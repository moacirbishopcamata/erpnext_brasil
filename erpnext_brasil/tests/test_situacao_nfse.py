# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A ação que a tela oferece em cada estado da NFS-e. Teste-âncora: `test_a_tabela_inteira`."""

import unittest
from itertools import product
from types import SimpleNamespace

from erpnext_brasil.fiscal.documento.desfecho_nfse import (
	SITUACAO_AUTORIZADA,
	SITUACAO_CANCELADA,
	SITUACAO_NAO_PROCESSADA,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADA,
)
from erpnext_brasil.fiscal.documento.situacao_nfse import (
	SITUACAO_NAO_EMITIDA,
	AcaoNfse,
	acao_da_nfse,
	registro_atual,
)

SITUACOES = (
	SITUACAO_NAO_EMITIDA,
	SITUACAO_AUTORIZADA,
	SITUACAO_CANCELADA,
	SITUACAO_NAO_PROCESSADA,
	SITUACAO_PENDENTE,
	SITUACAO_REJEITADA,
)
SEM_NOTA = {SITUACAO_NAO_EMITIDA, SITUACAO_REJEITADA, SITUACAO_NAO_PROCESSADA}


class TestAcao(unittest.TestCase):
	def test_a_tabela_inteira(self):
		"""Emitir só na enviada que pode; cancelar e retomar também na cancelada, porque a nota sobrevive à fatura."""
		for situacao, docstatus, pode in product(SITUACOES, (0, 1, 2), (True, False)):
			esperada = AcaoNfse.NENHUMA

			if docstatus and situacao == SITUACAO_AUTORIZADA:
				esperada = AcaoNfse.CANCELAR
			elif docstatus and situacao == SITUACAO_PENDENTE:
				esperada = AcaoNfse.RETOMAR
			elif docstatus == 1 and pode and situacao in SEM_NOTA:
				esperada = AcaoNfse.EMITIR

			with self.subTest(situacao=situacao, docstatus=docstatus, pode=pode):
				self.assertIs(acao_da_nfse(situacao, docstatus, pode), esperada)


class TestRegistroAtual(unittest.TestCase):
	def atual(self, *situacoes):
		registros = [SimpleNamespace(situacao=s, ordem=i) for i, s in enumerate(situacoes)]
		escolhido = registro_atual(registros)

		return escolhido and (escolhido.situacao, escolhido.ordem)

	def test_a_nota_que_vale_ou_pode_valer_vence_as_recusas(self):
		self.assertEqual(self.atual(SITUACAO_REJEITADA, SITUACAO_AUTORIZADA), (SITUACAO_AUTORIZADA, 1))
		self.assertEqual(self.atual(SITUACAO_PENDENTE, SITUACAO_REJEITADA), (SITUACAO_PENDENTE, 0))
		self.assertEqual(self.atual(SITUACAO_REJEITADA, SITUACAO_CANCELADA), (SITUACAO_CANCELADA, 1))

	def test_so_com_recusas_vale_a_ultima(self):
		self.assertEqual(
			self.atual(SITUACAO_REJEITADA, SITUACAO_NAO_PROCESSADA), (SITUACAO_NAO_PROCESSADA, 1)
		)

	def test_sem_registro(self):
		self.assertIsNone(self.atual())


if __name__ == "__main__":
	unittest.main()
