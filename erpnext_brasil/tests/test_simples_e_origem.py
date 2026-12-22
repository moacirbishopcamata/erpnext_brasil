# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CSOSN, tributos recolhidos no DAS e origem da mercadoria.

Teste-âncora: `test_o_total_da_nota_bate_com_a_soma_dos_itens`. Item sem base com total que a soma é a rejeição 531, e
era o que acontecia com CST 40, 41 e 60.
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.documento.imposto_item import (
	CSOSN_SUPORTADOS,
	CST_ICMS_SUPORTADOS,
	ImpostoInvalido,
	montar_imposto_item,
)
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE, MODELO_NFE
from erpnext_brasil.fiscal.documento.produto import montar_icmstot, montar_totais
from erpnext_brasil.fiscal.documento.situacao_icms import origem_da_mercadoria, situacao_do_icms
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.simples_nacional import CRT_COM_CSOSN
from erpnext_brasil.fiscal.tributacao_padrao import (
	CAMPOS_DO_SIMPLES,
	problemas_do_padrao,
	sugestao_para_linha,
)
from erpnext_brasil.setup.campos import todos_os_campos

IMPORTADA = "1 - Estrangeira - Importação direta, exceto a indicada no código 6"


def item(**ajustes) -> ItemFiscal:
	valores = {
		"valor_produtos": Decimal("1000.00"),
		"aliquota_icms": Decimal("0.18"),
		"aliquota_ipi": Decimal("0.10"),
		"aliquota_credito_sn": Decimal("0.0125"),
		"cst_ibs_cbs": "000",
		"classificacao_tributaria": "000001",
	}

	return ItemFiscal(**{**valores, **ajustes})


def situacao(linha: dict, crt: str = "1", nao_contribuinte: bool = True, modelo: str = MODELO_NFE) -> dict:
	return situacao_do_icms(linha, crt, nao_contribuinte, modelo, "linha 1")


class TestTributosNoDas(unittest.TestCase):
	def _tributos(self, crt: str) -> tuple:
		apurado = apurar(item(), Operacao(crt=crt))

		return apurado.icms.valor > 0, apurado.ipi.valor > 0, apurado.pis_cofins.total > 0

	def test_cada_regime_apura_so_o_que_nao_esta_no_das(self):
		esperado = {
			"1": (False, False, False),
			"4": (False, False, False),
			"2": (True, False, False),  # Excesso de sublimite tira do DAS só o ICMS e o ISS.
			"3": (True, True, True),
			"": (True, True, True),  # Compra: o regime do fornecedor não é conhecido.
		}

		self.assertEqual({crt: self._tributos(crt) for crt in esperado}, esperado)

	def test_pis_e_cofins_do_optante_saem_como_outras_operacoes_zeradas(self):
		grupo = montar_imposto_item(apurar(item(), Operacao(crt="1")), csosn="102")["imposto"]

		self.assertEqual(
			grupo["PIS"], {"PISOutr": {"CST": "99", "vBC": "0.00", "pPIS": "0.0000", "vPIS": "0.00"}}
		)
		self.assertEqual(grupo["COFINS"]["COFINSOutr"]["CST"], "99")

	def test_ibs_e_cbs_saem_da_nota_do_mei_sempre_e_do_optante_em_2026(self):
		zerado = item(**dict.fromkeys(("aliquota_ibs_uf", "aliquota_ibs_mun", "aliquota_cbs"), Decimal(0)))
		com_grupo = set()

		for crt in ("1", "2", "3", "4"):
			for ano in (2026, 2027):
				apurado = apurar(zerado, Operacao(crt=crt, ano=ano))
				codigo = {"csosn": "102"} if crt in CRT_COM_CSOSN else {"cst_icms": "00"}
				no_item = "IBSCBS" in montar_imposto_item(apurado, **codigo)["imposto"]
				self.assertEqual(no_item, "IBSCBSTot" in montar_totais([apurado]))

				if no_item:
					com_grupo.add((crt, ano))

		self.assertEqual(com_grupo, {("3", 2026), ("1", 2027), ("2", 2027), ("3", 2027)})

	def test_em_2027_o_optante_tambem_nao_leva_pis_nem_cofins(self):
		zero = Decimal("0")
		sem_ibs = item(aliquota_ibs_uf=zero, aliquota_ibs_mun=zero, aliquota_cbs=zero)
		grupo = montar_imposto_item(apurar(sem_ibs, Operacao(crt="1", ano=2027)), csosn="102")["imposto"]

		self.assertTrue({"PIS", "COFINS"}.isdisjoint(grupo))


class TestGruposDoItem(unittest.TestCase):
	def test_todo_csosn_oferecido_sai_no_grupo_do_leiaute(self):
		grupos = {}

		for csosn in CSOSN_SUPORTADOS:
			icms = montar_imposto_item(apurar(item(), Operacao(crt="1")), csosn=csosn)["imposto"]["ICMS"]
			((grupo, conteudo),) = icms.items()
			self.assertEqual(conteudo["CSOSN"], csosn)
			grupos[csosn] = grupo

		self.assertEqual({c for c, g in grupos.items() if g == "ICMSSN102"}, {"102", "103", "300", "400"})
		self.assertEqual((grupos["101"], grupos["500"]), ("ICMSSN101", "ICMSSN500"))

	def test_o_credito_do_101_vem_da_aliquota_do_simples_e_nao_vira_icms_da_nota(self):
		apurado = apurar(item(), Operacao(crt="1"))
		grupo = montar_imposto_item(apurado, csosn="101")["imposto"]["ICMS"]["ICMSSN101"]

		self.assertEqual((grupo["pCredSN"], grupo["vCredICMSSN"]), ("1.2500", "12.50"))
		self.assertEqual(montar_icmstot([apurado])["ICMSTot"]["vICMS"], "0.00")

		with self.assertRaises(ImpostoInvalido):
			montar_imposto_item(apurar(item(aliquota_credito_sn=Decimal(0)), Operacao(crt="1")), csosn="101")

	def test_csosn_que_o_app_nao_monta_e_recusado(self):
		for csosn in ("201", "900"):
			with self.subTest(csosn=csosn), self.assertRaises(ImpostoInvalido):
				montar_imposto_item(apurar(item(), Operacao(crt="1")), csosn=csosn)

	def test_o_total_da_nota_bate_com_a_soma_dos_itens(self):
		casos = [("3", {"cst_icms": cst}) for cst in CST_ICMS_SUPORTADOS]
		casos += [("1", {"csosn": csosn}) for csosn in CSOSN_SUPORTADOS]

		for crt, situacao_do_item in casos:
			cst = situacao_do_item.get("cst_icms")
			aliquota = Decimal("0.18") if cst in ("00", "20") else Decimal(0)
			reducao = Decimal("0.30") if cst == "20" else Decimal(0)
			apurado = apurar(item(aliquota_icms=aliquota, reducao_icms=reducao), Operacao(crt=crt))
			((_, grupo),) = montar_imposto_item(apurado, **situacao_do_item)["imposto"]["ICMS"].items()

			with self.subTest(situacao=situacao_do_item):
				self.assertEqual(montar_icmstot([apurado])["ICMSTot"]["vBC"], grupo.get("vBC", "0.00"))

	def test_a_origem_vai_em_todos_os_grupos(self):
		casos = [{"cst_icms": cst} for cst in CST_ICMS_SUPORTADOS] + [{"csosn": c} for c in CSOSN_SUPORTADOS]

		for caso in casos:
			apurado = apurar(item(reducao_icms=Decimal("0.30")), Operacao())
			((_, grupo),) = montar_imposto_item(apurado, origem="2", **caso)["imposto"]["ICMS"].items()

			with self.subTest(caso=caso):
				self.assertEqual(grupo["orig"], "2")

		with self.assertRaises(ImpostoInvalido):
			montar_imposto_item(apurado, cst_icms="00", origem="9")


class TestSituacaoDoIcms(unittest.TestCase):
	def test_cada_regime_usa_o_seu_codigo(self):
		for crt in ("2", "3"):
			self.assertEqual(situacao({"br_cst_icms": "00"}, crt), {"cst_icms": "00"})

		for crt in ("1", "4"):
			self.assertEqual(situacao({"br_csosn": "102"}, crt), {"csosn": "102"})

	def test_codigo_do_outro_regime_ou_ausente_e_recusado(self):
		for crt, linha in (
			("3", {"br_csosn": "102"}),
			("3", {}),
			("1", {"br_cst_icms": "00"}),
			("1", {"br_cst_icms": "00", "br_csosn": "102"}),
			("1", {}),
		):
			with self.subTest(crt=crt, linha=linha), self.assertRaisesRegex(ImpostoInvalido, "linha 1"):
				situacao(linha, crt)

	def test_mei_tem_lista_propria_por_modelo(self):
		self.assertEqual(situacao({"br_csosn": "400"}, "4"), {"csosn": "400"})

		for csosn, modelo in (("400", MODELO_NFCE), ("500", MODELO_NFE), ("101", MODELO_NFE)):
			with self.subTest(csosn=csosn), self.assertRaises(ImpostoInvalido):
				situacao({"br_csosn": csosn}, "4", False, modelo)

	def test_so_contribuinte_recebe_credito(self):
		self.assertEqual(situacao({"br_csosn": "101"}, nao_contribuinte=False), {"csosn": "101"})

		for nao_contribuinte, modelo in ((True, MODELO_NFE), (False, MODELO_NFCE)):
			with self.assertRaises(ImpostoInvalido):
				situacao({"br_csosn": "101"}, "1", nao_contribuinte, modelo)


class TestOrigem(unittest.TestCase):
	def test_a_linha_prevalece_e_o_cadastro_cobre_documento_antigo(self):
		importada = {"br_origem_mercadoria": IMPORTADA}

		self.assertEqual(origem_da_mercadoria(importada, {}), "1")
		self.assertEqual(origem_da_mercadoria({"br_origem_mercadoria": "0 - Nacional"}, importada), "0")
		self.assertEqual(origem_da_mercadoria({}, importada), "1")
		self.assertEqual(origem_da_mercadoria({}, {}), "")


class TestPadraoDoItem(unittest.TestCase):
	PADRAO = {"br_cst_icms_venda": "00", "br_aliquota_icms_venda": 18, "br_csosn_venda": "101"}  # noqa: RUF012

	def test_o_mesmo_item_serve_a_empresas_de_regimes_diferentes(self):
		self.assertEqual(problemas_do_padrao(self.PADRAO), [])
		self.assertEqual(sugestao_para_linha({}, self.PADRAO), {"br_cst_icms": "00", "br_aliquota_icms": 18})
		self.assertEqual(sugestao_para_linha({}, self.PADRAO, simples=True), {"br_csosn": "101"})

	def test_101_vira_102_para_quem_nao_aproveita_credito(self):
		sugestao = sugestao_para_linha({}, self.PADRAO, simples=True, nao_contribuinte=True)

		self.assertEqual(sugestao, {"br_csosn": "102"})
		self.assertEqual(sugestao_para_linha({"br_csosn": "500"}, self.PADRAO, True, True), {})

	def test_csosn_que_nao_e_emitido_e_apontado(self):
		self.assertEqual(len(problemas_do_padrao({"br_csosn_venda": "201"})), 1)

	def test_os_campos_existem_onde_sao_lidos(self):
		campos = todos_os_campos()
		criados = {doctype: {c["fieldname"] for c in campos[doctype]} for doctype in campos}

		self.assertLessEqual(set(CAMPOS_DO_SIMPLES.values()) | {"br_origem_mercadoria"}, criados["Item"])
		self.assertIn("br_aliquota_credito_sn", criados["Company"])

		da_linha = {"br_csosn", "br_aliquota_credito_sn", "br_origem_mercadoria"}

		for doctype in ("Sales Invoice Item", "Delivery Note Item", "Purchase Invoice Item"):
			self.assertLessEqual(da_linha, criados[doctype])


if __name__ == "__main__":
	unittest.main()
