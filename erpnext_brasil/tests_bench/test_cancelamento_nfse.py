# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`cancelar_nfse` em site real: da nota autorizada ao evento gravado, com o pedido montado e assinado de verdade.

A Sefin é um roteiro, e nenhum byte sai. O que se confere é relido por outra conexão, que só vê o que foi confirmado.

Testes-âncora: `test_cancela_e_grava_a_prova` e `test_banco_que_falha_depois_da_resposta_nao_perde_o_cancelamento`.
"""

from datetime import datetime
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.porta import Autorizacao, RespostaTransmissao
from erpnext_brasil.fiscal.documento.porta_nfse import DesfechoIncerto, RespostaDps
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transmissao_registro import (
	SITUACAO_AUTORIZADO,
	SITUACAO_PENDENTE,
	TIPO_AUTORIZACAO,
)
from erpnext_brasil.integracao import cancelamento_nfse, emissao_nfse
from erpnext_brasil.integracao.cancelamento_nfse import cancelar_nfse
from erpnext_brasil.integracao.certificado_a1 import CertificadoA1Ausente
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.emissao_nfse import emitir_nfse
from erpnext_brasil.integracao.registro_de_transmissao import registrar_evento
from erpnext_brasil.registros_fiscais.doctype.transmissao_nfse.transmissao_nfse import TransmissaoNfse
from erpnext_brasil.tests.test_cancelamento_nfse import (
	EVENTO,
	FORA_DO_PRAZO,
	JA_VINCULADO,
	REGISTRA,
	SefinDeEventos,
)
from erpnext_brasil.tests.test_desfecho_nfse import FALHAS, NOTA, REJEICAO, Sefin
from erpnext_brasil.tests.test_dps import tem_esquemas
from erpnext_brasil.tests.test_evento_nfse import erros_no_esquema
from erpnext_brasil.tests.test_sefin_nacional import CHAVE
from erpnext_brasil.tests_bench import test_emissao_nfse as emissao
from erpnext_brasil.tests_bench._cadastros import corrigir_documento
from erpnext_brasil.tests_bench.test_mdfe_documento import CHAVE_NFE
from erpnext_brasil.tests_bench.test_registro_de_transmissao import (
	conexao_consegue_travar,
	outra_conexao,
	outra_requisicao_consegue_travar,
)

MODULOS_COBERTOS = ("cancelamento_nfse", "nfse_da_fatura")

AUTORIZA = RespostaDps(nota=NOTA)
QUEDA = DesfechoIncerto("A conexão com a Sefin caiu depois do envio")
JUSTIFICATIVA = "Valor do serviço digitado errado"


class ComCancelamento(emissao.ComNfse):
	"""A nota autorizada e o pedido de cancelamento. Serve também à situação que a tela lê."""

	def setUp(self):
		super().setUp()

		for alvo, substituto in (
			("garantir_relogio_confiavel", lambda: None),
			("instante_de_emissao", lambda: emissao.AGORA),
		):
			patcher = mock.patch.object(cancelamento_nfse, alvo, substituto)
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

		for fatura in self.faturas:
			frappe.db.delete("Evento Nfse", {"documento": fatura})

		super().tearDown()

	def autorizada(self, **extras):
		fatura = self.fatura(**extras)
		self.emitir(fatura, envio=[AUTORIZA])
		frappe.db.commit()

		return fatura

	def cancelar(self, fatura, motivo="1", justificativa=JUSTIFICATIVA, **roteiro):
		self.sefin = SefinDeEventos(**roteiro)

		try:
			return cancelar_nfse(fatura, motivo, justificativa)
		finally:
			for operacao, pedido in self.sefin.chamadas:
				if operacao == "envio" and tem_esquemas():
					self.assertEqual(erros_no_esquema(para_xml(pedido)), [])

	def falhar(self, trecho, fatura, **roteiro):
		with self.assertRaisesRegex(frappe.ValidationError, f"(?s){trecho}"):
			self.cancelar(fatura, **roteiro)

	def nota(self, fatura):
		frappe.db.rollback()

		with outra_conexao():
			return frappe.db.get_value(
				"Transmissao Nfse",
				{"documento": fatura},
				["situacao", "chave_acesso", "id_evento_cancelamento", "cancelada_em", "xml_nfse"],
				as_dict=True,
			)

	def eventos(self, fatura):
		frappe.db.rollback()

		with outra_conexao():
			return frappe.get_all(
				"Evento Nfse", {"documento": fatura}, ["*"], order_by="creation asc, name asc"
			)


class TestCancelamentoNfse(ComCancelamento):
	# ------------------------------------------------------------------ permissão

	def test_sem_papel_nada_e_lido_nem_enviado(self):
		fatura = self.autorizada()

		for usuario in (emissao.USUARIO, "Guest"):
			with self.subTest(usuario):
				frappe.set_user(usuario)

				with (
					mock.patch.object(cancelamento_nfse, "travar_documento") as travar,
					self.assertRaises(frappe.PermissionError),
				):
					self.cancelar(fatura)

				travar.assert_not_called()
				self.assertEqual(self.sefin.chamadas, [])

	# ------------------------------------------------------------------ desfechos

	def test_cancela_e_grava_a_prova(self):
		fatura = self.autorizada()
		devolvido = self.cancelar(fatura, envio=[REGISTRA])
		(evento,), nota = self.eventos(fatura), self.nota(fatura)

		self.assertEqual((devolvido["situacao"], devolvido["id_evento"]), ("Cancelada", EVENTO.identificador))
		self.assertEqual((evento.situacao, evento.id_evento), ("Registrado", EVENTO.identificador))
		self.assertEqual((evento.xml_evento, evento.chave_acesso), (EVENTO.xml, CHAVE))
		self.assertEqual((evento.motivo, evento.justificativa), ("Erro na emissão", JUSTIFICATIVA))
		self.assertEqual(evento.company, emissao.MATRIZ)
		self.assertIn("Signature", evento.xml_enviado)
		self.assertFalse(evento.pedido_assinado)
		self.assertEqual((nota.situacao, nota.id_evento_cancelamento), ("Cancelada", EVENTO.identificador))
		self.assertEqual(nota.cancelada_em, evento.registrado_em)
		# A nota cancelada continua guardada: é documento fiscal.
		self.assertEqual((nota.chave_acesso, nota.xml_nfse), (CHAVE, NOTA.xml))

	def test_a_ja_cancelada_nao_transmite_de_novo(self):
		fatura = self.autorizada()
		self.cancelar(fatura, envio=[REGISTRA])
		self.falhar("1210.*já foi cancelada", fatura)

		self.assertEqual((self.sefin.chamadas, len(self.eventos(fatura))), ([], 1))

	def test_sem_nota_autorizada_nao_ha_o_que_cancelar(self):
		rejeitada, pendente = self.fatura(), self.fatura()

		for fatura, resposta in ((rejeitada, REJEICAO), (pendente, QUEDA)):
			with self.assertRaises(frappe.ValidationError):
				self.emitir(fatura, envio=[resposta])

		for fatura, trecho in (
			(self.fatura(), "não tem NFS-e autorizada"),
			(rejeitada, "não tem NFS-e autorizada"),
			(pendente, "sem desfecho"),
		):
			with self.subTest(trecho):
				self.falhar(f"1210.*{trecho}", fatura)
				self.assertEqual((self.sefin.chamadas, self.eventos(fatura)), ([], []))

	def test_a_nota_de_homologacao_nao_se_cancela_em_producao(self):
		fatura = self.autorizada()
		self.gravar("Company", emissao.MATRIZ, {"br_ambiente_sefaz": "Produção"})
		self.falhar("1210.*não tem NFS-e autorizada em Produção", fatura)

		self.assertEqual(self.sefin.chamadas, [])

	def test_recusa_fica_registrada_e_deixa_corrigir(self):
		fatura = self.autorizada()
		self.falhar("Prazo encerrado.*continua autorizada", fatura, envio=[FORA_DO_PRAZO])
		self.assertEqual(self.nota(fatura).situacao, "Autorizada")

		self.cancelar(fatura, motivo="2", envio=[REGISTRA])
		gravados = self.eventos(fatura)

		self.assertEqual([evento.situacao for evento in gravados], ["Rejeitado", "Registrado"])
		self.assertEqual((gravados[0].codigo, gravados[1].motivo), ("E0999", "Serviço não prestado"))

	def test_toda_falha_fica_registrada_e_a_nota_segue_autorizada(self):
		for falha, situacao in zip(FALHAS, ("Não Processado", "Não Processado", "Pendente"), strict=True):
			with self.subTest(type(falha).__name__):
				fatura = self.autorizada()
				self.falhar(str(falha), fatura, envio=[falha])
				(evento,) = self.eventos(fatura)
				self.assertEqual((evento.situacao, evento.mensagem), (situacao, str(falha)))
				self.assertEqual(self.nota(fatura).situacao, "Autorizada")

	def test_a_nota_cancelada_por_fora_e_atualizada_aqui(self):
		fatura = self.autorizada()
		self.cancelar(fatura, envio=[JA_VINCULADO], eventos={"305101": EVENTO})

		self.assertEqual(self.nota(fatura).situacao, "Cancelada")

	# ------------------------------------------------------------------ pendência

	def test_o_pendente_e_consultado_antes_de_reenviar(self):
		fatura = self.autorizada()
		self.falhar("pode ter sido cancelada", fatura, envio=[QUEDA])
		self.cancelar(fatura, eventos={"101101": EVENTO})

		self.assertEqual(self.sefin.chamadas, [("consulta", "101101")])
		self.assertEqual([evento.situacao for evento in self.eventos(fatura)], ["Registrado"])
		self.assertEqual(self.nota(fatura).situacao, "Cancelada")

	def test_o_pendente_nao_achado_e_reenviado_igual(self):
		fatura = self.autorizada()
		self.falhar("caiu", fatura, envio=[QUEDA])
		((_, primeiro),) = self.sefin.chamadas
		self.cancelar(fatura, justificativa="Outra justificativa qualquer", envio=[REGISTRA])

		self.assertEqual(para_xml(self.sefin.chamadas[-1][1]), para_xml(primeiro))
		self.assertEqual([evento.justificativa for evento in self.eventos(fatura)], [JUSTIFICATIVA])

	def test_o_pendente_recusado_no_reenvio_da_lugar_ao_novo(self):
		fatura = self.autorizada()
		self.falhar("caiu", fatura, envio=[QUEDA])
		self.cancelar(fatura, envio=[FORA_DO_PRAZO, REGISTRA])

		self.assertEqual([e.situacao for e in self.eventos(fatura)], ["Rejeitado", "Registrado"])

	def test_o_pedido_ja_esta_gravado_e_travado_quando_sai(self):
		fatura = self.autorizada()
		visto = []

		def observar(sefin, chave, pedido):
			with outra_conexao():
				visto.append(frappe.db.get_value("Evento Nfse", {"documento": fatura}, "situacao"))
				visto.append(conexao_consegue_travar("Sales Invoice", fatura))

			return REGISTRA

		with mock.patch.object(SefinDeEventos, "enviar_evento", observar):
			self.cancelar(fatura)

		self.assertEqual(visto, ["Pendente", False])
		self.assertTrue(outra_requisicao_consegue_travar("Sales Invoice", fatura))

	def test_banco_que_falha_depois_da_resposta_nao_perde_o_cancelamento(self):
		"""O evento e a nota mudam juntos: se a nota não grava, o evento volta a Pendente e a consulta o recupera."""
		fatura = self.autorizada()

		with (
			mock.patch.object(TransmissaoNfse, "save", side_effect=frappe.QueryTimeoutError),
			self.assertRaises(frappe.QueryTimeoutError),
		):
			self.cancelar(fatura, envio=[REGISTRA])

		self.assertEqual([evento.situacao for evento in self.eventos(fatura)], ["Pendente"])
		self.assertEqual(self.nota(fatura).situacao, "Autorizada")

		self.cancelar(fatura, eventos={"101101": EVENTO})
		self.assertEqual(self.nota(fatura).situacao, "Cancelada")

	# ------------------------------------------------------------------ recusas locais

	def test_pedido_que_nao_pode_sair_nao_deixa_registro(self):
		fatura = self.autorizada()

		for campos, trecho in (
			({"justificativa": "curta"}, "15 a 255"),
			({"motivo": "7"}, "motivo"),
		):
			with self.subTest(campos=campos):
				self.falhar(f"1210.*{trecho}", fatura, **campos)

		def sem_certificado(company):
			raise CertificadoA1Ausente("Empresa sem certificado")

		def ilegivel(company):
			raise OSError("/caminho/no/servidor.pfx")

		for carregar, trecho in ((sem_certificado, "sem certificado"), (ilegivel, "não pôde ser lido")):
			with (
				self.subTest(trecho),
				mock.patch.object(emissao_nfse, "carregar_certificado_da_empresa", carregar),
				self.assertRaisesRegex(frappe.ValidationError, f"(?s)1210.*{trecho}") as erro,
			):
				self.cancelar(fatura)

			self.assertNotIn("/caminho", str(erro.exception))

		self.assertEqual(self.eventos(fatura), [])
		self.assertEqual(self.nota(fatura).situacao, "Autorizada")

	# ------------------------------------------------------------------ a fatura

	def cancelar_fatura(self, fatura):
		frappe.clear_messages()
		doc = frappe.get_doc("Sales Invoice", fatura)
		doc.flags.ignore_permissions = True
		doc.cancel()
		frappe.db.commit()

		return " ".join(str(mensagem) for mensagem in frappe.get_message_log())

	def corrigir(self, fatura):
		"""Como o "Corrigir" do Frappe: copia tudo, inclusive os campos `no_copy`."""
		self.assertTrue(frappe.db.get_value("Sales Invoice", fatura, "br_numero_dps"))
		doc = corrigir_documento("Sales Invoice", fatura)
		self.faturas.insert(0, doc.name)
		frappe.db.commit()

		return doc.name

	def test_cancelar_a_fatura_avisa_da_nota_que_continua_valendo(self):
		com_nota, sem_nota, cancelada = self.autorizada(), self.fatura(), self.autorizada()
		self.cancelar(cancelada, envio=[REGISTRA])

		pendente = self.fatura()

		with self.assertRaises(frappe.ValidationError):
			self.emitir(pendente, envio=[QUEDA])

		self.assertIn("continua valendo", self.cancelar_fatura(com_nota))
		self.assertIn("pode existir", self.cancelar_fatura(pendente))
		self.assertNotIn("NFS-e", self.cancelar_fatura(sem_nota))
		self.assertNotIn("NFS-e", self.cancelar_fatura(cancelada))
		# A nota ainda se cancela depois da fatura.
		self.cancelar(com_nota, envio=[REGISTRA])
		self.assertEqual(self.nota(com_nota).situacao, "Cancelada")

	def test_a_fatura_da_nota_cancelada_nao_emite_outra(self):
		fatura = self.autorizada()
		self.cancelar(fatura, envio=[REGISTRA])
		self.sefin = Sefin()

		with self.assertRaisesRegex(frappe.ValidationError, "(?s)1209.*foi cancelada"):
			emitir_nfse(fatura)

		self.assertEqual(self.sefin.chamadas, [])

	def test_a_fatura_corrigida_so_emite_depois_de_cancelada_a_nota_antiga(self):
		antiga = self.autorizada()
		self.cancelar_fatura(antiga)
		nova = self.corrigir(antiga)
		numeros = ["br_numero_dps", "br_chave_nfse"]
		self.assertFalse(any(frappe.db.get_value("Sales Invoice", nova, numeros)))

		with self.assertRaisesRegex(frappe.ValidationError, "(?s)1209.*não foi cancelada"):
			self.emitir(nova)

		self.assertEqual(self.sefin.chamadas, [])
		self.cancelar(antiga, envio=[REGISTRA])
		self.emitir(nova, envio=[AUTORIZA])

		numero_antigo, numero_novo = (
			frappe.db.get_value("Sales Invoice", fatura, "br_numero_dps") for fatura in (antiga, nova)
		)
		self.assertNotEqual(numero_antigo, numero_novo)

	def test_a_nota_da_original_impede_a_de_outro_tipo_na_corrigida(self):
		com_nfse = self.autorizada()
		corrigida = self.corrigir(com_nfse)

		with self.assertRaisesRegex(
			frappe.ValidationError, f"{com_nfse}, cuja nota fiscal não foi cancelada"
		):
			emitir_nfe("Sales Invoice", corrigida)

		com_nfe = self.fatura()
		frappe.db.set_value("Sales Invoice", com_nfe, "br_numero_dps", "9")
		prova = Autorizacao("111260000000777", datetime.now().astimezone(), CHAVE_NFE)
		registrar_evento(
			frappe.get_doc("Sales Invoice", com_nfe),
			TIPO_AUTORIZACAO,
			RespostaTransmissao("100", "Autorizado", prova),
			"homologacao",
			CHAVE_NFE,
			SITUACAO_AUTORIZADO,
		)
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Transmissao Fiscal", {"documento": com_nfe})
		corrigida = self.corrigir(com_nfe)

		with self.assertRaisesRegex(frappe.ValidationError, f"(?s)1209.*{com_nfe}, cuja nota fiscal"):
			self.emitir(corrigida)

		self.assertEqual(self.sefin.chamadas, [])

	def test_a_nota_sem_resposta_impede_a_de_outro_tipo_na_mesma_fatura(self):
		"""Sem resposta não há chave gravada na fatura, e as duas notas podiam sair."""
		com_nfse = self.fatura()

		with self.assertRaises(frappe.ValidationError):
			self.emitir(com_nfse, envio=[QUEDA])

		self.assertEqual(self.nota(com_nfse).situacao, "Pendente")

		with self.assertRaisesRegex(frappe.ValidationError, f"{com_nfse} tem uma nota de outro tipo sem"):
			emitir_nfe("Sales Invoice", com_nfse)

		com_nfe = self.fatura()
		registrar_evento(
			frappe.get_doc("Sales Invoice", com_nfe),
			TIPO_AUTORIZACAO,
			RespostaTransmissao("", "Sem resposta"),
			"homologacao",
			CHAVE_NFE,
			SITUACAO_PENDENTE,
		)
		frappe.db.commit()
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Transmissao Fiscal", {"documento": com_nfe})

		with self.assertRaisesRegex(
			frappe.ValidationError, f"(?s)1209.*{com_nfe} tem uma nota de outro tipo sem"
		):
			self.emitir(com_nfe)

		self.assertEqual(self.sefin.chamadas, [])

	def test_o_registro_da_nota_cancelada_nao_volta_atras(self):
		fatura = self.autorizada()
		self.cancelar(fatura, envio=[REGISTRA])
		nota = frappe.get_doc("Transmissao Nfse", {"documento": fatura})
		nota.update({"situacao": "Autorizada", "id_evento_cancelamento": "", "cancelada_em": None})

		with self.assertRaisesRegex(frappe.ValidationError, "já foi registrado"):
			nota.save(ignore_permissions=True)
