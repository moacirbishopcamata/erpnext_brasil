# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os cadastros do Bloco 0 contra o que os demais blocos citam.

Teste-âncora: `test_falta_sobra_e_repeticao_sao_recusadas`, porque o PVA recusa o arquivo nos três casos.
"""

import unittest
from dataclasses import replace
from decimal import Decimal

from erpnext_brasil.contabil.efd_bloco_0 import (
	ATIVIDADE_INDUSTRIAL,
	ATIVIDADE_OUTROS,
	Contabilista,
	DadosComplementares,
	Identificacao,
	Item,
	Participante,
)
from erpnext_brasil.contabil.efd_cadastros import (
	Referencias,
	codigo_do_participante,
	montar_bloco_0,
	referencias_dos_blocos,
	reunir,
	tabela_de_unidades,
	texto_do_cadastro,
)
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido

CNPJ = "11222333000181"

IDENTIFICACAO = Identificacao(
	codigo_versao="020",
	data_inicial="01012026",
	data_final="31012026",
	nome="Empresa",
	uf="RO",
	inscricao_estadual="1",
	codigo_municipio="1100205",
	perfil="A",
	atividade=ATIVIDADE_OUTROS,
	cnpj=CNPJ,
)
CONTABILISTA = Contabilista("Fulano", "52998224725", "RO-001234/O-5", "a@exemplo.com.br", "1100205")
COMPLEMENTO = DadosComplementares("Empresa", "76801000", "Rua A", "Centro")


def _participante(codigo: str = CNPJ) -> Participante:
	return Participante(codigo, "Cliente", "01058", cnpj=CNPJ, codigo_municipio="1100205", endereco="Rua A")


def _item(codigo: str = "P1", unidade: str = "UN") -> Item:
	return Item(codigo=codigo, descricao="Produto", unidade_inventario=unidade, tipo="00")


def _citados(participantes=(), itens=(), unidades=()) -> Referencias:
	return Referencias(frozenset(participantes), frozenset(itens), frozenset(unidades))


def _bloco(participantes=(), unidades=None, itens=(), citados=None) -> list[dict]:
	return montar_bloco_0(
		IDENTIFICACAO,
		COMPLEMENTO,
		CONTABILISTA,
		list(participantes),
		unidades or {},
		list(itens),
		citados or _citados(),
	)


class TestContabilistaEClassificacao(unittest.TestCase):
	def _registros(self, identificacao: Identificacao, contabilista: Contabilista | None) -> list[str]:
		bloco = montar_bloco_0(identificacao, COMPLEMENTO, contabilista, [], {}, [], _citados())

		self.assertEqual(bloco[-1]["QTD_LIN_0"], str(len(bloco)))

		return [linha["REG"] for linha in bloco]

	def test_a_ordem_e_a_do_guia(self):
		industria = replace(IDENTIFICACAO, atividade=ATIVIDADE_INDUSTRIAL, classificacao_industrial="00")

		self.assertEqual(
			self._registros(industria, CONTABILISTA), ["0000", "0001", "0002", "0005", "0100", "0990"]
		)
		self.assertEqual(
			self._registros(IDENTIFICACAO, CONTABILISTA), ["0000", "0001", "0005", "0100", "0990"]
		)

	def test_sem_contabilista_so_o_perfil_c_sai(self):
		for perfil in ("A", "B"):
			with self.subTest(perfil), self.assertRaisesRegex(EfdInvalido, "contabilista"):
				self._registros(replace(IDENTIFICACAO, perfil=perfil), None)

		self.assertEqual(
			self._registros(replace(IDENTIFICACAO, perfil="C"), None), ["0000", "0001", "0005", "0990"]
		)


class TestReferencias(unittest.TestCase):
	def test_cada_campo_que_aponta_para_um_cadastro_e_lido(self):
		citados = referencias_dos_blocos(
			[
				[{"REG": "C100", "COD_PART": CNPJ}, {"REG": "C190", "VL_OPR": Decimal("1")}],
				[{"REG": "H010", "COD_ITEM": "P1", "UNID": "UN", "COD_PART": ""}],
				[
					{"REG": "K220", "COD_ITEM_ORI": "P2", "COD_ITEM_DEST": "P3"},
					{"REG": "K235", "COD_ITEM": "P1"},
				],
			]
		)

		self.assertEqual(citados, _citados([CNPJ], ["P1", "P2", "P3"], ["UN"]))

	def test_campo_vazio_e_bloco_sem_registro_nao_citam_nada(self):
		vazios = [[], [{"REG": "C100", "COD_PART": ""}, {"REG": "C100", "COD_PART": None}]]

		self.assertEqual(referencias_dos_blocos(vazios), _citados())
		self.assertEqual(referencias_dos_blocos([]), _citados())


class TestCodigoDoParticipante(unittest.TestCase):
	def test_a_mesma_empresa_cliente_e_fornecedora_tem_um_codigo_so(self):
		self.assertEqual(
			codigo_do_participante("C", "ACME", CNPJ), codigo_do_participante("F", "Acme SA", CNPJ)
		)

	def test_sem_cnpj_o_nome_igual_nao_junta_cliente_e_fornecedor(self):
		for documento in ("", "11122233344"):
			with self.subTest(documento=documento):
				self.assertEqual(codigo_do_participante("C", "João", documento), "C-João")
				self.assertEqual(codigo_do_participante("F", "João", documento), "F-João")

	def test_nomes_longos_e_parecidos_continuam_distintos_e_cabem_no_campo(self):
		nomes = ["N" * 58, "N" * 59, "N" * 139 + "1", "N" * 139 + "2", "A|B", "A B", "A  B"]
		codigos = [codigo_do_participante("C", nome, "") for nome in nomes]

		self.assertEqual(len(set(codigos)), len(nomes))
		self.assertTrue(all(len(codigo) <= 60 and "|" not in codigo for codigo in codigos), codigos)
		self.assertEqual(codigos[0], "C-" + "N" * 58)


class TestTextoEUnidades(unittest.TestCase):
	def test_o_separador_e_a_quebra_de_linha_saem_do_texto(self):
		self.assertEqual(texto_do_cadastro("Parafuso | 10mm\nzincado"), "Parafuso 10mm zincado")
		self.assertEqual(texto_do_cadastro("abcdef", 3), "abc")

		for vazio in (None, "", "|"):
			with self.subTest(vazio=vazio):
				self.assertEqual(texto_do_cadastro(vazio), "")

	def test_duas_unidades_no_mesmo_codigo_sao_recusadas(self):
		self.assertEqual(tabela_de_unidades([("UN", "Unidade"), ("UN", "Unidade")]), {"UN": "Unidade"})
		self.assertEqual(tabela_de_unidades([]), {})

		with self.assertRaisesRegex(EfdInvalido, "símbolo"):
			tabela_de_unidades([("Metro", "Metro Cúbico"), ("Metro", "Metro Quadrado")])


class TestReunir(unittest.TestCase):
	def test_todas_as_faltas_aparecem_de_uma_vez(self):
		prontos, faltas = reunir(
			[
				("Item A", lambda: _item("")),
				("Item B", lambda: _item("B")),
				("Item C", lambda: _item("C", unidade="")),
			]
		)

		self.assertEqual([item.codigo for item in prontos], ["B"])
		self.assertEqual([falta.split(":")[0] for falta in faltas], ["Item A", "Item C"])
		self.assertEqual(reunir([]), ([], []))

	def test_erro_que_nao_e_de_cadastro_nao_e_escondido(self):
		with self.assertRaises(ZeroDivisionError):
			reunir([("Item", lambda: 1 / 0)])


class TestMontarBloco0(unittest.TestCase):
	def test_a_ordem_e_a_contagem_do_bloco(self):
		linhas = _bloco(
			[_participante()],
			{"UN": "Unidade", "KG": "Quilograma"},
			[_item("P2", "KG"), _item("P1")],
			_citados([CNPJ], ["P1", "P2"], ["UN"]),
		)

		self.assertEqual(
			[linha["REG"] for linha in linhas],
			["0000", "0001", "0005", "0100", "0150", "0190", "0190", "0200", "0200", "0990"],
		)
		self.assertEqual([linha["COD_ITEM"] for linha in linhas if linha["REG"] == "0200"], ["P1", "P2"])
		self.assertEqual(linhas[-1]["QTD_LIN_0"], "10")

	def test_periodo_sem_movimento_nao_tem_cadastro(self):
		self.assertEqual([linha["REG"] for linha in _bloco()], ["0000", "0001", "0005", "0100", "0990"])

	def test_falta_sobra_e_repeticao_sao_recusadas(self):
		um, unidade = _item(), {"UN": "Unidade"}
		casos = {
			"participante sem cadastro": ([], {}, [], _citados([CNPJ])),
			"participante não citado": ([_participante()], {}, [], _citados()),
			"participante repetido": ([_participante(), _participante()], {}, [], _citados([CNPJ])),
			"item sem cadastro": ([], {}, [], _citados(itens=["P1"])),
			"item não citado": ([], unidade, [um], _citados()),
			"item repetido": ([], unidade, [um, um], _citados(itens=["P1"])),
			"unidade do inventário sem cadastro": (
				[],
				unidade,
				[um],
				_citados(itens=["P1"], unidades=["CX"]),
			),
			"unidade do item sem cadastro": ([], {}, [um], _citados(itens=["P1"])),
			"unidade não citada": ([], unidade, [], _citados()),
		}

		for nome, argumentos in casos.items():
			with self.subTest(caso=nome), self.assertRaises(EfdInvalido):
				_bloco(*argumentos)


if __name__ == "__main__":
	unittest.main()
