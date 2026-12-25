# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""No bench: a escrituração lida em lote sai igual à lida documento a documento, com menos consultas.

A referência é o `frappe.get_doc`, que carrega tudo: se um campo faltar na lista de `efd_escrituracao`, ele chegaria
vazio ao arquivo sem erro nenhum, e só esta comparação acusa.

Como rodar
-----------------
    bench --site v16.localhost run-tests --module erpnext_brasil.tests_bench.test_leitura_em_lote
"""

from unittest import mock

import frappe

from erpnext_brasil.integracao import efd_apuracao, efd_difal, efd_escrituracao
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.tests_bench import test_emissao_nfce as caixa
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ

MODULOS_COBERTOS = ("leitura_em_lote", "efd_escrituracao", "efd_apuracao")

DIA = f"{frappe.utils.now_datetime().year}-03-04"
"""Dia só deste arquivo: as vendas dos outros testes ficam no site, algumas sem chave de acesso."""


def um_a_um(doctype, company, data_inicial, data_final, *, situacoes, campos, tabelas):
	"""A leitura de referência, com os documentos inteiros."""
	nomes = frappe.get_all(
		doctype,
		filters={
			"company": company,
			"posting_date": ["between", [data_inicial, data_final]],
			"docstatus": ["in", situacoes],
		},
		pluck="name",
		order_by="posting_date, name",
	)

	return (frappe.get_doc(doctype, nome) for nome in nomes)


class TestLeituraEmLote(caixa.TestEmissaoNfce):
	locals().update({nome: None for nome in vars(caixa.TestEmissaoNfce) if nome.startswith("test_")})

	def _escriturar(self) -> tuple[list, list]:
		return (
			efd_escrituracao.bloco_c_do_periodo(MATRIZ, DIA, DIA),
			efd_apuracao.bloco_e_do_periodo(MATRIZ, DIA, DIA),
		)

	def _emitida(self) -> str:
		"""Venda com NFC-e autorizada: a EFD recusa documento sem chave de acesso."""
		venda = self._venda(set_posting_time=1, posting_date=DIA, due_date=DIA)
		emitir_nfce(venda)
		# A venda já está gravada: sem isto, a limpeza desfaria só a chave, e o dia ficaria com nota sem ela.
		frappe.db.commit()

		return venda

	def _consultas(self) -> int:
		with mock.patch.object(frappe.db, "sql", wraps=frappe.db.sql) as consultas:
			self._escriturar()

		return consultas.call_count

	def test_o_arquivo_e_o_mesmo_da_leitura_documento_a_documento(self):
		self._emitida()
		cancelada = self._emitida()
		frappe.db.set_value("Sales Invoice", cancelada, "docstatus", 2)

		em_lote = self._escriturar()

		with (
			mock.patch.object(efd_escrituracao, "documentos_do_periodo", um_a_um),
			mock.patch.object(efd_apuracao, "documentos_do_periodo", um_a_um),
			mock.patch.object(efd_difal, "documentos_do_periodo", um_a_um),
		):
			de_referencia = self._escriturar()

		self.assertEqual(em_lote, de_referencia)
		self.assertGreater(len(em_lote[0]), 4, "sem documento no período a comparação não prova nada")

	def test_mais_documentos_nao_custam_mais_consultas(self):
		self._emitida()
		self._escriturar()
		antes = self._consultas()

		for _ in range(3):
			self._emitida()

		self.assertEqual(self._consultas(), antes)
