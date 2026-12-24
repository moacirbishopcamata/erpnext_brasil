# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Teste real (bench) de `encerrar_mdfe` e `cancelar_mdfe`: um teste por evento, no banco.

Tarefa 5.4 de `fechar-laco-cte-mdfe`. O transporte é **falso**: o que se prova é a costura Frappe — o
registro de cada evento com a empresa de `pickup_company`, o "não reenvia o que já foi aceito" e a ordem
(encerrado não se cancela). Nenhum byte sai para a SEFAZ; o envelope e a assinatura do evento estão na
suíte pura (`test_transporte_mdfe.py`).

Teste-âncora: `test_cancelar_um_mdfe_ja_encerrado_recusa_antes_de_chamar_a_sefaz` — conta as chamadas ao
transporte: zero.

Como rodar
-----------------
    bench --site v16.localhost run-tests \\
        --module erpnext_brasil.tests_bench.test_eventos_mdfe
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.evento_mdfe import JUSTIFICATIVA_MAXIMA_MDFE, JUSTIFICATIVA_MINIMA_MDFE
from erpnext_brasil.fiscal.documento.porta import EventoNaSefaz, ResultadoConsulta
from erpnext_brasil.integracao.emissao_mdfe import emitir_mdfe
from erpnext_brasil.integracao.eventos_mdfe import cancelar_mdfe, encerrar_mdfe, estado_do_mdfe
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ
from erpnext_brasil.tests_bench.test_emissao_mdfe import EVENTO_ASSINADO, TransporteFalso, substituir_envio
from erpnext_brasil.tests_bench.test_mdfe_documento import TestMdfeDocumento, apagar_criados

MODULOS_COBERTOS = ("eventos_mdfe", "situacao_fiscal")
"""Declarados, não inferidos — ver `scripts/cobertura_de_bench.py`."""

JUSTIFICATIVA = "Veículo não saiu do pátio por falha mecânica"

EVENTO_CANCELAMENTO = "110111"
EVENTO_ENCERRAMENTO = "110112"
CONSTA_CANCELADO = "101"
CONSTA_ENCERRADO = "132"
EVENTO_RECUSADO = "501"
PROTOCOLO_NA_SEFAZ = "135260000000088"


class TestEventosMdfe(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		TestMdfeDocumento.setUpClass()

	def setUp(self):
		TransporteFalso.chamadas = 0
		TransporteFalso.eventos = 0
		self._criados: list[tuple[str, str]] = []
		self._shipments: list[str] = []
		substituir_envio(self, "emissao_mdfe")
		substituir_envio(self, "eventos_mdfe")

	def tearDown(self):
		for shipment in self._shipments:
			frappe.db.delete("Transmissao Fiscal", {"documento": shipment})

		apagar_criados(self._criados)

		frappe.db.commit()

	def _nota(self, chave="usar-padrao"):
		"""A nota (com chave) que o `Shipment` manifesta — emprestada do teste do mapeador."""
		return (
			TestMdfeDocumento._nota(self) if chave == "usar-padrao" else TestMdfeDocumento._nota(self, chave)
		)

	def _autorizado(self) -> str:
		"""Um `Shipment` com MDF-e autorizado — o ponto de partida de todo evento."""
		shipment = TestMdfeDocumento._shipment(self)
		self._shipments.append(shipment.name)
		TransporteFalso.resposta = "autorizado"
		emitir_mdfe("Shipment", shipment.name)

		return shipment.name

	def _registros(self, shipment: str, tipo: str) -> list[dict]:
		return frappe.get_all(
			"Transmissao Fiscal",
			filters={"documento_tipo": "Shipment", "documento": shipment, "tipo": tipo},
			fields=["situacao", "codigo_status", "protocolo", "company", "chave_acesso"],
		)

	# ------------------------------------------------------------------ encerramento

	def test_encerrar_grava_o_evento_e_o_estado_passa_a_encerrado(self):
		shipment = self._autorizado()

		resultado = encerrar_mdfe(shipment)

		registros = self._registros(shipment, "Encerramento")
		self.assertEqual([r.situacao for r in registros], ["Autorizado"])
		self.assertEqual(registros[0].company, MATRIZ)
		self.assertEqual(registros[0].protocolo, resultado["protocolo"])
		self.assertEqual(TransporteFalso.eventos, 1)

		estado = estado_do_mdfe(shipment)
		self.assertTrue(estado["encerrado"])
		self.assertEqual(estado["situacao"], "Autorizado", "encerrar não cancela: o manifesto segue válido")

	def test_a_hora_do_evento_segue_o_fuso_do_site_e_nao_o_do_servidor(self):
		"""RT-06: nos dois documentos de transporte, com um fuso que servidor nenhum daqui usa."""
		from datetime import datetime, timedelta
		from unittest import mock

		from erpnext_brasil.integracao import eventos_cte, eventos_mdfe

		with mock.patch("frappe.utils.get_system_timezone", return_value="Asia/Tokyo"):
			for instante in (eventos_mdfe._agora(), datetime.fromisoformat(eventos_cte._agora())):
				self.assertEqual(instante.utcoffset(), timedelta(hours=9))

	def test_encerrar_duas_vezes_recusa_sem_reenviar(self):
		shipment = self._autorizado()
		encerrar_mdfe(shipment)

		with self.assertRaises(frappe.ValidationError):
			encerrar_mdfe(shipment)

		self.assertEqual(TransporteFalso.eventos, 1, "reenviou um evento já aceito")
		self.assertEqual(len(self._registros(shipment, "Encerramento")), 1)

	def test_o_xml_enviado_fica_guardado_em_todos_os_desfechos(self):
		for resposta in ("autorizado", "evento_recusado", "pendente"):
			with self.subTest(resposta=resposta):
				shipment = self._autorizado()
				TransporteFalso.resposta = resposta

				if resposta == "autorizado":
					encerrar_mdfe(shipment)
				else:
					self.assertRaises(frappe.ValidationError, encerrar_mdfe, shipment)
					frappe.db.rollback()

				filtros = {"documento": shipment, "tipo": "Encerramento"}
				guardados = frappe.get_all("Transmissao Fiscal", filtros, pluck="xml_enviado")
				self.assertEqual(guardados, [EVENTO_ASSINADO])

	def test_encerrar_sem_autorizacao_recusa(self):
		shipment = TestMdfeDocumento._shipment(self)
		self._shipments.append(shipment.name)

		with self.assertRaises(frappe.ValidationError):
			encerrar_mdfe(shipment.name)

		self.assertEqual(TransporteFalso.eventos, 0)

	def test_encerramento_recusado_fica_registrado_apos_o_rollback(self):
		shipment = self._autorizado()
		TransporteFalso.resposta = "evento_recusado"

		with self.assertRaises(frappe.ValidationError):
			encerrar_mdfe(shipment)

		frappe.db.rollback()

		registros = self._registros(shipment, "Encerramento")
		self.assertEqual([(r.situacao, r.codigo_status) for r in registros], [("Rejeitado", EVENTO_RECUSADO)])
		self.assertFalse(estado_do_mdfe(shipment)["encerrado"], "recusa não encerra")

	def test_o_evento_sem_resposta_e_adotado_pela_consulta_e_nao_reenviado(self):
		for tipo, codigo, situacao, operacao in (
			("Encerramento", EVENTO_ENCERRAMENTO, (CONSTA_ENCERRADO, "Autorizado"), encerrar_mdfe),
			(
				"Cancelamento",
				EVENTO_CANCELAMENTO,
				(CONSTA_CANCELADO, "Cancelado"),
				lambda n: cancelar_mdfe(n, JUSTIFICATIVA),
			),
		):
			with self.subTest(tipo=tipo):
				shipment = self._autorizado()
				TransporteFalso.eventos = 0
				TransporteFalso.resposta = "pendente"
				self.assertRaises(frappe.ValidationError, operacao, shipment)
				frappe.db.rollback()
				self.assertEqual([r.situacao for r in self._registros(shipment, tipo)], ["Pendente"])

				consta = EventoNaSefaz(codigo, 1, PROTOCOLO_NA_SEFAZ, "135")
				TransporteFalso.consulta = ResultadoConsulta(situacao[0], "Situação", eventos=(consta,))
				operacao(shipment)

				(registro,) = self._registros(shipment, tipo)
				self.assertEqual((registro.situacao, registro.protocolo), (situacao[1], PROTOCOLO_NA_SEFAZ))
				self.assertEqual(TransporteFalso.eventos, 1, "enviou o evento duas vezes")

	# ------------------------------------------------------------------ cancelamento

	def test_cancelar_grava_o_evento_e_o_manifesto_passa_a_cancelado(self):
		shipment = self._autorizado()

		cancelar_mdfe(shipment, JUSTIFICATIVA)

		registros = self._registros(shipment, "Cancelamento")
		self.assertEqual([r.situacao for r in registros], ["Cancelado"])
		self.assertEqual(registros[0].company, MATRIZ)

		estado = estado_do_mdfe(shipment)
		self.assertEqual(estado["situacao"], "Cancelado")
		self.assertFalse(estado["encerrado"])

	def test_cancelar_um_mdfe_ja_cancelado_recusa_sem_reenviar(self):
		shipment = self._autorizado()
		cancelar_mdfe(shipment, JUSTIFICATIVA)

		with self.assertRaises(frappe.ValidationError):
			cancelar_mdfe(shipment, JUSTIFICATIVA)

		self.assertEqual(TransporteFalso.eventos, 1)

	def test_cancelar_um_mdfe_ja_encerrado_recusa_antes_de_chamar_a_sefaz(self):
		"""Teste-âncora. Encerrado não se cancela — e a recusa não gasta uma chamada à SEFAZ."""
		shipment = self._autorizado()
		encerrar_mdfe(shipment)
		antes = TransporteFalso.eventos

		with self.assertRaises(frappe.ValidationError):
			cancelar_mdfe(shipment, JUSTIFICATIVA)

		self.assertEqual(TransporteFalso.eventos, antes, "chamou a SEFAZ para cancelar um encerrado")
		self.assertEqual(self._registros(shipment, "Cancelamento"), [])

	def test_encerrar_um_mdfe_cancelado_recusa(self):
		shipment = self._autorizado()
		cancelar_mdfe(shipment, JUSTIFICATIVA)

		with self.assertRaises(frappe.ValidationError):
			encerrar_mdfe(shipment)

		self.assertEqual(TransporteFalso.eventos, 1)

	def test_justificativa_fora_dos_limites_vazia_ou_nula_e_recusada_antes_de_chamar_a_sefaz(self):
		"""A nula é barrada pelo próprio Frappe, que confere o tipo do argumento (`FrappeTypeError`)."""
		shipment = self._autorizado()

		curta, longa = "x" * (JUSTIFICATIVA_MINIMA_MDFE - 1), "x" * (JUSTIFICATIVA_MAXIMA_MDFE + 1)

		for justificativa in (curta, longa, "", " " * 20, None):
			with (
				self.subTest(justificativa=justificativa),
				self.assertRaises((frappe.ValidationError, TypeError)),
			):
				cancelar_mdfe(shipment, justificativa)

		self.assertEqual(TransporteFalso.eventos, 0)
		self.assertEqual(self._registros(shipment, "Cancelamento"), [])

	def test_justificativa_nos_limites_exatos_e_aceita(self):
		for tamanho in (JUSTIFICATIVA_MINIMA_MDFE, JUSTIFICATIVA_MAXIMA_MDFE):
			with self.subTest(tamanho=tamanho):
				shipment = self._autorizado()
				cancelar_mdfe(shipment, "x" * tamanho)
				self.assertEqual(
					[r.situacao for r in self._registros(shipment, "Cancelamento")], ["Cancelado"]
				)

	def test_sem_o_nome_do_embarque_nada_e_enviado(self):
		for nome in ("", None):
			for operacao in (encerrar_mdfe, lambda n: cancelar_mdfe(n, JUSTIFICATIVA)):
				with self.subTest(nome=nome), self.assertRaises((frappe.ValidationError, TypeError)):
					operacao(nome)

		self.assertEqual(TransporteFalso.eventos, 0)

	def test_cancelamento_recusado_fica_registrado_e_o_manifesto_segue_valido(self):
		shipment = self._autorizado()
		TransporteFalso.resposta = "evento_recusado"

		with self.assertRaises(frappe.ValidationError):
			cancelar_mdfe(shipment, JUSTIFICATIVA)

		frappe.db.rollback()

		self.assertEqual([r.situacao for r in self._registros(shipment, "Cancelamento")], ["Rejeitado"])
		self.assertEqual(estado_do_mdfe(shipment)["situacao"], "Autorizado")
