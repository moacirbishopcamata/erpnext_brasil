# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O modal aéreo do CT-e e do MDF-e: grupo, recusas e encaixe no documento."""

import unittest
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal import codigos_de_erro as codigos
from erpnext_brasil.fiscal.cte import CteInvalido
from erpnext_brasil.fiscal.cte_aereo import (
	MANUSEIOS,
	MANUSEIOS_COM_OBSERVACAO,
	AereoCte,
	ArtigoPerigoso,
	montar_aereo,
)
from erpnext_brasil.fiscal.cte_montagem import QuantidadeCarga
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.mdfe import MdfeInvalido
from erpnext_brasil.fiscal.mdfe_aereo import AereoMdfe
from erpnext_brasil.fiscal.mdfe_aereo import montar_aereo as montar_no_mdfe
from erpnext_brasil.fiscal.modal_comum import ModalInvalido, data
from erpnext_brasil.tests import test_cte_montagem, test_mdfe_montagem


def do_cte(**mudancas) -> AereoCte:
	base = dict(
		previsao_entrega=date(2026, 10, 5),
		classe_tarifa="G",
		valor_tarifa=Decimal("12.5"),
		dimensoes="120x80x100",
	)

	return AereoCte(**{**base, **mudancas})


def completo() -> AereoCte:
	return do_cte(
		minuta="000000123",
		conhecimento="957-1234567 5",
		codigo_tarifa="GCR",
		manuseios=("02", "03"),
		artigos_perigosos=(
			ArtigoPerigoso("1845", 2, Decimal("10.5"), "1"),
			ArtigoPerigoso("nd", "1", Decimal("3"), "5"),
		),
	)


def do_mdfe(**mudancas) -> AereoMdfe:
	base = dict(
		nacionalidade="PR",
		matricula="ABC",
		voo="AB1234",
		aerodromo_embarque="pvh",
		aerodromo_destino="SBMN",
		data_voo="2026-10-04",
	)

	return AereoMdfe(**{**base, **mudancas})


class TestGrupoDoCte(unittest.TestCase):
	def _recusa(self, campo: str, trecho: str, ausente: bool = False, **mudancas):
		with self.assertRaises(ModalInvalido) as erro:
			montar_aereo(do_cte(**mudancas))

		self.assertEqual((erro.exception.campo, erro.exception.ausente), (campo, ausente))
		self.assertIn(trecho, str(erro.exception))

	def test_o_grupo_completo_na_ordem_do_esquema(self):
		grupo = montar_aereo(completo())

		self.assertEqual(list(grupo), ["nMinu", "nOCA", "dPrevAereo", "natCarga", "tarifa", "peri"])
		self.assertEqual(grupo["nOCA"], "95712345675")
		self.assertEqual(grupo["dPrevAereo"], "2026-10-05")
		self.assertEqual(grupo["natCarga"], {"xDime": "120X80X100", "cInfManu": ["02", "03"]})
		self.assertEqual(grupo["tarifa"], {"CL": "G", "cTar": "GCR", "vTar": "12.50"})
		self.assertEqual(
			grupo["peri"],
			[
				{"nONU": "1845", "qTotEmb": "2", "infTotAP": {"qTotProd": "10.5000", "uniAP": "1"}},
				{"nONU": "ND", "qTotEmb": "1", "infTotAP": {"qTotProd": "3.0000", "uniAP": "5"}},
			],
		)

	def test_o_minimo_nao_leva_opcional_vazio(self):
		self.assertEqual(
			montar_aereo(do_cte(dimensoes="")),
			{"dPrevAereo": "2026-10-05", "natCarga": "", "tarifa": {"CL": "G", "vTar": "12.50"}},
		)

	def test_tarifa_zero_so_na_minima(self):
		self.assertEqual(
			montar_aereo(do_cte(classe_tarifa="M", valor_tarifa=0))["tarifa"], {"CL": "M", "vTar": "0.00"}
		)

		for classe in ("G", "E"):
			with self.subTest(classe):
				self._recusa("valor_tarifa", "tarifa mínima", True, classe_tarifa=classe, valor_tarifa=0)

	def test_digito_do_conhecimento_e_o_resto_por_sete(self):
		"""1234567 % 7 = 5. O 6 no fim é erro de digitação."""
		self._recusa("conhecimento", "deveria ser 5", conhecimento="95712345676")
		self._recusa("conhecimento", "11 dígitos", conhecimento="9571234567")

	def test_manuseio_que_pede_observacao_e_recusado_com_o_motivo(self):
		self.assertFalse(set(MANUSEIOS) & set(MANUSEIOS_COM_OBSERVACAO))

		for codigo in MANUSEIOS_COM_OBSERVACAO:
			with self.subTest(codigo):
				self._recusa("manuseios", "observações", manuseios=("03", codigo))

		self._recusa("manuseios", "código de manuseio", manuseios=("16",))

	def test_dado_ausente_ou_invalido_e_nomeado(self):
		self._recusa("previsao_entrega", "prevista", True, previsao_entrega=None)
		self._recusa("previsao_entrega", "não é uma data", previsao_entrega="05/10/2026")
		self._recusa("classe_tarifa", "classe", True, classe_tarifa="")
		self._recusa("dimensoes", "120X80X100", dimensoes="120 x 80")
		self._recusa("minuta", "9 dígitos", minuta="12")

	def test_artigo_perigoso_incompleto_diz_qual_linha(self):
		certo = ArtigoPerigoso("1845", 2, Decimal(1), "1")

		for errado, trecho, ausente in (
			(ArtigoPerigoso("18", 2, Decimal(1), "1"), "ONU do artigo perigoso 2", False),
			(ArtigoPerigoso("1845", 0, Decimal(1), "1"), "volumes do artigo perigoso 2", False),
			(ArtigoPerigoso("1845", 2, Decimal(0), "1"), "quantidade do artigo perigoso 2", True),
			(ArtigoPerigoso("1845", 2, Decimal(1), ""), "unidade do artigo perigoso 2", True),
		):
			with self.subTest(trecho):
				self._recusa("artigos_perigosos[2]", trecho, ausente, artigos_perigosos=(certo, errado))


class TestGrupoDoMdfe(unittest.TestCase):
	def test_os_seis_campos_na_ordem(self):
		self.assertEqual(
			list(montar_no_mdfe(do_mdfe()).items()),
			[
				("nac", "PR"),
				("matr", "ABC"),
				("nVoo", "AB1234"),
				("cAerEmb", "PVH"),
				("cAerDes", "SBMN"),
				("dVoo", "2026-10-04"),
			],
		)

	def test_todos_sao_obrigatorios(self):
		for campo in (
			"nacionalidade",
			"matricula",
			"voo",
			"aerodromo_embarque",
			"aerodromo_destino",
			"data_voo",
		):
			with self.subTest(campo), self.assertRaises(ModalInvalido) as erro:
				montar_no_mdfe(do_mdfe(**{campo: ""}))

			self.assertEqual((erro.exception.campo, erro.exception.ausente), (campo, True))

	def test_aerodromo_e_voo_fora_do_formato(self):
		for campo, valor in (("aerodromo_embarque", "PORTO"), ("aerodromo_destino", "P1-"), ("voo", "AB1")):
			with self.subTest(campo), self.assertRaises(ModalInvalido) as erro:
				montar_no_mdfe(do_mdfe(**{campo: valor}))

			self.assertFalse(erro.exception.ausente)


class TestData(unittest.TestCase):
	def test_fora_do_seculo_do_esquema(self):
		for valor in ("1999-12-31", "2100-01-01"):
			with self.subTest(valor), self.assertRaises(ModalInvalido):
				data(valor, "d", "a data")

		self.assertEqual(data("2024-02-29", "d", "a data"), "2024-02-29")


class TestNoCte(unittest.TestCase):
	def _montar(self, aereo=None, **mudancas):
		arvore, _ = test_cte_montagem._montar(modal="02", rntrc="", aereo=aereo or do_cte(), **mudancas)

		return arvore["CTe"]["infCte"]

	def _recusa(self, campo: str, codigo: int, **mudancas):
		with self.assertRaises(CteInvalido) as erro:
			test_cte_montagem._montar(**{"modal": "02", "rntrc": "", **mudancas})

		self.assertEqual((erro.exception.campo, erro.exception.codigo), (campo, codigo))

	def test_so_o_grupo_aereo_vai_no_documento(self):
		info = self._montar()

		self.assertEqual(info["ide"]["modal"], "02")
		self.assertEqual(list(info["infCTeNorm"]["infModal"]), ["@versaoModal", "aereo"])

	def test_sem_dimensoes_a_cubagem_e_obrigatoria(self):
		sem_dimensoes = do_cte(dimensoes="")
		self._recusa("aereo.dimensoes", codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE, aereo=sem_dimensoes)

		cubagem = QuantidadeCarga(unidade="00", tipo_medida="CUBAGEM", quantidade=Decimal("0.96"))
		info = self._montar(sem_dimensoes, carga=test_cte_montagem._carga(quantidades=(cubagem,)))
		xml = para_xml({"aereo": info["infCTeNorm"]["infModal"]["aereo"]})
		self.assertIn(
			"</dPrevAereo><natCarga></natCarga><tarifa>", xml, "o esquema exige o grupo, mesmo vazio"
		)

	def test_dados_e_modal_tem_de_combinar(self):
		self._recusa("aereo", codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE)
		self._recusa("aereo", codigos.DOCUMENTO_CTE_DADO_INVALIDO, modal="01", aereo=do_cte())

	def test_a_recusa_do_grupo_nomeia_o_campo(self):
		self._recusa(
			"aereo.classe_tarifa",
			codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE,
			aereo=do_cte(classe_tarifa=""),
		)


class TestNoMdfe(unittest.TestCase):
	def test_so_o_grupo_aereo_vai_no_documento(self):
		arvore, _ = test_mdfe_montagem._montar(modal="2", rntrc="", veiculo_tracao=None, aereo=do_mdfe())
		info = arvore["MDFe"]["infMDFe"]

		self.assertEqual(info["ide"]["modal"], "2")
		self.assertEqual(list(info["infModal"]), ["@versaoModal", "aereo"])

	def test_recusas_nomeiam_o_campo(self):
		for campo, mudancas in (
			("aereo", {"modal": "2"}),
			("aereo", {"aereo": do_mdfe()}),
			("aereo.voo", {"modal": "2", "aereo": do_mdfe(voo="")}),
		):
			with self.subTest(campo), self.assertRaises(MdfeInvalido) as erro:
				test_mdfe_montagem._montar(**mudancas)

			self.assertEqual(erro.exception.campo, campo)


if __name__ == "__main__":
	unittest.main()
