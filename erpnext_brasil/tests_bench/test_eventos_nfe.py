# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cancelamento da NF-e em site real, com o transporte trocado por um duplo.

Teste-âncora: `test_o_que_a_sefaz_nao_aceitou_deixa_registro_depois_do_rollback`. A recusa era gravada e desfeita pelo
próprio `throw`: um teste que só olhasse a mensagem passaria.
"""

from datetime import datetime
from typing import ClassVar
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.evento import EventoInvalido
from erpnext_brasil.fiscal.documento.porta import (
	Autorizacao,
	EventoNaSefaz,
	NadaEnviado,
	RespostaTransmissao,
	ResultadoConsulta,
	SefazSemResposta,
)
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.eventos_nfe import cancelar_nfe, enviar_carta_correcao
from erpnext_brasil.integracao.situacao_fiscal import situacao_fiscal
from erpnext_brasil.tests_bench import test_emissao_nfe as emissao
from erpnext_brasil.tests_bench.test_registro_de_transmissao import conexao_consegue_travar, outra_conexao

MODULOS_COBERTOS = ("eventos_nfe", "evento_unico", "tentativa_fiscal")

JUSTIFICATIVA = "Pedido cancelado pelo cliente"
EVENTO_ASSINADO = "<evento>assinado</evento>"


class TransporteDeEvento:
	resposta = None
	consulta = None
	enviados = 0
	observar = None
	ao_assinar = None
	"""Como no transporte real: quem registra o evento o define antes de enviar."""

	cartas: ClassVar[list] = []

	def __init__(self, *args, **kwargs):
		pass

	def __enter__(self):
		return self

	def __exit__(self, *_exc):
		return None

	def consultar(self, chave):
		if isinstance(self.consulta, Exception):
			raise self.consulta

		return self.consulta

	def cancelar(self, chave, protocolo, justificativa):
		if not isinstance(self.resposta, EventoInvalido | NadaEnviado):
			self.ao_assinar(EVENTO_ASSINADO)

		type(self).enviados += 1

		if type(self).observar:
			type(self).observar()

		if isinstance(self.resposta, Exception):
			raise self.resposta

		return self.resposta

	def corrigir(self, chave, texto, sequencia=1):
		self.cartas.append(sequencia)

		return self.cancelar(chave, "", texto)


class TestEventosNfe(emissao.TestEmissaoNfe):
	locals().update({nome: None for nome in vars(emissao.TestEmissaoNfe) if nome.startswith("test_")})

	def setUp(self):
		super().setUp()
		eventos = "erpnext_brasil.integracao.eventos_nfe"

		for alvo, substituto in (
			("TransporteSefaz", TransporteDeEvento),
			("carregar_certificado_da_empresa", lambda company: (b"", "")),
		):
			trecho = mock.patch(f"{eventos}.{alvo}", substituto)
			trecho.start()
			self.addCleanup(trecho.stop)

		TransporteDeEvento.cartas = []
		TransporteDeEvento.enviados = 0
		TransporteDeEvento.consulta = None
		TransporteDeEvento.observar = None
		self.chave = emitir_nfe("Sales Invoice", self.fatura)["chave_acesso"]
		frappe.db.commit()

	def _cancelar(self, resposta):
		with mock.patch.object(TransporteDeEvento, "resposta", resposta):
			return cancelar_nfe("Sales Invoice", self.fatura, JUSTIFICATIVA)

	def _aceita(self, protocolo: str = "135260000000001") -> RespostaTransmissao:
		aceita = Autorizacao(
			protocolo=protocolo, recebido_em=datetime.now().astimezone(), chave_acesso=self.chave
		)

		return RespostaTransmissao(codigo="135", mensagem="Registrado", autorizacao=aceita, bruto={})

	def _corrigir(self, resposta, texto="Correção do endereço de entrega"):
		with mock.patch.object(TransporteDeEvento, "resposta", resposta):
			return enviar_carta_correcao("Sales Invoice", self.fatura, texto)

	def _ficar_sem_resposta(self, operacao=None):
		self.assertRaises(frappe.ValidationError, operacao or self._cancelar, SefazSemResposta("ReadTimeout"))
		frappe.db.rollback()

	@staticmethod
	def _consta(codigo: str, *eventos: tuple) -> None:
		TransporteDeEvento.consulta = ResultadoConsulta(
			codigo=codigo,
			mensagem="Situação",
			eventos=tuple(EventoNaSefaz(tipo, sequencia, nprot, "135") for tipo, sequencia, nprot in eventos),
		)

	def _registros(self, tipo: str) -> list:
		campos = ["situacao", "protocolo", "justificativa"]
		filtros = {"documento": self.fatura, "tipo": tipo}

		return frappe.get_all("Transmissao Fiscal", filtros, campos, order_by="creation asc, name asc")

	def _cancelamentos(self) -> list:
		return frappe.get_all(
			"Transmissao Fiscal", {"documento": self.fatura, "tipo": "Cancelamento"}, pluck="situacao"
		)

	def test_o_que_a_sefaz_nao_aceitou_deixa_registro_depois_do_rollback(self):
		recusa = RespostaTransmissao(codigo="501", mensagem="Rejeição: prazo", bruto={"cStat": "501"})

		self._consta("100")

		for resposta, situacao in ((recusa, "Rejeitado"), (SefazSemResposta("ReadTimeout"), "Pendente")):
			with self.subTest(situacao=situacao):
				self.assertRaises(frappe.ValidationError, self._cancelar, resposta)
				frappe.db.rollback()

				self.assertIn(situacao, self._cancelamentos())
				self.assertTrue(situacao_fiscal("Sales Invoice", self.fatura)["vale"])

	def test_o_cancelamento_aceito_muda_a_situacao(self):
		self._cancelar(self._aceita())

		self.assertEqual(situacao_fiscal("Sales Invoice", self.fatura)["situacao"], "Cancelado")

	def test_cada_carta_aceita_avanca_a_sequencia_e_a_recusada_nao(self):
		"""Com a sequência fixa em 1, a segunda carta tinha o mesmo `Id` da primeira e era recusada como duplicada."""
		self._corrigir(self._aceita("135260000000011"))
		recusa = RespostaTransmissao(codigo="501", mensagem="Rejeição: prazo", bruto={"cStat": "501"})
		self.assertRaises(frappe.ValidationError, self._corrigir, recusa, "Outra correção do endereço")
		self._corrigir(self._aceita("135260000000012"), "Outra correção do endereço")

		self.assertEqual(TransporteDeEvento.cartas, [1, 2, 2])

	def test_cancelar_de_novo_adota_o_que_a_sefaz_ja_registrou(self):
		"""O cancelamento foi aceito, e a resposta se perdeu: repetir não pode enviar outro."""
		self._ficar_sem_resposta()
		self._consta("101", ("110111", 1, "135260000000077"))
		resultado = self._cancelar(self._aceita())
		frappe.db.commit()

		self.assertEqual(TransporteDeEvento.enviados, 1, "enviou o cancelamento duas vezes")
		self.assertEqual(resultado["protocolo"], "135260000000077")
		self.assertEqual([r.situacao for r in self._registros("Cancelamento")], ["Cancelado"])
		self.assertEqual(situacao_fiscal("Sales Invoice", self.fatura)["situacao"], "Cancelado")

	def test_o_que_nao_consta_e_enviado_de_novo_e_o_registro_conta_a_historia(self):
		self._ficar_sem_resposta()
		self._consta("100")
		self._cancelar(self._aceita())

		self.assertEqual(TransporteDeEvento.enviados, 2)
		self.assertEqual([r.situacao for r in self._registros("Cancelamento")], ["Rejeitado", "Cancelado"])

	def test_sem_saber_da_tentativa_anterior_nada_e_enviado(self):
		self._ficar_sem_resposta()

		for consulta in (SefazSemResposta("ReadTimeout"), ResultadoConsulta("656", "Consumo indevido")):
			with self.subTest(consulta=str(consulta)):
				TransporteDeEvento.consulta = consulta
				self.assertRaises(frappe.ValidationError, self._cancelar, self._aceita())
				frappe.db.rollback()

		self.assertEqual(TransporteDeEvento.enviados, 1)
		self.assertEqual([r.situacao for r in self._registros("Cancelamento")], ["Pendente"])

	def test_evento_duplicado_e_adotado_e_o_cancelado_nao_se_cancela_de_novo(self):
		"""573: alguém já cancelou por fora. Era gravado como recusa, e a nota cancelada seguia como válida."""
		self._consta("101", ("110111", 1, "135260000000078"))
		self._cancelar(RespostaTransmissao(codigo="573", mensagem="Rejeição: Duplicidade de Evento"))
		self.assertRaises(frappe.ValidationError, self._cancelar, self._aceita())

		self.assertEqual(TransporteDeEvento.enviados, 1)
		(registro,) = self._registros("Cancelamento")
		self.assertEqual((registro.situacao, registro.protocolo), ("Cancelado", "135260000000078"))

	def test_a_tentativa_existe_no_banco_e_a_nota_esta_travada_durante_o_envio(self):
		visto = {}

		def observar():
			with outra_conexao():
				visto["registros"] = self._registros("Cancelamento")
				visto["xml"] = self._xml_guardado()
				visto["livre"] = conexao_consegue_travar("Sales Invoice", self.fatura)

		TransporteDeEvento.observar = staticmethod(observar)
		self._cancelar(self._aceita())

		self.assertEqual(
			[(r.situacao, r.justificativa) for r in visto["registros"]], [("Pendente", JUSTIFICATIVA)]
		)
		self.assertEqual(visto["xml"], [EVENTO_ASSINADO], "uma queda agora perderia o que foi enviado")
		self.assertFalse(visto["livre"], "um segundo clique cancelaria ao mesmo tempo")

	def _xml_guardado(self) -> list:
		filtros = {"documento": self.fatura, "tipo": "Cancelamento"}

		return frappe.get_all("Transmissao Fiscal", filtros, pluck="xml_enviado")

	def test_o_xml_enviado_fica_guardado_em_todos_os_desfechos(self):
		recusa = RespostaTransmissao(codigo="501", mensagem="Rejeição: prazo", bruto={"cStat": "501"})
		self._consta("100")
		self.assertRaises(frappe.ValidationError, self._cancelar, recusa)
		frappe.db.rollback()
		self._ficar_sem_resposta()
		self.assertEqual(sorted(self._cancelamentos()), ["Pendente", "Rejeitado"])
		self.assertEqual(self._xml_guardado(), [EVENTO_ASSINADO] * 2)

		self._cancelar(self._aceita())
		self.assertEqual(sorted(self._cancelamentos()), ["Cancelado", "Rejeitado", "Rejeitado"])
		self.assertEqual(self._xml_guardado(), [EVENTO_ASSINADO] * 3)

	def test_quem_perde_a_vez_depois_de_assinar_nao_envia(self):
		"""Guardar o XML solta a trava por um instante: se outra requisição concluir a tentativa, esta para."""
		confirmar = frappe.db.commit

		def outra_assume():
			confirmar()
			filtros = {"documento": self.fatura, "tipo": "Cancelamento", "xml_enviado": EVENTO_ASSINADO}
			aberta = frappe.db.get_value("Transmissao Fiscal", filtros)

			if aberta:
				frappe.db.set_value("Transmissao Fiscal", aberta, "situacao", "Rejeitado")
				confirmar()

		with mock.patch.object(frappe.db, "commit", outra_assume), self.assertRaises(frappe.ValidationError):
			self._cancelar(self._aceita())

		self.assertEqual(TransporteDeEvento.enviados, 0)

	def test_o_que_nem_saiu_nao_deixa_tentativa_em_aberto(self):
		for recusa in (EventoInvalido("justificativa curta", "justificativa"), NadaEnviado("sem endereço")):
			with self.subTest(recusa=type(recusa).__name__):
				self.assertRaises(type(recusa), self._cancelar, recusa)
				frappe.db.rollback()
				self.assertEqual(self._registros("Cancelamento"), [])

	def test_a_carta_sem_resposta_que_foi_aceita_empurra_a_sequencia(self):
		self._ficar_sem_resposta(self._corrigir)
		self._consta("100", ("110110", 1, "135260000000021"))
		self._corrigir(self._aceita("135260000000022"), "Outra correção do endereço")

		self.assertEqual(TransporteDeEvento.cartas, [1, 2])
		self.assertEqual(
			[(r.situacao, r.protocolo) for r in self._registros("Carta de Correção")],
			[("Autorizado", "135260000000021"), ("Autorizado", "135260000000022")],
		)

	def test_a_mesma_carta_nao_sai_duas_vezes(self):
		self._corrigir(self._aceita())
		self.assertRaises(frappe.ValidationError, self._corrigir, self._aceita("135260000000023"))

		self.assertEqual(TransporteDeEvento.cartas, [1])
