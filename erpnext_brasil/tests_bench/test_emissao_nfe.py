# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A emissão da NF-e contra um site real, com transporte falso: nada é enviado à SEFAZ.

A montagem, a numeração, o registro e a gravação da chave são de verdade; só o certificado, a assinatura e a rede
são trocados. Teste-âncora: `test_fatura_consolidada_do_caixa_nao_emite`, porque emitir sobre ela tributa duas vezes.
"""

from datetime import datetime
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao, ResultadoConsulta
from erpnext_brasil.integracao import efd_escrituracao
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.fila_fiscal import enfileirar_emissao, enfileirar_emissao_em_massa
from erpnext_brasil.integracao.partes_da_nota import endereco_vinculado
from erpnext_brasil.integracao.transporte_pagamento import pag_do_documento
from erpnext_brasil.setup.custom_fields import MODALIDADES_FRETE, ORIGENS_MERCADORIA
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ

MODULOS_COBERTOS = ("emissao_nfe", "fila_fiscal", "transporte_pagamento")

PROTOCOLO = "111260000000001"
SERIE = "1"
TRIBUTOS = {
	"br_cst_icms": "00",
	"br_aliquota_icms": 19.5,
	"br_cst_ibs_cbs": "000",
	"br_cclasstrib": "000001",
}
ORIGEM_IMPORTADA = next(o for o in ORIGENS_MERCADORIA.splitlines() if o.startswith("1"))
SEM_FRETE = next(rotulo for rotulo, codigo in MODALIDADES_FRETE.items() if str(codigo) == "9")


class TransporteFalso:
	autoriza = True
	enviados: list = []  # noqa: RUF012

	def __init__(self, *args, **kwargs):
		pass

	def transmitir(self, documento):
		type(self).enviados.append(documento)

		if not type(self).autoriza:
			return RespostaTransmissao(codigo="539", mensagem="Rejeição: duplicidade", bruto={"cStat": "539"})

		return RespostaTransmissao(
			codigo="100",
			mensagem="Autorizado o uso da NF-e",
			autorizacao=Autorizacao(
				protocolo=PROTOCOLO,
				recebido_em=datetime.now().astimezone(),
				chave_acesso=documento["NFe"]["infNFe"]["@Id"].removeprefix("NFe"),
			),
			bruto={"cStat": "100", "nProt": PROTOCOLO},
		)


def grupos_aninhados(no, caminho: str = "") -> list[str]:
	"""Elementos dentro de outro com o mesmo nome. O leiaute da NF-e não tem nenhum; um grupo embrulhado tem."""
	if isinstance(no, list):
		return [achado for filho in no for achado in grupos_aninhados(filho, caminho)]

	if not isinstance(no, dict):
		return []

	achados = []

	for nome, filho in no.items():
		aqui = f"{caminho}/{nome}"
		achados += [aqui] if caminho.endswith(f"/{nome}") else grupos_aninhados(filho, aqui)

	return achados


class TestEmissaoNfe(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestCteDocumento.setUpClass()
		frappe.db.set_value("Company", MATRIZ, "br_serie_nfe", SERIE, update_modified=False)
		fiscais = {"br_ncm": "22030000", "br_origem_mercadoria": ORIGEM_IMPORTADA}
		frappe.db.set_value("Item", ITEM, fiscais, update_modified=False)
		frappe.clear_document_cache("Item", ITEM)
		frappe.db.commit()

	def setUp(self):
		TransporteFalso.autoriza = True
		TransporteFalso.enviados = []
		emissao = "erpnext_brasil.integracao.emissao_nfe"

		for alvo, substituto in (
			("TransporteSefaz", TransporteFalso),
			("carregar_certificado_da_empresa", lambda company: (b"", "")),
			("AssinadorLocal", lambda pfx, senha: None),
			("assinar_nfe", lambda arvore, assinador: arvore),
		):
			trecho = mock.patch(f"{emissao}.{alvo}", substituto)
			trecho.start()
			self.addCleanup(trecho.stop)

		item = {"item_code": ITEM, "qty": 1, "rate": 100, "uom": "Unidade"}
		self.fatura = base.TestCteDocumento._fatura(
			self,
			br_natureza_operacao="Venda de mercadoria",
			br_natureza_transporte="",
			br_modalidade_frete=SEM_FRETE,
			br_indicador_ie="Não Contribuinte",
			items=[{**item, **TRIBUTOS}],
		).name

	def tearDown(self):
		# A rejeição faz `commit`; a limpeza também precisa ser explícita.
		frappe.db.rollback()
		frappe.db.delete("Transmissao Fiscal", {"documento": self.fatura})
		frappe.db.commit()

	def test_o_contato_do_cliente_nao_toma_o_lugar_do_endereco(self):
		"""Contato e endereço se ligam ao cliente pela mesma tabela, e o contato mais novo vinha primeiro."""
		esperado = endereco_vinculado("Customer", base.DESTINATARIO)["name"]
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "_Teste contato",
				"links": [{"link_doctype": "Customer", "link_name": base.DESTINATARIO}],
			}
		).insert(ignore_permissions=True)

		self.assertEqual(endereco_vinculado("Customer", base.DESTINATARIO)["name"], esperado)

	def _registros(self) -> list:
		return frappe.get_all(
			"Transmissao Fiscal",
			{"documento_tipo": "Sales Invoice", "documento": self.fatura},
			["situacao", "codigo_status", "chave_acesso", "protocolo"],
		)

	def _gravado(self, campo: str):
		return frappe.db.get_value("Sales Invoice", self.fatura, campo)

	def test_autorizada_grava_registro_e_chave_relidos_do_banco(self):
		resultado = emitir_nfe("Sales Invoice", self.fatura)
		chave, numero = self._gravado("br_chave_acesso"), self._gravado("br_numero_nfe")
		(registro,) = self._registros()

		(enviada,) = TransporteFalso.enviados
		self.assertEqual(grupos_aninhados(enviada), [])
		self.assertEqual(enviada["NFe"]["infNFe"]["ide"]["indFinal"], "1")
		self.assertEqual(enviada["NFe"]["infNFe"]["det"][0]["imposto"]["ICMS"]["ICMS00"]["orig"], "1")
		self.assertEqual((registro.situacao, registro.protocolo), ("Autorizado", PROTOCOLO))
		self.assertEqual({chave, registro.chave_acesso}, {resultado["chave_acesso"]})
		self.assertEqual((len(chave), chave[20:22], int(chave[25:34])), (44, "55", int(numero)))

	def test_forma_de_pagamento_desconhecida_ou_ausente_vai_descrita(self):
		"""Sem isto a emissão quebrava em toda venda sem forma cadastrada: `99` exige `xPag`."""
		for modo, esperado in (
			(None, {"tPag": "99", "xPag": "Forma não informada"}),
			("Permuta " + "x" * 70, {"tPag": "99", "xPag": "Permuta " + "x" * 52}),
			("Pix", {"tPag": "17"}),
		):
			with self.subTest(modo=modo):
				grupo = pag_do_documento(frappe._dict(grand_total=100, mode_of_payment=modo))

				self.assertEqual(grupo["pag"]["detPag"], [{**esperado, "vPag": "100.00"}])

	def test_rejeitada_deixa_registro_depois_do_rollback_e_nenhuma_chave(self):
		TransporteFalso.autoriza = False

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfe("Sales Invoice", self.fatura)

		frappe.db.rollback()
		self.assertIn("539", str(contexto.exception))
		self.assertEqual([(r.situacao, r.codigo_status) for r in self._registros()], [("Rejeitado", "539")])
		self.assertFalse(self._gravado("br_chave_acesso"))

	def test_a_efd_repete_a_origem_da_nota_mesmo_que_o_cadastro_mude(self):
		nacional = next(o for o in ORIGENS_MERCADORIA.splitlines() if o.startswith("0"))
		frappe.db.set_value("Item", ITEM, "br_origem_mercadoria", nacional, update_modified=False)
		frappe.clear_document_cache("Item", ITEM)
		self.addCleanup(frappe.clear_document_cache, "Item", ITEM)
		(analitico,) = efd_escrituracao._analiticos(frappe.get_doc("Sales Invoice", self.fatura))

		self.assertEqual(analitico.cst_icms, "100")

	def test_item_sem_origem_nao_emite_como_nacional(self):
		# A emissão confirma a transação ao travar a venda: o `rollback` do fim do teste não devolve o cadastro.
		origem = frappe.db.get_value("Item", ITEM, "br_origem_mercadoria")
		self.addCleanup(frappe.db.commit)
		self.addCleanup(
			frappe.db.set_value, "Item", ITEM, "br_origem_mercadoria", origem, update_modified=False
		)
		frappe.db.set_value("Item", ITEM, "br_origem_mercadoria", "", update_modified=False)
		frappe.db.set_value("Sales Invoice Item", {"parent": self.fatura}, "br_origem_mercadoria", "")
		frappe.clear_document_cache("Item", ITEM)
		self.addCleanup(frappe.clear_document_cache, "Item", ITEM)

		with self.assertRaisesRegex(ValueError, "origem da mercadoria"):
			emitir_nfe("Sales Invoice", self.fatura)

		self.assertEqual(TransporteFalso.enviados, [])

	def test_devolucao_nao_sai_como_venda(self):
		frappe.db.set_value("Sales Invoice", self.fatura, "is_return", 1)

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfe("Sales Invoice", self.fatura)

		self.assertIn("[1208]", str(contexto.exception))
		self.assertEqual((TransporteFalso.enviados, self._registros()), ([], []))
		self.assertFalse(self._gravado("br_numero_nfe"), "consumiu número")

	def test_frete_e_desconto_da_linha_chegam_ao_item_e_ao_total(self):
		"""Entravam na base do imposto e no total, mas não no item: a SEFAZ confere a soma e recusaria."""
		frappe.db.set_value(
			"Sales Invoice Item", {"parent": self.fatura}, {"br_frete": 10, "amount": 100, "net_amount": 90}
		)
		emitir_nfe("Sales Invoice", self.fatura)
		(enviada,) = TransporteFalso.enviados
		(item,) = enviada["NFe"]["infNFe"]["det"]
		total = enviada["NFe"]["infNFe"]["total"]["ICMSTot"]

		self.assertEqual(
			[item["prod"][tag] for tag in ("vProd", "vFrete", "vDesc")], ["100.00", "10.00", "10.00"]
		)
		self.assertEqual([total[tag] for tag in ("vProd", "vFrete", "vDesc")], ["100.00", "10.00", "10.00"])
		self.assertEqual(float(total["vNF"]), 100 + float(total["vIPI"]))
		# O bench cadastra "Unidade", com sete letras; o leiaute aceita seis.
		self.assertLessEqual(len(item["prod"]["uCom"]), 6)

	def _de_transporte(self):
		frappe.db.set_value("Sales Invoice", self.fatura, "br_natureza_transporte", "Prestação de transporte")

	def test_fatura_de_transporte_nao_emite_nem_entra_na_fila(self):
		"""Ela emite CT-e. Só o botão do formulário se calava: a lista e a API transmitiam a nota errada."""
		self._de_transporte()

		with mock.patch("frappe.enqueue") as enfileirar:
			for pedir in (emitir_nfe, enfileirar_emissao):
				with (
					self.subTest(pedir=pedir.__name__),
					self.assertRaisesRegex(frappe.ValidationError, "CT-e"),
				):
					pedir("Sales Invoice", self.fatura)

		enfileirar.assert_not_called()
		self.assertEqual((TransporteFalso.enviados, self._registros()), ([], []))
		self.assertFalse(self._gravado("br_numero_nfe"), "consumiu número")

	def test_o_lote_separa_a_fatura_de_transporte_e_enfileira_as_outras(self):
		copia = frappe.copy_doc(frappe.get_doc("Sales Invoice", self.fatura))
		outra = copia.insert(ignore_permissions=True).name
		self._de_transporte()

		with mock.patch("frappe.enqueue") as enfileirar:
			resultado = enfileirar_emissao_em_massa("Sales Invoice", [self.fatura, outra])

		self.assertEqual(resultado["de_transporte"], [self.fatura])
		self.assertEqual(resultado["enfileirados"], [outra])
		self.assertEqual([c.kwargs["name"] for c in enfileirar.call_args_list], [outra])

	def test_a_nota_sem_resposta_da_fatura_de_transporte_ainda_se_resolve(self):
		"""Transmitida antes desta recusa existir, ela pode ter sido autorizada: alguém precisa poder descobrir."""
		emitir_nfe("Sales Invoice", self.fatura)
		chave = self._gravado("br_chave_acesso")
		frappe.db.set_value("Transmissao Fiscal", {"documento": self.fatura}, "situacao", "Pendente")
		frappe.db.set_value("Sales Invoice", self.fatura, "br_chave_acesso", "")
		self._de_transporte()
		consta = ResultadoConsulta("100", "Autorizado o uso", "100", PROTOCOLO)

		with mock.patch("frappe.enqueue") as enfileirar:
			self.assertTrue(enfileirar_emissao("Sales Invoice", self.fatura)["enfileirado"])

		enfileirar.assert_called_once()

		with mock.patch.object(TransporteFalso, "consultar", lambda *_args: consta, create=True):
			emitir_nfe("Sales Invoice", self.fatura)

		self.assertEqual(self._gravado("br_chave_acesso"), chave)
		self.assertEqual(len(TransporteFalso.enviados), 1, "transmitiu outra nota")

	def test_fatura_consolidada_do_caixa_nao_emite(self):
		frappe.db.set_value("Sales Invoice", self.fatura, "is_consolidated", 1)

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfe("Sales Invoice", self.fatura)

		self.assertIn("[1204]", str(contexto.exception))
		self.assertEqual((TransporteFalso.enviados, self._registros()), ([], []))
		self.assertFalse(self._gravado("br_numero_nfe"), "consumiu número")
