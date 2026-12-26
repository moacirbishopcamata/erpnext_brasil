# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O tomador da NFS-e em site real: o paciente que paga, ou a operadora que paga por ele.

O Marley Health não está no site de teste. Os campos que ele cria na linha da fatura entram na leitura, com os nomes do
`setup.py` dele (16.6.1), e o vínculo da operadora com o cliente é simulado.

Testes-âncora: `test_a_operadora_que_paga_e_a_tomadora` e `test_conta_dividida_nao_emite`.
"""

from contextlib import contextmanager
from unittest import mock

import frappe

from erpnext_brasil.integracao import tomador_da_nfse
from erpnext_brasil.integracao.situacao_nfse import situacao_nfse
from erpnext_brasil.tests_bench.test_emissao_nfse import AUTORIZA, CLIENTE, ComNfse

MODULOS_COBERTOS = ("tomador_da_nfse",)

PACIENTE = "Paciente de teste da NFS-e"
CPF = "52998224725"


class TestTomadorDaNfse(ComNfse):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		if not frappe.db.exists("Customer", PACIENTE):
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": PACIENTE, "customer_type": "Individual"}
			).insert(ignore_permissions=True)

		frappe.db.commit()

	def setUp(self):
		super().setUp()
		self.gravar("Customer", PACIENTE, {"tax_id": CPF})
		frappe.db.commit()

	@contextmanager
	def convenio(self, coberto, cliente=CLIENTE):
		"""A linha como o Marley a grava, com a operadora vinculada a `cliente`."""
		ler = tomador_da_nfse._linha_cobrada

		def com_os_campos(linha):
			linha.update({"insurance_payor": "Saúde SA", "insurance_coverage_amount": coberto})

			return ler(linha)

		with (
			mock.patch.object(tomador_da_nfse, "_linha_cobrada", com_os_campos),
			mock.patch.object(tomador_da_nfse, "_cliente_da_operadora", lambda operadora: cliente),
		):
			yield

	def test_o_paciente_que_paga_e_o_tomador(self):
		fatura = self.fatura(customer=PACIENTE)
		self.assertEqual(situacao_nfse(fatura)["tomador"], PACIENTE)

		self.emitir(fatura, envio=[AUTORIZA])
		tomador = self.enviada()["toma"]
		self.assertEqual((tomador["CPF"], tomador["xNome"]), (CPF, PACIENTE))
		self.assertNotIn("CNPJ", tomador)

	def test_a_operadora_que_paga_e_a_tomadora(self):
		fatura = self.fatura(customer=PACIENTE)

		with self.convenio(100):
			self.assertEqual(situacao_nfse(fatura)["tomador"], CLIENTE)
			self.emitir(fatura, envio=[AUTORIZA])

		tomador = self.enviada()["toma"]
		self.assertEqual((tomador["CNPJ"], tomador["xNome"]), ("04252011000110", CLIENTE))
		self.assertEqual(tomador["end"]["endNac"]["cMun"], "1100205")

		# O paciente não aparece em lugar nenhum da nota paga pelo convênio.
		enviado = frappe.db.get_value("Transmissao Nfse", {"documento": fatura}, "xml_enviado")
		self.assertNotIn(PACIENTE, enviado)
		self.assertNotIn(CPF, enviado)

	def test_conta_dividida_nao_emite(self):
		fatura = self.fatura(customer=PACIENTE)

		with self.convenio(80):
			lido = situacao_nfse(fatura)
			self.assertEqual((lido["acao"], lido["tomador"]), ("", ""))
			self.assertIn("80,00 de 100,00", lido["impedimento"])
			self.recusa("80,00 de 100,00", fatura)

	def test_quem_nao_se_identifica_nao_recebe_nota(self):
		with self.convenio(100, cliente=""):
			self.recusa("Saúde SA não tem cliente vinculado", self.fatura(customer=PACIENTE))

		# Operadora cadastrada com CPF.
		with self.convenio(100, cliente=PACIENTE):
			self.recusa("precisa de CNPJ", self.fatura())

		self.gravar("Customer", PACIENTE, {"tax_id": ""})
		frappe.db.commit()
		self.recusa(f"{PACIENTE} não tem CPF ou CNPJ", self.fatura(customer=PACIENTE))
