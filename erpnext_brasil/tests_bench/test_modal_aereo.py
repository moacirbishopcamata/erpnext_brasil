# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O transporte aéreo lido da fatura e do embarque salvos, até o CT-e e o MDF-e assinados.

Como rodar
----------
    bench --site v16pg.localhost run-tests --app erpnext_brasil \\
        --module erpnext_brasil.tests_bench.test_modal_aereo
"""

import frappe

from erpnext_brasil.fiscal.cte import CteInvalido, assinar_cte
from erpnext_brasil.fiscal.mdfe import assinar_mdfe
from erpnext_brasil.integracao.cte_documento import montar_cte_do_documento
from erpnext_brasil.integracao.mdfe_documento import montar_mdfe_do_documento
from erpnext_brasil.setup.campos_aereo import get_custom_fields
from erpnext_brasil.tests.test_dps_assinatura import conferir
from erpnext_brasil.tests_bench import test_cte_documento as cte
from erpnext_brasil.tests_bench import test_mdfe_documento as mdfe
from erpnext_brasil.tests_bench.test_modal_aquaviario import _SemCaminhao, assinar

MODULOS_COBERTOS = ("leitura_do_modal", "modais", "modal_aereo")

FATURA = {
	"br_modal_cte": "Aéreo",
	"br_previsao_entrega": "2026-12-30",
	"br_classe_tarifa": "Geral",
	"br_valor_tarifa": 12.5,
	"br_codigo_tarifa": "GCR",
	"br_dimensoes_carga": "120x80x100",
	"br_minuta": "000000123",
	"br_conhecimento_aereo": "957-12345675",
	"br_manuseios": [
		{"manuseio": "02 - artigo perigoso conforme declaração do expedidor anexa"},
		{"manuseio": "03 - somente em aeronave cargueira"},
	],
	"br_artigos_perigosos": [{"numero_onu": "1845", "volumes": 2, "quantidade": 10.5, "unidade": "kg"}],
}
EMBARQUE = {
	"br_modal_mdfe": "Aéreo",
	"br_nacionalidade_aeronave": "PR",
	"br_matricula_aeronave": "ABC",
	"br_numero_voo": "AB1234",
	"br_data_voo": "2026-12-29",
	"br_aerodromo_embarque": "PVH",
	"br_aerodromo_destino": "MAO",
}


class TestCteAereo(_SemCaminhao, cte.FrappeTestCase):
	_fatura = cte.TestCteDocumento._fatura
	_ultimo_numero = cte.TestCteDocumento._ultimo_numero

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cte.TestCteDocumento.setUpClass()

	def test_a_fatura_salva_vira_o_grupo_aereo_assinado_e_sem_rntrc(self):
		self.sem_rntrc()
		fatura = frappe.get_doc("Sales Invoice", self._fatura(**FATURA).name)
		arvore, _ = montar_cte_do_documento(fatura, "homologacao")
		info = arvore["CTe"]["infCte"]
		modal = info["infCTeNorm"]["infModal"]

		self.assertEqual((info["ide"]["modal"], list(modal)), ("02", ["@versaoModal", "aereo"]))
		self.assertEqual(
			modal["aereo"],
			{
				"nMinu": "000000123",
				"nOCA": "95712345675",
				"dPrevAereo": "2026-12-30",
				"natCarga": {"xDime": "120X80X100", "cInfManu": ["02", "03"]},
				"tarifa": {"CL": "G", "cTar": "GCR", "vTar": "12.50"},
				"peri": [{"nONU": "1845", "qTotEmb": "2", "infTotAP": {"qTotProd": "10.5000", "uniAP": "1"}}],
			},
		)
		self.assertEqual(conferir(assinar(arvore, assinar_cte)), [])

	def test_dado_ausente_e_nomeado_sem_gastar_numero(self):
		for campo, trecho in (
			("br_previsao_entrega", "prevista de entrega"),
			("br_classe_tarifa", "classe da tarifa"),
			("br_valor_tarifa", "valor da tarifa"),
			("br_dimensoes_carga", "dimensões"),
		):
			with self.subTest(campo):
				fatura = self._fatura(**{**FATURA, campo: None})
				antes = self._ultimo_numero()

				with self.assertRaisesRegex(CteInvalido, f"modal aéreo.*{trecho}"):
					montar_cte_do_documento(fatura, "homologacao")

				self.assertEqual(self._ultimo_numero(), antes, "a recusa consumiu número da série")


class TestMdfeAereo(_SemCaminhao, mdfe.FrappeTestCase):
	setUp = mdfe.TestMdfeDocumento.setUp
	tearDown = mdfe.TestMdfeDocumento.tearDown
	_nota = mdfe.TestMdfeDocumento._nota
	_shipment = mdfe.TestMdfeDocumento._shipment
	_ultimo_numero = mdfe.TestMdfeDocumento._ultimo_numero
	_recusa = mdfe.TestMdfeDocumento._recusa

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		mdfe.TestMdfeDocumento.setUpClass()

	def test_o_embarque_salvo_vira_o_grupo_aereo_assinado_e_sem_caminhao(self):
		self.sem_rntrc()
		sem_veiculo = {"br_placa_mdfe": "", "br_condutor_cpf_mdfe": "", "br_rodado_mdfe": ""}
		embarque = frappe.get_doc("Shipment", self._shipment(**EMBARQUE, **sem_veiculo).name)
		arvore, _ = montar_mdfe_do_documento(embarque, "homologacao")
		info = arvore["MDFe"]["infMDFe"]

		self.assertEqual((info["ide"]["modal"], list(info["infModal"])), ("2", ["@versaoModal", "aereo"]))
		self.assertEqual(
			info["infModal"]["aereo"],
			{
				"nac": "PR",
				"matr": "ABC",
				"nVoo": "AB1234",
				"cAerEmb": "PVH",
				"cAerDes": "MAO",
				"dVoo": "2026-12-29",
			},
		)
		self.assertEqual(conferir(assinar(arvore, assinar_mdfe)), [])

	def test_dado_ausente_e_nomeado_sem_gastar_numero(self):
		for campo, dado, trecho in (
			("br_numero_voo", "voo", "número do voo"),
			("br_data_voo", "data_voo", "data do voo"),
			("br_aerodromo_destino", "aerodromo_destino", "aeródromo de destino"),
		):
			with self.subTest(campo):
				self._recusa(f"aereo.{dado}", trecho, self._shipment(**{**EMBARQUE, campo: None}))


class TestCamposNoSite(cte.FrappeTestCase):
	def test_os_campos_existem_na_ordem_e_na_secao_certa(self):
		"""Fora da seção, o campo apareceria em todo transporte."""
		for doctype, campos in get_custom_fields().items():
			nomes = [campo["fieldname"] for campo in campos]
			na_tela = [campo.fieldname for campo in frappe.get_meta(doctype).fields]
			inicio = na_tela.index("br_secao_aereo")

			with self.subTest(doctype):
				self.assertEqual(na_tela[inicio : inicio + len(nomes)], nomes)
				self.assertEqual(na_tela[inicio - 1], "br_balsas")
