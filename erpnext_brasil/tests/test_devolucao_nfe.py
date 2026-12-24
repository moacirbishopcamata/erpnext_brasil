# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução de venda, do lado puro.

Teste-âncora: `test_tributacao_diferente_da_venda_e_recusada`. A SEFAZ dispensa a devolução das regras de alíquota do IBS
e da CBS: a divergência seria **autorizada**, e só apareceria na apuração.
"""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from erpnext_brasil.fiscal.cfop import (
	FINALIDADE_COMERCIALIZACAO,
	FINALIDADE_INDUSTRIALIZACAO,
	cfop_devolucao_transferencia_entrada,
	cfop_devolucao_transferencia_saida,
	cfop_devolucao_venda,
)
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.devolucao import (
	CFOP_DE_DEVOLUCAO_DE_VENDA,
	DevolucaoInvalida,
	LinhaDaNota,
	conferir_cfop,
	conferir_espelho,
	conferir_quem_emite,
	identificacao_da_devolucao,
	pagamento_da_devolucao,
)
from erpnext_brasil.fiscal.documento.nfe import Identificacao, NFeInvalida, montar_ide
from erpnext_brasil.fiscal.natureza_operacao import natureza_da_devolucao

CHAVE = montar_chave("35", "2612", "11222333000181", "55", "1", "42", "1", "12345678")
VENDA = Identificacao(
	uf="35",
	municipio_fato_gerador="3550308",
	natureza_operacao="Devolucao de venda",
	serie="1",
	numero="43",
	codigo_numerico="87654321",
	emissao=datetime(2026, 12, 24, 10, tzinfo=timezone(timedelta(hours=-3))),
)
ORIGINAL = LinhaDaNota(
	"linha 1", Decimal(5), Decimal("500.00"), {"CST do ICMS": "00", "alíquota do ICMS": 18}
)


class TestIdentificacao(unittest.TestCase):
	def test_a_devolucao_e_entrada_com_a_nota_de_origem(self):
		ide = montar_ide(replace(VENDA, **identificacao_da_devolucao(CHAVE)), CHAVE)

		self.assertEqual((ide["tpNF"], ide["finNFe"], ide["NFref"]), ("0", "4", {"refNFe": CHAVE}))
		# No XSD, `NFref` só pode vir depois de `verProc`.
		self.assertEqual(list(ide)[-2:], ["verProc", "NFref"])

	def test_a_venda_nao_leva_referencia(self):
		self.assertNotIn("NFref", montar_ide(VENDA, CHAVE))

	def test_finalidade_e_referencia_so_andam_juntas(self):
		for campos in ({"finalidade": "4"}, {"nota_devolvida": CHAVE}):
			with self.subTest(campos), self.assertRaises(NFeInvalida):
				replace(VENDA, **campos).validar()

	def test_chave_de_origem_com_digito_errado_e_recusada(self):
		errada = CHAVE[:-1] + str((int(CHAVE[-1]) + 1) % 10)

		with self.assertRaises(ValueError):
			replace(VENDA, **identificacao_da_devolucao(errada)).validar()

	def test_o_pagamento_e_sem_pagamento(self):
		(detalhe,) = pagamento_da_devolucao()["pag"]["detPag"]

		self.assertEqual((detalhe["tPag"], detalhe["vPag"]), ("90", "0.00"))


class TestQuemEmite(unittest.TestCase):
	def test_o_contribuinte_emite_a_propria_nota(self):
		with self.assertRaisesRegex(DevolucaoInvalida, "emitida por ele"):
			conferir_quem_emite("1")

		for indicador in ("2", "9"):
			conferir_quem_emite(indicador)


class TestCfop(unittest.TestCase):
	def test_todo_cfop_determinado_para_a_volta_e_aceito(self):
		determinados = {
			funcao(estado, propria)
			for funcao in (cfop_devolucao_venda, cfop_devolucao_transferencia_saida)
			for estado in (True, False)
			for propria in (True, False)
		}

		self.assertEqual(determinados, CFOP_DE_DEVOLUCAO_DE_VENDA)

	def test_transferencia_devolvida(self):
		self.assertEqual(cfop_devolucao_transferencia_saida(True, True), "1208")
		self.assertEqual(cfop_devolucao_transferencia_saida(False, False), "2209")
		self.assertEqual(cfop_devolucao_transferencia_entrada(True, FINALIDADE_INDUSTRIALIZACAO), "5208")
		self.assertEqual(cfop_devolucao_transferencia_entrada(False, FINALIDADE_COMERCIALIZACAO), "6209")

	def test_cfop_de_venda_e_recusado(self):
		for cfop in ("5102", "6108", ""):
			with self.subTest(cfop), self.assertRaisesRegex(DevolucaoInvalida, "não é de devolução"):
				conferir_cfop(cfop, "3", "linha 1")

	def test_o_mei_tem_lista_propria(self):
		conferir_cfop("1202", "4", "linha 1")
		conferir_cfop("1201", "3", "linha 1")

		with self.assertRaisesRegex(DevolucaoInvalida, "MEI"):
			conferir_cfop("1201", "4", "linha 1")


class TestEspelho(unittest.TestCase):
	def test_devolucao_parcial_com_a_mesma_tributacao(self):
		conferir_espelho(replace(ORIGINAL, quantidade=Decimal(2), valor=Decimal(200)), ORIGINAL)

	def test_vazio_e_zero_dizem_o_mesmo(self):
		vazia = replace(ORIGINAL, tributacao={"alíquota do IPI": None})
		conferir_espelho(vazia, replace(ORIGINAL, tributacao={"alíquota do IPI": 0.0}))

	def test_tributacao_diferente_da_venda_e_recusada(self):
		mudada = replace(ORIGINAL, tributacao={**ORIGINAL.tributacao, "alíquota do ICMS": 12})

		with self.assertRaisesRegex(DevolucaoInvalida, "alíquota do ICMS era 18 e está 12"):
			conferir_espelho(mudada, ORIGINAL)

	def test_cst_zero_nao_e_o_mesmo_que_cst_vazio(self):
		sem_cst = replace(ORIGINAL, tributacao={**ORIGINAL.tributacao, "CST do ICMS": None})

		with self.assertRaisesRegex(DevolucaoInvalida, "CST do ICMS era 00 e está vazio"):
			conferir_espelho(sem_cst, ORIGINAL)

	def test_nao_devolve_mais_do_que_vendeu(self):
		for campos in ({"quantidade": Decimal(6)}, {"valor": Decimal("500.02")}):
			with self.subTest(campos), self.assertRaisesRegex(DevolucaoInvalida, "mais do que"):
				conferir_espelho(replace(ORIGINAL, **campos), ORIGINAL)

	def test_credito_sem_mercadoria_nao_e_devolucao(self):
		with self.assertRaisesRegex(DevolucaoInvalida, "não tem quantidade"):
			conferir_espelho(replace(ORIGINAL, quantidade=Decimal(0)), ORIGINAL)


class TestNatureza(unittest.TestCase):
	def test_um_cfop_tem_descricao_propria_e_varios_tem_a_geral(self):
		self.assertEqual(natureza_da_devolucao({"1202"}), "Devolucao de venda de mercadoria de terceiros")
		self.assertEqual(natureza_da_devolucao({"1201", "1202"}), "Devolucao de venda")
		self.assertEqual(natureza_da_devolucao({"5201", "5202"}), "Devolucao de compra")
		self.assertEqual(natureza_da_devolucao(set()), "")


if __name__ == "__main__":
	unittest.main()
