# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O serviço do `Item` em site real: do cadastro, com o código da lista nacional, à NFS-e que o leva.

Testes-âncora: `test_codigo_fora_da_tabela_nao_e_gravado` e `test_a_nota_leva_o_codigo_escolhido_no_item`.
"""

import frappe

from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM
from erpnext_brasil.tests_bench.test_emissao_nfse import AUTORIZA, ComNfse

MODULOS_COBERTOS = ("servico_do_item",)

CODIGO = "br_codigo_tributacao_nacional"
NOME = "br_servico_nacional"


class TestServicoDoItem(ComNfse):
	def salvar(self, **valores):
		"""Pelo documento, como a tela faz, e relido do banco."""
		item = frappe.get_doc("Item", ITEM)
		item.update(valores)
		item.save()

		return frappe.db.get_value("Item", ITEM, [CODIGO, NOME], as_dict=True)

	def no_banco(self, campo):
		return frappe.db.get_value("Item", ITEM, campo)

	def test_o_item_mostra_o_nome_oficial_do_servico(self):
		for codigo, nome in (
			("040201", "Análises clínicas e congêneres."),
			(" 040302 ", "Laboratórios e congêneres."),
			("", ""),
		):
			with self.subTest(codigo):
				gravado = self.salvar(**{CODIGO: codigo})

				self.assertEqual(gravado[CODIGO] or "", codigo.strip())
				self.assertEqual(gravado[NOME] or "", nome)

	def test_codigo_fora_da_tabela_nao_e_gravado(self):
		for campo, codigo in (
			(CODIGO, "40201"),
			("br_codigo_tributacao_municipal", "000"),
			("br_codigo_nbs", "999999999"),
			("br_indicador_operacao", "999999"),
		):
			with self.subTest(campo):
				antes = self.no_banco(campo)

				with self.assertRaisesRegex(frappe.ValidationError, f"(?s)1107.*{codigo}"):
					self.salvar(**{campo: codigo})

				self.assertEqual(self.no_banco(campo), antes)

	def test_todos_os_erros_vem_de_uma_vez(self):
		with self.assertRaisesRegex(frappe.ValidationError, "(?s)049999.*999999999"):
			self.salvar(**{CODIGO: "049999", "br_codigo_nbs": "999999999"})

	def test_codigo_antigo_errado_nao_impede_outra_alteracao(self):
		"""Gravado antes desta conferência. A emissão continua recusando."""
		self.gravar("Item", ITEM, {CODIGO: "049999"})
		descricao = self.no_banco("description")
		gravado = self.salvar(description="Outra descrição")
		self.assertEqual((gravado[CODIGO], gravado[NOME] or ""), ("049999", ""))
		self.assertIn("Outra descrição", self.no_banco("description"))
		self.salvar(description=descricao)
		frappe.db.commit()

		self.recusa("049999")

	def test_a_nota_leva_o_codigo_escolhido_no_item(self):
		self.salvar(**{CODIGO: "040201"})
		frappe.db.commit()
		self.emitir(self.fatura(), envio=[AUTORIZA])

		self.assertEqual(self.enviada()["serv"]["cServ"]["cTribNac"], "040201")

	def test_item_sem_codigo_nao_emite(self):
		self.salvar(**{CODIGO: ""})
		frappe.db.commit()

		self.recusa(f"{ITEM} não tem o Código de tributação")
