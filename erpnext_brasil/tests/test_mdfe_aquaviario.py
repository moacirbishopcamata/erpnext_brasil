# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `fiscal/mdfe_aquaviario.py` — modal aquaviário do MDF-e (`infModal/aquav`)."""

import unittest

from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.mdfe import NAMESPACE_MDFE
from erpnext_brasil.fiscal.mdfe_aquaviario import (
	AquaviarioMdfe,
	EmbarcacaoDoComboio,
	TerminalMdfe,
	UnidadeVazia,
	montar_aquav,
)
from erpnext_brasil.fiscal.modal_comum import ModalInvalido
from erpnext_brasil.tests import _xsd_modais


def _dados(**mudancas) -> AquaviarioMdfe:
	base = dict(
		irin="ABC1234567",
		tipo_embarcacao="05",
		codigo_embarcacao="E001",
		nome_embarcacao="Lancha Madeira I",
		numero_viagem="7",
		porto_embarque="PVH01",
		porto_destino="CAL01",
	)

	return AquaviarioMdfe(**{**base, **mudancas})


def _completo() -> AquaviarioMdfe:
	return _dados(
		porto_transbordo="Porto de transbordo",
		tipo_navegacao="0",
		terminais_carregamento=(TerminalMdfe("T01", "Terminal Porto Velho"),),
		terminais_descarregamento=(TerminalMdfe("T02", "Terminal Calama"),),
		comboio=(EmbarcacaoDoComboio("B01", "Balsa 1"), EmbarcacaoDoComboio("B02", "Balsa 2")),
		unidades_carga_vazias=(UnidadeVazia("abcu1234567", "1"),),
		unidades_transporte_vazias=(UnidadeVazia("TRA0001", "2"),),
		mmsi="710123456",
	)


class TestGrupo(unittest.TestCase):
	def test_ordem_do_xsd_no_minimo(self):
		self.assertEqual(
			list(montar_aquav(_dados())),
			["irin", "tpEmb", "cEmbar", "xEmbar", "nViag", "cPrtEmb", "cPrtDest"],
		)

	def test_ordem_do_xsd_no_completo(self):
		self.assertEqual(
			list(montar_aquav(_completo())),
			[
				"irin", "tpEmb", "cEmbar", "xEmbar", "nViag", "cPrtEmb", "cPrtDest", "prtTrans", "tpNav",
				"infTermCarreg", "infTermDescarreg", "infEmbComb", "infUnidCargaVazia", "infUnidTranspVazia",
				"MMSI",
			],
		)  # fmt: skip

	def test_conteudo_de_cada_grupo_repetido(self):
		grupo = montar_aquav(_completo())

		self.assertEqual(
			grupo["infTermCarreg"], [{"cTermCarreg": "T01", "xTermCarreg": "Terminal Porto Velho"}]
		)
		self.assertEqual(
			grupo["infEmbComb"],
			[{"cEmbComb": "B01", "xBalsa": "Balsa 1"}, {"cEmbComb": "B02", "xBalsa": "Balsa 2"}],
		)
		self.assertEqual(
			grupo["infUnidCargaVazia"], [{"idUnidCargaVazia": "ABCU1234567", "tpUnidCargaVazia": "1"}]
		)
		self.assertEqual(grupo["MMSI"], "710123456")

	def test_viagem_e_obrigatoria_diferente_do_cte(self):
		with self.assertRaises(ModalInvalido) as erro:
			montar_aquav(_dados(numero_viagem=""))

		self.assertEqual(erro.exception.campo, "numero_viagem")


class TestRecusas(unittest.TestCase):
	def _campo(self, **mudancas) -> str:
		with self.assertRaises(ModalInvalido) as erro:
			montar_aquav(_dados(**mudancas))

		return erro.exception.campo

	def test_irin_vazio(self):
		self.assertEqual(self._campo(irin=""), "irin")

	def test_tipo_de_embarcacao_com_um_digito(self):
		self.assertEqual(self._campo(tipo_embarcacao="5"), "tipo_embarcacao")

	def test_porto_acima_de_cinco_caracteres(self):
		self.assertEqual(self._campo(porto_embarque="PORTO1"), "porto_embarque")

	def test_mais_de_cinco_terminais(self):
		terminais = tuple(TerminalMdfe(f"T{i}", "x") for i in range(6))

		self.assertEqual(self._campo(terminais_carregamento=terminais), "terminais_carregamento")

	def test_mais_de_trinta_embarcacoes_no_comboio(self):
		comboio = tuple(EmbarcacaoDoComboio(f"B{i}", "b") for i in range(31))

		self.assertEqual(self._campo(comboio=comboio), "comboio")

	def test_tipo_de_unidade_de_carga_invalido(self):
		self.assertEqual(
			self._campo(unidades_carga_vazias=(UnidadeVazia("ABCU1234567", "9"),)), "unidades_carga_vazias"
		)

	def test_tipo_de_unidade_de_transporte_aceita_so_um_e_dois(self):
		self.assertEqual(
			self._campo(unidades_transporte_vazias=(UnidadeVazia("TRA0001", "3"),)),
			"unidades_transporte_vazias",
		)

	def test_mmsi_com_oito_digitos(self):
		self.assertEqual(self._campo(mmsi="71012345"), "mmsi")


@unittest.skipUnless(_xsd_modais.disponivel(), _xsd_modais.MOTIVO)
class TestConformidadeAoXsd(unittest.TestCase):
	"""O grupo gerado valida contra `mdfeModalAquaviario_v3.00.xsd` de verdade."""

	def _validar(self, dados: AquaviarioMdfe) -> list[str]:
		xml = para_xml({"aquav": montar_aquav(dados)}, namespace=NAMESPACE_MDFE)

		return _xsd_modais.validar(xml, "mdfe", "mdfeModalAquaviario_v3.00.xsd")

	def test_minimo_valida(self):
		self.assertEqual(self._validar(_dados()), [])

	def test_completo_valida(self):
		self.assertEqual(self._validar(_completo()), [])

	def test_o_xsd_realmente_recusa_viagem_ausente(self):
		"""Contraprova: sem `nViag` o XSD rejeita, então os testes acima não são vacuamente verdes."""
		grupo = {k: v for k, v in montar_aquav(_dados()).items() if k != "nViag"}
		xml = para_xml({"aquav": grupo}, namespace=NAMESPACE_MDFE)

		self.assertTrue(_xsd_modais.validar(xml, "mdfe", "mdfeModalAquaviario_v3.00.xsd"))


if __name__ == "__main__":
	unittest.main()
