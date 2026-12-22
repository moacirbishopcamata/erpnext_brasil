# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/ecf_respostas.py` e da costura dele com o DocType `Respostas ECF`.

O alvo é a costura: o JSON do DocType (que o Frappe cria) e o módulo puro (que lê os campos) são duas formas
do mesmo objeto, e um nome divergente entre elas faria a resposta digitada na tela nunca chegar ao arquivo.
"""

import ast
import json
import unittest
from datetime import date
from pathlib import Path

from erpnext_brasil.contabil.ecf_aplicabilidade import exigir_aplicavel
from erpnext_brasil.contabil.ecf_arquivo import (
	montar_arquivo_ecf,
	montar_bloco_0,
	serializar_arquivo_ecf,
	validar_estrutura,
)
from erpnext_brasil.contabil.ecf_bloco_0 import DadosCadastrais, IdentificacaoEcf
from erpnext_brasil.contabil.ecf_campos import EcfInvalida
from erpnext_brasil.contabil.ecf_parametros import (
	FORMAS_DE_TRIBUTACAO,
	INDICADORES_0020,
	INDICADORES_0021,
)
from erpnext_brasil.contabil.ecf_respostas import (
	CAMPOS_DA_FICHA,
	ETAPAS_FORA_DO_SISTEMA,
	nome_do_campo,
	periodo_do_ano,
	respostas_de,
	validar_respostas,
)

RAIZ = Path(__file__).resolve().parents[1]
DOCTYPE = RAIZ / "registros_fiscais" / "doctype" / "respostas_ecf" / "respostas_ecf.json"


def ficha_lucro_real() -> dict:
	"""Uma ficha de Lucro Real trimestral, completa. Cada resposta é explícita: nada vem de padrão."""
	return {
		"company": "Empresa Teste",
		"ano_calendario": 2025,
		"indicador_situacao_inicio_periodo": "0",
		"orgao_publico": "Não",
		"inativa_o_ano_todo": "Não",
		"optante_refis": "N",
		"forma_tributacao": "1",
		"forma_apuracao": "T",
		"qualificacao_pj": "01",
		"forma_tributacao_periodo": "RRRR",
		"aliquota_csll": "1",
		**{nome_do_campo(i): "N" for i in INDICADORES_0020},
		"representante_nome": "Maria Representante",
		"representante_cpf_cnpj": "52998224725",
		"representante_qualificacao": "203",
		"representante_email": "maria@empresa.com.br",
		"representante_telefone": "6932221111",
		"contador_nome": "Jose Contador",
		"contador_cpf": "11144477735",
		"contador_crc": "RO012345",
		"contador_email": "jose@contador.com.br",
		"contador_telefone": "6932223333",
		"confirmado": 1,
	}


def _json_do_doctype() -> dict:
	return json.loads(DOCTYPE.read_text(encoding="utf-8"))


class TestCosturaComODocType(unittest.TestCase):
	def setUp(self):
		self.campos = {c["fieldname"]: c for c in _json_do_doctype()["fields"]}

	def test_a_ficha_declara_todo_campo_que_o_modulo_le(self):
		faltando = [c for c in CAMPOS_DA_FICHA if c not in self.campos]

		self.assertEqual(faltando, [], "campo lido pelo módulo e inexistente no DocType")

	def test_o_doctype_nao_tem_campo_de_resposta_que_o_modulo_ignora(self):
		estruturais = {"Section Break", "Column Break"}
		sobrando = [
			nome
			for nome, c in self.campos.items()
			if c["fieldtype"] not in estruturais and nome not in CAMPOS_DA_FICHA
		]

		self.assertEqual(sobrando, [], "campo digitado na tela que nunca chega ao arquivo")

	def test_field_order_cobre_todos_os_campos(self):
		doc = _json_do_doctype()

		self.assertEqual(doc["field_order"], [c["fieldname"] for c in doc["fields"]])

	def test_os_indicadores_sao_sim_nao_sem_padrao(self):
		for indicador in (*INDICADORES_0020, *INDICADORES_0021):
			campo = self.campos[nome_do_campo(indicador)]

			with self.subTest(indicador=indicador):
				self.assertEqual(campo["fieldtype"], "Select")
				self.assertEqual(campo["options"], "\nS\nN")
				self.assertNotIn("default", campo)

	def test_nenhum_campo_de_resposta_tem_valor_padrao(self):
		com_padrao = [nome for nome, c in self.campos.items() if "default" in c]

		self.assertEqual(com_padrao, [])

	def test_forma_de_tributacao_aceita_o_que_a_regra_aceita(self):
		opcoes = self.campos["forma_tributacao"]["options"].split("\n")[1:]

		self.assertEqual(opcoes, [k for k in FORMAS_DE_TRIBUTACAO if k != "10"])

	def test_o_que_a_api_trata_como_opcional_nao_e_obrigatorio_na_tela(self):
		obrigatorios = {nome for nome, c in self.campos.items() if c.get("reqd")}

		self.assertEqual(
			obrigatorios,
			{
				"company",
				"ano_calendario",
				"indicador_situacao_inicio_periodo",
				"optante_refis",
				"forma_tributacao",
				"aliquota_csll",
			},
		)

	def test_programas_so_aparecem_com_a_empresa_habilitada(self):
		for indicador in INDICADORES_0021:
			self.assertEqual(self.campos[nome_do_campo(indicador)]["depends_on"], "eval:doc.ind_pj_hab=='S'")

	def test_um_registro_por_empresa_e_ano(self):
		self.assertEqual(_json_do_doctype()["autoname"], "format:ECF-{company}-{ano_calendario}")


class TestRespostasDe(unittest.TestCase):
	def test_ficha_completa_vira_um_bloco_0_valido(self):
		respostas = respostas_de(ficha_lucro_real())
		inicio, fim = periodo_do_ano(respostas.ano_calendario)

		bloco = montar_bloco_0(
			IdentificacaoEcf("11222333000181", "EMPRESA TESTE", inicio, fim, "0", "0"),
			respostas.p10,
			respostas.p20,
			DadosCadastrais(
				"2062", "6201501", "RUA A", "10", "CENTRO", "RO", "1100205", "76801000", "a@b.com.br"
			),
			respostas.p21,
			respostas.signatarios,
		)
		linhas = montar_arquivo_ecf(bloco)
		validar_estrutura(linhas)
		texto = serializar_arquivo_ecf(linhas)

		self.assertIn("|0010||N|1|T|01|RRRR|", texto)
		self.assertEqual(sum(1 for linha in texto.split("\r\n") if linha.startswith("|0930|")), 2)
		self.assertTrue(texto.endswith("\r\n"))

	def test_contador_entra_com_a_qualificacao_900(self):
		respostas = respostas_de(ficha_lucro_real())

		self.assertEqual([s.qualificacao for s in respostas.signatarios], ["203", "900"])
		self.assertEqual(respostas.signatarios[1].crc, "RO012345")

	def test_sem_nome_nao_ha_signatario(self):
		ficha = {**ficha_lucro_real(), "representante_nome": "", "contador_nome": ""}

		self.assertEqual(respostas_de(ficha).signatarios, ())

	def test_programas_so_existem_com_habilitacao(self):
		self.assertIsNone(respostas_de(ficha_lucro_real()).p21)

		habilitada = {**ficha_lucro_real(), "ind_pj_hab": "S"}
		habilitada.update({nome_do_campo(i): "N" for i in INDICADORES_0021})
		habilitada["ind_repes"] = "S"

		self.assertEqual(respostas_de(habilitada).p21.indicadores["IND_REPES"], "S")

	def test_campo_vazio_continua_vazio(self):
		respostas = respostas_de({**ficha_lucro_real(), "ind_op_ext": ""})

		self.assertEqual(respostas.p20.indicadores["IND_OP_EXT"], "")

	def test_aplicabilidade_nao_respondida_vira_none(self):
		respostas = respostas_de({**ficha_lucro_real(), "orgao_publico": ""})

		self.assertIsNone(respostas.orgao_publico)
		with self.assertRaises(EcfInvalida) as erro:
			exigir_aplicavel(False, respostas.orgao_publico, respostas.inativa_o_ano_todo)

		self.assertTrue(erro.exception.ausente)

	def test_sim_e_nao(self):
		respostas = respostas_de({**ficha_lucro_real(), "orgao_publico": "Sim"})

		self.assertIs(respostas.orgao_publico, True)
		self.assertIs(respostas.inativa_o_ano_todo, False)

	def test_resposta_de_aplicabilidade_fora_da_lista_e_recusada(self):
		with self.assertRaises(EcfInvalida):
			respostas_de({**ficha_lucro_real(), "orgao_publico": "talvez"})

	def test_ano_ausente_ou_invalido(self):
		for ano in (None, 0, "abc"):
			with self.subTest(ano=ano), self.assertRaises(EcfInvalida):
				respostas_de({**ficha_lucro_real(), "ano_calendario": ano})

	def test_periodo_e_o_ano_inteiro(self):
		self.assertEqual(periodo_do_ano(2025), (date(2025, 1, 1), date(2025, 12, 31)))


class TestValidarRespostas(unittest.TestCase):
	def test_ficha_completa_passa(self):
		self.assertIsNone(validar_respostas(respostas_de(ficha_lucro_real())))

	def test_falta_responder_um_indicador_e_dita_pelo_nome(self):
		with self.assertRaises(EcfInvalida) as erro:
			validar_respostas(respostas_de({**ficha_lucro_real(), "ind_op_ext": ""}))

		self.assertEqual(erro.exception.campo, "IND_OP_EXT")
		self.assertTrue(erro.exception.ausente)

	def test_sem_forma_de_tributacao(self):
		with self.assertRaises(EcfInvalida) as erro:
			validar_respostas(respostas_de({**ficha_lucro_real(), "forma_tributacao": ""}))

		self.assertTrue(erro.exception.ausente)

	def test_sem_contador_e_recusada_fora_da_imune(self):
		with self.assertRaises(EcfInvalida) as erro:
			validar_respostas(respostas_de({**ficha_lucro_real(), "contador_nome": ""}))

		self.assertEqual(erro.exception.campo, "signatarios")

	def test_regra_do_manual_e_aplicada_na_confirmacao(self):
		"""IND_OP_VINC deve ser N quando IND_OP_EXT é N: a ficha não confirma o que o PVA recusaria."""
		with self.assertRaises(EcfInvalida) as erro:
			validar_respostas(respostas_de({**ficha_lucro_real(), "ind_op_vinc": "S"}))

		self.assertEqual(erro.exception.campo, "IND_OP_VINC")

	def test_futebol_e_recusado(self):
		with self.assertRaises(EcfInvalida):
			validar_respostas(respostas_de({**ficha_lucro_real(), "forma_tributacao": "10"}))


class TestEtapasForaDoSistema(unittest.TestCase):
	def test_o_usuario_e_avisado_do_que_nao_e_feito_aqui(self):
		texto = " ".join(ETAPAS_FORA_DO_SISTEMA)

		for termo in ("PVA", "ECD", "ECF anterior", "certificado"):
			with self.subTest(termo=termo):
				self.assertIn(termo, texto)


class TestGeracaoIntegrada(unittest.TestCase):
	"""A camada Frappe não roda aqui; confere-se o que o código declara (`ast`), como os demais testes de costura."""

	def _funcao(self):
		fonte = (RAIZ / "integracao" / "ecf_geracao.py").read_text(encoding="utf-8")

		return next(
			n for n in ast.parse(fonte).body if isinstance(n, ast.FunctionDef) and n.name == "gerar_ecf"
		)

	def test_permissao_vem_antes_de_qualquer_leitura(self):
		corpo = ast.unparse(self._funcao())

		self.assertLess(corpo.index("has_permission('Company'"), corpo.index("_ficha_confirmada"))
		self.assertLess(
			corpo.index("has_permission('Arquivo SPED', 'create'"), corpo.index("_ficha_confirmada")
		)

	def test_nao_ignora_permissao(self):
		fonte = (RAIZ / "integracao" / "ecf_geracao.py").read_text(encoding="utf-8")

		usadas = {
			n.arg for n in ast.walk(ast.parse(fonte)) if isinstance(n, ast.keyword) and n.arg is not None
		}

		self.assertNotIn("ignore_permissions", usadas)

	def test_o_botao_esta_ligado_no_hooks(self):
		hooks = ast.parse((RAIZ / "hooks.py").read_text(encoding="utf-8"))
		mapa = next(
			n.value
			for n in hooks.body
			if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "doctype_js"
		)
		doctype_js = {
			ast.literal_eval(k): ast.literal_eval(v) for k, v in zip(mapa.keys, mapa.values, strict=True)
		}

		self.assertEqual(doctype_js["Respostas ECF"], "public/js/geracao_ecf.js")
		self.assertTrue((RAIZ / "public" / "js" / "geracao_ecf.js").is_file())


if __name__ == "__main__":
	unittest.main()
