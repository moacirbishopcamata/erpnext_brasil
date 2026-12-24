# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""ICMS da linha e grupos do IBS/CBS conferidos na emissão, e não só no cadastro do item."""

import unittest

from erpnext_brasil.fiscal.codigos.classificacao import CstIbsCbs
from erpnext_brasil.fiscal.codigos.compatibilidade import problemas_dos_grupos
from erpnext_brasil.fiscal.documento.imposto_item import ImpostoInvalido
from erpnext_brasil.fiscal.documento.situacao_icms import situacao_do_icms

REGIME_NORMAL, SIMPLES = "3", "1"
NFE = "55"


def _situacao(crt: str = REGIME_NORMAL, **linha) -> dict:
	return situacao_do_icms(linha, crt, False, NFE, "linha 1")


class TestIcmsDaLinha(unittest.TestCase):
	def test_combinacoes_que_a_sefaz_recusaria_param_antes(self):
		for linha in (
			{"br_cst_icms": "40", "br_aliquota_icms": 18},
			{"br_cst_icms": "60", "br_aliquota_icms": 18},
			{"br_cst_icms": "00"},
			{"br_cst_icms": "00", "br_aliquota_icms": 18, "br_reducao_icms": 10},
			{"br_cst_icms": "20", "br_aliquota_icms": 18},
		):
			with self.subTest(linha=linha), self.assertRaisesRegex(ImpostoInvalido, "linha 1"):
				_situacao(**linha)

	def test_combinacoes_validas_passam(self):
		for linha in (
			{"br_cst_icms": "00", "br_aliquota_icms": 18},
			{"br_cst_icms": "20", "br_aliquota_icms": 18, "br_reducao_icms": 10},
			{"br_cst_icms": "41", "br_aliquota_icms": 0},
		):
			with self.subTest(linha=linha):
				self.assertEqual(_situacao(**linha), {"cst_icms": linha["br_cst_icms"]})

	def test_no_simples_a_aliquota_esquecida_na_linha_nao_impede(self):
		self.assertEqual(_situacao(SIMPLES, br_csosn="102", br_aliquota_icms=18), {"csosn": "102"})


def _cst(codigo: str, **indicadores) -> CstIbsCbs:
	return CstIbsCbs(codigo=codigo, descricao="", indicadores=indicadores)


class _Tabela:
	def cst(self):
		return {
			"000": _cst("000", ind_gIBSCBS="1", ind_gRed="0"),
			"200": _cst("200", ind_gIBSCBS="1", ind_gRed="1"),
			"400": _cst("400", ind_gIBSCBS="0", ind_gRed="0"),
		}


class TestGruposDoIbsCbs(unittest.TestCase):
	def _problemas(self, cst: str, **grupos) -> str:
		xml = {"imposto": {"IBSCBS": {"CST": cst, "cClassTrib": "000001", **grupos}}}

		return " ".join(problemas_dos_grupos([xml], _Tabela()))

	def test_so_a_tributacao_integral_e_montada(self):
		integral = {"gIBSCBS": {"vBC": "1.00", "gCBS": {"pCBS": "0.9000"}}}

		self.assertEqual(self._problemas("000", **integral), "")
		self.assertIn("exige o grupo gRed", self._problemas("200", **integral))
		self.assertIn("não permite o grupo gIBSCBS", self._problemas("400", **integral))

	def test_compra_publica_leva_gred_sem_ser_erro(self):
		publica = {"gIBSCBS": {"gCBS": {"gRed": {}}, "gTribCompraGov": {}}}

		self.assertEqual(self._problemas("000", **publica), "")

	def test_regime_do_das_e_item_sem_grupo_nao_sao_conferidos(self):
		self.assertEqual(self._problemas("400", gTribSN={}), "")
		self.assertEqual(problemas_dos_grupos([{"imposto": {}}], _Tabela()), [])
