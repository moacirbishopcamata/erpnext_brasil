# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `fiscal/cte_aquaviario.py` — modal aquaviário do CT-e (`infModal/aquav`)."""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.cte import NAMESPACE_CTE
from erpnext_brasil.fiscal.cte_aquaviario import (
	AquaviarioCte,
	ContainerCte,
	NfeContainer,
	NotaContainer,
	montar_aquav,
)
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.modal_comum import ModalInvalido
from erpnext_brasil.tests import _xsd_modais

CHAVE_NFE = montar_chave("35", "2606", "11222333000181", "55", "1", "1", "1", "00000001")
CHAVE_NFE_ALFANUMERICA = montar_chave("35", "2606", "12ABC34501DE35", "55", "1", "1", "1", "00000001")


def _dados(**mudancas) -> AquaviarioCte:
	base = dict(
		valor_base_afrmm=Decimal("1500.00"),
		afrmm=Decimal("150.00"),
		navio="Aurora do Madeira",
		direcao="N",
		irin="ABC1234567",
	)

	return AquaviarioCte(**{**base, **mudancas})


class TestGrupoMinimo(unittest.TestCase):
	def test_ordem_do_xsd(self):
		"""A ordem das chaves é a ordem do XML: vPrest, vAFRMM, xNavio, direc, irin."""
		self.assertEqual(list(montar_aquav(_dados())), ["vPrest", "vAFRMM", "xNavio", "direc", "irin"])

	def test_valores_no_formato_do_leiaute(self):
		grupo = montar_aquav(_dados())

		self.assertEqual(grupo["vPrest"], "1500.00")
		self.assertEqual(grupo["vAFRMM"], "150.00")
		self.assertEqual(grupo["xNavio"], "Aurora do Madeira")

	def test_opcionais_vazios_nao_aparecem(self):
		grupo = montar_aquav(_dados())

		for ausente in ("balsa", "nViag", "detCont", "tpNav"):
			self.assertNotIn(ausente, grupo)


class TestAfrmm(unittest.TestCase):
	def test_zero_esquecido_e_recusado_e_zero_declarado_sai(self):
		zeros = {"valor_base_afrmm": Decimal(0), "afrmm": Decimal(0)}

		with self.assertRaisesRegex(ModalInvalido, "marque 'Sem AFRMM'") as erro:
			montar_aquav(_dados(**zeros))

		self.assertTrue(erro.exception.ausente)
		grupo = montar_aquav(_dados(**zeros, sem_afrmm=True))
		self.assertEqual((grupo["vPrest"], grupo["vAFRMM"]), ("0.00", "0.00"))

	def test_sem_afrmm_com_valor_se_contradiz(self):
		for valores in ({"afrmm": Decimal(0)}, {"valor_base_afrmm": Decimal(0)}):
			with self.subTest(valores), self.assertRaisesRegex(ModalInvalido, "sem AFRMM") as erro:
				montar_aquav(_dados(**valores, sem_afrmm=True))

			self.assertFalse(erro.exception.ausente)


class TestGrupoCompleto(unittest.TestCase):
	def _completo(self):
		return _dados(
			balsas=("Balsa 1", "Balsa 2"),
			numero_viagem="42",
			tipo_navegacao="0",
			containers=(
				ContainerCte(
					"abcu1234567",
					lacres=("L1", "L2"),
					nfes=(NfeContainer(CHAVE_NFE, Decimal("12.5")),),
				),
				ContainerCte("XYZU7654321", notas=(NotaContainer("1", "9876", Decimal("3")),)),
			),
		)

	def test_ordem_completa(self):
		self.assertEqual(
			list(montar_aquav(self._completo())),
			["vPrest", "vAFRMM", "xNavio", "balsa", "nViag", "direc", "irin", "detCont", "tpNav"],
		)

	def test_conteiner_com_nfe(self):
		primeiro = montar_aquav(self._completo())["detCont"][0]

		self.assertEqual(primeiro["nCont"], "ABCU1234567")
		self.assertEqual(primeiro["lacre"], [{"nLacre": "L1"}, {"nLacre": "L2"}])
		self.assertEqual(primeiro["infDoc"], {"infNFe": [{"chave": CHAVE_NFE, "unidRat": "12.500"}]})

	def test_conteiner_com_nota(self):
		segundo = montar_aquav(self._completo())["detCont"][1]

		self.assertEqual(segundo["infDoc"], {"infNF": [{"serie": "1", "nDoc": "9876", "unidRat": "3.000"}]})

	def test_serializa_balsas_como_irmaos_repetidos(self):
		xml = para_xml({"aquav": montar_aquav(self._completo())}, namespace=NAMESPACE_CTE)

		self.assertEqual(xml.count("<balsa>"), 2)
		self.assertIn("<balsa><xBalsa>Balsa 1</xBalsa></balsa><balsa><xBalsa>Balsa 2</xBalsa></balsa>", xml)


class TestRecusas(unittest.TestCase):
	def _recusa(self, **mudancas) -> ModalInvalido:
		with self.assertRaises(ModalInvalido) as erro:
			montar_aquav(_dados(**mudancas))

		return erro.exception

	def test_irin_vazio_nomeia_o_dado(self):
		erro = self._recusa(irin="")

		self.assertEqual(erro.campo, "irin")
		self.assertIn("IRIN", str(erro))

	def test_direcao_invalida_lista_as_opcoes(self):
		erro = self._recusa(direcao="X")

		self.assertEqual(erro.campo, "direcao")
		self.assertIn("N (norte)", str(erro))

	def test_navio_vazio(self):
		self.assertEqual(self._recusa(navio=" ").campo, "navio")

	def test_quatro_balsas(self):
		self.assertEqual(self._recusa(balsas=("a", "b", "c", "d")).campo, "balsas")

	def test_numero_de_viagem_com_zero_a_esquerda(self):
		self.assertEqual(self._recusa(numero_viagem="0123").campo, "numero_viagem")

	def test_tipo_de_navegacao_invalido(self):
		self.assertEqual(self._recusa(tipo_navegacao="2").campo, "tipo_navegacao")

	def test_valor_negativo(self):
		self.assertEqual(self._recusa(afrmm=Decimal("-1")).campo, "afrmm")

	def test_mais_de_tres_lacres(self):
		erro = self._recusa(containers=(ContainerCte("ABCU1234567", lacres=("1", "2", "3", "4")),))

		self.assertIn("lacres", erro.campo)

	def test_conteiner_com_nota_e_nfe_ao_mesmo_tempo(self):
		erro = self._recusa(
			containers=(
				ContainerCte(
					"ABCU1234567", notas=(NotaContainer("1", "1"),), nfes=(NfeContainer(CHAVE_NFE),)
				),
			)
		)

		self.assertIn("mistura", str(erro))

	def test_chave_com_digito_verificador_errado(self):
		ruim = CHAVE_NFE[:-1] + ("0" if CHAVE_NFE[-1] != "0" else "1")
		erro = self._recusa(containers=(ContainerCte("ABCU1234567", nfes=(NfeContainer(ruim),)),))

		self.assertIn("nfes", erro.campo)

	def test_chave_alfanumerica_e_recusada_com_o_motivo(self):
		"""O `TChDFe` do CT-e 4.00 é `[0-9]{44}`; a chave de CNPJ alfanumérico não passa no XSD."""
		erro = self._recusa(
			containers=(ContainerCte("ABCU1234567", nfes=(NfeContainer(CHAVE_NFE_ALFANUMERICA),)),)
		)

		self.assertIn("alfanumérico", str(erro))

	def test_numero_de_conteiner_invalido(self):
		erro = self._recusa(containers=(ContainerCte("abc-123"),))

		self.assertIn("numero", erro.campo)


@unittest.skipUnless(_xsd_modais.disponivel(), _xsd_modais.MOTIVO)
class TestConformidadeAoXsd(unittest.TestCase):
	"""O grupo gerado valida contra `cteModalAquaviario_v4.00.xsd` de verdade."""

	def _validar(self, dados: AquaviarioCte) -> list[str]:
		xml = para_xml({"aquav": montar_aquav(dados)}, namespace=NAMESPACE_CTE)

		return _xsd_modais.validar(xml, "cte", "cteModalAquaviario_v4.00.xsd")

	def test_minimo_valida(self):
		self.assertEqual(self._validar(_dados()), [])

	def test_completo_valida(self):
		completo = _dados(
			balsas=("Balsa 1",),
			numero_viagem="42",
			tipo_navegacao="1",
			containers=(
				ContainerCte("ABCU1234567", lacres=("L1",), nfes=(NfeContainer(CHAVE_NFE, Decimal("12.5")),)),
				ContainerCte("XYZU7654321", notas=(NotaContainer("1", "9876"),)),
			),
		)

		self.assertEqual(self._validar(completo), [])

	def test_o_xsd_realmente_recusa_irin_ausente(self):
		"""Contraprova: sem o IRIN o XSD rejeita, então o teste acima não é vacuamente verde."""
		xml = para_xml(
			{"aquav": {k: v for k, v in montar_aquav(_dados()).items() if k != "irin"}},
			namespace=NAMESPACE_CTE,
		)

		self.assertTrue(_xsd_modais.validar(xml, "cte", "cteModalAquaviario_v4.00.xsd"))


if __name__ == "__main__":
	unittest.main()
