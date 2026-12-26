# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O transporte aquaviário lido da fatura e do embarque salvos, até a árvore do CT-e e do MDF-e.

Como rodar
----------
    bench --site v16pg.localhost run-tests --app erpnext_brasil \\
        --module erpnext_brasil.tests_bench.test_modal_aquaviario
"""

import frappe

from erpnext_brasil.fiscal.codigos_de_erro import (
	DOCUMENTO_CTE_DADO_INVALIDO,
	DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE,
)
from erpnext_brasil.fiscal.cte import CteInvalido, assinar_cte
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.mdfe import assinar_mdfe
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.integracao.cte_documento import montar_cte_do_documento
from erpnext_brasil.integracao.mdfe_documento import montar_mdfe_do_documento
from erpnext_brasil.setup.campos_aquaviario import get_custom_fields
from erpnext_brasil.tests.test_assinador_local import _gerar_pfx
from erpnext_brasil.tests.test_dps_assinatura import conferir
from erpnext_brasil.tests_bench import test_cte_documento as cte
from erpnext_brasil.tests_bench import test_mdfe_documento as mdfe

MODULOS_COBERTOS = ("modal_aquaviario",)

BALSAS = [{"balsa": "Balsa Um", "codigo": "BL1"}, {"balsa": "Balsa Dois", "codigo": "BL2"}]
FATURA = {
	"br_modal_cte": "Aquaviário",
	"br_irin": "IRIN123",
	"br_embarcacao": "Aurora do Madeira",
	"br_direcao_navegacao": "Norte",
	"br_numero_viagem": "42",
	"br_tipo_navegacao": "Interior",
	"br_base_afrmm": 1500,
	"br_valor_afrmm": 120.5,
	"br_balsas": BALSAS,
}
EMBARQUE = {
	"br_modal_mdfe": "Aquaviário",
	"br_irin": "IRIN123",
	"br_embarcacao": "Aurora do Madeira",
	"br_numero_viagem": "42",
	"br_tipo_navegacao": "Interior",
	"br_tipo_embarcacao": "01",
	"br_codigo_embarcacao": "EMB1",
	"br_porto_embarque": "BRPVH",
	"br_porto_destino": "BRMAO",
	"br_mmsi": "710000001",
	"br_balsas": BALSAS,
}


def assinar(arvore: dict, assinar_documento) -> str:
	"""O XML assinado com um certificado de teste, como a emissão o monta."""
	return para_xml(assinar_documento(arvore, AssinadorLocal(_gerar_pfx(), "teste123")))


class _SemCaminhao:
	"""`br_rntrc` é do transporte rodoviário: o aquaviário não pode depender dele."""

	def sem_rntrc(self):
		antes = frappe.db.get_value("Company", cte.MATRIZ, "br_rntrc")
		self.addCleanup(frappe.db.commit)
		self.addCleanup(self._gravar_rntrc, antes)
		self._gravar_rntrc("")

	def _gravar_rntrc(self, valor):
		frappe.db.set_value("Company", cte.MATRIZ, "br_rntrc", valor, update_modified=False)
		frappe.clear_document_cache("Company", cte.MATRIZ)


class TestCteAquaviario(_SemCaminhao, cte.FrappeTestCase):
	_fatura = cte.TestCteDocumento._fatura
	_ultimo_numero = cte.TestCteDocumento._ultimo_numero

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cte.TestCteDocumento.setUpClass()

	def modal(self, **trocas) -> dict:
		"""O grupo do modal, com a fatura relida do banco."""
		nome = self._fatura(**{**FATURA, **trocas}).name
		arvore, _ = montar_cte_do_documento(frappe.get_doc("Sales Invoice", nome), "homologacao")
		info = arvore["CTe"]["infCte"]
		self.assertEqual(info["ide"]["modal"], "03")

		return info["infCTeNorm"]["infModal"]

	def recusa(self, trecho: str, codigo: int, **trocas):
		fatura = self._fatura(**{**FATURA, **trocas})
		antes = self._ultimo_numero()

		with self.assertRaisesRegex(CteInvalido, f"modal aquaviário.*{trecho}") as erro:
			montar_cte_do_documento(fatura, "homologacao")

		self.assertEqual(erro.exception.codigo, codigo)
		self.assertEqual(self._ultimo_numero(), antes, "a recusa consumiu número da série")

	def test_a_fatura_vira_o_grupo_aquaviario_sem_rntrc(self):
		self.sem_rntrc()
		modal = self.modal()

		self.assertNotIn("rodo", modal)
		self.assertEqual(
			modal["aquav"],
			{
				"vPrest": "1500.00",
				"vAFRMM": "120.50",
				"xNavio": "Aurora do Madeira",
				"balsa": [{"xBalsa": "Balsa Um"}, {"xBalsa": "Balsa Dois"}],
				"nViag": "42",
				"direc": "N",
				"irin": "IRIN123",
				"tpNav": "0",
			},
		)

	def test_a_fatura_salva_chega_assinada_com_o_modal(self):
		nome = self._fatura(**FATURA).name
		arvore, _ = montar_cte_do_documento(frappe.get_doc("Sales Invoice", nome), "homologacao")
		xml = assinar(arvore, assinar_cte)

		self.assertEqual(conferir(xml), [])
		self.assertIn("<xNavio>Aurora do Madeira</xNavio>", xml)

	def test_afrmm_zero_so_vai_a_nota_quando_declarado(self):
		sem_valor = {"br_base_afrmm": 0, "br_valor_afrmm": 0}
		self.recusa("AFRMM", DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE, **sem_valor)
		self.recusa("AFRMM", DOCUMENTO_CTE_DADO_INVALIDO, br_sem_afrmm=1)

		aquav = self.modal(**sem_valor, br_sem_afrmm=1)["aquav"]
		self.assertEqual((aquav["vPrest"], aquav["vAFRMM"]), ("0.00", "0.00"))

	def test_dado_ausente_e_nomeado_sem_gastar_numero(self):
		for campo, trecho in (
			("br_irin", "IRIN"),
			("br_embarcacao", "navio"),
			("br_direcao_navegacao", "direção"),
		):
			with self.subTest(campo):
				self.recusa(trecho, DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE, **{campo: ""})

	def test_o_que_sobrou_do_aquaviario_nao_entra_no_rodoviario(self):
		fatura = self._fatura(**{**FATURA, "br_modal_cte": "Rodoviário"})
		info = montar_cte_do_documento(fatura, "homologacao")[0]["CTe"]["infCte"]

		self.assertEqual(list(info["infCTeNorm"]["infModal"]), ["@versaoModal", "rodo"])


class TestMdfeAquaviario(_SemCaminhao, mdfe.FrappeTestCase):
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

	def modal(self, **campos) -> tuple[str, dict]:
		info = montar_mdfe_do_documento(self._shipment(**campos), "homologacao")[0]["MDFe"]["infMDFe"]

		return info["ide"]["modal"], info["infModal"]

	def test_o_embarque_vira_o_grupo_aquaviario_sem_caminhao(self):
		self.sem_rntrc()
		sem_veiculo = {"br_placa_mdfe": "", "br_condutor_cpf_mdfe": "", "br_rodado_mdfe": ""}
		codigo, modal = self.modal(**EMBARQUE, **sem_veiculo)

		self.assertEqual(codigo, "3")
		self.assertNotIn("rodo", modal)
		self.assertEqual(
			modal["aquav"],
			{
				"irin": "IRIN123",
				"tpEmb": "01",
				"cEmbar": "EMB1",
				"xEmbar": "Aurora do Madeira",
				"nViag": "42",
				"cPrtEmb": "BRPVH",
				"cPrtDest": "BRMAO",
				"tpNav": "0",
				"infEmbComb": [
					{"cEmbComb": "BL1", "xBalsa": "Balsa Um"},
					{"cEmbComb": "BL2", "xBalsa": "Balsa Dois"},
				],
				"MMSI": "710000001",
			},
		)

	def test_dado_ausente_e_nomeado_sem_gastar_numero(self):
		for campo, dado, trecho in (
			("br_numero_viagem", "numero_viagem", "número da viagem"),
			("br_porto_destino", "porto_destino", "porto de destino"),
			("br_tipo_embarcacao", "tipo_embarcacao", "tipo de embarcação"),
		):
			with self.subTest(campo):
				self._recusa(f"aquaviario.{dado}", trecho, self._shipment(**{**EMBARQUE, campo: ""}))

	def test_o_embarque_salvo_chega_assinado_com_o_modal(self):
		embarque = frappe.get_doc("Shipment", self._shipment(**EMBARQUE).name)
		xml = assinar(montar_mdfe_do_documento(embarque, "homologacao")[0], assinar_mdfe)

		self.assertEqual(conferir(xml), [])
		self.assertIn("<xEmbar>Aurora do Madeira</xEmbar>", xml)

	def test_modal_que_o_mdfe_nao_tem_e_recusado(self):
		embarque = self._shipment()
		embarque.br_modal_mdfe = "Dutoviário"

		self._recusa("modal", "o MDF-e não tem", embarque)

	def test_o_embarque_sem_modal_continua_rodoviario(self):
		embarque = self._shipment()
		frappe.db.set_value("Shipment", embarque.name, "br_modal_mdfe", None)
		embarque = frappe.get_doc("Shipment", embarque.name)
		info = montar_mdfe_do_documento(embarque, "homologacao")[0]["MDFe"]["infMDFe"]

		self.assertEqual((info["ide"]["modal"], list(info["infModal"])), ("1", ["@versaoModal", "rodo"]))


class TestCamposNoSite(cte.FrappeTestCase):
	def test_os_campos_existem_na_ordem_e_na_secao_certa(self):
		"""Fora da seção, o campo apareceria em todo transporte."""
		for doctype, campos in get_custom_fields().items():
			nomes = [campo["fieldname"] for campo in campos]
			na_tela = [campo.fieldname for campo in frappe.get_meta(doctype).fields]
			inicio = na_tela.index("br_secao_aquaviario")

			with self.subTest(doctype):
				self.assertEqual(na_tela[inicio : inicio + len(nomes)], nomes)
				self.assertFalse(frappe.db.has_column(doctype, "br_balsas"))

		tela = [campo.fieldname for campo in frappe.get_meta("Sales Invoice").fields]
		self.assertEqual(tela[tela.index("br_balsas") + 1], "br_secao_municipios")
