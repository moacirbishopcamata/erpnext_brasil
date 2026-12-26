# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Quem é o tomador da NFS-e: o cliente da fatura ou a operadora de saúde que a paga.

Teste-âncora: `test_a_operadora_que_paga_tudo_e_a_tomadora`.
"""

import unittest
from dataclasses import replace
from decimal import Decimal as D

from erpnext_brasil.fiscal.documento.dps_dados import DpsInvalida
from erpnext_brasil.fiscal.documento.tomador_do_servico import (
	LinhaCobrada,
	conferir_documento_da_operadora,
	quem_paga,
)

PACIENTE = "Maria"
PARTICULAR = LinhaCobrada("Consulta", D("100.00"))
COBERTA = LinhaCobrada("Hemograma", D("100.00"), D("100.00"), "Saúde SA", "Cliente Saúde SA")


class TestQuemPaga(unittest.TestCase):
	def recusa(self, linhas, trecho, cliente=PACIENTE):
		with self.assertRaisesRegex(DpsInvalida, trecho) as recusa:
			quem_paga(cliente, linhas)

		self.assertEqual(recusa.exception.campo, "tomador")

	def test_sem_convenio_e_o_cliente_da_fatura(self):
		# A operadora escolhida sem valor coberto não paga nada.
		for linhas in ([PARTICULAR], [replace(COBERTA, coberto=D(0))], []):
			with self.subTest(linhas):
				self.assertEqual(quem_paga(PACIENTE, linhas), PACIENTE)

	def test_a_operadora_que_paga_tudo_e_a_tomadora(self):
		cortesia = LinhaCobrada("Retorno", D(0))

		self.assertEqual(quem_paga(PACIENTE, [COBERTA, COBERTA, cortesia]), "Cliente Saúde SA")

	def test_o_centavo_do_arredondamento_nao_divide_a_conta(self):
		self.assertEqual(quem_paga(PACIENTE, [replace(COBERTA, coberto=D("99.995"))]), "Cliente Saúde SA")

	def test_fatura_ja_em_nome_da_operadora(self):
		self.assertEqual(quem_paga("Cliente Saúde SA", [COBERTA, PARTICULAR]), "Cliente Saúde SA")

	def test_conta_dividida_e_recusada_com_os_valores(self):
		self.recusa([replace(COBERTA, coberto=D("80.00"))], "Saúde SA.*80,00 de 100,00")
		self.recusa([COBERTA, PARTICULAR], "100,00 de 200,00.*em separado")

	def test_duas_operadoras_sao_recusadas(self):
		outra = replace(COBERTA, operadora="Vida SA", cliente_da_operadora="Cliente Vida SA")

		self.recusa([COBERTA, outra], "Saúde SA e Vida SA")

	def test_operadora_que_nao_se_identifica_e_recusada(self):
		self.recusa([replace(COBERTA, operadora="", cliente_da_operadora="")], "Hemograma.*operadora")
		self.recusa([replace(COBERTA, cliente_da_operadora="")], "Saúde SA não tem cliente")


class TestDocumentoDaOperadora(unittest.TestCase):
	def test_precisa_de_cnpj(self):
		conferir_documento_da_operadora("Saúde SA", "04.252.011/0001-10")

		for documento in ("", "529.982.247-25"):
			with self.subTest(documento), self.assertRaisesRegex(DpsInvalida, "Saúde SA.*CNPJ"):
				conferir_documento_da_operadora("Saúde SA", documento)


if __name__ == "__main__":
	unittest.main()
