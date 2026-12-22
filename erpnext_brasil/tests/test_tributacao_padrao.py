# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A tributação padrão do item.

Teste-âncora: `test_cst_tributado_sem_aliquota_nao_e_sugerido`. Levado sozinho, o CST 00 faria a nota ser aceita com
ICMS de 0%.
"""

import unittest

from erpnext_brasil.fiscal.tributacao_padrao import (
	CAMPOS_DO_IBS_CBS,
	CAMPOS_DO_ICMS,
	problemas_do_padrao,
	sugestao_para_linha,
)
from erpnext_brasil.setup.campos import todos_os_campos

ITEM = {
	"br_cst_icms_venda": "00",
	"br_aliquota_icms_venda": 19.5,
	"br_cst_ibs_cbs_venda": "000",
	"br_cclasstrib_venda": "000001",
}
LINHA = {
	"br_cst_icms": "00",
	"br_aliquota_icms": 19.5,
	"br_cst_ibs_cbs": "000",
	"br_cclasstrib": "000001",
}


class TestTributacaoPadrao(unittest.TestCase):
	def test_linha_vazia_recebe_tudo(self):
		self.assertEqual(sugestao_para_linha({}, ITEM), LINHA)

	def test_cst_tributado_sem_aliquota_nao_e_sugerido(self):
		self.assertEqual(sugestao_para_linha({}, {**ITEM, "br_aliquota_icms_venda": 0}), {})

	def test_o_que_foi_digitado_prevalece_no_bloco_inteiro(self):
		sugestao = sugestao_para_linha({"br_cst_icms": "40"}, ITEM)

		self.assertEqual(sugestao, {"br_cst_ibs_cbs": "000", "br_cclasstrib": "000001"})
		self.assertNotIn("br_cst_icms", sugestao_para_linha({"br_aliquota_icms": 12}, ITEM))

	def test_item_sem_padrao_nao_sugere_nem_reclama(self):
		self.assertEqual((problemas_do_padrao({}), sugestao_para_linha({}, {})), ([], {}))

	def test_padrao_pela_metade_e_apontado(self):
		for caso in (
			{"br_cst_icms_venda": "00"},
			{"br_cst_icms_venda": "20", "br_aliquota_icms_venda": 18},
			{"br_cst_icms_venda": "00", "br_aliquota_icms_venda": 18, "br_reducao_icms_venda": 10},
			{"br_cst_icms_venda": "40", "br_aliquota_icms_venda": 18},
			{"br_aliquota_icms_venda": 18},
			{"br_cst_icms_venda": "10"},
			{"br_cst_ibs_cbs_venda": "000"},
			{"br_cclasstrib_venda": "000001"},
		):
			with self.subTest(caso=caso):
				self.assertEqual(len(problemas_do_padrao(caso)), 1)

	def test_padroes_completos_passam(self):
		for caso in (
			ITEM,
			{"br_cst_icms_venda": "20", "br_aliquota_icms_venda": 18, "br_reducao_icms_venda": 33.33},
			{"br_cst_icms_venda": "60"},
		):
			with self.subTest(caso=caso):
				self.assertEqual(problemas_do_padrao(caso), [])

	def test_todo_campo_citado_e_criado_pela_instalacao(self):
		campos = todos_os_campos()
		criados = {doctype: {c["fieldname"] for c in campos[doctype]} for doctype in campos}
		pares = {**CAMPOS_DO_ICMS, **CAMPOS_DO_IBS_CBS}

		self.assertLessEqual(set(pares.values()), criados["Item"])

		for doctype in ("Sales Invoice Item", "Delivery Note Item"):
			self.assertLessEqual(set(pares), criados[doctype])
