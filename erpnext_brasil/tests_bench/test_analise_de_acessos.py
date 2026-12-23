# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O envio de acessos ao Google Analytics, do `Route History` ao pedido HTTP. Nada sai para a rede."""

import time
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from erpnext_brasil.integracao.analise_de_acessos import CHAVE_DO_PONTO, enviar_acessos

MODULOS_COBERTOS = ("analise_de_acessos",)

LIGADO = {"br_ga4_measurement_id": "G-TESTE", "br_ga4_api_secret": "segredo-de-teste"}


class TestAnaliseDeAcessos(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Route History")
		frappe.db.set_global(CHAVE_DO_PONTO, str(now_datetime() - timedelta(hours=8)))

	def tearDown(self):
		frappe.db.rollback()

	def _acesso(self, rota, horas):
		acesso = frappe.get_doc({"doctype": "Route History", "user": "Administrator", "route": rota})
		acesso.insert(ignore_permissions=True)
		acesso.db_set("creation", now_datetime() - timedelta(hours=horas), update_modified=False)

	def _rodar(self, configuracao=LIGADO, **resposta):
		resposta = resposta or {"return_value": SimpleNamespace(ok=True, status_code=204)}

		with mock.patch.dict(frappe.local.conf, configuracao):
			with mock.patch("requests.post", **resposta) as envio:
				enviar_acessos()

		return [pedido.kwargs["json"]["events"] for pedido in envio.call_args_list]

	def test_desligado_nao_chama_ninguem(self):
		self._acesso("List/Item/List", 5)

		self.assertEqual(self._rodar({"br_ga4_measurement_id": None, "br_ga4_api_secret": None}), [])

	def test_envia_uma_vez_so_e_deixa_o_recente_para_depois(self):
		self._acesso("List/Customer/List", 5)
		self._acesso("List/Item/List", 1)
		((evento,),) = self._rodar()

		self.assertEqual(evento["params"]["page_title"], "List/Customer")
		instante = evento["params"]["timestamp_micros"] / 1e6
		self.assertAlmostEqual(instante, time.time() - 5 * 3600, delta=60)
		self.assertEqual(self._rodar(), [])

	def test_primeira_rodada_nao_manda_o_passado(self):
		frappe.db.set_global(CHAVE_DO_PONTO, None)
		self._acesso("List/Item/List", 5)

		self.assertEqual(self._rodar(), [])

	def test_falha_de_rede_nao_grava_o_segredo_no_log(self):
		self._acesso("List/Item/List", 5)

		with mock.patch("frappe.log_error") as registro:
			self._rodar(side_effect=requests.ConnectionError("https://x/?api_secret=segredo-de-teste"))

		self.assertEqual(registro.call_args.kwargs["message"], "ConnectionError")

	def test_erro_de_banco_chega_ao_agendador(self):
		"""É o agendador que desfaz a transação e registra a falha: engolir o erro aqui perderia os acessos."""
		with mock.patch("frappe.get_all", side_effect=frappe.QueryTimeoutError):
			self.assertRaises(frappe.QueryTimeoutError, self._rodar)
