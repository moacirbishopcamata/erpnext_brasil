# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O transporte ferroviário lido da fatura e do embarque salvos, até o CT-e e o MDF-e assinados.

Como rodar
----------
    bench --site v16pg.localhost run-tests --app erpnext_brasil \\
        --module erpnext_brasil.tests_bench.test_modal_ferroviario
"""

from unittest.mock import patch

import frappe

from erpnext_brasil.fiscal.cte import CteInvalido, assinar_cte
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.mdfe import assinar_mdfe
from erpnext_brasil.integracao.cte_documento import montar_cte_do_documento
from erpnext_brasil.integracao.mdfe_documento import montar_mdfe_do_documento
from erpnext_brasil.setup.campos_ferroviario import get_custom_fields
from erpnext_brasil.tests.test_dps_assinatura import conferir
from erpnext_brasil.tests_bench import test_cte_documento as cte
from erpnext_brasil.tests_bench import test_mdfe_documento as mdfe
from erpnext_brasil.tests_bench.test_modal_aquaviario import _SemCaminhao, assinar

MODULOS_COBERTOS = ("modal_ferroviario",)

FERROVIA = "Ferrovia Envolvida de Teste"
CNPJ_DA_FERROVIA = "11222333000181"
CHAVE_DE_ORIGEM = montar_chave("11", "2612", CNPJ_DA_FERROVIA, "57", "1", "10", "1", "12345678")
FATURA = {
	"br_modal_cte": "Ferroviário",
	"br_tipo_trafego": "Mútuo",
	"br_fluxo_ferroviario": "F123",
	"br_responsavel_faturamento": "Ferrovia de destino",
	"br_ferrovia_emitente": "Ferrovia de destino",
	"br_frete_trafego_mutuo": 800,
	"br_chave_cte_origem": CHAVE_DE_ORIGEM,
	"br_ferrovias": [{"ferrovia": FERROVIA, "codigo_interno": "FN1"}],
}
EMBARQUE = {
	"br_modal_mdfe": "Ferroviário",
	"br_prefixo_trem": "M001",
	"br_liberacao_trem": "2026-12-26 06:00:00",
	"br_estacao_origem": "PVH",
	"br_estacao_destino": "GJM",
	"br_vagoes": [
		{
			"serie": "HFD",
			"numero": "1234567",
			"posicao": 1,
			"peso_base_calculo": 60,
			"peso_real": 82.5,
			"tonelada_util": 58.25,
		},
		{
			"serie": "HFE",
			"numero": "7654321",
			"peso_base_calculo": 0.5,
			"peso_real": 0.996,
			"tonelada_util": 0.4,
		},
	],
}


def _ferrovia_cadastrada() -> None:
	if not frappe.db.exists("Supplier", FERROVIA):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": FERROVIA, "tax_id": CNPJ_DA_FERROVIA}).insert(
			ignore_permissions=True
		)
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": FERROVIA,
				"address_type": "Billing",
				"address_line1": "Rua da Estação",
				"br_numero_endereco": "1",
				"br_bairro": "Centro",
				"city": "Porto Velho",
				"state": "Rondônia",
				"pincode": "76800-000",
				"country": "Brazil",
				"br_codigo_municipio_ibge": "1100205",
				"links": [{"link_doctype": "Supplier", "link_name": FERROVIA}],
			}
		).insert(ignore_permissions=True)


class TestCteFerroviario(_SemCaminhao, cte.FrappeTestCase):
	_fatura = cte.TestCteDocumento._fatura
	_ultimo_numero = cte.TestCteDocumento._ultimo_numero

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cte.TestCteDocumento.setUpClass()
		_ferrovia_cadastrada()
		frappe.db.commit()

	def modal(self, **trocas) -> dict:
		"""O grupo do modal, com a fatura relida do banco e a assinatura conferida."""
		fatura = frappe.get_doc("Sales Invoice", self._fatura(**{**FATURA, **trocas}).name)
		arvore, _ = montar_cte_do_documento(fatura, "homologacao")
		info = arvore["CTe"]["infCte"]
		modal = info["infCTeNorm"]["infModal"]

		self.assertEqual((info["ide"]["modal"], list(modal)), ("04", ["@versaoModal", "ferrov"]))
		self.assertEqual(conferir(assinar(arvore, assinar_cte)), [])

		return modal["ferrov"]

	def test_o_trafego_mutuo_leva_a_ferrovia_do_cadastro(self):
		self.sem_rntrc()
		grupo = self.modal()

		self.assertEqual((grupo["tpTraf"], grupo["fluxo"]), ("1", "F123"))
		self.assertEqual(
			grupo["trafMut"],
			{
				"respFat": "2",
				"ferrEmi": "2",
				"vFrete": "800.00",
				"chCTeFerroOrigem": CHAVE_DE_ORIGEM,
				"ferroEnv": [
					{
						"CNPJ": CNPJ_DA_FERROVIA,
						"cInt": "FN1",
						"xNome": FERROVIA,
						"enderFerro": {
							"xLgr": "Rua da Estação",
							"nro": "1",
							"xBairro": "Centro",
							"cMun": "1100205",
							"xMun": "Porto Velho",
							"CEP": "76800000",
							"UF": "RO",
						},
					}
				],
			},
		)

	def test_trocado_o_trafego_o_que_sobrou_do_mutuo_nao_vai_ao_documento(self):
		self.assertEqual(self.modal(br_tipo_trafego="Próprio"), {"tpTraf": "0", "fluxo": "F123"})

	def test_a_recusa_diz_o_dado_sem_gastar_numero(self):
		for campo, valor, trecho in (
			("br_tipo_trafego", "", "tipo de tráfego"),
			("br_fluxo_ferroviario", "", "fluxo ferroviário"),
			("br_frete_trafego_mutuo", 0, "valor do frete"),
			("br_chave_cte_origem", "", "rejeição 584"),
			("br_responsavel_faturamento", "Ferrovia de origem", "rejeição 583"),
			("br_ferrovias", [{"ferrovia": FERROVIA, "sem_cnpj": 1}], "marcada como sem CNPJ"),
		):
			with self.subTest(campo):
				fatura = self._fatura(**{**FATURA, campo: valor})
				antes = self._ultimo_numero()

				with self.assertRaisesRegex(CteInvalido, f"modal ferroviário.*{trecho}"):
					montar_cte_do_documento(fatura, "homologacao")

				self.assertEqual(self._ultimo_numero(), antes, "a recusa consumiu número da série")

	def test_ferrovia_sem_endereco_ou_com_endereco_incompleto_e_nomeada(self):
		endereco = frappe.db.get_value(
			"Dynamic Link", {"link_name": FERROVIA, "parenttype": "Address"}, ["name", "parent"], as_dict=True
		)
		fatura = self._fatura(**FATURA)
		antes = self._ultimo_numero()

		for doctype, nome, campo, dado in (
			("Address", endereco.parent, "br_bairro", "br_bairro"),
			("Dynamic Link", endereco.name, "link_name", "logradouro"),
		):
			with self.subTest(dado):
				valor = frappe.db.get_value(doctype, nome, campo)
				self._trocar(endereco.parent, doctype, nome, campo, "")

				try:
					with self.assertRaisesRegex(CteInvalido, f"{dado}.*Supplier {FERROVIA}"):
						montar_cte_do_documento(fatura, "homologacao")
				finally:
					self._trocar(endereco.parent, doctype, nome, campo, valor)

				self.assertEqual(self._ultimo_numero(), antes, "a recusa consumiu número da série")

	def test_ferrovia_apagada_do_cadastro_para_a_montagem(self):
		"""O Frappe confere o link ao salvar; se o cadastro sumir depois, a montagem para e diz qual era."""
		fatura = self._fatura(**FATURA)
		fatura.br_ferrovias[0].ferrovia = "Ferrovia Apagada"
		antes = self._ultimo_numero()

		with self.assertRaisesRegex(frappe.DoesNotExistError, "Ferrovia Apagada"):
			montar_cte_do_documento(fatura, "homologacao")

		self.assertEqual(self._ultimo_numero(), antes, "a recusa consumiu número da série")

	def _trocar(self, endereco, doctype, nome, campo, valor):
		frappe.db.set_value(doctype, nome, campo, valor, update_modified=False)
		frappe.clear_document_cache("Address", endereco)


class TestMdfeFerroviario(_SemCaminhao, mdfe.FrappeTestCase):
	def setUp(self):
		mdfe.TestMdfeDocumento.setUp(self)
		# O site de teste fica no fuso padrão do Frappe, de meia hora, que o leiaute não aceita.
		fuso = patch("frappe.utils.get_system_timezone", return_value="America/Porto_Velho")
		fuso.start()
		self.addCleanup(fuso.stop)

	tearDown = mdfe.TestMdfeDocumento.tearDown
	_nota = mdfe.TestMdfeDocumento._nota
	_shipment = mdfe.TestMdfeDocumento._shipment
	_ultimo_numero = mdfe.TestMdfeDocumento._ultimo_numero
	_recusa = mdfe.TestMdfeDocumento._recusa

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		mdfe.TestMdfeDocumento.setUpClass()

	def test_o_embarque_salvo_vira_o_trem_assinado_e_sem_caminhao(self):
		self.sem_rntrc()
		sem_veiculo = {"br_placa_mdfe": "", "br_condutor_cpf_mdfe": "", "br_rodado_mdfe": ""}
		embarque = frappe.get_doc("Shipment", self._shipment(**EMBARQUE, **sem_veiculo).name)
		arvore, _ = montar_mdfe_do_documento(embarque, "homologacao")
		info = arvore["MDFe"]["infMDFe"]
		grupo = info["infModal"]["ferrov"]

		self.assertEqual((info["ide"]["modal"], list(info["infModal"])), ("4", ["@versaoModal", "ferrov"]))
		self.assertEqual((grupo["trem"]["xPref"], grupo["trem"]["qVag"]), ("M001", "2"))
		self.assertRegex(grupo["trem"]["dhTrem"], r"^2026-12-26T06:00:00-04:00$")
		self.assertEqual(
			grupo["vag"],
			[
				{
					"pesoBC": "60.000",
					"pesoR": "82.500",
					"serie": "HFD",
					"nVag": "1234567",
					"nSeq": "1",
					"TU": "58.250",
				},
				{"pesoBC": "0.50", "pesoR": "1.000", "serie": "HFE", "nVag": "7654321", "TU": "0.400"},
			],
		)
		self.assertEqual(conferir(assinar(arvore, assinar_mdfe)), [])

	def test_dado_ausente_e_nomeado_sem_gastar_numero(self):
		for campo, dado, trecho in (
			("br_prefixo_trem", "prefixo", "prefixo do trem"),
			("br_estacao_destino", "estacao_destino", "estação de destino"),
			("br_vagoes", "vagoes", "nenhum vagão"),
		):
			with self.subTest(campo):
				self._recusa(f"ferroviario.{dado}", trecho, self._shipment(**{**EMBARQUE, campo: None}))


class TestCamposNoSite(cte.FrappeTestCase):
	def test_os_campos_existem_na_ordem_e_na_secao_certa(self):
		"""Fora da seção, o campo apareceria em todo transporte."""
		for doctype, campos in get_custom_fields().items():
			nomes = [campo["fieldname"] for campo in campos]
			na_tela = [campo.fieldname for campo in frappe.get_meta(doctype).fields]
			inicio = na_tela.index("br_secao_ferroviario")

			with self.subTest(doctype):
				self.assertEqual(na_tela[inicio : inicio + len(nomes)], nomes)

		tela = [campo.fieldname for campo in frappe.get_meta("Sales Invoice").fields]
		self.assertEqual(tela[tela.index("br_ferrovias") + 1], "br_secao_municipios")
