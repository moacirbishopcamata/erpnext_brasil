# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O estado da NFS-e em site real: gravado em todo desfecho, relido por outra conexão, e sem reenvio da autorizada.

A Sefin é um roteiro (`Sefin`), e nenhum byte sai. A outra conexão só enxerga o que foi confirmado no banco: é ela que
mostraria um desfecho perdido no `rollback`.

Teste-âncora: `test_o_segundo_pedido_nao_transmite`.
"""

from contextlib import contextmanager
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.porta_nfse import DesfechoIncerto, RespostaDps
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.integracao.tentativa_fiscal import travar_documento
from erpnext_brasil.integracao.transmissao_nfse import emitir_dps_uma_vez
from erpnext_brasil.registros_fiscais.doctype.transmissao_nfse.transmissao_nfse import TransmissaoNfse
from erpnext_brasil.tests.test_desfecho_nfse import DE_OUTRA_VENDA, FALHAS, JA_USADA, NOTA, REJEICAO, Sefin
from erpnext_brasil.tests.test_sefin_nacional import ASSINADA, CHAVE, ID_DPS
from erpnext_brasil.tests_bench.test_cte_documento import TestCteDocumento
from erpnext_brasil.tests_bench.test_registro_de_transmissao import (
	conexao_consegue_travar,
	outra_conexao,
	outra_requisicao_consegue_travar,
)

MODULOS_COBERTOS = ("transmissao_nfse",)

AUTORIZA = RespostaDps(nota=NOTA)
QUEDA = DesfechoIncerto("A conexão com a Sefin caiu depois do envio")
CAMPOS = [
	"name",
	"situacao",
	"codigo",
	"mensagem",
	"id_dps",
	"chave_acesso",
	"autorizada_em",
	"xml_enviado",
	"xml_nfse",
	"dps_assinada",
	"ambiente",
	"company",
]


class TestTransmissaoNfse(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		TestCteDocumento.setUpClass()

	def setUp(self):
		self.fatura = TestCteDocumento._fatura(self).name
		frappe.db.commit()
		self.montagens = 0

	def tearDown(self):
		frappe.db.rollback()
		frappe.db.delete("Transmissao Nfse", {"documento": self.fatura})
		frappe.db.commit()

	def emitir(self, ambiente="homologacao", ao_enviar=None, **roteiro):
		self.sefin = Sefin(**roteiro)
		enviar = self.sefin.enviar_dps

		def enviar_observado(recebida):
			if ao_enviar:
				ao_enviar()

			return enviar(recebida)

		self.sefin.enviar_dps = enviar_observado

		@contextmanager
		def abrir():
			yield self.sefin

		def montar():
			self.montagens += 1
			return ASSINADA

		return emitir_dps_uma_vez(travar_documento("Sales Invoice", self.fatura), ambiente, abrir, montar)

	def gravados(self):
		"""O que outra requisição lê, depois de um erro de quem chamou."""
		frappe.db.rollback()

		with outra_conexao():
			return frappe.get_all(
				"Transmissao Nfse", {"documento": self.fatura}, CAMPOS, order_by="creation asc, name asc"
			)

	def test_autorizada_guarda_chave_xml_e_data(self):
		self.emitir(envio=[AUTORIZA])
		(gravado,) = self.gravados()

		self.assertEqual(
			(gravado.situacao, gravado.chave_acesso, gravado.id_dps), ("Autorizada", CHAVE, ID_DPS)
		)
		self.assertEqual(gravado.xml_nfse, NOTA.xml)
		self.assertEqual(gravado.xml_enviado, para_xml(ASSINADA, declaracao=True))
		self.assertTrue(gravado.autorizada_em)
		self.assertEqual(gravado.ambiente, "Homologação")
		self.assertEqual(gravado.company, frappe.db.get_value("Sales Invoice", self.fatura, "company"))
		self.assertFalse(gravado.dps_assinada)

	def test_o_segundo_pedido_nao_transmite(self):
		primeiro = self.emitir(envio=[AUTORIZA])
		segundo = self.emitir()

		self.assertEqual((segundo.name, segundo.chave_acesso), (primeiro.name, CHAVE))
		self.assertEqual((self.sefin.chamadas, self.montagens), ([], 1))
		self.assertEqual(len(self.gravados()), 1)

	def test_rejeitada_guarda_o_motivo_e_deixa_corrigir(self):
		self.emitir(envio=[REJEICAO])
		(gravado,) = self.gravados()
		self.assertEqual((gravado.situacao, gravado.codigo), ("Rejeitada", "E0037"))
		self.assertIn("E0040", gravado.mensagem)

		self.emitir(envio=[AUTORIZA])
		self.assertEqual([r.situacao for r in self.gravados()], ["Rejeitada", "Autorizada"])

	def test_toda_falha_fica_registrada(self):
		for falha, situacao in zip(FALHAS, ("Não Processada", "Não Processada", "Pendente"), strict=True):
			with self.subTest(type(falha).__name__):
				self.emitir(envio=[falha])
				gravado = self.gravados()[-1]
				self.assertEqual((gravado.situacao, gravado.mensagem), (situacao, str(falha)))

	def test_o_envio_ja_esta_registrado_e_travado_quando_sai(self):
		"""Se o servidor cair durante o envio, a pendência já está no banco."""
		visto = []

		def observar():
			with outra_conexao():
				visto.append(frappe.db.get_value("Transmissao Nfse", {"documento": self.fatura}, "situacao"))
				visto.append(conexao_consegue_travar("Sales Invoice", self.fatura))

		self.emitir(envio=[AUTORIZA], ao_enviar=observar)

		self.assertEqual(visto, ["Pendente", False])
		self.assertTrue(outra_requisicao_consegue_travar("Sales Invoice", self.fatura))

	def test_erro_inesperado_no_envio_deixa_a_pendencia(self):
		with self.assertRaises(ZeroDivisionError):
			self.emitir(envio=[ZeroDivisionError()])

		self.assertEqual([r.situacao for r in self.gravados()], ["Pendente"])

	def test_certificado_que_nao_abre_nao_deixa_pendencia(self):
		def abrir():
			raise ValueError("certificado vencido")

		with self.assertRaisesRegex(ValueError, "vencido"):
			emitir_dps_uma_vez(
				travar_documento("Sales Invoice", self.fatura), "homologacao", abrir, lambda: ASSINADA
			)

		self.assertEqual(self.gravados(), [])

	def test_banco_que_falha_antes_do_envio_impede_o_envio(self):
		with (
			mock.patch.object(TransmissaoNfse, "insert", side_effect=frappe.QueryTimeoutError),
			self.assertRaises(frappe.QueryTimeoutError),
		):
			self.emitir(envio=[AUTORIZA])

		self.assertEqual((self.sefin.chamadas, self.gravados()), ([], []))

	def test_banco_que_falha_depois_da_resposta_nao_duplica_a_nota(self):
		"""A nota existe na Sefin e não aqui: o próximo pedido a encontra pela consulta, sem enviar outra."""
		with (
			mock.patch.object(TransmissaoNfse, "save", side_effect=frappe.QueryTimeoutError),
			self.assertRaises(frappe.QueryTimeoutError),
		):
			self.emitir(envio=[AUTORIZA])

		self.assertEqual([r.situacao for r in self.gravados()], ["Pendente"])

		self.emitir(dps=[CHAVE], nfse=[NOTA])
		self.assertEqual([r.chave_acesso for r in self.gravados()], [CHAVE])

	def test_a_pendente_e_consultada_e_a_nota_adotada(self):
		self.emitir(envio=[QUEDA])
		registro = self.emitir(dps=[CHAVE], nfse=[NOTA])

		self.assertEqual(registro.situacao, "Autorizada")
		self.assertEqual([operacao for operacao, _ in self.sefin.chamadas], ["dps", "nfse"])
		self.assertEqual((len(self.gravados()), self.montagens), (1, 1))

	def test_a_pendente_que_nao_existe_e_reenviada_igual(self):
		self.emitir(envio=[QUEDA])
		self.emitir(dps=[None], envio=[AUTORIZA])

		self.assertEqual(para_xml(self.sefin.chamadas[-1][1]), para_xml(ASSINADA))
		self.assertEqual([r.situacao for r in self.gravados()], ["Autorizada"])
		self.assertEqual(self.montagens, 1)

	def test_a_pendente_sem_esclarecimento_nao_envia_nada(self):
		self.emitir(envio=[QUEDA])

		for falha in FALHAS:
			with self.subTest(type(falha).__name__):
				self.assertEqual(self.emitir(dps=[falha]).situacao, "Pendente")
				(gravado,) = self.gravados()
				self.assertEqual((gravado.situacao, gravado.mensagem), ("Pendente", str(falha)))
				self.assertTrue(gravado.dps_assinada)

	def test_a_pendente_rejeitada_no_reenvio_da_lugar_a_uma_nova(self):
		self.emitir(envio=[QUEDA])
		self.emitir(dps=[None], envio=[REJEICAO, AUTORIZA])

		self.assertEqual([r.situacao for r in self.gravados()], ["Rejeitada", "Autorizada"])
		self.assertEqual(self.montagens, 2)

	def test_a_nota_de_outra_venda_nao_entra_nesta_fatura(self):
		registro = self.emitir(envio=[JA_USADA], dps=[CHAVE], nfse=[DE_OUTRA_VENDA])

		self.assertEqual((registro.situacao, registro.chave_acesso), ("Rejeitada", ""))

	def test_a_nota_de_homologacao_nao_vale_em_producao(self):
		self.emitir(envio=[AUTORIZA])

		with self.assertRaisesRegex(frappe.ValidationError, "ambiente"):
			self.emitir(ambiente="producao")

		# Não devolveu a nota de homologação, e a DPS de homologação não saiu para a produção.
		self.assertEqual((self.sefin.chamadas, self.montagens), ([], 2))

	def test_o_desfecho_registrado_nao_se_altera(self):
		registro = self.emitir(envio=[AUTORIZA])
		registro.update({"situacao": "Rejeitada", "chave_acesso": "", "xml_nfse": "", "autorizada_em": None})

		with self.assertRaisesRegex(frappe.ValidationError, "já foi registrado"):
			registro.save(ignore_permissions=True)

		self.assertEqual([r.situacao for r in self.gravados()], ["Autorizada"])

	def test_a_fatura_com_registro_nao_pode_ser_apagada(self):
		self.emitir(envio=[AUTORIZA])

		with self.assertRaisesRegex(frappe.LinkExistsError, "Transmissao Nfse"):
			frappe.delete_doc("Sales Invoice", self.fatura, force=False)
