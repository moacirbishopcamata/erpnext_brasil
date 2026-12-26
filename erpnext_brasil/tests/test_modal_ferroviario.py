# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O modal ferroviário do CT-e e do MDF-e: grupo, recusas e encaixe no documento."""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from erpnext_brasil.fiscal import codigos_de_erro as codigos
from erpnext_brasil.fiscal.cte import CteInvalido
from erpnext_brasil.fiscal.cte_ferroviario import (
	FerroviaEnvolvida,
	FerroviarioCte,
	TrafegoMutuo,
	montar_ferrov,
)
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.mdfe import MdfeInvalido
from erpnext_brasil.fiscal.mdfe_ferroviario import FerroviarioMdfe, Vagao
from erpnext_brasil.fiscal.mdfe_ferroviario import montar_ferrov as montar_no_mdfe
from erpnext_brasil.fiscal.modal_comum import ModalInvalido
from erpnext_brasil.tests import test_cte_montagem, test_mdfe_montagem

CNPJ = "11222333000181"


def _chave(modelo: str = "57") -> str:
	return montar_chave("11", "2610", CNPJ, modelo, "1", "10", "1", "12345678")


ENDERECO = {
	"xLgr": "Rua da Estação",
	"nro": "1",
	"xBairro": "Centro",
	"cMun": "1100205",
	"xMun": "Porto Velho",
	"UF": "RO",
	"CEP": "76800000",
}
FERROVIA = FerroviaEnvolvida("Ferrovia do Norte", ENDERECO, "11.222.333/0001-81", False, "FN1", "110.042.490")
MUTUO = TrafegoMutuo(
	responsavel_faturamento="2",
	ferrovia_emitente="2",
	valor_frete=Decimal("800"),
	chave_cte_origem=_chave(),
	ferrovias=(FERROVIA, FerroviaEnvolvida("Ferrocarril Oriental", ENDERECO, sem_cnpj=True)),
)
PROPRIO = FerroviarioCte(tipo_trafego="0", fluxo="F123")
VAGAO = Vagao("HFD", "1234567", Decimal("60"), Decimal("82.5"), Decimal("58.25"), "HFD", 1)


def do_mdfe(**mudancas) -> FerroviarioMdfe:
	base = dict(
		prefixo="M001",
		estacao_origem="PVH",
		estacao_destino="GJM",
		vagoes=(VAGAO, Vagao("HFE", "7654321", Decimal("0.5"), Decimal("0.996"), Decimal("0.4"))),
		liberacao=datetime(2026, 10, 4, 6, 0, tzinfo=timezone(timedelta(hours=-4))),
	)

	return FerroviarioMdfe(**{**base, **mudancas})


class TestGrupoDoCte(unittest.TestCase):
	def _recusa(self, campo: str, trecho: str, ausente: bool, dados: FerroviarioCte):
		with self.assertRaises(ModalInvalido) as erro:
			montar_ferrov(dados)

		self.assertEqual((erro.exception.campo, erro.exception.ausente), (campo, ausente))
		self.assertIn(trecho, str(erro.exception))

	def _recusa_mutuo(self, campo: str, trecho: str, ausente: bool, **mudancas):
		dados = FerroviarioCte("1", "F123", replace(MUTUO, **mudancas))
		self._recusa(f"trafego_mutuo.{campo}", trecho, ausente, dados)

	def test_trafego_proprio_leva_so_o_tipo_e_o_fluxo(self):
		self.assertEqual(montar_ferrov(PROPRIO), {"tpTraf": "0", "fluxo": "F123"})

	def test_trafego_mutuo_completo_na_ordem_do_esquema(self):
		grupo = montar_ferrov(FerroviarioCte("1", "F123", MUTUO))
		mutuo = grupo["trafMut"]

		self.assertEqual(list(grupo), ["tpTraf", "trafMut", "fluxo"])
		self.assertEqual(list(mutuo), ["respFat", "ferrEmi", "vFrete", "chCTeFerroOrigem", "ferroEnv"])
		self.assertEqual(mutuo["vFrete"], "800.00")
		self.assertEqual(list(mutuo["ferroEnv"][0]), ["CNPJ", "cInt", "IE", "xNome", "enderFerro"])
		self.assertEqual((mutuo["ferroEnv"][0]["CNPJ"], mutuo["ferroEnv"][0]["IE"]), (CNPJ, "110042490"))
		self.assertEqual(list(mutuo["ferroEnv"][0]["enderFerro"])[-2:], ["CEP", "UF"])
		self.assertEqual(mutuo["ferroEnv"][1]["CNPJ"], "0" * 14)

	def test_tipo_e_fluxo_sao_obrigatorios(self):
		self._recusa("tipo_trafego", "tráfego", True, FerroviarioCte("", "F1"))
		self._recusa("fluxo", "contrato", True, FerroviarioCte("0", " "))
		self._recusa("fluxo", "10", False, FerroviarioCte("0", "12345678901"))

	def test_o_grupo_do_trafego_mutuo_acompanha_o_tipo(self):
		self._recusa("trafego_mutuo", "rejeição 582", True, FerroviarioCte("1", "F1"))
		self._recusa("trafego_mutuo", "tráfego é próprio", False, FerroviarioCte("0", "F1", MUTUO))

	def test_origem_fatura_origem_emite(self):
		self._recusa_mutuo("ferrovia_emitente", "rejeição 583", False, responsavel_faturamento="1")

		grupo = montar_ferrov(
			FerroviarioCte(
				"1",
				"F1",
				replace(MUTUO, responsavel_faturamento="1", ferrovia_emitente="1", chave_cte_origem=""),
			)
		)
		self.assertNotIn("chCTeFerroOrigem", grupo["trafMut"])

	def test_destino_fatura_exige_a_chave_de_um_cte(self):
		self._recusa_mutuo("chave_cte_origem", "rejeição 584", True, chave_cte_origem="")
		self._recusa_mutuo("chave_cte_origem", "modelo 55", False, chave_cte_origem=_chave("55"))
		self._recusa_mutuo("chave_cte_origem", "inválida", False, chave_cte_origem="123")

	def test_frete_zerado_e_campo_esquecido(self):
		self._recusa_mutuo("valor_frete", "não foi informado", True, valor_frete=Decimal(0))

	def test_ferrovia_sem_cnpj_so_quando_declarada(self):
		for mudancas, trecho, ausente in (
			({"cnpj": ""}, "Sem CNPJ", True),
			({"sem_cnpj": True}, "marcada como sem CNPJ", False),
			({"cnpj": "11222333000180"}, "inválido", False),
			({"nome": ""}, "nome da ferrovia envolvida 1", True),
		):
			with self.subTest(trecho):
				self._recusa_mutuo(
					"ferrovias[1]", trecho, ausente, ferrovias=(replace(FERROVIA, **mudancas),)
				)


class TestGrupoDoMdfe(unittest.TestCase):
	def _recusa(self, campo: str, trecho: str, ausente: bool, **mudancas):
		with self.assertRaises(ModalInvalido) as erro:
			montar_no_mdfe(do_mdfe(**mudancas))

		self.assertEqual((erro.exception.campo, erro.exception.ausente), (campo, ausente))
		self.assertIn(trecho, str(erro.exception))

	def test_o_trem_e_os_vagoes_na_ordem_do_esquema(self):
		grupo = montar_no_mdfe(do_mdfe())

		self.assertEqual(
			grupo["trem"],
			{
				"xPref": "M001",
				"dhTrem": "2026-10-04T06:00:00-04:00",
				"xOri": "PVH",
				"xDest": "GJM",
				"qVag": "2",
			},
		)
		self.assertEqual(
			list(grupo["vag"][0].items()),
			[
				("pesoBC", "60.000"),
				("pesoR", "82.500"),
				("tpVag", "HFD"),
				("serie", "HFD"),
				("nVag", "1234567"),
				("nSeq", "1"),
				("TU", "58.250"),
			],
		)

	def test_peso_abaixo_de_uma_tonelada_tem_duas_casas_e_o_que_arredonda_para_uma_tem_tres(self):
		vagao = montar_no_mdfe(do_mdfe())["vag"][1]

		self.assertEqual((vagao["pesoBC"], vagao["pesoR"], vagao["TU"]), ("0.50", "1.000", "0.400"))

	def test_dado_ausente_e_nomeado(self):
		self._recusa("prefixo", "prefixo do trem", True, prefixo="")
		self._recusa("estacao_origem", "estação de origem", True, estacao_origem="")
		self._recusa("estacao_destino", "3 caracteres", False, estacao_destino="GUAJ")
		self._recusa("vagoes", "nenhum vagão", True, vagoes=())

	def test_vagao_incompleto_diz_qual_linha(self):
		for mudancas, trecho, ausente in (
			({"serie": "H"}, "série do vagão 2", False),
			({"numero": "012"}, "número do vagão 2", False),
			({"peso_real": Decimal(0)}, "peso real do vagão 2", True),
			({"tonelada_util": Decimal(1000)}, "tonelada útil do vagão 2", False),
			({"tipo": "H"}, "tipo do vagão 2", False),
		):
			with self.subTest(trecho):
				errado = replace(VAGAO, **{"numero": "99", **mudancas})
				self._recusa("vagoes[2]", trecho, ausente, vagoes=(VAGAO, errado))

	def test_o_mesmo_vagao_nao_entra_duas_vezes(self):
		self._recusa("vagoes[2]", "linhas 1 e 2", False, vagoes=(VAGAO, VAGAO))

	def test_liberacao_e_opcional_e_exige_fuso(self):
		self.assertNotIn("dhTrem", montar_no_mdfe(do_mdfe(liberacao=None))["trem"])
		self._recusa("liberacao", "fuso", False, liberacao=datetime(2026, 10, 4, 6, 0))
		quebrado = timezone(timedelta(hours=-3, minutes=-30))
		self._recusa("liberacao", "hora cheia", False, liberacao=datetime(2026, 10, 4, tzinfo=quebrado))


class TestNoDocumento(unittest.TestCase):
	def test_so_o_grupo_ferroviario_vai_no_cte(self):
		arvore, _ = test_cte_montagem._montar(modal="04", rntrc="", ferroviario=PROPRIO)
		info = arvore["CTe"]["infCte"]

		self.assertEqual(info["ide"]["modal"], "04")
		self.assertEqual(list(info["infCTeNorm"]["infModal"]), ["@versaoModal", "ferrov"])

	def test_so_o_grupo_ferroviario_vai_no_mdfe(self):
		arvore, _ = test_mdfe_montagem._montar(
			modal="4", rntrc="", veiculo_tracao=None, ferroviario=do_mdfe()
		)
		info = arvore["MDFe"]["infMDFe"]

		self.assertEqual(info["ide"]["modal"], "4")
		self.assertEqual(list(info["infModal"]), ["@versaoModal", "ferrov"])

	def test_recusas_do_cte_nomeiam_o_campo_e_o_codigo(self):
		ausente, invalido = (
			codigos.DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE,
			codigos.DOCUMENTO_CTE_DADO_INVALIDO,
		)

		for campo, codigo, mudancas in (
			("ferroviario", ausente, {"modal": "04"}),
			("ferroviario", invalido, {"ferroviario": PROPRIO}),
			("ferroviario.fluxo", ausente, {"modal": "04", "ferroviario": replace(PROPRIO, fluxo="")}),
		):
			with self.subTest(campo), self.assertRaises(CteInvalido) as erro:
				test_cte_montagem._montar(**mudancas)

			self.assertEqual((erro.exception.campo, erro.exception.codigo), (campo, codigo))

	def test_recusas_do_mdfe_nomeiam_o_campo(self):
		for campo, mudancas in (
			("ferroviario", {"modal": "4"}),
			("ferroviario", {"ferroviario": do_mdfe()}),
			("ferroviario.vagoes", {"modal": "4", "ferroviario": do_mdfe(vagoes=())}),
		):
			with self.subTest(campo), self.assertRaises(MdfeInvalido) as erro:
				test_mdfe_montagem._montar(**mudancas)

			self.assertEqual(erro.exception.campo, campo)


if __name__ == "__main__":
	unittest.main()
