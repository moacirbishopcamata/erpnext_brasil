# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NFC-e da venda do caixa num site real, com transporte falso: nada é enviado à SEFAZ.

Teste-âncora: `test_uma_venda_so_tem_um_documento_fiscal`. A SEFAZ aceitaria a NF-e e a NFC-e da mesma venda.
"""

from datetime import datetime, timedelta, timezone
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.contabil.efd_bloco_c import montar_c100
from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CONSOLIDADO_NAO_EMITE
from erpnext_brasil.fiscal.documento.nfe import NFeInvalida
from erpnext_brasil.integracao import efd_escrituracao
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.eventos_nfe import enviar_carta_correcao
from erpnext_brasil.integracao.nfce_documento import montar_nfce_do_documento
from erpnext_brasil.setup.custom_fields import TIPO_DO_REGIME_IBS_CBS
from erpnext_brasil.tests_bench import test_emissao_nfe as base
from erpnext_brasil.tests_bench._cadastros import garantir_ano_fiscal
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ

MODULOS_COBERTOS = ("emissao_nfce", "nfce_documento", "regime_ibs_cbs")

CONSUMIDOR = "Consumidor de Balcão BR"


class TestEmissaoNfce(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestEmissaoNfe.setUpClass()
		frappe.db.set_value("Company", MATRIZ, "br_serie_nfce", "2", update_modified=False)

		if not frappe.db.exists("Customer", CONSUMIDOR):
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": CONSUMIDOR, "customer_type": "Individual"}
			).insert(ignore_permissions=True)

		conta = {"company": MATRIZ, "is_group": 0, "account_type": "Cash"}
		cls.caixa = frappe.db.get_value("Account", conta, "name")
		modo = frappe.get_doc("Mode of Payment", "Cash")

		if MATRIZ not in [linha.company for linha in modo.accounts]:
			modo.append("accounts", {"company": MATRIZ, "default_account": cls.caixa})
			modo.save(ignore_permissions=True)

		frappe.db.commit()

	def setUp(self):
		base.TransporteFalso.autoriza = True
		base.TransporteFalso.enviados = []
		emissao = "erpnext_brasil.integracao.emissao_nfe"

		for alvo, substituto in (
			(f"{emissao}.TransporteSefaz", base.TransporteFalso),
			(f"{emissao}.carregar_certificado_da_empresa", lambda company: (b"", "")),
			(f"{emissao}.AssinadorLocal", lambda pfx, senha: None),
			(f"{emissao}.assinar_nfe", lambda arvore, assinador: arvore),
			("erpnext_brasil.integracao.emissao_nfce.csc_da_empresa", lambda company: ("000001", "SEGREDO")),
		):
			trecho = mock.patch(alvo, substituto)
			trecho.start()
			self.addCleanup(trecho.stop)

		self.vendas: list[str] = []

	def tearDown(self):
		# A recusa faz `commit`; a limpeza também precisa ser explícita.
		frappe.db.rollback()

		for venda in self.vendas:
			frappe.db.delete("Transmissao Fiscal", {"documento": venda})

		frappe.db.commit()

	def _venda(self, pago=100, tributos=base.TRIBUTOS, **extras) -> str:
		"""Uma venda de caixa já enviada. O caixa em si (perfil e abertura) é do ERPNext, não desta emissão."""
		item = {"item_code": ITEM, "qty": 1, "rate": 100, "uom": "Unidade", **tributos}
		venda = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": MATRIZ,
				"customer": CONSUMIDOR,
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"is_pos": 1,
				"account_for_change_amount": self.caixa,
				"items": [item],
				"payments": [{"mode_of_payment": "Cash", "account": self.caixa, "amount": pago}],
				**extras,
			}
		)
		venda.flags.ignore_permissions = True
		venda.insert().submit()
		self.vendas.append(venda.name)
		frappe.db.commit()

		return venda.name

	def test_venda_sem_tributacao_digitada_usa_a_do_item(self):
		"""É o que o caixa de verdade grava: a tela dele não pergunta CST, alíquota nem cClassTrib."""
		padrao = {f"{campo}_venda": valor for campo, valor in base.TRIBUTOS.items()}
		frappe.db.set_value("Item", ITEM, padrao, update_modified=False)
		self.addCleanup(frappe.db.commit)
		vazio = {campo: type(valor)() for campo, valor in padrao.items()}
		self.addCleanup(frappe.db.set_value, "Item", ITEM, vazio, update_modified=False)

		emitir_nfce(self._venda(tributos={}))
		(item,) = base.TransporteFalso.enviados[0]["NFe"]["infNFe"]["det"]

		self.assertEqual(item["imposto"]["ICMS"]["ICMS00"]["vICMS"], "19.50")
		self.assertEqual(item["imposto"]["IBSCBS"]["cClassTrib"], "000001")

	def _regime(self, regime: str, **campos) -> None:
		self._cadastro("Company", MATRIZ, br_regime_tributario=regime, **campos)

	def _cadastro(self, doctype: str, nome: str, **campos) -> None:
		"""Muda o cadastro e devolve o que havia ao fim do teste."""
		anterior = frappe.db.get_value(doctype, nome, list(campos), as_dict=True)
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.clear_document_cache, doctype, nome)
		self.addCleanup(frappe.db.set_value, doctype, nome, dict(anterior))
		frappe.db.set_value(doctype, nome, campos)
		frappe.clear_document_cache(doctype, nome)

	def _nota_de_marco_de_2027(self) -> tuple:
		"""A venda relida do banco e a nota montada, sem transmitir."""
		garantir_ano_fiscal("2027")
		tributos = {"br_csosn": "102", "br_cst_ibs_cbs": "000", "br_cclasstrib": "000001"}
		data = {"set_posting_time": 1, "posting_date": "2027-03-10", "due_date": "2027-03-10"}
		venda = frappe.get_doc("Sales Invoice", self._venda(tributos=tributos, **data))
		venda.br_numero_nfce = "1"
		agora = datetime(2027, 3, 10, 12, tzinfo=timezone(timedelta(hours=-3)))

		return venda, montar_nfce_do_documento(venda, "2", "homologacao", agora)["NFe"]["infNFe"]

	def test_optante_em_2027_informa_ibs_e_cbs_do_das_com_as_aliquotas_do_cadastro(self):
		self._cadastro("Item", ITEM, br_atividade_sn="01 - Revenda ou venda de produção própria (Anexo I)")
		self._regime("Simples Nacional", br_aliquota_ibs_sn=0.0068, br_aliquota_cbs_sn=0.6132)
		venda, inf = self._nota_de_marco_de_2027()
		(det,) = inf["det"]
		(linha,) = venda.items

		self.assertEqual(det["prod"]["cAtivSN"], "01")
		no_das = det["imposto"]["IBSCBS"]["gTribSN"]
		self.assertEqual(no_das["gIBSSN"], {"pIBSSN": "0.0068", "vIBSSN": "0.01"})
		self.assertEqual(no_das["gCBSSN"], {"pCBSSN": "0.6132", "vCBSSN": "0.61"})
		self.assertNotIn("gIBSCBS", det["imposto"]["IBSCBS"])
		self.assertEqual(inf["total"]["IBSCBSTot"]["gTribSN"], {"vIBSSN": "0.01", "vCBSSN": "0.61"})
		self.assertNotIn("tpRegimeIBSCBS", inf["emit"])
		self.assertAlmostEqual(linha.br_aliquota_ibs_sn, 0.0068, 6)
		self.assertAlmostEqual(linha.br_valor_cbs_sn, 0.61, 2)
		self.assertEqual((linha.br_valor_cbs, venda.grand_total), (0, 100))

	def test_optante_no_regime_regular_destaca_ibs_e_cbs(self):
		self._cadastro("Item", ITEM, br_atividade_sn="01 - Revenda ou venda de produção própria (Anexo I)")
		regular = next(iter(TIPO_DO_REGIME_IBS_CBS))
		self._regime("Simples Nacional", br_regime_ibs_cbs=regular)
		_venda, inf = self._nota_de_marco_de_2027()
		grupo = inf["det"][0]["imposto"]["IBSCBS"]

		self.assertEqual((inf["emit"]["CRT"], inf["emit"]["tpRegimeIBSCBS"]), ("1", "1"))
		self.assertEqual(grupo["gIBSCBS"]["gCBS"]["pCBS"], "10.4000")
		self.assertNotIn("gTribSN", grupo)

	def test_optante_sem_as_aliquotas_do_mes_salva_a_venda_e_nao_monta_a_nota(self):
		self._cadastro("Item", ITEM, br_atividade_sn="01 - Revenda ou venda de produção própria (Anexo I)")
		self._regime("Simples Nacional", br_aliquota_ibs_sn=0, br_aliquota_cbs_sn=0)

		with self.assertRaisesRegex(ValueError, "alíquotas efetivas"):
			self._nota_de_marco_de_2027()

	def test_simples_e_mei_emitem_com_csosn_e_sem_tributo_destacado(self):
		for regime, crt in (("Simples Nacional", "1"), ("Simples Nacional - MEI", "4")):
			with self.subTest(regime=regime):
				base.TransporteFalso.enviados = []
				self._regime(regime)
				venda = self._venda(tributos={"br_csosn": "102"})
				emitir_nfce(venda)
				inf = base.TransporteFalso.enviados[0]["NFe"]["infNFe"]
				imposto, total = inf["det"][0]["imposto"], inf["total"]["ICMSTot"]

				self.assertEqual(inf["emit"]["CRT"], crt)
				self.assertEqual(imposto["ICMS"], {"ICMSSN102": {"orig": "1", "CSOSN": "102"}})
				self.assertEqual(imposto["PIS"]["PISOutr"]["CST"], "99")
				self.assertNotIn("IBSCBS", imposto)
				self.assertNotIn("IBSCBSTot", inf["total"])
				self.assertEqual({total[t] for t in ("vBC", "vICMS", "vPIS", "vCOFINS")}, {"0.00"})

	def test_simples_com_cst_e_recusado_antes_da_sefaz(self):
		self._regime("Simples Nacional")

		with self.assertRaisesRegex(ValueError, "CSOSN"):
			emitir_nfce(self._venda())

		self.assertEqual(base.TransporteFalso.enviados, [])

	def _gravado(self, venda: str, campo: str):
		return frappe.db.get_value("Sales Invoice", venda, campo)

	def test_venda_com_troco_emite_modelo_65_com_qrcode_e_serie_propria(self):
		venda = self._venda(pago=120)
		resultado = emitir_nfce(venda)
		chave = self._gravado(venda, "br_chave_acesso")
		(enviada,) = base.TransporteFalso.enviados
		inf = enviada["NFe"]["infNFe"]

		self.assertEqual((resultado["chave_acesso"], chave[20:22], chave[22:25]), (chave, "65", "002"))
		self.assertEqual(int(chave[25:34]), int(self._gravado(venda, "br_numero_nfce")))
		self.assertFalse(self._gravado(venda, "br_numero_nfe"), "consumiu número da série da NF-e")
		self.assertEqual(base.grupos_aninhados(enviada), [])
		self.assertNotIn("dest", inf)
		self.assertEqual(inf["pag"], {"detPag": [{"tPag": "01", "vPag": "120.00"}], "vTroco": "20.00"})

		qrcode = str(enviada["NFe"]["infNFeSupl"]["qrCode"])
		self.assertIn(f"{chave}|2|{inf['ide']['tpAmb']}|1|", qrcode)
		self.assertNotIn("SEGREDO", qrcode)

	def test_uma_venda_so_tem_um_documento_fiscal(self):
		venda = self._venda()
		emitir_nfce(venda)

		for emitir in (lambda: emitir_nfce(venda), lambda: emitir_nfe("Sales Invoice", venda)):
			with self.assertRaises(frappe.ValidationError):
				emitir()

		self.assertEqual(len(base.TransporteFalso.enviados), 1)

	def test_recusada_deixa_registro_e_repete_o_mesmo_numero(self):
		venda = self._venda()
		base.TransporteFalso.autoriza = False

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfce(venda)

		frappe.db.rollback()
		numero = self._gravado(venda, "br_numero_nfce")
		self.assertIn("NFC-e: a SEFAZ recusou (539)", str(contexto.exception))
		self.assertTrue(numero)
		self.assertFalse(self._gravado(venda, "br_chave_acesso"))
		self.assertEqual(
			frappe.get_all("Transmissao Fiscal", {"documento": venda}, pluck="situacao"), ["Rejeitado"]
		)

		base.TransporteFalso.autoriza = True
		emitir_nfce(venda)
		self.assertEqual(self._gravado(venda, "br_numero_nfce"), numero)

	def test_o_que_nao_pode_sair_em_nfce_e_recusado_antes_da_sefaz(self):
		com_frete = next(r for r, c in base.MODALIDADES_FRETE.items() if str(c) == "0")
		contribuinte = self._venda(br_indicador_ie="Contribuinte ICMS", customer=base.base.DESTINATARIO)

		for venda in (self._venda(br_modalidade_frete=com_frete), contribuinte):
			with self.subTest(venda=venda), self.assertRaises(NFeInvalida):
				emitir_nfce(venda)

			frappe.db.rollback()

		publica = self._venda()
		frappe.db.set_value("Sales Invoice", publica, "br_ente_publico", 1)

		with self.assertRaises(frappe.ValidationError):
			emitir_nfce(publica)

		de_transporte = self._venda(br_natureza_transporte="Prestação de transporte")

		with self.assertRaisesRegex(frappe.ValidationError, "CT-e"):
			emitir_nfce(de_transporte)

		self.assertFalse(frappe.db.get_value("Sales Invoice", de_transporte, "br_numero_nfce"))

		consolidada = self._venda()
		frappe.db.set_value("Sales Invoice", consolidada, "is_consolidated", 1)

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfce(consolidada)

		self.assertIn(str(DOCUMENTO_CONSOLIDADO_NAO_EMITE), str(contexto.exception))
		self.assertEqual(base.TransporteFalso.enviados, [])

	def test_a_efd_escritura_como_modelo_65_sem_participante_nem_tributos_federais(self):
		venda = self._venda()
		chave = emitir_nfce(venda)["chave_acesso"]
		doc = frappe.get_doc("Sales Invoice", venda)
		# Série "9" de propósito: é a da NF-e, e a da NFC-e tem de vir da chave.
		c100 = montar_c100(efd_escrituracao._documento_fiscal(doc, "Sales Invoice", "9"))

		self.assertEqual((c100["COD_MOD"], c100["COD_PART"], int(c100["SER"])), ("65", "", 2))
		self.assertEqual(c100["CHV_NFE"], chave)
		self.assertFalse(c100["VL_PIS"] or c100["VL_COFINS"] or c100["VL_IPI"])

	def test_nfce_nao_admite_carta_de_correcao(self):
		venda = self._venda()
		emitir_nfce(venda)

		with self.assertRaises(frappe.ValidationError):
			enviar_carta_correcao("Sales Invoice", venda, "Correção do endereço de entrega")
