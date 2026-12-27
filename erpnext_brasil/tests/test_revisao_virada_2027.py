# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Defeitos achados na revisão da virada de 2027 (`docs/gaps.md`): cada classe trava um."""

import ast
import pathlib
import unittest
from datetime import date, datetime
from decimal import Decimal

from erpnext_brasil.fiscal.documento.imposto_item import montar_imposto_item
from erpnext_brasil.fiscal.documento.produto import montar_totais
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar, apurar_documento
from erpnext_brasil.fiscal.impostos.ibs_cbs import aviso_sem_aliquota
from erpnext_brasil.fiscal.impostos.retencoes import calcular_csrf_do_pagamento, decompor_csrf
from erpnext_brasil.fiscal.impostos.split_payment import pagamentos_da_nota, simular
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime, conferir_ano_de_emissao
from erpnext_brasil.folha.inss import calcular_inss
from erpnext_brasil.folha.irrf import calcular_base_mensal, calcular_irrf
from erpnext_brasil.integracao.mapeamento import operacao_de_documento
from erpnext_brasil.integracao.tabela_de_impostos import linhas_de_imposto


def d(v: str) -> Decimal:
	return Decimal(v)


NORMAL_2027 = Operacao(ano=2027, crt="3")
TESTE_2026 = {"aliquota_ibs_uf": d("0.001"), "aliquota_ibs_mun": d("0"), "aliquota_cbs": d("0.009")}


def item(**ajustes) -> ItemFiscal:
	valores = {
		"valor_produtos": d("1000.00"),
		"aliquota_icms": d("0.18"),
		"cst_ibs_cbs": "000",
		"classificacao_tributaria": "000001",
	}

	return ItemFiscal(**{**valores, **ajustes})


class TestBaseDeIbsCbs(unittest.TestCase):
	"""LC 214/2025, art. 12, § 2º, V: ICMS, PIS e COFINS fora da base de 2026 a 2032."""

	def test_2027_exclui_o_icms(self):
		r = apurar(item(), NORMAL_2027).ibs_cbs

		self.assertEqual(r.base, d("820.00"))
		self.assertEqual((r.ibs_uf, r.ibs_mun, r.cbs), (d("0.41"), d("0.41"), d("85.28")))

	def test_2026_exclui_tambem_pis_e_cofins(self):
		r = apurar(item(), Operacao(ano=2026, regime_pis_cofins="nao_cumulativo")).ibs_cbs

		self.assertEqual(r.base, d("744.15"))

	def test_imposto_seletivo_continua_na_base(self):
		self.assertEqual(apurar(item(imposto_seletivo=d("50.00")), NORMAL_2027).ibs_cbs.base, d("870.00"))

	def test_a_exclusao_termina_em_2032(self):
		aliquotas = {"aliquota_ibs_uf": d("0.1"), "aliquota_ibs_mun": d("0.1"), "aliquota_cbs": d("0.08")}

		self.assertEqual(apurar(item(**aliquotas), Operacao(ano=2032)).ibs_cbs.base, d("820.00"))
		self.assertEqual(apurar(item(**aliquotas), Operacao(ano=2033)).ibs_cbs.base, d("1000.00"))


class TestAliquotaDeTesteForaDe2026(unittest.TestCase):
	def test_nota_duplicada_de_2026_e_recusada(self):
		for nome, operacao in {"normal": NORMAL_2027, "sem regime": Operacao(ano=2027)}.items():
			with self.subTest(nome), self.assertRaisesRegex(ValueError, "teste de 2026"):
				apurar(item(**TESTE_2026), operacao)

	def test_so_a_cbs_de_teste_tambem_e_recusada_no_regime_normal(self):
		with self.assertRaisesRegex(ValueError, "teste de 2026"):
			apurar(item(aliquota_cbs=d("0.009")), NORMAL_2027)

	def test_em_2026_continua_valendo(self):
		self.assertEqual(apurar(item(**TESTE_2026), Operacao(ano=2026)).ibs_cbs.aliquota_cbs, d("0.009"))


class TestAvisoSemAliquota(unittest.TestCase):
	"""Compra e emitente fora do regime normal: zero deixa de ser silencioso."""

	def test_avisa_na_tributacao_integral_zerada(self):
		zerado = {"aliquota_ibs_uf": d("0"), "aliquota_ibs_mun": d("0"), "aliquota_cbs": d("0")}
		resultado = apurar(item(**zerado), Operacao(ano=2027)).ibs_cbs

		self.assertIn("alíquotas", aviso_sem_aliquota("000001", resultado))

	def test_nao_avisa_com_aliquota_nem_em_classificacao_que_admite_zero(self):
		cheio = apurar(item(), NORMAL_2027).ibs_cbs
		zerado = apurar(
			item(aliquota_ibs_uf=d("0"), aliquota_ibs_mun=d("0"), aliquota_cbs=d("0")), Operacao(ano=2027)
		).ibs_cbs

		self.assertIsNone(aviso_sem_aliquota("000001", cheio))
		self.assertIsNone(aviso_sem_aliquota("200001", zerado))
		self.assertIsNone(aviso_sem_aliquota("", zerado))


class TestDevolucao(unittest.TestCase):
	DEVOLUCAO = Operacao(ano=2027, crt="3", devolucao=True)

	def test_estorna_exatamente_o_que_a_venda_apurou(self):
		venda = apurar(item(aliquota_ipi=d("0.10")), NORMAL_2027)
		volta = apurar(item(aliquota_ipi=d("0.10"), valor_produtos=d("-1000.00")), self.DEVOLUCAO)

		self.assertEqual(volta.total_item, -venda.total_item)
		self.assertEqual(volta.icms.valor, -venda.icms.valor)
		self.assertEqual(volta.ipi.valor, -venda.ipi.valor)
		self.assertEqual(volta.ibs_cbs.base, -venda.ibs_cbs.base)
		self.assertEqual(volta.ibs_cbs.total, -venda.ibs_cbs.total)
		self.assertEqual(volta.ibs_cbs.aliquota_cbs, venda.ibs_cbs.aliquota_cbs)

	def test_acessorio_copiado_com_sinal_positivo_tambem_e_estornado(self):
		"""O ERPNext inverte quantidade e valor, não os campos `br_*` copiados da nota."""
		volta = apurar(item(valor_produtos=d("-1000.00"), frete=d("80.00")), self.DEVOLUCAO)

		self.assertEqual(volta.item.valor_liquido, d("-1080.00"))

	def test_pis_e_cofins_de_2026_sao_estornados(self):
		volta = apurar(item(valor_produtos=d("-1000.00")), Operacao(ano=2026, devolucao=True))

		self.assertEqual(volta.pis_cofins.total, d("-29.93"))

	def test_linhas_de_imposto_saem_negativas(self):
		apuracao = apurar_documento([item(valor_produtos=d("-1000.00"))], self.DEVOLUCAO)
		linhas = linhas_de_imposto(apuracao.itens, {"CBS": "CBS - _TC"})

		self.assertEqual(linhas[0]["tax_amount"], d("-85.28"))

	def test_negativo_fora_de_devolucao_continua_erro(self):
		with self.assertRaisesRegex(ValueError, "negativo"):
			apurar(item(valor_produtos=d("-1000.00")), NORMAL_2027)

	def test_vem_do_cabecalho(self):
		self.assertTrue(operacao_de_documento({"is_return": 1}).devolucao)
		self.assertFalse(operacao_de_documento({"is_return": 0}).devolucao)


class TestXmlDaNfe(unittest.TestCase):
	def test_item_com_ipi_sai_tributado_e_com_enquadramento(self):
		apuracao = apurar(item(aliquota_ipi=d("0.10")), Operacao(ano=2026))
		ipi = montar_imposto_item(apuracao, cst_icms="00")["imposto"]["IPI"]

		self.assertEqual(list(ipi), ["cEnq", "IPITrib"])
		self.assertEqual(ipi["IPITrib"]["vIPI"], "100.00")

	def test_item_sem_ipi_sai_nao_tributado(self):
		ipi = montar_imposto_item(apurar(item(), NORMAL_2027), cst_icms="00")["imposto"]["IPI"]

		self.assertEqual(ipi, {"cEnq": "999", "IPINT": {"CST": "53"}})

	def test_total_traz_ibs_e_cbs_iguais_a_soma_dos_itens(self):
		apuracao = apurar_documento([item(), item()], NORMAL_2027)
		totais = montar_totais(apuracao.itens)

		self.assertEqual(list(totais), ["ICMSTot", "IBSCBSTot"])
		self.assertEqual(totais["IBSCBSTot"]["gCBS"]["vCBS"], "170.56")
		self.assertEqual(totais["IBSCBSTot"]["vBCIBSCBS"], "1640.00")

	def test_ano_da_apuracao_tem_de_ser_o_da_emissao(self):
		conferir_ano_de_emissao(2026, datetime(2027, 1, 2))
		conferir_ano_de_emissao(2027, datetime(2027, 3, 1))
		with self.assertRaisesRegex(ValueError, "2026.*2027"):
			conferir_ano_de_emissao(2026, datetime(2027, 3, 1))


class TestCosturaDaEmissao(unittest.TestCase):
	"""Os módulos da emissão importam `frappe`: aqui o fonte é lido, não executado."""

	def setUp(self):
		pasta = pathlib.Path(__file__).resolve().parents[1] / "integracao"
		fontes = [
			(pasta / nome).read_text(encoding="utf-8") for nome in ("nfe_documento.py", "itens_da_nota.py")
		]
		self.arvore = ast.parse("\n".join(fontes))

	def test_o_grupo_imposto_nao_e_aninhado_em_outro(self):
		"""`montar_imposto_item` já devolve `{"imposto": ...}`."""
		aninhados = [
			chave.value
			for no in ast.walk(self.arvore)
			if isinstance(no, ast.Dict)
			for chave, valor in zip(no.keys, no.values, strict=True)
			if isinstance(chave, ast.Constant)
			and isinstance(valor, ast.Call)
			and getattr(valor.func, "id", "") == "montar_imposto_item"
		]

		self.assertEqual(aninhados, [])

	def test_a_emissao_confere_o_ano_e_usa_o_total_completo(self):
		chamadas = {getattr(no.func, "id", "") for no in ast.walk(self.arvore) if isinstance(no, ast.Call)}

		self.assertLessEqual({"conferir_ano_de_emissao", "montar_totais"}, chamadas)


class TestSplitComAdiantamento(unittest.TestCase):
	def test_adiantamento_e_um_pagamento_com_tributo_proporcional(self):
		pagamentos = pagamentos_da_nota(d("900.00"), [d("205.00")])
		s = simular(pagamentos, ibs=d("1.00"), cbs=d("104.00"))

		self.assertEqual(s.total_pago, d("1105.00"))
		self.assertEqual(s.parcelas[1].ibs + s.parcelas[1].cbs, d("19.48"))

	def test_nota_quitada_por_adiantamento_nao_tem_parcela_zero(self):
		self.assertEqual(pagamentos_da_nota(d("1105.00"), [d("0.00")]), [d("1105.00")])

	def test_sem_adiantamento_nada_muda(self):
		self.assertEqual(pagamentos_da_nota(d("0"), [d("50.00"), d("50.00")]), [d("50.00"), d("50.00")])


class TestDataDaVirada(unittest.TestCase):
	"""Acordo homologado no STF em 21/12/2026: o regime de 2026 vale até 28/02/2027."""

	def test_ano_de_regime(self):
		casos = {
			date(2025, 12, 31): 2025,
			date(2027, 1, 1): 2026,
			date(2027, 2, 28): 2026,
			date(2027, 3, 1): 2027,
			date(2028, 1, 1): 2028,
		}
		for data, ano in casos.items():
			with self.subTest(data=data):
				self.assertEqual(ano_de_regime(data), ano)

	def test_nota_de_janeiro_mantem_pis_e_cofins(self):
		"""`posting_date` chega como `date` ou como texto."""
		for data in (date(2027, 1, 15), "2027-01-15"):
			with self.subTest(data=data):
				r = apurar(item(), operacao_de_documento({"posting_date": data, "crt_empresa": "3"}))

				self.assertEqual(r.pis_cofins.total, d("29.93"))
				self.assertTrue(r.ibs_cbs.informativo)

	def test_nota_de_marco_cobra_cbs(self):
		r = apurar(item(), operacao_de_documento({"posting_date": "2027-03-01", "crt_empresa": "3"}))

		self.assertEqual(r.pis_cofins.total, d("0.00"))
		self.assertEqual(r.ibs_cbs.cbs, d("85.28"))

	def test_xml_leva_pis_e_cofins_ate_fevereiro_e_depois_nao(self):
		"""A SEFAZ dispensa os grupos já em 01/01/2027 (NT 2025.002, Q01-20 e S01-20): se faltassem em
		janeiro e fevereiro, quando ainda são devidos, nenhuma rejeição avisaria."""
		do_simples = {
			"aliquota_ibs_sn": d("0.000068"),
			"aliquota_cbs_sn": d("0.006132"),
			"atividade_sn": "01",
		}
		for data, leva in {"2027-01-01": True, "2027-02-28": True, "2027-03-01": False}.items():
			for crt, situacao in {"1": {"csosn": "102"}, "3": {"cst_icms": "00"}}.items():
				with self.subTest(data=data, crt=crt):
					operacao = operacao_de_documento({"posting_date": data, "crt_empresa": crt})
					r = apurar(item(**do_simples), operacao)
					grupo = montar_imposto_item(r, **situacao)["imposto"]
					total = montar_totais([r])["ICMSTot"]

					self.assertEqual(("PIS" in grupo, "COFINS" in grupo), (leva, leva))
					if not leva:
						self.assertEqual((total["vPIS"], total["vCOFINS"]), ("0.00", "0.00"))


class TestCsrfDoPagamento(unittest.TestCase):
	def test_ate_fevereiro_retem_as_tres(self):
		self.assertEqual(calcular_csrf_do_pagamento(d("2000.00"), date(2027, 2, 28)).retido, d("93.00"))

	def test_de_marco_em_diante_so_a_csll(self):
		retencao = calcular_csrf_do_pagamento(d("2000.00"), date(2027, 3, 1))

		self.assertEqual(retencao.retido, d("20.00"))
		self.assertEqual(decompor_csrf(retencao), {"CSLL": d("20.00"), "PIS": d("0.00"), "COFINS": d("0.00")})

	def test_piso_de_dez_reais_acompanha_a_aliquota(self):
		self.assertTrue(calcular_csrf_do_pagamento(d("1000.00"), date(2027, 3, 1)).dispensada)
		self.assertFalse(calcular_csrf_do_pagamento(d("1001.00"), date(2027, 3, 1)).dispensada)


class TestIrrfMaisBenefico(unittest.TestCase):
	def _irrf(self, bruto: Decimal) -> Decimal:
		return calcular_irrf(bruto, calcular_base_mensal(bruto, calcular_inss(bruto)))

	def test_cinco_mil_reais_e_isento(self):
		self.assertEqual(self._irrf(d("5000.00")), d("0.00"))

	def test_acima_do_simplificado_vale_o_inss(self):
		self.assertEqual(self._irrf(d("10000.00")), d("1569.55"))

	def test_dependente_so_conta_quando_supera_o_simplificado(self):
		self.assertEqual(calcular_base_mensal(d("3000.00"), d("250.00"), 1), d("2392.80"))
		self.assertEqual(calcular_base_mensal(d("6000.00"), d("641.51"), 2), d("4979.31"))


if __name__ == "__main__":
	unittest.main()
