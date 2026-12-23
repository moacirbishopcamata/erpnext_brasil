# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que vai ao Google Analytics: tipo de tela sim, registro e usuário não."""

import json
import unittest

from erpnext_brasil.sistema.ga4 import corpos_dos_acessos, identificador_anonimo, tela_da_rota


class TestTelaDaRota(unittest.TestCase):
	def test_guarda_so_o_tipo_de_tela(self):
		casos = {
			"List/Sales Invoice/List": "List/Sales Invoice",
			"Form/Customer/Fulano de Tal": "Form/Customer",
			"print/Sales Invoice/ACC-SINV-2026-00001": "print/Sales Invoice",
			"query-report/Notas por Situacao?company=Empresa": "query-report/Notas por Situacao",
			"Workspaces/private/Salário do Fulano": "Workspaces",
			"dashboard-view/Painel do Fulano": "dashboard-view",
			"navegador-de-estoque": "navegador-de-estoque",
		}

		for rota, tela in casos.items():
			with self.subTest(rota=rota):
				self.assertEqual(tela_da_rota(rota), tela)

	def test_rota_vazia_nao_e_tela(self):
		for rota in (None, "", "/", "?x=1"):
			self.assertIsNone(tela_da_rota(rota))


class TestCorpos(unittest.TestCase):
	def test_nao_leva_usuario_nem_registro(self):
		(corpo,) = corpos_dos_acessos([("fulano@exemplo.test", "Form/Customer/Beltrano", 1.5)], "s")
		texto = json.dumps(corpo)

		self.assertNotIn("fulano", texto)
		self.assertNotIn("Beltrano", texto)
		self.assertEqual(corpo["events"][0]["params"]["timestamp_micros"], 1_500_000)

	def test_no_maximo_25_eventos_e_um_usuario_por_pedido(self):
		acessos = [("a", "List/Item/List", n) for n in range(30)] + [("b", "List/Item/List", 1)]

		self.assertEqual([len(c["events"]) for c in corpos_dos_acessos(acessos, "s")], [25, 5, 1])

	def test_identificador_e_estavel_e_depende_do_segredo(self):
		self.assertEqual(identificador_anonimo("a", "s"), identificador_anonimo("a", "s"))
		self.assertNotEqual(identificador_anonimo("a", "s"), identificador_anonimo("b", "s"))
		self.assertNotEqual(identificador_anonimo("a", "s"), identificador_anonimo("a", "outro"))
		self.assertRegex(identificador_anonimo("a", "s"), r"^[1-9]\d*\.[1-9]\d*$")


if __name__ == "__main__":
	unittest.main()
