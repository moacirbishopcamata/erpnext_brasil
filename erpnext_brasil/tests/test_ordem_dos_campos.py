# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A seção de cada campo não pode depender do banco.

O Frappe lê os Custom Fields com `order_by="idx"`, e dois campos com o mesmo `insert_after` saem na ordem que o banco der.
Se um deles puxa uma cadeia com seções, o outro vai parar depois dela: no MariaDB, a natureza da operação da fatura caía na
seção do ICMS do CT-e, e no PostgreSQL ficava no lugar.
"""

import unittest

from erpnext_brasil.setup.campos import todos_os_campos

QUEBRAS = ("Section Break", "Tab Break")


def _posicionados(campos: list[dict]) -> list[str]:
	"""O laço de `frappe.model.meta._update_field_order_based_on_insert_after`, lido no Frappe 16.

	Os campos padrão entram só como âncoras, uma por `insert_after` que não é nosso.
	"""
	nossos = {campo["fieldname"] for campo in campos}
	apos: dict[str, list[str]] = {}

	for campo in campos:
		apos.setdefault(campo["insert_after"], []).append(campo["fieldname"])

	ordem = sorted(alvo for alvo in apos if alvo not in nossos)
	repetir = True

	while repetir:
		repetir = False

		for alvo in [a for a in apos if a in ordem]:
			posicao = ordem.index(alvo) + 1
			ordem[posicao:posicao] = apos.pop(alvo)
			repetir = True

	return ordem


def _secoes(campos: list[dict]) -> dict[str, str]:
	"""`{campo: seção}`. A âncora padrão conta como seção, porque a dela não muda."""
	tipos = {campo["fieldname"]: campo["fieldtype"] for campo in campos}
	secoes, atual = {}, ""

	for nome in _posicionados(campos):
		if tipos.get(nome, QUEBRAS[0]) in QUEBRAS:
			atual = nome
		else:
			secoes[nome] = atual

	return secoes


class TestOrdemDosCampos(unittest.TestCase):
	def test_a_simulacao_acusa_o_defeito_que_motivou_o_teste(self):
		campos = [
			{"fieldname": "a", "fieldtype": "Data", "insert_after": "padrao"},
			{"fieldname": "b", "fieldtype": "Data", "insert_after": "a"},
			{"fieldname": "c", "fieldtype": "Data", "insert_after": "a"},
			{"fieldname": "secao", "fieldtype": "Section Break", "insert_after": "c"},
		]

		self.assertEqual(_secoes(campos)["b"], "padrao")
		self.assertEqual(_secoes(campos[::-1])["b"], "secao")

	def test_nenhum_campo_muda_de_secao_com_a_ordem_que_o_banco_devolve(self):
		for doctype, declarados in todos_os_campos().items():
			# Declarado duas vezes, vale o último: é o que a instalação grava.
			campos = list({campo["fieldname"]: campo for campo in declarados}.values())
			direta, inversa = _secoes(campos), _secoes(campos[::-1])
			mudam = {c: (direta[c], inversa.get(c)) for c in direta if direta[c] != inversa.get(c)}

			with self.subTest(doctype=doctype):
				self.assertEqual(mudam, {})


if __name__ == "__main__":
	unittest.main()
