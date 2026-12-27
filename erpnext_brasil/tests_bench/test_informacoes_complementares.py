# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O texto de informações complementares, da venda à nota, num site real e com transporte falso.

Teste-âncora: `test_texto_recusado_na_emissao_nao_consome_numero`. Número reservado e não usado vira lacuna a inutilizar.
"""

import frappe
from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.tests_bench import test_emissao_nfce as nfce
from erpnext_brasil.tests_bench import test_emissao_nfe as nfe

MODULOS_COBERTOS = ("informacoes_complementares",)

CAMPO = "br_informacoes_complementares"
DIGITADO = "Contrato 12/2026 –\nentrega na doca 3"
NA_NOTA = "Contrato 12/2026 - entrega na doca 3"
LONGO = "a" * 5001


class _Comum:
	"""O que vale para os dois modelos. Cada classe diz como emitir e onde fica o número."""

	def _gravar_sem_validar(self, venda: str, texto: str) -> None:
		"""Como chega uma venda enviada antes de o campo ser conferido, ou alterada por fora."""
		frappe.db.set_value("Sales Invoice", venda, CAMPO, texto, update_modified=False)
		frappe.db.commit()

	def test_o_texto_da_venda_vai_a_nota(self):
		venda = self._nova(DIGITADO)
		resultado = self._emitir(venda)
		(enviada,) = nfe.TransporteFalso.enviados

		self.assertEqual(enviada["NFe"]["infNFe"]["infAdic"], {"infCpl": NA_NOTA})
		xml = frappe.db.get_value("Transmissao Fiscal", {"documento": venda}, "xml_enviado")
		self.assertIn(f"<infCpl>{NA_NOTA}</infCpl>", xml)
		self.assertTrue(resultado["chave_acesso"])

	def test_campo_vazio_ou_so_com_espacos_nao_leva_o_grupo(self):
		for texto in ("", " \n "):
			with self.subTest(texto=texto):
				nfe.TransporteFalso.enviados = []
				self._emitir(self._nova(texto))
				(enviada,) = nfe.TransporteFalso.enviados

				self.assertNotIn("infAdic", enviada["NFe"]["infNFe"])

	def test_texto_recusado_na_emissao_nao_consome_numero(self):
		venda = self._nova("")
		self._gravar_sem_validar(venda, LONGO)

		with self.assertRaisesRegex(frappe.ValidationError, "5000.*5001"):
			self._emitir(venda)

		# Sem `rollback` antes de ler: o que conta é não ter reservado, e não ter desfeito.
		self.assertFalse(frappe.db.get_value("Sales Invoice", venda, self.numero))
		self.assertEqual(nfe.TransporteFalso.enviados, [])

		self._gravar_sem_validar(venda, "curto")
		self._emitir(venda)
		self.assertTrue(frappe.db.get_value("Sales Invoice", venda, self.numero))

	def test_a_venda_nao_grava_texto_que_a_nota_recusaria(self):
		"""Depois do envio a fatura não se edita: recusar só na emissão deixaria a venda sem nota e sem conserto."""
		for texto, motivo in ((LONGO, "5000.*5001"), ("Total em €", "€")):
			with self.subTest(motivo=motivo), self.assertRaisesRegex(frappe.ValidationError, motivo):
				self._nova(texto)

	def test_a_copia_e_a_devolucao_comecam_vazias(self):
		venda = self._nova(DIGITADO)
		# `ignore_no_copy=False` é o que o botão Duplicar faz; o padrão da função em Python copia tudo.
		copia = frappe.copy_doc(frappe.get_doc("Sales Invoice", venda), ignore_no_copy=False)

		self.assertFalse(copia.get(CAMPO))
		self.assertFalse(make_sales_return(venda).get(CAMPO))

	def test_o_campo_esta_na_fatura_e_na_venda_do_caixa(self):
		for doctype in ("Sales Invoice", "POS Invoice"):
			meta = frappe.get_meta(doctype)
			campo = meta.get_field(CAMPO)
			antes = [c for c in meta.fields if c.fieldtype == "Section Break" and c.idx < campo.idx]

			self.assertEqual(max(antes, key=lambda c: c.idx).fieldname, "br_secao_fiscal", doctype)
			self.assertEqual((campo.no_copy, campo.hidden), (1, 0), doctype)
			self.assertIn("5000", campo.description)


class TestNaNfe(_Comum, nfe.TestEmissaoNfe):
	numero = "br_numero_nfe"

	def setUp(self):
		super().setUp()
		self.addCleanup(self._limpar_registros)
		self.vendas = []

	def _limpar_registros(self) -> None:
		for venda in self.vendas:
			frappe.db.delete("Transmissao Fiscal", {"documento": venda})

		frappe.db.commit()

	def _nova(self, texto: str) -> str:
		copia = frappe.copy_doc(frappe.get_doc("Sales Invoice", self.fatura))
		copia.set(CAMPO, texto)
		copia.flags.ignore_permissions = True
		copia.insert()
		self.vendas.append(copia.name)
		copia.submit()

		return copia.name

	def _emitir(self, venda: str) -> dict:
		return emitir_nfe("Sales Invoice", venda)


class TestNaNfce(_Comum, nfce.TestEmissaoNfce):
	numero = "br_numero_nfce"

	def _nova(self, texto: str) -> str:
		return self._venda(**{CAMPO: texto})

	def _emitir(self, venda: str) -> dict:
		return emitir_nfce(venda)


# O unittest coletaria de novo os testes herdados dos preparos, que já rodam nos módulos deles.
for _classe, _preparo in ((TestNaNfe, nfe.TestEmissaoNfe), (TestNaNfce, nfce.TestEmissaoNfce)):
	for _nome in [n for n in dir(_preparo) if n.startswith("test_")]:
		setattr(_classe, _nome, None)
