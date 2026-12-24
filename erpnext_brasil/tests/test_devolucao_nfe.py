# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução, de venda e de compra, do lado puro.

Teste-âncora: `test_tributacao_diferente_da_venda_e_recusada`. A SEFAZ dispensa a devolução das regras de alíquota do IBS
e da CBS: a divergência seria **autorizada**, e só apareceria na apuração.
"""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from erpnext_brasil.fiscal.cfop import (
	FINALIDADE_COMERCIALIZACAO,
	FINALIDADE_INDUSTRIALIZACAO,
	cfop_devolucao_compra,
	cfop_devolucao_transferencia_entrada,
	cfop_devolucao_transferencia_saida,
	cfop_devolucao_venda,
)
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.devolucao import (
	CFOP_DE_DEVOLUCAO_DE_COMPRA,
	CFOP_DE_DEVOLUCAO_DE_VENDA,
	DevolucaoInvalida,
	LinhaDaNota,
	NotaDevolvida,
	conferir_cfop,
	conferir_espelho,
	conferir_fornecedor,
	conferir_quem_emite,
	conferir_regime,
	identificacao_da_devolucao,
	pagamento_da_devolucao,
	tributos_da_devolucao_de_compra,
)
from erpnext_brasil.fiscal.documento.nfe import Identificacao, NFeInvalida, montar_ide
from erpnext_brasil.fiscal.natureza_operacao import natureza_da_devolucao

CHAVE = montar_chave("35", "2612", "11222333000181", "55", "1", "42", "1", "12345678")
VENDA = Identificacao(
	uf="35",
	municipio_fato_gerador="3550308",
	natureza_operacao="Devolucao de venda",
	serie="1",
	numero="43",
	codigo_numerico="87654321",
	emissao=datetime(2026, 12, 24, 10, tzinfo=timezone(timedelta(hours=-3))),
)
ORIGINAL = LinhaDaNota(
	"linha 1", Decimal(5), Decimal("500.00"), {"CST do ICMS": "00", "alíquota do ICMS": 18}
)


class TestIdentificacao(unittest.TestCase):
	def test_a_devolucao_e_entrada_com_a_nota_de_origem(self):
		ide = montar_ide(replace(VENDA, **identificacao_da_devolucao(NotaDevolvida(CHAVE))), CHAVE)

		self.assertEqual((ide["tpNF"], ide["finNFe"], ide["NFref"]), ("0", "4", {"refNFe": CHAVE}))
		# No XSD, `NFref` só pode vir depois de `verProc`.
		self.assertEqual(list(ide)[-2:], ["verProc", "NFref"])

	def test_a_de_compra_e_saida(self):
		ide = montar_ide(replace(VENDA, **identificacao_da_devolucao(NotaDevolvida(CHAVE, True))), CHAVE)

		self.assertEqual((ide["tpNF"], ide["finNFe"], ide["NFref"]), ("1", "4", {"refNFe": CHAVE}))

	def test_a_venda_nao_leva_referencia(self):
		self.assertNotIn("NFref", montar_ide(VENDA, CHAVE))

	def test_finalidade_e_referencia_so_andam_juntas(self):
		for campos in ({"finalidade": "4"}, {"nota_devolvida": CHAVE}):
			with self.subTest(campos), self.assertRaises(NFeInvalida):
				replace(VENDA, **campos).validar()

	def test_chave_de_origem_com_digito_errado_e_recusada(self):
		errada = CHAVE[:-1] + str((int(CHAVE[-1]) + 1) % 10)

		with self.assertRaises(ValueError):
			replace(VENDA, **identificacao_da_devolucao(NotaDevolvida(errada))).validar()

	def test_o_pagamento_e_sem_pagamento(self):
		(detalhe,) = pagamento_da_devolucao()["pag"]["detPag"]

		self.assertEqual((detalhe["tPag"], detalhe["vPag"]), ("90", "0.00"))


class TestQuemEmite(unittest.TestCase):
	def test_o_contribuinte_emite_a_propria_nota(self):
		with self.assertRaisesRegex(DevolucaoInvalida, "emitida por ele"):
			conferir_quem_emite("1")

		for indicador in ("2", "9"):
			conferir_quem_emite(indicador)


class TestFornecedor(unittest.TestCase):
	"""NT 2025.002, VC02-70 (1194) e VC02-72 (1330)."""

	EMPRESA = "99888777000166"

	def test_a_nota_e_do_fornecedor_ou_de_outra_filial_dele(self):
		for cnpj in ("11222333000181", "11222333000262"):
			with self.subTest(cnpj):
				conferir_fornecedor(CHAVE, cnpj, self.EMPRESA)

	def test_nota_de_outro_emitente_e_recusada(self):
		for documento in ("44555666000181", "", "12345678909"):
			with self.subTest(documento), self.assertRaisesRegex(DevolucaoInvalida, "não é o fornecedor"):
				conferir_fornecedor(CHAVE, documento, self.EMPRESA)

	def test_a_nossa_nota_de_entrada_serve(self):
		conferir_fornecedor(CHAVE, "12345678909", "11222333000181")

	def test_o_cpf_vai_com_zeros_na_chave(self):
		produtor = montar_chave("35", "2612", "00012345678909", "55", "920", "42", "1", "12345678")

		conferir_fornecedor(produtor, "12345678909", self.EMPRESA)

		with self.assertRaises(DevolucaoInvalida):
			conferir_fornecedor(produtor, "98765432100", self.EMPRESA)

	def test_a_nota_avulsa_traz_o_cnpj_da_sefaz(self):
		avulsa = montar_chave("35", "2612", "11222333000181", "55", "890", "42", "1", "12345678")

		conferir_fornecedor(avulsa, "44555666000181", self.EMPRESA)


class TestRegime(unittest.TestCase):
	def test_o_simples_devolve_a_qualquer_regime(self):
		conferir_regime("3", {"CST do ICMS": "00"}, "linha 1")

		for crt in ("1", "4"):
			conferir_regime(crt, {"CSOSN": "102"}, "linha 1")
			conferir_regime(crt, {"CST do ICMS": "00"}, "linha 1")

		conferir_regime("1", {"CST do ICMS": "60"}, "linha 1")

	def test_o_mei_nao_tem_codigo_para_a_st(self):
		with self.assertRaisesRegex(DevolucaoInvalida, "CSOSN 500"):
			conferir_regime("4", {"CST do ICMS": "60"}, "linha 1")

	def test_do_regime_normal_para_o_simples_e_recusado(self):
		for crt, tributacao in (
			("3", {"CSOSN": "102"}),
			("2", {"CSOSN": "101"}),
		):
			with self.subTest(crt), self.assertRaisesRegex(DevolucaoInvalida, "fornecedor do Simples"):
				conferir_regime(crt, tributacao, "linha 1")


class TestTributosDaCompra(unittest.TestCase):
	TOTAIS = {  # noqa: RUF012
		"ICMSTot": {"vICMS": "18.00", "vIPI": "5.00", "vPIS": "1.65", "vCOFINS": "7.60", "vNF": "105.00"},
		"IBSCBSTot": {"vBCIBSCBS": "100.00"},
	}

	def _devolver(self, cfop: str, crt: str = "3", **impostos):
		item = {
			"prod": {"CFOP": cfop},
			"imposto": {
				"ICMS": {"ICMS00": {"vICMS": "18.00"}},
				"IPI": {"cEnq": "999", "IPITrib": {"CST": "50", "vIPI": "5.00"}},
				"PIS": {"PISAliq": {"CST": "01", "vPIS": "1.65"}},
				"COFINS": {"COFINSAliq": {"CST": "01", "vCOFINS": "7.60"}},
				**impostos,
			},
		}
		(devolvido,), totais = tributos_da_devolucao_de_compra([item], self.TOTAIS, [Decimal(100) / 3], crt)

		return devolvido, totais

	def test_quem_revende_devolve_o_ipi_fora_do_imposto(self):
		item, totais = self._devolver("5202")

		self.assertNotIn("IPI", item["imposto"])
		self.assertEqual(item["impostoDevol"], {"pDevol": "33.33", "IPI": {"vIPIDevol": "5.00"}})
		# `det` é sequência no XSD: `impostoDevol` vem depois de `imposto`.
		self.assertEqual(list(item), ["prod", "imposto", "impostoDevol"])
		icmstot = totais["ICMSTot"]
		self.assertEqual((icmstot["vIPI"], icmstot["vIPIDevol"]), ("0.00", "5.00"))
		self.assertEqual((icmstot["vNF"], icmstot["vICMS"]), ("105.00", "18.00"))
		self.assertEqual(totais["IBSCBSTot"], self.TOTAIS["IBSCBSTot"])

	def test_a_industria_destaca_o_ipi(self):
		item, totais = self._devolver("6201")

		self.assertNotIn("impostoDevol", item)
		self.assertIn("IPITrib", item["imposto"]["IPI"])
		self.assertEqual((totais["ICMSTot"]["vIPI"], totais["ICMSTot"]["vIPIDevol"]), ("5.00", "0.00"))

	def test_sem_ipi_nao_ha_o_que_devolver(self):
		item, _totais = self._devolver("5202", IPI={"cEnq": "999", "IPINT": {"CST": "53"}})

		self.assertNotIn("impostoDevol", item)

	def test_pis_e_cofins_vao_zerados_com_cst_49(self):
		item, totais = self._devolver("5202")

		self.assertEqual(item["imposto"]["PIS"]["PISOutr"]["CST"], "49")
		self.assertEqual(item["imposto"]["COFINS"]["COFINSOutr"]["vCOFINS"], "0.00")
		self.assertEqual((totais["ICMSTot"]["vPIS"], totais["ICMSTot"]["vCOFINS"]), ("0.00", "0.00"))

	def test_o_item_recebido_nao_muda(self):
		original = {"prod": {"CFOP": "5202"}, "imposto": {"IPI": {"IPITrib": {"vIPI": "5.00"}}}}
		tributos_da_devolucao_de_compra([original], self.TOTAIS, [Decimal(100)], "3")

		self.assertIn("IPI", original["imposto"])
		self.assertEqual(self.TOTAIS["ICMSTot"]["vPIS"], "1.65")

	def _icms(self, crt: str, **grupo) -> dict:
		item, _totais = self._devolver("5202", crt, ICMS={"ICMSxx": grupo})

		return item["imposto"]["ICMS"]

	def test_o_simples_destaca_o_icms_com_csosn_900(self):
		"""Resolução CGSN 140/2018, art. 59, § 9º. Sem base e imposto nos campos próprios, o fornecedor perde o crédito."""
		integral = {
			"orig": "0",
			"CST": "00",
			"modBC": "3",
			"vBC": "100.00",
			"pICMS": "18.0000",
			"vICMS": "18.00",
		}

		for crt in ("1", "4"):
			(grupo,) = self._icms(crt, **integral).values()
			self.assertEqual(grupo, {**{k: v for k, v in integral.items() if k != "CST"}, "CSOSN": "900"})

		self.assertEqual(self._icms("3", **integral), {"ICMSxx": integral})

	def test_a_reducao_vem_depois_da_base(self):
		grupo = {"orig": "0", "CST": "20", "modBC": "3", "pRedBC": "30.0000", "vBC": "70.00"}

		self.assertEqual(
			list(self._icms("1", **grupo, pICMS="18.0000", vICMS="12.60")["ICMSSN900"]),
			["orig", "CSOSN", "modBC", "vBC", "pRedBC", "pICMS", "vICMS"],
		)

	def test_sem_icms_na_compra_nao_se_inventa_base(self):
		self.assertEqual(self._icms("1", orig="0", CST="40"), {"ICMSSN900": {"orig": "0", "CSOSN": "900"}})
		self.assertEqual(self._icms("1", orig="0", CST="60"), {"ICMSSN500": {"orig": "0", "CSOSN": "500"}})

	def test_de_simples_para_simples_o_csosn_e_o_mesmo(self):
		grupo = {"orig": "0", "CSOSN": "102"}

		self.assertEqual(self._icms("1", **grupo), {"ICMSxx": grupo})

	def test_a_industria_do_simples_so_devolve_o_ipi(self):
		item, totais = self._devolver("5201", "1")

		self.assertEqual(item["impostoDevol"]["IPI"], {"vIPIDevol": "5.00"})
		self.assertEqual(totais["ICMSTot"]["vIPIDevol"], "5.00")

	def test_o_ibs_e_a_cbs_sao_espelho_menos_no_mei(self):
		"""NT 2026.005, itens 2.3 e 2.4."""
		for crt, leva in (("1", True), ("4", False)):
			item, totais = self._devolver("5202", crt, IBSCBS={"CST": "000"})

			with self.subTest(crt):
				self.assertEqual("IBSCBS" in item["imposto"], leva)
				self.assertEqual("IBSCBSTot" in totais, leva)


class TestCfop(unittest.TestCase):
	def test_todo_cfop_determinado_para_a_volta_e_aceito(self):
		determinados = {
			funcao(estado, propria)
			for funcao in (cfop_devolucao_venda, cfop_devolucao_transferencia_saida)
			for estado in (True, False)
			for propria in (True, False)
		}

		self.assertEqual(determinados, CFOP_DE_DEVOLUCAO_DE_VENDA)

	def test_todo_cfop_determinado_para_a_compra_devolvida_e_aceito(self):
		determinados = {
			funcao(estado, finalidade)
			for funcao in (cfop_devolucao_compra, cfop_devolucao_transferencia_entrada)
			for estado in (True, False)
			for finalidade in (FINALIDADE_COMERCIALIZACAO, FINALIDADE_INDUSTRIALIZACAO)
		}

		self.assertEqual(determinados, CFOP_DE_DEVOLUCAO_DE_COMPRA)

	def test_o_cfop_da_venda_nao_serve_a_compra(self):
		conferir_cfop("5202", "3", "linha 1", de_compra=True)

		with self.assertRaisesRegex(DevolucaoInvalida, "devolução de compra"):
			conferir_cfop("1202", "3", "linha 1", de_compra=True)

		with self.assertRaisesRegex(DevolucaoInvalida, "devolução de venda"):
			conferir_cfop("5202", "3", "linha 1")

	def test_transferencia_devolvida(self):
		self.assertEqual(cfop_devolucao_transferencia_saida(True, True), "1208")
		self.assertEqual(cfop_devolucao_transferencia_saida(False, False), "2209")
		self.assertEqual(cfop_devolucao_transferencia_entrada(True, FINALIDADE_INDUSTRIALIZACAO), "5208")
		self.assertEqual(cfop_devolucao_transferencia_entrada(False, FINALIDADE_COMERCIALIZACAO), "6209")

	def test_cfop_de_venda_e_recusado(self):
		for cfop in ("5102", "6108", ""):
			with self.subTest(cfop), self.assertRaisesRegex(DevolucaoInvalida, "não é de devolução"):
				conferir_cfop(cfop, "3", "linha 1")

	def test_o_mei_tem_lista_propria(self):
		conferir_cfop("1202", "4", "linha 1")
		conferir_cfop("1201", "3", "linha 1")

		with self.assertRaisesRegex(DevolucaoInvalida, "MEI"):
			conferir_cfop("1201", "4", "linha 1")


class TestEspelho(unittest.TestCase):
	def test_devolucao_parcial_com_a_mesma_tributacao(self):
		conferir_espelho(replace(ORIGINAL, quantidade=Decimal(2), valor=Decimal(200)), ORIGINAL)

	def test_vazio_e_zero_dizem_o_mesmo(self):
		vazia = replace(ORIGINAL, tributacao={"alíquota do IPI": None})
		conferir_espelho(vazia, replace(ORIGINAL, tributacao={"alíquota do IPI": 0.0}))

	def test_tributacao_diferente_da_venda_e_recusada(self):
		mudada = replace(ORIGINAL, tributacao={**ORIGINAL.tributacao, "alíquota do ICMS": 12})

		with self.assertRaisesRegex(DevolucaoInvalida, "alíquota do ICMS era 18 e está 12"):
			conferir_espelho(mudada, ORIGINAL)

	def test_cst_zero_nao_e_o_mesmo_que_cst_vazio(self):
		sem_cst = replace(ORIGINAL, tributacao={**ORIGINAL.tributacao, "CST do ICMS": None})

		with self.assertRaisesRegex(DevolucaoInvalida, "CST do ICMS era 00 e está vazio"):
			conferir_espelho(sem_cst, ORIGINAL)

	def test_nao_devolve_mais_do_que_vendeu(self):
		for campos in ({"quantidade": Decimal(6)}, {"valor": Decimal("500.02")}):
			with self.subTest(campos), self.assertRaisesRegex(DevolucaoInvalida, "mais do que"):
				conferir_espelho(replace(ORIGINAL, **campos), ORIGINAL)

	def test_credito_sem_mercadoria_nao_e_devolucao(self):
		with self.assertRaisesRegex(DevolucaoInvalida, "não tem quantidade"):
			conferir_espelho(replace(ORIGINAL, quantidade=Decimal(0)), ORIGINAL)


class TestNatureza(unittest.TestCase):
	def test_um_cfop_tem_descricao_propria_e_varios_tem_a_geral(self):
		self.assertEqual(natureza_da_devolucao({"1202"}), "Devolucao de venda de mercadoria de terceiros")
		self.assertEqual(natureza_da_devolucao({"1201", "1202"}), "Devolucao de venda")
		self.assertEqual(natureza_da_devolucao({"5201", "5202"}), "Devolucao de compra")
		self.assertEqual(natureza_da_devolucao(set()), "")


if __name__ == "__main__":
	unittest.main()
