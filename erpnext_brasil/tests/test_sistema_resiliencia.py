# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Base de resiliência das ferramentas: executor, redator, confinamento de caminhos e log com teto.

Os testes do executor usam processos reais, porque prazo e cano cheio só existem de verdade.
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from erpnext_brasil.persistencia.documentos import ArquivoIlegivel
from erpnext_brasil.persistencia.json_arquivo import RepositorioJson
from erpnext_brasil.persistencia.sqlite_arquivo import RepositorioSqlite
from erpnext_brasil.sistema.caminhos import CaminhoForaDaPasta, confinar
from erpnext_brasil.sistema.execucao import executar
from erpnext_brasil.sistema.limites import RegistroRotativo
from erpnext_brasil.sistema.redator import MASCARA, Redator
from erpnext_brasil.tests.ajudantes import entradas_malformadas


def _python(codigo: str) -> list[str]:
	return [sys.executable, "-c", codigo]


class TestExecutor(unittest.TestCase):
	def test_devolve_codigo_saida_e_erro(self):
		resultado = executar(
			_python("import sys; print('oi'); print('ruim', file=sys.stderr); sys.exit(3)"), prazo=20
		)

		self.assertEqual((resultado.codigo, resultado.ok), (3, False))
		self.assertEqual((resultado.saida.strip(), resultado.erro.strip()), ("oi", "ruim"))

	def test_prazo_estourado_encerra_e_diz_o_comando_e_o_prazo(self):
		inicio = time.monotonic()
		resultado = executar(_python("import time; time.sleep(60)"), prazo=0.5)

		self.assertTrue(resultado.estourou_o_prazo)
		self.assertFalse(resultado.ok)
		self.assertIn("0.5 s", resultado.motivo)
		self.assertIn(sys.executable, resultado.motivo)
		self.assertLess(time.monotonic() - inicio, 15)

	def test_saida_acima_do_limite_e_cortada_sem_travar_o_processo(self):
		resultado = executar(_python("print('x' * 3_000_000)"), prazo=30, limite_de_saida=1000)

		self.assertTrue(resultado.ok)
		self.assertTrue(resultado.truncada)
		self.assertEqual(len(resultado.saida), 1000)

	def test_saida_no_limite_exato_nao_e_truncada(self):
		resultado = executar(
			_python("import sys; sys.stdout.write('x' * 1000)"), prazo=20, limite_de_saida=1000
		)

		self.assertFalse(resultado.truncada)
		self.assertEqual(len(resultado.saida), 1000)

	def test_comando_inexistente_e_resultado_e_nao_excecao(self):
		resultado = executar(["comando-que-nao-existe-xyz"], prazo=5)

		self.assertIsNone(resultado.codigo)
		self.assertFalse(resultado.ok)
		self.assertIn("comando-que-nao-existe-xyz", resultado.motivo)

	def test_argumento_com_sintaxe_de_shell_chega_literal(self):
		perigoso = "; echo invadido && $(whoami)"
		resultado = executar([*_python("import sys; print(sys.argv[1])"), perigoso], prazo=20)

		self.assertEqual(resultado.saida.strip(), perigoso)

	def test_ambiente_informado_chega_ao_processo(self):
		resultado = executar(
			_python("import os; print(os.environ['TESTE_X'])"),
			prazo=20,
			ambiente={**os.environ, "TESTE_X": "valor"},
		)

		self.assertEqual(resultado.saida.strip(), "valor")

	def test_texto_de_shell_lista_vazia_e_limites_nao_positivos_sao_recusados(self):
		for comando in ("ls -la", [], ["ls", 1]):
			with self.subTest(comando=comando), self.assertRaises(ValueError):
				executar(comando, prazo=1)

		for limites in ({"prazo": 0}, {"prazo": 1, "limite_de_saida": 0}):
			with self.subTest(limites=limites), self.assertRaises(ValueError):
				executar(["x"], **limites)


class TestRedator(unittest.TestCase):
	def test_mascara_todas_as_ocorrencias_e_as_formas_codificadas(self):
		redator = Redator()
		redator.registrar('s&nh@ "é"')
		puro = 's&nh@ "é"'
		texto = redator.mascarar(f'{puro}, de novo {puro}, url s%26nh%40%20%22%C3%A9%22, json s&nh@ \\"é\\"')

		self.assertEqual(texto.count(MASCARA), 4)
		self.assertNotIn("nh", texto)

	def test_segredo_contido_em_outro_nao_deixa_resto(self):
		redator = Redator()
		redator.registrar("abc")
		redator.registrar("abc123")

		self.assertEqual(redator.mascarar("senha=abc123"), f"senha={MASCARA}")

	def test_segredo_vazio_nao_mascara_nada_e_o_repr_nao_revela(self):
		redator = Redator()
		redator.registrar("")
		self.assertEqual(redator.mascarar("texto"), "texto")

		redator.registrar("segredo")
		self.assertNotIn("segredo", repr(redator))


class TestConfinar(unittest.TestCase):
	def setUp(self):
		pasta = tempfile.TemporaryDirectory()
		self.addCleanup(pasta.cleanup)
		self.base = Path(pasta.name) / "sites"
		self.base.mkdir()

	def test_caminho_de_dentro_e_devolvido_resolvido(self):
		self.assertEqual(confinar(self.base, "a/b.json"), self.base.resolve() / "a" / "b.json")

	def test_o_que_sai_da_pasta_e_recusado_nas_duas_convencoes(self):
		posix = ("", "..", "../x", "a/../../x", "/etc/passwd", "a\0b")
		windows = ("C:\\x", "C:x", "\\\\srv\\c", "a\\..\\..\\x")

		for fora in posix + windows:
			with self.subTest(caminho=fora), self.assertRaises(CaminhoForaDaPasta):
				confinar(self.base, fora)

	def test_link_simbolico_para_fora_e_recusado(self):
		fora = self.base.parent / "fora"
		fora.mkdir()

		try:
			(self.base / "atalho").symlink_to(fora, target_is_directory=True)
		except OSError as erro:
			self.skipTest(f"este sistema não deixa criar link simbólico: {erro}")

		with self.assertRaises(CaminhoForaDaPasta):
			confinar(self.base, "atalho/x")


class TestRegistroRotativo(unittest.TestCase):
	def setUp(self):
		pasta = tempfile.TemporaryDirectory()
		self.addCleanup(pasta.cleanup)
		self.caminho = Path(pasta.name) / "logs" / "acoes.log"

	def test_passa_do_teto_roda_descarta_o_mais_antigo_e_mantem_o_mais_recente(self):
		registro = RegistroRotativo(self.caminho, teto=100, arquivos=3)

		for numero in range(200):
			registro.escrever(f"linha {numero:04d}")

		arquivos = sorted(self.caminho.parent.iterdir())
		self.assertEqual([a.name for a in arquivos], ["acoes.log", "acoes.log.1", "acoes.log.2"])
		self.assertTrue(all(a.stat().st_size <= 100 for a in arquivos))
		self.assertTrue(self.caminho.read_text(encoding="utf-8").endswith("linha 0199\n"))
		self.assertNotIn("linha 0000", "".join(a.read_text(encoding="utf-8") for a in arquivos))

	def test_um_arquivo_so_tambem_respeita_o_teto(self):
		registro = RegistroRotativo(self.caminho, teto=30, arquivos=1)

		for numero in range(20):
			registro.escrever(f"linha {numero}")

		self.assertEqual(len(list(self.caminho.parent.iterdir())), 1)
		self.assertLessEqual(self.caminho.stat().st_size, 30)

	def test_linha_maior_que_o_teto_e_cortada_sem_quebrar_acento(self):
		RegistroRotativo(self.caminho, teto=10).escrever("é" * 50)

		self.assertLessEqual(self.caminho.stat().st_size, 10)
		self.assertEqual(self.caminho.read_text(encoding="utf-8"), "éééé\n")

	def test_quebra_de_linha_nao_forja_outra_entrada(self):
		RegistroRotativo(self.caminho).escrever("um\r\ndois\ntrês")

		self.assertEqual(self.caminho.read_text(encoding="utf-8"), "um dois três\n")

	def test_limites_nao_positivos_sao_recusados(self):
		for limites in ({"teto": 0}, {"arquivos": 0}):
			with self.subTest(limites=limites), self.assertRaises(ValueError):
				RegistroRotativo(self.caminho, **limites)

	@unittest.skipIf(os.name == "nt", "no Windows vale a ACL da pasta do usuário, não o modo POSIX")
	def test_o_arquivo_nasce_so_do_dono(self):
		RegistroRotativo(self.caminho).escrever("x")

		self.assertEqual(self.caminho.stat().st_mode & 0o777, 0o600)


class TestLeitoresDePersistencia(unittest.TestCase):
	def setUp(self):
		pasta = tempfile.TemporaryDirectory()
		self.addCleanup(pasta.cleanup)
		self.pasta = Path(pasta.name)

	def test_registro_json_malformado_e_ilegivel_e_nunca_outra_excecao(self):
		valido = self.pasta / "valido.json"
		RepositorioJson(valido).gravar("instancias", "a", {"porta": 8001})
		caminho = self.pasta / "registro.json"

		for conteudo in entradas_malformadas(valido.read_bytes()):
			caminho.write_bytes(conteudo)

			try:
				RepositorioJson(caminho).listar("instancias")
			except ArquivoIlegivel:
				pass

	@unittest.skipIf(os.name == "nt", "no Windows vale a ACL da pasta do usuário, não o modo POSIX")
	def test_arquivos_de_estado_nascem_so_do_dono(self):
		RepositorioJson(self.pasta / "a.json").gravar("c", "k", {"v": 1})
		RepositorioSqlite(self.pasta / "a.db").gravar("c", "k", {"v": 1})

		for caminho in self.pasta.iterdir():
			with self.subTest(arquivo=caminho.name):
				self.assertEqual(caminho.stat().st_mode & 0o777, 0o600)
