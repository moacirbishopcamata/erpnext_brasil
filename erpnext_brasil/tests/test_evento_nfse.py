# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O pedido de cancelamento da NFS-e: montagem, recusas, assinatura e o esquema oficial.

`TestConformidadeAoXsd` roda com `XSD_NFSE_DIR` (`docs/nfse-fontes.md`); sem a variável é pulado.
"""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from erpnext_brasil.fiscal.documento.dps import montar_dps
from erpnext_brasil.fiscal.documento.evento_nfse import (
	DadosCancelamento,
	assinar_evento,
	montar_cancelamento,
	tipo_do_pedido,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.tests.test_assinador_local import TEM_DEPENDENCIAS, _gerar_pfx
from erpnext_brasil.tests.test_dps import PASTA_XSD, SIMPLES, carregar_esquema, tem_esquemas
from erpnext_brasil.tests.test_dps_assinatura import conferir
from erpnext_brasil.tests.test_sefin_nacional import CHAVE, ID_DPS

DADOS = DadosCancelamento(
	ambiente="2",
	chave=CHAVE,
	id_dps=ID_DPS,
	momento=datetime(2026, 12, 26, 15, 0, tzinfo=timezone(timedelta(hours=-4))),
	versao_aplicativo="erpnext_br 1",
	motivo="1",
	justificativa="Valor do serviço digitado errado",
)
CPF = "52998224725"
DE_CPF = replace(DADOS, id_dps=f"DPS11002051{CPF:0>14}0000100000000000000{7}")


def informacoes(dados=DADOS):
	return montar_cancelamento(dados)["pedRegEvento"]["infPedReg"]


class TestMontagem(unittest.TestCase):
	def test_o_pedido(self):
		pedido = montar_cancelamento(DADOS)
		inf = pedido["pedRegEvento"]["infPedReg"]

		self.assertEqual(inf["@Id"], f"PRE{CHAVE}101101")
		self.assertEqual((inf["chNFSe"], inf["dhEvento"]), (CHAVE, "2026-12-26T15:00:00-04:00"))
		self.assertEqual(inf["e101101"]["cMotivo"], "1")
		self.assertEqual(inf["e101101"]["xMotivo"], DADOS.justificativa)
		self.assertEqual(tipo_do_pedido(pedido), "101101")

	def test_o_autor_e_o_prestador_da_nota(self):
		emitente = montar_dps(SIMPLES, "7")[0]["DPS"]["infDPS"]["prest"]["CNPJ"]

		self.assertEqual(informacoes()["CNPJAutor"], emitente)
		self.assertNotIn("CPFAutor", informacoes())
		self.assertEqual(informacoes(DE_CPF)["CPFAutor"], CPF)
		self.assertNotIn("CNPJAutor", informacoes(DE_CPF))

	def test_a_justificativa_e_limpa_e_nunca_encurtada(self):
		texto = informacoes(replace(DADOS, justificativa="  Erro no valor\n do  serviço – refazer "))

		self.assertEqual(texto["e101101"]["xMotivo"], "Erro no valor do serviço - refazer")

	def test_recusas(self):
		for campos, trecho in (
			({"ambiente": "3"}, "ambiente"),
			({"chave": "1"}, "Chave"),
			({"versao_aplicativo": ""}, "versão"),
			({"motivo": "3"}, "motivo"),
			({"motivo": ""}, "motivo"),
			({"justificativa": "x" * 14}, "tem 14"),
			# Quinze posições de espaço não são justificativa.
			({"justificativa": "curta" + " " * 30}, "tem 5"),
			({"justificativa": "x" * 256}, "tem 256"),
			({"justificativa": None}, "tem 0"),
			({"momento": datetime(2026, 12, 26)}, "fuso"),
			({"momento": DADOS.momento.astimezone(timezone(timedelta(hours=5, minutes=30)))}, "hora cheia"),
			({"id_dps": "DPS1"}, "fora do padrão"),
		):
			with self.subTest(campos=campos), self.assertRaisesRegex(ValueError, trecho):
				montar_cancelamento(replace(DADOS, **campos))

	def test_os_limites_da_justificativa_passam(self):
		for tamanho in (15, 255):
			self.assertEqual(
				len(informacoes(replace(DADOS, justificativa="x" * tamanho))["e101101"]["xMotivo"]), tamanho
			)


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer cryptography e lxml, disponíveis no bench")
class TestAssinatura(unittest.TestCase):
	def test_confere_no_xml_final(self):
		from erpnext_brasil.integracao.assinador_local import AssinadorLocal

		pedido = montar_cancelamento(DADOS)
		assinado = para_xml(assinar_evento(pedido, AssinadorLocal(_gerar_pfx(), "teste123")))

		self.assertNotIn("Signature", pedido["pedRegEvento"])
		self.assertEqual(conferir(assinado), [])
		self.assertEqual(conferir(assinado.replace("<cMotivo>1<", "<cMotivo>2<")), ["digest"])

		if tem_esquemas():
			self.assertEqual(erros_no_esquema(assinado), [])


def erros_no_esquema(xml: str) -> list[str]:
	from lxml import etree

	esquema = carregar_esquema(PASTA_XSD, "pedRegEvento_v1.02.xsd")
	esquema.validate(etree.fromstring(xml.encode()))

	return [erro.message for erro in esquema.error_log]


@unittest.skipUnless(
	tem_esquemas(), "defina XSD_NFSE_DIR com os esquemas 1.02 da NFS-e (ver docs/nfse-fontes.md)"
)
class TestConformidadeAoXsd(unittest.TestCase):
	def test_todo_pedido_montado_passa(self):
		for motivo in ("1", "2", "9"):
			for dados in (DADOS, DE_CPF):
				with self.subTest(motivo, id_dps=dados.id_dps):
					xml = para_xml(montar_cancelamento(replace(dados, motivo=motivo)))
					self.assertEqual(erros_no_esquema(xml), [])

	def test_o_esquema_recusa_o_que_o_app_recusa(self):
		xml = para_xml(montar_cancelamento(DADOS))

		self.assertTrue(erros_no_esquema(xml.replace(DADOS.justificativa, "curta")))
		self.assertTrue(erros_no_esquema(xml.replace("<cMotivo>1<", "<cMotivo>3<")))


if __name__ == "__main__":
	unittest.main()
