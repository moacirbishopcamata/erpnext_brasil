# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS do Simples na nota (NT 2026.005).

Teste-âncora: `test_cada_regime_leva_os_grupos_da_tabela_da_nt`. Grupo a mais ou a menos é nota recusada ou tributo
declarado duas vezes, uma no DAS e outra fora.
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.documento.ibs_cbs_xml import grupo_ibscbs_item, grupo_totais_ibscbs
from erpnext_brasil.fiscal.documento.nfe import Emitente, montar_emit
from erpnext_brasil.fiscal.documento.produto import montar_prod
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import (
	ATIVIDADES,
	atividade_na_nota,
	composicao_do_regime,
)
from erpnext_brasil.integracao.tabela_de_impostos import linhas_de_imposto
from erpnext_brasil.setup.campos import todos_os_campos
from erpnext_brasil.setup.custom_fields import TIPO_DO_REGIME_IBS_CBS

IBS_NO_DAS = Decimal("0.000068")
"""Primeira faixa do Anexo I em 2027: 4% de alíquota, com 0,17% de IBS."""
CBS_NO_DAS = Decimal("0.006132")
"""A mesma faixa, com 15,33% de CBS."""


def apurado(crt: str, tipo: str = "", ano: int = 2027, **extras):
	valores = {
		"valor_produtos": Decimal("1000.00"),
		"aliquota_ibs_sn": IBS_NO_DAS,
		"aliquota_cbs_sn": CBS_NO_DAS,
		"atividade_sn": "01",
		"classificacao_tributaria": "000001",
	}
	da_operacao = {campo: extras.pop(campo) for campo in ("compra_publica", "devolucao") if campo in extras}
	operacao = Operacao(ano=ano, crt=crt, regime_ibs_cbs=tipo, **da_operacao)

	return apurar(ItemFiscal(**{**valores, **extras}), operacao)


def grupo(crt: str, tipo: str = "", **extras) -> dict:
	return grupo_ibscbs_item(apurado(crt, tipo, **extras).ibs_cbs, "000", "000001")["IBSCBS"]


class TestGruposPorRegime(unittest.TestCase):
	def test_cada_regime_leva_os_grupos_da_tabela_da_nt(self):
		normal = ("0.0500", "0.0500", "10.4000")
		# (CRT, tpRegimeIBSCBS): alíquotas de gIBSCBS, alíquotas de gTribSN.
		esperado = {
			("1", "1"): (normal, None),
			("2", "1"): (normal, None),
			("1", ""): (None, ("0.0068", "0.6132")),
			("2", ""): (("0.0500", "0.0500", "0.0000"), (None, "0.6132")),
			("3", ""): (normal, None),
			("3", "2"): (normal, ("0.0068", "0.6132")),
			("3", "3"): (normal, (None, "0.6132")),
			("3", "4"): (normal, None),
		}
		obtido = {}

		for regime in esperado:
			item = grupo(*regime)
			regular, simples = item.get("gIBSCBS"), item.get("gTribSN")
			obtido[regime] = (
				regular
				and (regular["gIBSUF"]["pIBSUF"], regular["gIBSMun"]["pIBSMun"], regular["gCBS"]["pCBS"]),
				simples and (simples.get("gIBSSN", {}).get("pIBSSN"), simples["gCBSSN"]["pCBSSN"]),
			)

		self.assertEqual(obtido, esperado)

	def test_combinacao_que_nao_existe_e_recusada_so_depois_do_inicio_da_cobranca(self):
		for crt, tipo in (("1", "2"), ("2", "4"), ("3", "1")):
			with self.subTest(crt=crt, tipo=tipo), self.assertRaisesRegex(ValueError, "não combina"):
				composicao_do_regime(crt, tipo, 2027)

		self.assertFalse(composicao_do_regime("3", "1", 2026).atividade)

	def test_o_total_soma_os_itens_e_so_existe_com_eles(self):
		"""Rejeições 1275, 1276, 1277 e 1284."""
		itens = [apurado("1", valor_produtos=Decimal(valor)).ibs_cbs for valor in ("1000.00", "77.77")]
		total = grupo_totais_ibscbs(itens)["IBSCBSTot"]

		self.assertEqual(total, {"vBCIBSCBS": "0.00", "gTribSN": {"vIBSSN": "0.08", "vCBSSN": "6.61"}})
		self.assertNotIn("gTribSN", grupo_totais_ibscbs([apurado("1", "1").ibs_cbs])["IBSCBSTot"])


class TestParcelaDoDas(unittest.TestCase):
	def test_nao_entra_no_preco_nem_no_razao(self):
		contas = {"IBS": "IBS a recolher", "CBS": "CBS a recolher"}
		no_das, com_sublimite = apurado("1"), apurado("2")

		self.assertEqual(no_das.total_item, Decimal("1000.00"))
		self.assertEqual(linhas_de_imposto([no_das], contas), [])
		# No excesso de sublimite só o IBS é devido por fora do DAS.
		(linha,) = linhas_de_imposto([com_sublimite], contas)
		self.assertEqual((linha["description"], linha["tax_amount"]), ("IBS", Decimal("1.00")))

	def test_sem_aliquota_a_venda_e_apurada_mas_a_nota_e_recusada(self):
		zero = Decimal(0)
		casos = (("1", "aliquota_ibs_sn"), ("1", "aliquota_cbs_sn"), ("2", "aliquota_cbs_sn"))

		for crt, falta in casos:
			with self.subTest(crt=crt, falta=falta), self.assertRaisesRegex(ValueError, "alíquotas efetivas"):
				grupo(crt, **{falta: zero})

		self.assertNotIn("gIBSSN", grupo("2", aliquota_ibs_sn=zero)["gTribSN"])

	def test_operacao_nao_tributavel_sai_zerada_mesmo_com_aliquota(self):
		simples = grupo("1", atividade_sn="90")["gTribSN"]

		self.assertEqual((simples["gIBSSN"]["vIBSSN"], simples["gCBSSN"]["pCBSSN"]), ("0.00", "0.0000"))

	def test_devolucao_estorna_a_parcela_do_das(self):
		self.assertEqual(apurado("1", devolucao=True).ibs_cbs.simples.cbs, Decimal("-6.13"))

	def test_monofasico_e_recusado(self):
		with self.assertRaisesRegex(ValueError, "620"):
			grupo_ibscbs_item(apurado("1").ibs_cbs, "620", "620001")


class TestVendaAEntePublico(unittest.TestCase):
	def test_a_uniao_recebe_tudo_como_cbs_e_os_demais_nao_mudam(self):
		aliquotas = {}

		for ente in ("1", "4"):
			simples = grupo("1", compra_publica=CompraPublica(ente, "1"))["gTribSN"]
			aliquotas[ente] = (simples["gIBSSN"]["pIBSSN"], simples["gCBSSN"]["pCBSSN"])

		self.assertEqual(aliquotas, {"1": ("0.0000", "0.6200"), "4": ("0.0068", "0.6132")})

	def test_o_que_a_lei_nao_esclarece_e_recusado(self):
		compra = CompraPublica("1", "1")

		for crt, ano, motivo in (("2", 2027, "sublimite"), ("1", 2029, "2029")):
			with self.subTest(crt=crt, ano=ano), self.assertRaisesRegex(ValueError, motivo):
				apurado(crt, ano=ano, compra_publica=compra)


class TestCamposDaNota(unittest.TestCase):
	def test_atividade_so_vai_na_nota_do_optante_e_ali_e_obrigatoria(self):
		optante, normal = composicao_do_regime("1", "", 2027), composicao_do_regime("3", "", 2027)

		self.assertEqual(atividade_na_nota(optante, "01 - Revenda", "linha 1"), "01")
		self.assertEqual(atividade_na_nota(normal, "01 - Revenda", "linha 1"), "")

		with self.assertRaisesRegex(ValueError, "linha 1"):
			atividade_na_nota(optante, "", "linha 1")

	def test_posicao_das_tags_novas(self):
		"""A ordem é a do XSD: tag fora do lugar é nota recusada."""
		prod = montar_prod("1", "Item", "84713012", "5102", "UN", 1, 10, 10, atividade_sn="01")
		emit = montar_emit(Emitente("11222333000181", "Empresa", "110042490114", "1", regime_ibs_cbs="1"))
		tags = list(emit)

		self.assertEqual(list(prod)[-2:], ["indTot", "cAtivSN"])
		self.assertEqual(tags[tags.index("CRT") + 1], "tpRegimeIBSCBS")

	def test_a_tela_oferece_os_codigos_que_a_nota_aceita(self):
		campos = todos_os_campos()

		for doctype in ("Item", "Sales Invoice Item"):
			(campo,) = [c for c in campos[doctype] if c["fieldname"] == "br_atividade_sn"]
			self.assertEqual({opcao[:2] for opcao in campo["options"].splitlines() if opcao}, set(ATIVIDADES))

		self.assertEqual(sorted(TIPO_DO_REGIME_IBS_CBS.values()), ["1", "2", "3", "4"])

	def test_as_aliquotas_guardam_as_quatro_casas_da_nota(self):
		campos = todos_os_campos()

		for doctype in ("Company", "Sales Invoice Item"):
			precisao = {c["fieldname"]: c.get("precision") for c in campos[doctype]}
			self.assertEqual((precisao["br_aliquota_ibs_sn"], precisao["br_aliquota_cbs_sn"]), ("4", "4"))


if __name__ == "__main__":
	unittest.main()
