# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Emissor da NFS-e e série da DPS na empresa, num site real.

Os campos precisam existir na `Company` (e não só no código), sobreviver ao `save` e chegar à leitura. A gravação passa
pelo `validate` ligado no `hooks.py`, e a conferência relê do banco.
"""

from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.caminho_nfse import CaminhoIncoerente, CaminhoNfse
from erpnext_brasil.fiscal.documento.identificador_nfse import IdentificadorInvalido
from erpnext_brasil.integracao.configuracao_fiscal import ConfiguracaoFiscalAusente
from erpnext_brasil.integracao.configuracao_nfse import caminho_da_empresa, serie_da_dps

MODULOS_COBERTOS = ("configuracao_nfse",)

EMPRESA = "_Teste NFS-e (erpnext_brasil)"
SIMPLES = "Simples Nacional"
NORMAL = "Regime Normal"
NACIONAL = "Emissor nacional"
MUNICIPAL = "Emissor do município"
DEZEMBRO = date(2026, 12, 1)
OUTUBRO = date(2026, 10, 1)


class TestConfiguracaoNfse(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		# Sem `commit`: o rollback do fim da classe leva a empresa e os endereços embora.
		if not frappe.db.exists("Company", EMPRESA):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": EMPRESA,
					"abbr": "TNFSE",
					"default_currency": "BRL",
					"country": "Brazil",
				}
			).insert(ignore_permissions=True)

	def setUp(self):
		frappe.db.savepoint("nfse")
		self.addCleanup(self._desfazer)

	def _desfazer(self):
		frappe.db.rollback(save_point="nfse")
		frappe.clear_document_cache("Company", EMPRESA)

	def _endereco(self, cidade="Porto Velho", uf="RO", municipio="1100205"):
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": EMPRESA,
				"address_type": "Billing",
				"address_line1": "Rua de Teste, 1",
				"city": cidade,
				"state": uf,
				"country": "Brazil",
				"br_codigo_municipio_ibge": municipio,
				"links": [{"link_doctype": "Company", "link_name": EMPRESA}],
			}
		).insert(ignore_permissions=True)

	def _salvar(self, **campos):
		empresa = frappe.get_doc("Company", EMPRESA)
		empresa.update(campos)
		empresa.save(ignore_permissions=True)

	def _no_banco(self, campo):
		return frappe.db.get_value("Company", EMPRESA, campo)

	def test_os_campos_existem_na_empresa(self):
		meta = frappe.get_meta("Company")

		self.assertEqual(meta.get_field("br_caminho_nfse").options.split("\n"), ["", NACIONAL, MUNICIPAL])
		self.assertEqual(meta.get_field("br_serie_nfse").fieldtype, "Data")

		for campo in ("br_caminho_nfse", "br_serie_nfse"):
			self.assertTrue(frappe.db.has_column("Company", campo), campo)

	def test_a_serie_e_gravada_sem_zeros_e_lida_pela_integracao(self):
		self._salvar(br_serie_nfse="00007")

		self.assertEqual(self._no_banco("br_serie_nfse"), "7")
		self.assertEqual(serie_da_dps(EMPRESA), "7")

	def test_serie_da_faixa_do_governo_e_recusada_ao_salvar(self):
		with self.assertRaisesRegex(frappe.ValidationError, "1105"):
			self._salvar(br_serie_nfse="50000")

		self.assertFalse(self._no_banco("br_serie_nfse"))

	def test_serie_gravada_por_fora_do_validate_e_recusada_na_leitura(self):
		frappe.db.set_value("Company", EMPRESA, "br_serie_nfse", "70000")

		with self.assertRaises(IdentificadorInvalido):
			serie_da_dps(EMPRESA)

	def test_sem_serie_a_leitura_diz_o_que_falta(self):
		with self.assertRaisesRegex(ConfiguracaoFiscalAusente, "Série da DPS"):
			serie_da_dps(EMPRESA)

	def test_sem_escolha_a_regra_decide(self):
		self._endereco()
		self._salvar(br_regime_tributario=SIMPLES)

		self.assertIs(caminho_da_empresa(EMPRESA, DEZEMBRO).caminho, CaminhoNfse.NACIONAL)
		self.assertIs(caminho_da_empresa(EMPRESA, OUTUBRO).caminho, CaminhoNfse.MUNICIPAL)

	def test_a_escolha_gravada_responde_o_que_a_regra_nao_sabe(self):
		self._endereco("São Paulo", "SP", "3550308")
		self._salvar(br_regime_tributario=NORMAL)
		self.assertIs(caminho_da_empresa(EMPRESA, DEZEMBRO).caminho, CaminhoNfse.DESCONHECIDO)

		self._salvar(br_caminho_nfse=MUNICIPAL)

		self.assertEqual(self._no_banco("br_caminho_nfse"), MUNICIPAL)
		self.assertIs(caminho_da_empresa(EMPRESA, DEZEMBRO).caminho, CaminhoNfse.MUNICIPAL)

	def test_escolha_que_contradiz_a_regra_e_recusada_ao_salvar(self):
		self._endereco()

		with self.assertRaisesRegex(frappe.ValidationError, "1106"):
			self._salvar(br_regime_tributario=NORMAL, br_caminho_nfse=NACIONAL)

		self.assertFalse(self._no_banco("br_caminho_nfse"))

	def test_escolha_que_envelheceu_nao_impede_salvar_outra_coisa_mas_nao_emite(self):
		"""O cadastro era válido antes de 01/11/2026. Salvar o telefone passa; a leitura para emitir recusa."""
		self._endereco()
		frappe.db.set_value(
			"Company", EMPRESA, {"br_regime_tributario": SIMPLES, "br_caminho_nfse": MUNICIPAL}
		)
		frappe.clear_document_cache("Company", EMPRESA)

		self._salvar(phone_no="6932221111")

		self.assertEqual(self._no_banco("phone_no"), "6932221111")

		with self.assertRaises(CaminhoIncoerente):
			caminho_da_empresa(EMPRESA, DEZEMBRO)

	def test_sem_municipio_no_endereco_a_leitura_diz_o_que_falta(self):
		self._salvar(br_regime_tributario=SIMPLES)

		with self.assertRaisesRegex(ConfiguracaoFiscalAusente, "código IBGE"):
			caminho_da_empresa(EMPRESA, DEZEMBRO)

	def test_empresa_de_fora_do_brasil_nao_e_conferida(self):
		empresa = frappe.get_doc("Company", EMPRESA)
		empresa.country = "Portugal"
		empresa.br_serie_nfse = "A1"
		empresa.run_method("validate")

		self.assertEqual(empresa.br_serie_nfse, "A1")
