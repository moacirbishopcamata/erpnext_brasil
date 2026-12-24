# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cálculo puro do relatório "Lacunas de Numeracao" (`fiscal/relatorio_numeracao.py`).

Teste-âncora: `test_rejeitado_nao_fecha_o_numero`. Um número rejeitado foi consumido e não existe na SEFAZ: se o
relatório o desse por resolvido, a lacuna passaria sem inutilização.
"""

import random
import unittest

from erpnext_brasil.fiscal.relatorio_numeracao import DESFECHOS_QUE_FECHAM, faixas_sem_desfecho


class TestFaixasSemDesfecho(unittest.TestCase):
	def test_serie_sem_lacuna_devolve_vazio(self):
		self.assertEqual(faixas_sem_desfecho(3, {1: {"Autorizado"}, 2: {"Autorizado"}, 3: {"Denegado"}}), [])

	def test_numero_sem_registro_e_lacuna(self):
		faixas = faixas_sem_desfecho(3, {1: {"Autorizado"}, 3: {"Autorizado"}})

		self.assertEqual(faixas, [{"inicio": 2, "fim": 2, "motivo": "Sem registro", "quantidade": 1}])

	def test_numeros_consecutivos_viram_uma_faixa(self):
		faixas = faixas_sem_desfecho(6, {1: {"Autorizado"}, 6: {"Autorizado"}})

		self.assertEqual(faixas, [{"inicio": 2, "fim": 5, "motivo": "Sem registro", "quantidade": 4}])

	def test_rejeitado_nao_fecha_o_numero(self):
		faixas = faixas_sem_desfecho(2, {1: {"Autorizado"}, 2: {"Rejeitado"}})

		self.assertEqual(faixas[0]["motivo"], "Só rejeitado")

	def test_autorizado_depois_de_rejeitado_fecha(self):
		self.assertEqual(faixas_sem_desfecho(1, {1: {"Rejeitado", "Autorizado"}}), [])

	def test_cancelado_e_denegado_fecham(self):
		self.assertEqual(faixas_sem_desfecho(2, {1: {"Cancelado"}, 2: {"Denegado"}}), [])

	def test_pendente_e_apontado_como_pendente(self):
		self.assertEqual(faixas_sem_desfecho(1, {1: {"Pendente"}})[0]["motivo"], "Pendente")

	def test_motivos_diferentes_nao_se_fundem(self):
		faixas = faixas_sem_desfecho(3, {2: {"Rejeitado"}})

		self.assertEqual(
			[(f["inicio"], f["fim"], f["motivo"]) for f in faixas],
			[
				(1, 1, "Sem registro"),
				(2, 2, "Só rejeitado"),
				(3, 3, "Sem registro"),
			],
		)

	def test_numero_acima_do_contador_e_ignorado(self):
		self.assertEqual(faixas_sem_desfecho(1, {1: {"Autorizado"}, 99: set()}), [])

	def test_inutilizacao_sem_resposta_aparece_como_pendente_e_a_aceita_some(self):
		pendentes = ((5, 6), (9, 9))
		faixas = faixas_sem_desfecho(9, {9: {"Rejeitado"}}, inutilizadas=((2, 3),), pendentes=pendentes)

		self.assertEqual(
			[(f["inicio"], f["fim"], f["motivo"]) for f in faixas],
			[
				(1, 1, "Sem registro"),
				(4, 4, "Sem registro"),
				(5, 6, "Inutilização pendente"),
				(7, 8, "Sem registro"),
				(9, 9, "Inutilização pendente"),
			],
		)

	def test_pendente_nao_reabre_numero_que_ja_tem_desfecho(self):
		self.assertEqual(faixas_sem_desfecho(1, {1: {"Autorizado"}}, pendentes=((1, 1),)), [])

	def test_contador_zero_nao_tem_lacuna(self):
		self.assertEqual(faixas_sem_desfecho(0, {}), [])


class TestFaixasInutilizadas(unittest.TestCase):
	def test_faixa_inutilizada_deixa_de_ser_lacuna(self):
		self.assertEqual(
			faixas_sem_desfecho(5, {1: {"Autorizado"}, 5: {"Autorizado"}}, inutilizadas=((2, 4),)), []
		)

	def test_faixa_parcial_deixa_o_resto_como_candidato(self):
		faixas = faixas_sem_desfecho(5, {1: {"Autorizado"}, 5: {"Autorizado"}}, inutilizadas=((2, 3),))

		self.assertEqual([(f["inicio"], f["fim"]) for f in faixas], [(4, 4)])

	def test_inutilizada_no_meio_separa_as_faixas_de_mesmo_motivo(self):
		faixas = faixas_sem_desfecho(5, {1: {"Autorizado"}, 5: {"Autorizado"}}, inutilizadas=((3, 3),))

		self.assertEqual([(f["inicio"], f["fim"]) for f in faixas], [(2, 2), (4, 4)])


def numero_a_numero(ultimo, situacoes, primeiro, inutilizadas) -> dict[int, str]:
	"""A regra dita sem atalho: o motivo de cada número que não fechou."""
	motivos = {}

	for numero in range(primeiro, ultimo + 1):
		if any(de <= numero <= ate for de, ate in inutilizadas):
			continue

		vistas = situacoes.get(numero, set())

		if not vistas & DESFECHOS_QUE_FECHAM:
			rejeitado = "Só rejeitado" if vistas else "Sem registro"
			motivos[numero] = "Pendente" if "Pendente" in vistas else rejeitado

	return motivos


class TestFaixasSemPercorrerTudo(unittest.TestCase):
	def test_da_o_mesmo_que_numero_a_numero(self):
		sorteio = random.Random(20261222)
		opcoes = [set(), {"Autorizado"}, {"Rejeitado"}, {"Pendente"}, {"Rejeitado", "Autorizado"}]

		for _ in range(500):
			ultimo, primeiro = sorteio.randint(0, 25), sorteio.randint(1, 8)
			conhecidos = sorteio.sample(range(1, 31), sorteio.randint(0, 20))
			situacoes = {numero: sorteio.choice(opcoes) for numero in conhecidos}
			inicios = [sorteio.randint(1, 28) for _ in range(sorteio.randint(0, 3))]
			inutilizadas = tuple((inicio, inicio + sorteio.randint(0, 6)) for inicio in inicios)
			faixas = faixas_sem_desfecho(ultimo, situacoes, primeiro, inutilizadas)
			abertas = {n: f["motivo"] for f in faixas for n in range(f["inicio"], f["fim"] + 1)}

			self.assertEqual(abertas, numero_a_numero(ultimo, situacoes, primeiro, inutilizadas))
			self.assertEqual(sum(f["quantidade"] for f in faixas), len(abertas))

	def test_contador_no_maximo_do_leiaute_responde_na_hora(self):
		(faixa,) = faixas_sem_desfecho(999_999_999, {1: {"Autorizado"}})

		self.assertEqual((faixa["inicio"], faixa["fim"]), (2, 999_999_999))


if __name__ == "__main__":
	unittest.main()
