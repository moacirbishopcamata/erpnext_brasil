# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Todo campo do app diz o que é, na tela e no banco. Campo novo sem descrição reprova aqui."""

import json
import unittest
from pathlib import Path

from erpnext_brasil.setup.campos import MAPAS, todos_os_campos
from erpnext_brasil.setup.descricoes import DESCRICOES, comentario_da_coluna

SEM_DADO = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading"}
DOCTYPES = Path(__file__).resolve().parent.parent / "registros_fiscais" / "doctype"


def _sem_descricao(dono: str, campos: list[dict]) -> set[str]:
	return {
		f"{dono}.{campo['fieldname']}"
		for campo in campos
		if campo["fieldtype"] not in SEM_DADO and not campo.get("description")
	}


class TestDescricoes(unittest.TestCase):
	def test_todo_campo_customizado_tem_descricao(self):
		faltam = set().union(*(_sem_descricao(d, campos) for d, campos in todos_os_campos().items()))

		self.assertEqual(sorted(faltam), [], "descreva em `setup/descricoes.py` ou na definição do campo")

	def test_todo_campo_dos_doctypes_do_app_tem_descricao(self):
		doctypes = [json.loads(a.read_text(encoding="utf-8")) for a in DOCTYPES.glob("*/*.json")]
		faltam = set().union(*(_sem_descricao(d["name"], d["fields"]) for d in doctypes))

		self.assertEqual(sorted(faltam), [])

	def test_nenhuma_descricao_ficou_sem_campo(self):
		usados = {
			campo["fieldname"]
			for mapa in MAPAS
			for campos in mapa().values()
			for campo in campos
			if not campo.get("description")
		}

		self.assertEqual(sorted(set(DESCRICOES) - usados), [])

	def test_a_descricao_escrita_no_campo_prevalece(self):
		campos = {campo["fieldname"]: campo for campo in todos_os_campos()["Shipment"]}

		self.assertEqual(campos["br_placa_mdfe"]["description"], "Sem hífen (ex.: ABC1D23).")

	def test_comentario_junta_rotulo_e_descricao_em_uma_linha(self):
		self.assertEqual(comentario_da_coluna("Frete", "Rateado\nna linha."), "Frete: Rateado na linha.")
		self.assertEqual(comentario_da_coluna("Frete", None), "Frete")
