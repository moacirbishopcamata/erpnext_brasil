# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O ICMS-ST do cadastro ao total da fatura e ao razão, contra um site real.

Teste-âncora: `test_o_total_cobrado_leva_o_icms_st`. O envio é recusado enquanto a nota não leva o imposto; o teste do razão
liga `NOTA_LEVA_O_ST` só para si.
"""

from unittest.mock import patch

import frappe

from erpnext_brasil.fiscal.impostos.margem_st import AJUSTAR, FCP_SOMADO
from erpnext_brasil.integracao import icms_st
from erpnext_brasil.tests_bench import test_difal as difal
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ

MODULOS_COBERTOS = ("icms_st", "tabela_de_impostos")

CEST = "0100100"
CONTAS = "Conta do Tributo Retido"
CAMPOS = ["br_regra_st", "br_mva_st", "br_base_st", "br_valor_st", "br_valor_fcp_st"]


class TestIcmsSt(difal.TestDifal):
	"""Herda o preparo do DIFAL: cliente em SP, com 18% de alíquota interna e 2% de FCP. Os testes dele ficam lá."""

	def setUp(self):
		super().setUp()
		self.addCleanup(self._cest_do_item, frappe.db.get_value("Item", ITEM, "br_cest"))
		self._cest_do_item(CEST)
		self.conta = frappe.db.get_value(
			"Account", {"company": MATRIZ, "root_type": "Liability", "account_type": "Tax", "is_group": 0}
		)
		self.addCleanup(self._apagar_contas)
		self._apagar_contas()

		for posicao, tributo in enumerate(("ICMS-ST", "FCP-ST"), start=1):
			self._conta_do_retido(tributo, posicao)

		self.margem = self._cadastrar_margem()
		# Os avisos ficam na sessão de um teste para o outro.
		frappe.clear_messages()

	@staticmethod
	def _cest_do_item(cest: str | None) -> None:
		frappe.db.set_value("Item", ITEM, "br_cest", cest, update_modified=False)
		frappe.clear_document_cache("Item", ITEM)
		frappe.db.commit()

	@staticmethod
	def _apagar_contas(tributo: str = "") -> None:
		frappe.db.delete(CONTAS, {"parent": MATRIZ, **({"tributo": tributo} if tributo else {})})
		frappe.clear_document_cache("Company", MATRIZ)
		frappe.db.commit()

	def _conta_do_retido(self, tributo: str, posicao: int) -> None:
		pai = {"parent": MATRIZ, "parenttype": "Company", "parentfield": "br_contas_dos_retidos"}
		frappe.get_doc(
			{"doctype": CONTAS, **pai, "idx": posicao, "tributo": tributo, "conta": self.conta}
		).insert(ignore_permissions=True)
		frappe.clear_document_cache("Company", MATRIZ)
		frappe.db.commit()

	def _cadastrar_margem(self, **outros) -> str:
		campos = {
			"company": MATRIZ,
			"uf": difal.DESTINO,
			"cest": CEST,
			"margem": 40,
			"ajuste": AJUSTAR,
			"fcp_no_ajuste": FCP_SOMADO,
			"vigente_desde": "2020-01-01",
			"fundamento": "Número de teste, sem valor legal",
		}
		doc = frappe.get_doc({"doctype": "Margem ICMS ST", **campos, **outros})
		doc.insert(ignore_permissions=True)
		self.addCleanup(self._apagar_margem, doc.name)
		frappe.db.commit()

		return doc.name

	@staticmethod
	def _apagar_margem(nome: str) -> None:
		frappe.db.delete("Margem ICMS ST", {"name": nome})
		frappe.db.commit()

	def _venda_com_st(self, **tributos):
		frappe.clear_messages()

		return self._venda("Contribuinte ICMS", **{"br_cst_icms": "10", **tributos})

	@staticmethod
	def _relida(doc) -> dict:
		return frappe.db.get_value("Sales Invoice Item", {"parent": doc.name}, CAMPOS, as_dict=True)

	@staticmethod
	def _avisos() -> str:
		return " ".join(str(aviso.get("message")) for aviso in frappe.get_message_log())

	def test_o_total_cobrado_leva_o_icms_st(self):
		"""1,40 x 0,88 / 0,80 - 1 = 54%. Base 1.540; 18% são 277,20, menos 120 do próprio; FCP de 2%, 30,80."""
		linha = self._relida(doc := self._venda_com_st())

		self.assertEqual((linha.br_regra_st, float(linha.br_mva_st)), (self.margem, 54))
		self.assertEqual((linha.br_base_st, linha.br_valor_st, linha.br_valor_fcp_st), (1540, 157.2, 30.8))
		self.assertEqual(float(frappe.db.get_value("Sales Invoice", doc.name, "grand_total")), 1188)

	def test_salvar_de_novo_nao_soma_duas_vezes_e_trocar_o_cst_limpa(self):
		doc = self._venda_com_st()
		doc.save()
		self.assertEqual(float(frappe.db.get_value("Sales Invoice", doc.name, "grand_total")), 1188)

		doc.items[0].br_cst_icms = "00"
		doc.save()
		linha = self._relida(doc)

		self.assertEqual(
			(linha.br_regra_st, linha.br_base_st, linha.br_valor_st, linha.br_valor_fcp_st), (None, 0, 0, 0)
		)
		self.assertEqual(float(frappe.db.get_value("Sales Invoice", doc.name, "grand_total")), 1000)
		self.assertIn("tem margem de ICMS-ST", self._avisos())

	def test_o_envio_e_recusado_enquanto_a_nota_nao_leva_o_imposto(self):
		doc = self._venda_com_st()
		frappe.db.commit()

		with self.assertRaisesRegex(frappe.ValidationError, "a NF-e ainda não o leva"):
			doc.submit()

		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value("Sales Invoice", doc.name, "docstatus"), 0)

	def test_o_razao_recebe_o_retido_na_conta_da_empresa(self):
		doc = self._venda_com_st()

		with patch.object(icms_st, "NOTA_LEVA_O_ST", True):
			doc.submit()

		lancado = frappe.get_all(
			"GL Entry", filters={"voucher_no": doc.name, "account": self.conta}, fields=["credit", "debit"]
		)
		self.assertAlmostEqual(sum(float(g.credit - g.debit) for g in lancado), 188, places=2)

	def test_o_rascunho_avisa_e_o_envio_recusa_o_que_falta(self):
		casos = (
			("falta a margem do produto em SP", lambda: self._cest_do_item("9999999")),
			("Falta a conta do FCP-ST", lambda: self._apagar_contas("FCP-ST")),
		)

		for motivo, estragar in casos:
			with self.subTest(motivo):
				estragar()
				doc = self._venda_com_st()
				self.assertIn(motivo, self._avisos())
				frappe.db.commit()

				with self.assertRaisesRegex(frappe.ValidationError, motivo):
					doc.submit()

				frappe.db.rollback()
				self._cest_do_item(CEST)

	def test_duas_contas_para_o_mesmo_tributo_sao_recusadas_na_empresa(self):
		empresa = frappe.get_doc("Company", MATRIZ)
		empresa.append("br_contas_dos_retidos", {"tributo": "ICMS-ST", "conta": self.conta})

		with self.assertRaisesRegex(frappe.ValidationError, "mais de uma conta.*ICMS-ST"):
			empresa.save(ignore_permissions=True)

	def test_a_conta_repetida_no_banco_so_atinge_quem_retem(self):
		"""Gravada por fora da validação: a venda comum segue, e a que retém diz o que falta."""
		self._conta_do_retido("ICMS-ST", 3)
		comum = self._venda("Contribuinte ICMS")
		self.assertEqual(float(frappe.db.get_value("Sales Invoice", comum.name, "grand_total")), 1000)

		self._venda_com_st()
		self.assertIn("Falta a conta do ICMS-ST", self._avisos())

	def test_a_venda_sem_st_continua_como_era(self):
		self._cest_do_item(None)
		doc = self._venda("Contribuinte ICMS")

		self.assertEqual(float(frappe.db.get_value("Sales Invoice", doc.name, "grand_total")), 1000)
		self.assertNotIn("ICMS-ST", self._avisos())


# Os testes herdados são do DIFAL e já rodam no módulo dele.
for _nome in [n for n in dir(difal.TestDifal) if n.startswith("test_")]:
	setattr(TestIcmsSt, _nome, None)
