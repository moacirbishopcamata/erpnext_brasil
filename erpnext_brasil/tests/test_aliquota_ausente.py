# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Alíquota vazia de IBS e CBS: o Frappe a entrega como zero, e só a tabela oficial diz se o zero é o certo.

Os códigos, indicadores e reduções abaixo são os da tabela publicada pela SVRS, lida em 2026-12-26.
"""

import unittest
from dataclasses import replace

from erpnext_brasil.fiscal.codigos.classificacao import ClassificacaoTributaria, CstIbsCbs
from erpnext_brasil.fiscal.codigos.repositorio import RepositorioEmMemoria
from erpnext_brasil.fiscal.impostos.aliquota_ausente import problemas_de_aliquota
from erpnext_brasil.fiscal.impostos.apuracao import Operacao
from erpnext_brasil.integracao.mapeamento import item_fiscal_de_linha, operacao_de_documento


def _classe(codigo: str, tipo: str = "Padrão", ibs: str = "0", cbs: str = "0") -> ClassificacaoTributaria:
	return ClassificacaoTributaria(codigo, codigo[:3], codigo, "", tipo, ibs, cbs)


TABELA = RepositorioEmMemoria(
	cst={
		cst: CstIbsCbs(cst, cst, {"ind_gIBSCBS": exige})
		for cst, exige in {"000": "1", "200": "1", "400": "0", "410": "0", "510": "1", "550": "1"}.items()
	},
	classificacoes={
		classe.codigo: classe
		for classe in (
			_classe("000001"),
			_classe("200002", ibs="100", cbs="100"),
			_classe("200025", ibs="60", cbs="100"),
			_classe("200028", ibs="60", cbs="60"),
			_classe("400001"),
			_classe("410004", "Sem alíquota"),
			_classe("510001", "Sem Alíquota"),
			_classe("550001", "Sem aliquota"),
		)
	},
)
SEM_TABELA = RepositorioEmMemoria()
NORMAL = Operacao(ano=2027, crt="3")


def linha(classe: str, uf=0, mun=0, cbs=0):
	"""A linha como `as_dict()` a entrega: percentual vazio é `0`, e não `None`."""
	return item_fiscal_de_linha(
		{
			"net_amount": 1000,
			"br_cst_ibs_cbs": classe[:3],
			"br_cclasstrib": classe,
			"br_aliquota_ibs_uf": uf,
			"br_aliquota_ibs_mun": mun,
			"br_aliquota_cbs": cbs,
		}
	)


def problemas(item, operacao=NORMAL, tabela=TABELA) -> list[str]:
	return problemas_de_aliquota([item], operacao, tabela)


class TestAliquotaVaziaRecusada(unittest.TestCase):
	def test_reducao_parcial_sem_aliquota(self):
		mensagem = "".join(problemas(linha("200028")))

		self.assertRegex(mensagem, "Item 1: .*IBS estadual, IBS municipal, CBS em .*200028")

	def test_so_o_que_falta_e_apontado(self):
		self.assertRegex("".join(problemas(linha("200028", 0.02, 0.02))), r"alíquota de CBS\b")
		self.assertNotIn("IBS estadual", "".join(problemas(linha("200028", 0.02, 0.02))))

	def test_reducao_total_de_um_tributo_nao_libera_o_outro(self):
		"""Prouni (200025): CBS reduzida a zero, IBS só em 60%."""
		mensagem = "".join(problemas(linha("200025")))

		self.assertIn("IBS estadual, IBS municipal", mensagem)
		self.assertNotIn("CBS em", mensagem)
		self.assertEqual(problemas(linha("200025", 0.02, 0.02)), [])

	def test_sem_classificacao_pede_a_classificacao(self):
		self.assertIn("cClassTrib", "".join(problemas(linha(""))))

	def test_integral_sem_regime_cadastrado_pede_o_regime(self):
		self.assertIn("regime tributário", "".join(problemas(linha("000001"), replace(NORMAL, crt=""))))

	def test_sem_a_tabela_ninguem_sabe_se_o_zero_e_o_certo(self):
		for classe in ("200028", "410004"):
			with self.subTest(classe):
				self.assertIn("importe", "".join(problemas(linha(classe), tabela=SEM_TABELA)).lower())

	def test_cada_item_e_numerado(self):
		itens = [linha("000001"), linha("200028"), linha("200028")]
		mensagens = problemas_de_aliquota(itens, NORMAL, TABELA)

		self.assertEqual([m[:6] for m in mensagens], ["Item 2", "Item 3"])


class TestZeroLegitimo(unittest.TestCase):
	def test_a_tabela_diz_que_nao_ha_aliquota(self):
		casos = {
			"isenção": "400001",
			"exportação": "410004",
			"diferimento": "510001",
			"suspensão": "550001",
			"redução de 100%": "200002",
		}
		for nome, classe in casos.items():
			with self.subTest(nome):
				self.assertEqual(problemas(linha(classe)), [])

	def test_integral_do_regime_normal_usa_a_aliquota_do_ano(self):
		self.assertEqual(problemas(linha("000001"), tabela=SEM_TABELA), [])

	def test_aliquota_informada_dispensa_a_tabela(self):
		self.assertEqual(problemas(linha("200028", 0.02, 0.02, 4.16), tabela=SEM_TABELA), [])

	def test_antes_da_cobranca_nada_e_exigido(self):
		for data in ("2026-12-31", "2027-02-28"):
			with self.subTest(data):
				operacao = operacao_de_documento({"posting_date": data, "crt_empresa": "3"})
				self.assertEqual(problemas(linha("200028"), operacao), [])

	def test_marco_e_a_fronteira(self):
		operacao = operacao_de_documento({"posting_date": "2027-03-01", "crt_empresa": "3"})

		self.assertTrue(problemas(linha("200028"), operacao))

	def test_quem_recolhe_no_das_nao_informa_a_aliquota_regular(self):
		"""O optante (CRT 1) e o MEI (CRT 4) não têm `gIBSCBS`; no excesso de sublimite (CRT 2), só a CBS está no DAS."""
		for crt in ("1", "4"):
			with self.subTest(crt):
				self.assertEqual(problemas(linha("200028"), replace(NORMAL, crt=crt)), [])

		self.assertNotIn("CBS em", "".join(problemas(linha("200028"), replace(NORMAL, crt="2"))))
		self.assertEqual(problemas(linha("200028", 0.02, 0.02), replace(NORMAL, crt="2")), [])

	def test_optante_no_regime_regular_informa(self):
		self.assertTrue(problemas(linha("200028"), replace(NORMAL, crt="1", regime_ibs_cbs="1")))


if __name__ == "__main__":
	unittest.main()
