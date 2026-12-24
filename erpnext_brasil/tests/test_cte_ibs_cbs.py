# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS no CT-e (`fiscal/cte_ibs_cbs.py`), conferidos na árvore pronta e não no módulo isolado."""

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from erpnext_brasil.fiscal import codigos_de_erro as codigos
from erpnext_brasil.fiscal.cte import CteInvalido
from erpnext_brasil.fiscal.cte_ibs_cbs import IbsCbsCte
from erpnext_brasil.fiscal.cte_montagem import IcmsCte, montar_cte_alocando_numero
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao
from erpnext_brasil.fiscal.impostos.compra_publica import CompraPublica
from erpnext_brasil.tests.test_cte_montagem import _dados, _emitente, _info, _montar, ibs_cbs

FUSO = timezone(timedelta(hours=-3))
ISENTO = IcmsCte("40")
DO_SIMPLES = {"aliquota_ibs_sn": Decimal("0.0001"), "aliquota_cbs_sn": Decimal("0.0123")}


def _cobranca(crt="3", regime="", cobrado="157.50", **mudancas) -> dict:
	"""Frete de R$ 1.500,00 em 01/03/2027, isento de ICMS. IBS e CBS: 0,05% + 0,05% + 10,4%."""
	return {
		"emissao": datetime(2027, 3, 1, 9, 0, tzinfo=FUSO),
		"emitente": _emitente(regime_tributario=crt),
		"icms": ISENTO,
		"ibs_cbs": ibs_cbs(cobrado, linha=DO_SIMPLES, ano=2027, regime_ibs_cbs=regime),
		**mudancas,
	}


class TestAnoDeTeste(unittest.TestCase):
	def test_o_grupo_vem_depois_do_icms_e_antes_do_total(self):
		self.assertEqual(list(_info()["imp"]), ["ICMS", "IBSCBS", "vTotDFe"])

	def test_a_base_exclui_icms_pis_e_cofins(self):
		"""1500 - 255 de ICMS = 1245; menos 0,65% e 3% sobre 1245 (8,09 e 37,35) = 1199,56."""
		regular = _info()["imp"]["IBSCBS"]["gIBSCBS"]

		self.assertEqual(regular["vBC"], "1199.56")
		self.assertEqual(regular["gIBSUF"], {"pIBSUF": "0.1000", "vIBSUF": "1.20"})
		self.assertEqual(regular["gCBS"], {"pCBS": "0.9000", "vCBS": "10.80"})

	def test_a_base_usa_o_icms_que_o_proprio_cte_destaca(self):
		"""Com 40% de redução: ICMS de 108,00; base de PIS/COFINS 1392; excluídos 9,05 e 41,76."""
		imp = _info(icms=IcmsCte("20", Decimal("12"), Decimal("40")))["imp"]

		self.assertEqual(imp["ICMS"]["ICMS20"]["vICMS"], "108.00")
		self.assertEqual(imp["IBSCBS"]["gIBSCBS"]["vBC"], "1341.19")

	def test_o_total_nao_soma_o_que_ainda_nao_se_cobra(self):
		self.assertEqual(_info()["imp"]["vTotDFe"], "1500.00")

	def test_fevereiro_de_2027_ainda_segue_2026(self):
		imp = _info(emissao=datetime(2027, 2, 28, 23, 0, tzinfo=FUSO))["imp"]

		self.assertEqual(imp["IBSCBS"]["gIBSCBS"]["gCBS"]["pCBS"], "0.9000")
		self.assertEqual(imp["vTotDFe"], "1500.00")

	def test_simples_e_mei_nao_levam_o_grupo(self):
		for crt in ("1", "2", "4"):
			with self.subTest(crt=crt):
				info = _info(emitente=_emitente(regime_tributario=crt), icms=IcmsCte("SN"))

				self.assertEqual(list(info["imp"]), ["ICMS"])
				self.assertNotIn("tpRegimeIBSCBS", info["emit"])


class TestCobranca(unittest.TestCase):
	def test_o_total_soma_ibs_e_cbs_e_a_prestacao_nao(self):
		info = _info(**_cobranca())

		self.assertEqual(info["imp"]["IBSCBS"]["gIBSCBS"]["vBC"], "1500.00")
		self.assertEqual(info["vPrest"]["vTPrest"], "1500.00")
		self.assertEqual(info["imp"]["vTotDFe"], "1657.50")

	def test_os_grupos_de_cada_regime(self):
		"""Tabela da NT 2026.005: (CRT, regime) -> grupos, CBS regular, e o que há do DAS."""
		casos = {
			("1", "", "0"): (False, None, {"gIBSSN", "gCBSSN"}, "1500.00"),
			("1", "1", "157.50"): (True, "10.4000", set(), "1657.50"),
			("2", "", "1.50"): (True, "0.0000", {"gCBSSN"}, "1501.50"),
			("3", "2", "157.50"): (True, "10.4000", {"gIBSSN", "gCBSSN"}, "1657.50"),
			("3", "3", "157.50"): (True, "10.4000", {"gCBSSN"}, "1657.50"),
			("3", "4", "157.50"): (True, "10.4000", set(), "1657.50"),
		}

		for (crt, regime, cobrado), (regular, cbs, no_das, total) in casos.items():
			with self.subTest(crt=crt, regime=regime):
				info = _info(**_cobranca(crt, regime, cobrado))
				grupo = info["imp"]["IBSCBS"]

				self.assertEqual("gIBSCBS" in grupo, regular)
				self.assertEqual(grupo.get("gIBSCBS", {}).get("gCBS", {}).get("pCBS"), cbs)
				self.assertEqual(set(grupo.get("gTribSN", {})), no_das)
				self.assertEqual(info["imp"]["vTotDFe"], total)
				self.assertEqual(info["emit"].get("tpRegimeIBSCBS", ""), regime)

	def test_o_regime_e_o_ultimo_campo_do_emitente(self):
		self.assertEqual(list(_info(**_cobranca("1", "1"))["emit"])[-2:], ["CRT", "tpRegimeIBSCBS"])


class TestRecusas(unittest.TestCase):
	def _recusa(self, **mudancas) -> CteInvalido:
		with self.assertRaises(CteInvalido) as erro:
			_montar(**mudancas)

		self.assertEqual(erro.exception.campo, "ibs_cbs")

		return erro.exception

	def test_sem_cst_ou_sem_classificacao(self):
		for campo in ("cst_ibs_cbs", "classificacao_tributaria"):
			with self.subTest(campo=campo):
				erro = self._recusa(ibs_cbs=ibs_cbs(linha={campo: ""}))

				self.assertEqual(erro.codigo, codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE)

	def test_sem_linha(self):
		erro = self._recusa(ibs_cbs=IbsCbsCte((), Operacao()))

		self.assertEqual(erro.codigo, codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE)

	def test_linhas_com_tributacoes_diferentes(self):
		linhas = tuple(
			ItemFiscal(Decimal(1), cst_ibs_cbs="000", classificacao_tributaria=codigo)
			for codigo in ("000001", "000002")
		)

		self.assertIn("diferentes", str(self._recusa(ibs_cbs=IbsCbsCte(linhas, Operacao()))))

	def test_fatura_que_cobrou_outro_valor(self):
		for cobrado in ("0", "157.00", "160.00"):
			with self.subTest(cobrado=cobrado):
				self.assertIn("157.50", str(self._recusa(**_cobranca(cobrado=cobrado))))

	def test_fatura_apurada_pelas_regras_de_outro_ano(self):
		self.assertIn("2026", str(self._recusa(**_cobranca(ibs_cbs=ibs_cbs()))))

	def test_ente_publico_so_depois_da_cobranca(self):
		compra = CompraPublica("4", "1")

		self.assertIn(
			"ente público", str(self._recusa(**_cobranca(ibs_cbs=ibs_cbs(ano=2027, compra_publica=compra))))
		)
		self.assertIn("IBSCBS", _info(ibs_cbs=ibs_cbs(compra_publica=compra))["imp"])

	def test_a_conferencia_recusa_antes_de_gastar_o_numero(self):
		alocados = []

		def conferir(imposto):
			self.assertIn("IBSCBS", imposto)
			raise CteInvalido("grupo que o CST não admite")

		with self.assertRaises(CteInvalido):
			montar_cte_alocando_numero(_dados(), lambda: alocados.append(1) or "1", conferir=conferir)

		self.assertEqual(alocados, [])
