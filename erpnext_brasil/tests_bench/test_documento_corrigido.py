# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O documento corrigido e a nota do original, em site real: NF-e, NFC-e, CT-e e MDF-e, com a SEFAZ simulada.

Teste-âncora: `test_a_corrigida_so_emite_depois_de_cancelada_a_nota_da_original`, rodado nos quatro documentos de saída.
O "Corrigir" copia o número e a chave da nota antiga: a corrigida não emitia, ou emitia com um número já usado.
"""

from datetime import datetime
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao, ResultadoConsulta
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	SITUACAO_CANCELADO,
	SITUACAO_PENDENTE,
	TIPO_CANCELAMENTO,
	TIPO_ENCERRAMENTO,
)
from erpnext_brasil.integracao.emissao_cte import emitir_cte
from erpnext_brasil.integracao.emissao_mdfe import emitir_mdfe
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.registro_de_transmissao import registrar_evento
from erpnext_brasil.tests_bench import test_contingencia_nfce as contingencia
from erpnext_brasil.tests_bench import test_devolucao_de_compra as compra
from erpnext_brasil.tests_bench import test_emissao_cte as cte
from erpnext_brasil.tests_bench import test_emissao_mdfe as mdfe
from erpnext_brasil.tests_bench import test_emissao_nfe as nfe
from erpnext_brasil.tests_bench import test_pos_invoice as pos
from erpnext_brasil.tests_bench._cadastros import corrigir_documento
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ

MODULOS_COBERTOS = ("documento_corrigido",)

CHAVE_DE_FORA = compra.CHAVE_DO_FORNECEDOR
SEM_CANCELAR = "cuja .* não foi cancelada"


def sem_os_testes_da_mae(classe) -> dict:
	return {nome: None for nome in dir(classe) if nome.startswith("test_")}


class Corrigida:
	"""As mesmas provas para cada documento. Cada classe diz como criar, emitir e contar os envios."""

	doctype = "Sales Invoice"
	numero = "br_numero_nfe"

	def corrigir(self, nome):
		doc = corrigir_documento(self.doctype, nome)
		self.addCleanup(self._apagar_registros, doc.name)

		return doc.name

	def _apagar_registros(self, nome):
		frappe.db.rollback()
		frappe.db.delete("Transmissao Fiscal", {"documento": nome})
		frappe.db.commit()

	def gravados(self, nome):
		"""Chave e número, relidos do banco."""
		return frappe.db.get_value(self.doctype, nome, ["br_chave_acesso", self.numero])

	def registrar(self, nome, tipo, situacao, ambiente="homologacao"):
		"""O que o evento aceito pela SEFAZ deixa gravado."""
		doc = frappe.get_doc(self.doctype, nome)
		prova = Autorizacao("111260000000777", datetime.now().astimezone(), doc.br_chave_acesso)
		resposta = RespostaTransmissao("135", "Evento registrado", prova)
		registrar_evento(doc, tipo, resposta, ambiente, doc.br_chave_acesso, situacao, MATRIZ)
		frappe.db.commit()

	def recusar(self, nome, motivo):
		antes = self.enviadas()

		with self.assertRaisesRegex(frappe.ValidationError, motivo):
			self.emitir(nome)

		frappe.db.rollback()
		self.assertEqual(self.enviadas(), antes, "a recusa chegou à SEFAZ")

	def test_a_corrigida_so_emite_depois_de_cancelada_a_nota_da_original(self):
		original = self.documento()
		self.emitir(original)
		da_original = self.gravados(original)
		corrigida = self.corrigir(original)

		self.assertTrue(all(da_original))
		self.assertFalse(any(self.gravados(corrigida)), "herdou a nota da original")
		self.assertEqual(self.gravados(original), da_original, "a original perdeu a nota")
		self.recusar(corrigida, SEM_CANCELAR)
		self.assertFalse(any(self.gravados(corrigida)), "a recusa consumiu número")

		self.registrar(original, TIPO_CANCELAMENTO, SITUACAO_CANCELADO)
		self.emitir(corrigida)
		chave, numero = self.gravados(corrigida)
		self.assertNotEqual(chave, da_original[0])
		self.assertNotEqual(int(numero), int(da_original[1]), "reaproveitou o número da nota cancelada")


class TestNfeCorrigida(Corrigida, nfe.TestEmissaoNfe):
	locals().update(sem_os_testes_da_mae(nfe.TestEmissaoNfe))

	def documento(self):
		doc = frappe.get_doc("Sales Invoice", self.fatura)
		doc.flags.ignore_permissions = True
		doc.submit()
		frappe.db.commit()

		return doc.name

	def emitir(self, nome):
		return emitir_nfe("Sales Invoice", nome)

	def enviadas(self):
		return len(nfe.TransporteFalso.enviados)

	def test_original_sem_resposta_da_sefaz_impede_a_corrigida(self):
		original = self.documento()
		self.emitir(original)
		frappe.db.set_value("Transmissao Fiscal", {"documento": original}, "situacao", SITUACAO_PENDENTE)
		frappe.db.set_value("Sales Invoice", original, "br_chave_acesso", "")
		corrigida = self.corrigir(original)

		self.recusar(corrigida, "(?s)sem resposta.*" + original)

	def test_a_nota_recusada_libera_a_corrigida_e_a_original_nao_emite_mais(self):
		original = self.documento()
		nfe.TransporteFalso.autoriza = False
		self.assertRaises(frappe.ValidationError, self.emitir, original)
		corrigida = self.corrigir(original)
		nfe.TransporteFalso.autoriza = True

		self.recusar(original, "está cancelado")
		self.emitir(corrigida)
		self.assertNotEqual(self.gravados(corrigida)[1], self.gravados(original)[1])

	def test_a_cadeia_inteira_de_correcoes_conta(self):
		original = self.documento()
		self.emitir(original)
		segunda = self.corrigir(self.corrigir(original))

		self.recusar(segunda, SEM_CANCELAR)

	def test_a_chave_de_nota_emitida_fora_daqui_continua(self):
		original = self.documento()
		frappe.db.set_value("Sales Invoice", original, "br_chave_acesso", CHAVE_DE_FORA)
		corrigida = self.corrigir(original)

		self.assertEqual(self.gravados(corrigida)[0], CHAVE_DE_FORA)
		self.recusar(corrigida, "já tem documento fiscal emitido")

	def test_a_nota_de_outro_ambiente_nao_impede(self):
		original = self.documento()
		self.emitir(original)
		frappe.db.set_value("Transmissao Fiscal", {"documento": original}, "ambiente", "Produção")

		self.emitir(self.corrigir(original))
		self.assertEqual(self.enviadas(), 2)


class TestCteCorrigido(Corrigida, cte.TestEmissaoCte):
	numero = "br_numero_cte"
	locals().update(sem_os_testes_da_mae(cte.TestEmissaoCte))

	def documento(self):
		cte.TransporteFalso.resposta = "autorizado"
		doc = self._fatura()
		doc.flags.ignore_permissions = True
		doc.submit()
		frappe.db.commit()

		return doc.name

	def emitir(self, nome):
		return emitir_cte("Sales Invoice", nome)

	def enviadas(self):
		return cte.TransporteFalso.chamadas

	def test_o_protocolo_tambem_nao_e_herdado(self):
		original = self.documento()
		self.emitir(original)
		protocolos = [
			frappe.db.get_value("Sales Invoice", nome, "br_protocolo_autorizacao")
			for nome in (original, self.corrigir(original))
		]

		self.assertTrue(protocolos[0])
		self.assertFalse(protocolos[1])


class TestMdfeCorrigido(Corrigida, mdfe.TestEmissaoMdfe):
	doctype = "Shipment"
	numero = "br_numero_mdfe"
	locals().update(sem_os_testes_da_mae(mdfe.TestEmissaoMdfe))

	def documento(self):
		mdfe.TransporteFalso.resposta = "autorizado"
		doc = self._shipment(
			value_of_goods=250,
			description_of_content="Bebidas",
			pickup_date=frappe.utils.today(),
			shipment_parcel=[{"length": 1, "width": 1, "height": 1, "weight": 1200.5, "count": 1}],
		)
		doc.flags.ignore_permissions = True
		doc.flags.ignore_mandatory = True
		doc.submit()
		frappe.db.commit()

		return doc.name

	def corrigir(self, nome):
		corrigido = super().corrigir(nome)
		self._criados.append(("Shipment", corrigido))

		return corrigido

	def emitir(self, nome):
		return emitir_mdfe("Shipment", nome)

	def enviadas(self):
		return mdfe.TransporteFalso.chamadas

	def test_a_nota_de_entrega_corrigida_nao_herda_o_numero(self):
		original = self._nota(None)
		frappe.db.set_value("Delivery Note", original, "br_numero_nfe", "77")
		doc = corrigir_documento("Delivery Note", original)
		self._criados.append(("Delivery Note", doc.name))

		self.assertFalse(frappe.db.get_value("Delivery Note", doc.name, "br_numero_nfe"))

	def test_a_viagem_encerrada_nao_impede_o_manifesto_seguinte(self):
		original = self.documento()
		self.emitir(original)
		self.registrar(original, TIPO_ENCERRAMENTO, SITUACAO_AUTORIZADO)
		corrigido = self.corrigir(original)
		self.emitir(corrigido)

		self.assertNotEqual(self.gravados(corrigido)[0], self.gravados(original)[0])


class TestVendaDoCaixaCorrigida(Corrigida, pos.TestPosInvoice):
	doctype = "POS Invoice"
	numero = "br_numero_nfce"
	locals().update(sem_os_testes_da_mae(pos.TestPosInvoice))

	def documento(self):
		return self._enviada()

	def emitir(self, nome):
		return emitir_nfce(nome, "POS Invoice")

	def enviadas(self):
		return len(nfe.TransporteFalso.enviados)

	def recusar(self, nome, motivo):
		# Aqui nada é confirmado no banco: o `rollback` da prova comum apagaria a venda.
		with mock.patch.object(frappe.db, "rollback"):
			super().recusar(nome, motivo)


class TestContingenciaCorrigida(Corrigida, contingencia.TestContingenciaNfce):
	numero = "br_numero_nfce"
	locals().update(sem_os_testes_da_mae(contingencia.TestContingenciaNfce))

	def corrigir(self, nome):
		self.vendas.append(super().corrigir(nome))

		return self.vendas[-1]

	def documento(self):
		return self._venda()

	def emitir(self, nome):
		return emitir_nfce(nome)

	def enviadas(self):
		return len(nfe.TransporteFalso.enviados)

	def test_o_cupom_em_contingencia_impede_a_corrigida_ate_ser_autorizado_e_cancelado(self):
		original, _ = self._em_contingencia()
		corrigida = self.corrigir(original)
		self.assertFalse(any(self.gravados(corrigida)), "herdou a nota da contingência")
		self.recusar(corrigida, original + ".*contingência")

		self._rodar(transmitir=contingencia._autorizada(), consultar=contingencia.NAO_CONSTA)
		self.recusar(corrigida, SEM_CANCELAR)

		self.registrar(original, TIPO_CANCELAMENTO, SITUACAO_CANCELADO)
		self.emitir(corrigida)
		self.assertTrue(all(self.gravados(corrigida)))

	def test_a_venda_cancelada_ainda_descobre_o_desfecho_da_nota_sem_resposta(self):
		"""Sem isto a corrigida ficaria presa: ela espera um desfecho que ninguém conseguiria obter."""
		frappe.db.set_value("Company", MATRIZ, "br_contingencia_nfce", 0)
		frappe.clear_document_cache("Company", MATRIZ)
		original = self.documento()
		self.assertRaises(frappe.ValidationError, self._emitir_com, contingencia.FORA_DO_AR, original)
		corrigida = self.corrigir(original)
		self.recusar(corrigida, "(?s)sem resposta.*" + original)

		consta = ResultadoConsulta("100", "Autorizado o uso", "100", nfe.PROTOCOLO)

		with mock.patch.object(nfe.TransporteFalso, "consultar", lambda *_args: consta, create=True):
			self.emitir(original)

		self.assertTrue(self.gravados(original)[0])
		self.recusar(corrigida, SEM_CANCELAR)


class TestCompraCorrigida(compra.TestDevolucaoDeCompra):
	locals().update(sem_os_testes_da_mae(compra.TestDevolucaoDeCompra))

	def corrigir(self, nome):
		doc = corrigir_documento("Purchase Invoice", nome)
		self.addCleanup(self._apagar, doc.name)

		return frappe.db.get_value("Purchase Invoice", doc.name, ["br_chave_acesso", "br_numero_nfe"])

	def test_a_compra_corrigida_guarda_a_nota_do_fornecedor(self):
		self.assertEqual(self.corrigir(self.original), (CHAVE_DE_FORA, "4321"))

	def test_a_devolucao_corrigida_nao_herda_a_nota_que_emitimos(self):
		doc = self._devolucao()
		doc.submit()
		emitir_nfe("Purchase Invoice", doc.name)

		self.assertFalse(any(self.corrigir(doc.name)))
