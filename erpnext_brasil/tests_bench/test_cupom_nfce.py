# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O cupom da NFC-e impresso pelo Frappe num site real, com transporte falso: nada é enviado à SEFAZ.

Teste-âncora: `test_o_cupom_da_contingencia_e_o_da_nota_que_a_fila_transmite`. O consumidor consulta pela chave do
papel: se a fila autorizasse outra, a compra dele não existiria para o Fisco.
"""

from datetime import datetime, timedelta, timezone

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.chave_acesso import formatar
from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_xml
from erpnext_brasil.integracao.configuracao_fiscal import no_fuso_do_site
from erpnext_brasil.integracao.cupom_nfce import cupom_da_venda
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.tests_bench import test_contingencia_nfce as contingencia
from erpnext_brasil.tests_bench import test_emissao_nfce as caixa
from erpnext_brasil.tests_bench import test_emissao_nfe as base
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ

MODULOS_COBERTOS = ("cupom_nfce",)

MODELO = "Cupom NFC-e"
EXPRESSAO = "EMITIDA EM CONTINGÊNCIA"
PENDENTE = "Pendente de autorização"
CONSULTA = "Consulte pela Chave de Acesso em"
NAO_FISCAL = "NÃO É DOCUMENTO FISCAL"
# Fuso diferente do site, como o de uma SEFAZ de outra região: o cupom tem de imprimir a hora local.
AUTORIZADA_EM = datetime(2026, 12, 22, 3, 4, 5, tzinfo=timezone(timedelta(hours=1)))


class TestCupomNfce(FrappeTestCase):
	_trocar = contingencia.TestContingenciaNfce._trocar
	_venda = contingencia.TestContingenciaNfce._venda
	_emitir_com = contingencia.TestContingenciaNfce._emitir_com
	_em_contingencia = contingencia.TestContingenciaNfce._em_contingencia
	_pendencia = contingencia.TestContingenciaNfce._pendencia
	_sefaz = contingencia.TestContingenciaNfce._sefaz
	_rodar = contingencia.TestContingenciaNfce._rodar

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		contingencia.TestContingenciaNfce.setUpClass()
		cls.caixa = contingencia.TestContingenciaNfce.caixa

	def setUp(self):
		contingencia.TestContingenciaNfce.setUp(self)

	def tearDown(self):
		contingencia.TestContingenciaNfce.tearDown(self)

	def _imprimir(self, venda: str) -> str:
		return frappe.get_print("Sales Invoice", venda, MODELO)

	def _autorizada(self, protocolo: str = "111260000000009") -> RespostaTransmissao:
		return RespostaTransmissao("100", "Autorizado", Autorizacao(protocolo, AUTORIZADA_EM))

	def test_nota_autorizada_sai_com_chave_qrcode_consulta_e_protocolo(self):
		venda, resultado = self._emitir_com(self._autorizada())
		papel = self._imprimir(venda)
		cupom = cupom_da_venda(frappe.get_doc("Sales Invoice", venda)).cupom

		for trecho in (
			formatar(resultado["chave_acesso"]),
			CONSULTA,
			cupom.url_consulta,
			"Documento Auxiliar da Nota Fiscal de Consumidor Eletrônica",
			"CONSUMIDOR NÃO IDENTIFICADO",
			"111260000000009",
			no_fuso_do_site(AUTORIZADA_EM).strftime("%d/%m/%Y %H:%M:%S"),
			"Dinheiro",
			"100,00",
		):
			with self.subTest(trecho=trecho):
				self.assertIn(trecho, papel)

		self.assertEqual(papel.count("<svg"), 1)
		self.assertNotIn(EXPRESSAO, papel)

	def test_o_cupom_da_contingencia_e_o_da_nota_que_a_fila_transmite(self):
		venda, resultado = self._em_contingencia()
		chave = formatar(resultado["chave_acesso"])
		guardada = para_xml(de_json(self._pendencia(venda).nota))
		cupom = cupom_da_venda(frappe.get_doc("Sales Invoice", venda)).cupom
		antes = self._imprimir(venda)

		# Duas vias, com a expressão em dois lugares de cada uma.
		self.assertEqual((antes.count(chave), antes.count("<svg")), (2, 2))
		self.assertEqual((antes.count(EXPRESSAO), antes.count(PENDENTE)), (4, 4))
		self.assertIn("Via do Estabelecimento", antes)
		self.assertNotIn("Protocolo de autorização", antes)

		sefaz = self._rodar(transmitir=self._autorizada(), consultar=contingencia.NAO_CONSTA)
		depois = self._imprimir(venda)

		self.assertEqual(sefaz.chamadas[0], ("transmitir", guardada))
		self.assertIn(cupom.qrcode, guardada)
		self.assertEqual((depois.count(chave), depois.count(PENDENTE)), (1, 0))
		self.assertEqual(depois.count(EXPRESSAO), 2)
		self.assertIn("111260000000009", depois)
		self.assertIn(no_fuso_do_site(AUTORIZADA_EM).strftime("%d/%m/%Y %H:%M:%S"), depois)

	def _sem_cupom(self, venda: str) -> None:
		papel = self._imprimir(venda)

		self.assertIn(NAO_FISCAL, papel)
		self.assertNotIn(CONSULTA, papel)
		self.assertNotIn("<svg", papel)

	def test_venda_sem_nota_imprime_aviso_e_nao_cupom(self):
		"""O caixa pode imprimir ao enviar a venda, antes da emissão."""
		self._sem_cupom(self._venda())

	def test_nota_recusada_na_primeira_vez_nao_tem_cupom(self):
		venda = self._venda()

		with self.assertRaises(frappe.ValidationError):
			self._emitir_com(RespostaTransmissao("539", "Rejeição: duplicidade"), venda)

		self._sem_cupom(venda)

	def test_contingencia_recusada_nao_tem_segunda_via(self):
		venda, _ = self._em_contingencia()
		recusa = RespostaTransmissao("225", "Falha de schema")
		self._rodar(transmitir=recusa, consultar=contingencia.NAO_CONSTA)

		self._sem_cupom(venda)

	def test_nota_cancelada_nao_tem_segunda_via(self):
		venda = self._venda()
		chave = emitir_nfce(venda)["chave_acesso"]
		frappe.get_doc(
			{
				"doctype": "Transmissao Fiscal",
				"documento_tipo": "Sales Invoice",
				"documento": venda,
				"chave_acesso": chave,
				"tipo": "Cancelamento",
				"ambiente": "Homologação",
				"company": MATRIZ,
				"situacao": "Cancelado",
			}
		).insert(ignore_permissions=True)

		self._sem_cupom(venda)

	def test_venda_com_nfe_nao_imprime_cupom_de_nfce(self):
		venda = caixa.TestEmissaoNfce._venda(
			self,
			customer=base.base.DESTINATARIO,
			br_indicador_ie="Não Contribuinte",
			br_natureza_operacao="Venda de mercadoria",
			br_modalidade_frete=base.SEM_FRETE,
		)
		emitir_nfe("Sales Invoice", venda)

		self._sem_cupom(venda)

	def test_o_texto_da_nota_nao_vira_html(self):
		venda = self._venda()
		registro = emitir_nfce(venda)["registro"]
		xml = frappe.db.get_value("Transmissao Fiscal", registro, "xml_enviado")
		adulterado = xml.replace("<xProd>", "<xProd>&lt;script&gt;alert(1)&lt;/script&gt;")
		self.assertNotEqual(adulterado, xml)
		frappe.db.set_value("Transmissao Fiscal", registro, "xml_enviado", adulterado)

		papel = self._imprimir(venda)

		self.assertNotIn("<script>alert(1)", papel)
		self.assertIn("&lt;script&gt;alert(1)", papel)
