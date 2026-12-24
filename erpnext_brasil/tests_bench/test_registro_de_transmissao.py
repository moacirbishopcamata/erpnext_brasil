# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Dois cliques em emitir são duas requisições: a trava é provada com duas conexões ao banco."""

from contextlib import contextmanager
from unittest import mock

import frappe

from erpnext_brasil.integracao.certificado_a1 import ambiente_sefaz_da_empresa
from erpnext_brasil.integracao.emissao_cte import emitir_cte
from erpnext_brasil.integracao.emissao_mdfe import emitir_mdfe
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.registro_de_transmissao import recusar_ja_autorizado
from erpnext_brasil.tests_bench import test_emissao_cte as cte
from erpnext_brasil.tests_bench import test_emissao_mdfe as mdfe
from erpnext_brasil.tests_bench import test_emissao_nfe as nfe

MODULOS_COBERTOS = ("registro_de_transmissao",)


@contextmanager
def outra_conexao():
	"""Dentro do bloco, `frappe.db` é o de outra requisição: só enxerga o que foi confirmado."""
	principal = frappe.local.db
	frappe.connect(set_admin_as_user=False)

	try:
		yield
	finally:
		frappe.db.close()
		frappe.local.db = principal


def conexao_consegue_travar(doctype: str, name: str) -> bool:
	try:
		frappe.db.get_value(doctype, name, "name", for_update=True, wait=False)
	except frappe.QueryTimeoutError:
		return False

	return True


def outra_requisicao_consegue_travar(doctype: str, name: str) -> bool:
	with outra_conexao():
		return conexao_consegue_travar(doctype, name)


def emitir_observando(modulo: str, transporte, doctype: str, name: str, emitir) -> bool:
	"""Emite `name` e devolve se outra requisição conseguiria travá-lo logo depois da leitura.

	Observar na transmissão não provaria nada: até lá, a gravação do número já travou a linha.
	"""
	alvo = f"erpnext_brasil.integracao.{modulo}.ambiente_sefaz_da_empresa"
	livre = []

	def ambiente(company):
		livre.append(outra_requisicao_consegue_travar(doctype, name))

		return ambiente_sefaz_da_empresa(company)

	# A outra conexão só enxerga o que foi confirmado.
	frappe.db.commit()
	transporte.resposta = "autorizado"

	with mock.patch(alvo, ambiente):
		emitir(doctype, name)

	return livre[0]


class TestTravaDoCte(cte.TestEmissaoCte):
	locals().update({nome: None for nome in vars(cte.TestEmissaoCte) if nome.startswith("test_")})

	def test_a_segunda_requisicao_espera_a_primeira(self):
		fatura = self._fatura().name
		frappe.db.commit()
		self.assertTrue(outra_requisicao_consegue_travar("Sales Invoice", fatura))

		livre = emitir_observando("emissao_cte", cte.TransporteFalso, "Sales Invoice", fatura, emitir_cte)

		self.assertFalse(livre, "um segundo clique emitiria outro CT-e")

	def test_a_chave_do_proprio_documento_ja_recusa(self):
		fatura = self._fatura()
		fatura.br_chave_acesso = "0" * 20 + "57" + "0" * 22

		self.assertRaises(frappe.ValidationError, recusar_ja_autorizado, fatura, "57", "CT-e")
		recusar_ja_autorizado(fatura, "58", "MDF-e")


class TestTravaDaNfe(nfe.TestEmissaoNfe):
	locals().update({nome: None for nome in vars(nfe.TestEmissaoNfe) if nome.startswith("test_")})

	def test_a_segunda_requisicao_espera_a_primeira(self):
		livre = emitir_observando(
			"emissao_nfe", nfe.TransporteFalso, "Sales Invoice", self.fatura, emitir_nfe
		)

		self.assertFalse(livre, "um segundo clique emitiria outra NF-e")


class TestTravaDoMdfe(mdfe.TestEmissaoMdfe):
	locals().update({nome: None for nome in vars(mdfe.TestEmissaoMdfe) if nome.startswith("test_")})

	def test_a_segunda_requisicao_espera_a_primeira(self):
		shipment = self._shipment().name
		livre = emitir_observando("emissao_mdfe", mdfe.TransporteFalso, "Shipment", shipment, emitir_mdfe)

		self.assertFalse(livre, "um segundo clique emitiria outro MDF-e")
