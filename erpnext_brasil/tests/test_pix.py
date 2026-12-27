# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/pix.py` — payload Pix (BR Code / "Copia e Cola")."""

import unittest
from decimal import Decimal

from erpnext_brasil.contabil.pix import (
	CODIGO_PAIS,
	MOEDA_REAL,
	PixInvalido,
	_crc16_ccitt_false,
	chave_no_formato_do_dict,
	montar_payload,
	txid_do_documento,
)


def _decodificar_tlv(payload: str) -> dict:
	"""Parser TLV independente da montagem — usado só para os testes conferirem a
	estrutura de verdade, não confiar cegamente no que `montar_payload` produziu."""
	campos = {}
	i = 0

	while i < len(payload):
		id_campo = payload[i : i + 2]
		tamanho = int(payload[i + 2 : i + 4])
		valor = payload[i + 4 : i + 4 + tamanho]
		campos[id_campo] = valor
		i += 4 + tamanho

	return campos


EXEMPLO_OFICIAL = (
	"00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-426655440000"
	"5204000053039865802BR5913Fulano de Tal6008BRASILIA62070503***63041D3D"
)
"""Manual de Padrões para Iniciação do Pix, Banco Central, versão 2.11.0, seção 2.6.3."""


class TestExemploOficial(unittest.TestCase):
	def test_o_codigo_e_identico_ao_do_manual(self):
		"""Teste-âncora: a única prova que não depende da nossa leitura do leiaute."""
		payload = montar_payload("123e4567-e12b-12d1-a456-426655440000", "Fulano de Tal", "BRASILIA")

		self.assertEqual(payload, EXEMPLO_OFICIAL)


class TestChaveNoFormatoDoDict(unittest.TestCase):
	def test_cada_tipo_sai_como_o_manual_escreve(self):
		for digitada, esperada in (
			("00.038.166/0001-05", "00038166000105"),
			("12.ABC.345/01DE-35", "12ABC34501DE35"),
			("529.982.247-25", "52998224725"),
			("+55 (61) 91234-5678", "+5561912345678"),
			(" Fulano.Silva@Example.com ", "fulano.silva@example.com"),
			("123E4567-E12B-12D1-A456-426655440000", "123e4567-e12b-12d1-a456-426655440000"),
		):
			with self.subTest(digitada=digitada):
				self.assertEqual(chave_no_formato_do_dict(digitada), esperada)

	def test_chave_que_o_banco_nao_acharia_e_recusada(self):
		for digitada, motivo in (
			("(61) 91234-5678", r"\+55"),
			("00.038.166/0001-06", "CNPJ"),
			("+55 61 9123A-5678", "telefone"),
			("fulano@", "e-mail"),
			("fulano silva@example.com", "e-mail"),
			("a" * 70 + "@example.com", "77"),
			("minha chave", "formato"),
			("", "vazia"),
			("   ", "vazia"),
		):
			with self.subTest(digitada=digitada), self.assertRaisesRegex(PixInvalido, motivo):
				chave_no_formato_do_dict(digitada)


class TestTxidDoDocumento(unittest.TestCase):
	def test_so_letras_e_digitos(self):
		self.assertEqual(txid_do_documento("ACC-SINV-2026-00001"), "ACCSINV202600001")
		self.assertEqual(txid_do_documento("Serviço/São João nº 7"), "ServicoSaoJoaono7")

	def test_nome_longo_guarda_o_fim_onde_esta_o_numero(self):
		txid = txid_do_documento("FATURA-DE-VENDA-DA-MATRIZ-2026-000123")

		self.assertEqual(len(txid), 25)
		self.assertTrue(txid.endswith("2026000123"))

	def test_sem_nada_aproveitavel_fica_sem_identificador(self):
		self.assertEqual(txid_do_documento("---"), "***")


class TestCrc16CcittFalse(unittest.TestCase):
	def test_vetor_de_teste_padrao(self):
		"""CRC16-CCITT-FALSE("123456789") == 0x29B1 — vetor de teste universal
		desta variante, citado por praticamente toda implementação de referência."""
		self.assertEqual(_crc16_ccitt_false(b"123456789"), "29B1")

	def test_string_vazia(self):
		self.assertEqual(_crc16_ccitt_false(b""), "FFFF")


class TestMontarPayload(unittest.TestCase):
	def test_estrutura_basica(self):
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo"
		)
		campos = _decodificar_tlv(payload)

		self.assertEqual(campos["00"], "01")
		self.assertNotIn("01", campos)
		self.assertEqual(campos["52"], "0000")
		self.assertEqual(campos["53"], MOEDA_REAL)
		self.assertEqual(campos["58"], CODIGO_PAIS)
		self.assertEqual(campos["59"], "Maria Silva")
		self.assertEqual(campos["60"], "Sao Paulo")

	def test_conta_carrega_gui_e_chave(self):
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo"
		)
		campos = _decodificar_tlv(payload)
		subcampos = _decodificar_tlv(campos["26"])

		self.assertEqual(subcampos["00"], "br.gov.bcb.pix")
		self.assertEqual(subcampos["01"], "52998224725")

	def test_valor_omitido_por_padrao(self):
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo"
		)
		campos = _decodificar_tlv(payload)

		self.assertNotIn("54", campos)

	def test_valor_informado_aparece_com_duas_casas(self):
		payload = montar_payload(
			chave_pix="52998224725",
			nome_recebedor="Maria Silva",
			cidade_recebedor="Sao Paulo",
			valor=Decimal("25.7"),
		)
		campos = _decodificar_tlv(payload)

		self.assertEqual(campos["54"], "25.70")

	def test_valor_que_nao_chega_a_um_centavo_e_erro(self):
		for valor in ("0", "-1", "0.004"):
			with self.subTest(valor=valor), self.assertRaises(PixInvalido):
				montar_payload("52998224725", "Maria Silva", "Sao Paulo", valor=Decimal(valor))

	def test_txid_fora_do_padrao_e_erro_e_nao_corte(self):
		for txid in ("PED-1", "A" * 26, "ção"):
			with self.subTest(txid=txid), self.assertRaisesRegex(PixInvalido, "txid"):
				montar_payload("52998224725", "Maria Silva", "Sao Paulo", txid=txid)

	def test_nome_que_some_sem_acento_e_erro(self):
		with self.assertRaisesRegex(PixInvalido, "nome_recebedor"):
			montar_payload("52998224725", "株式会社", "Sao Paulo")

	def test_txid_padrao_e_asteriscos(self):
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo"
		)
		campos = _decodificar_tlv(payload)
		additional = _decodificar_tlv(campos["62"])

		self.assertEqual(additional["05"], "***")

	def test_txid_informado(self):
		payload = montar_payload(
			chave_pix="52998224725",
			nome_recebedor="Maria Silva",
			cidade_recebedor="Sao Paulo",
			txid="PEDIDO123",
		)
		campos = _decodificar_tlv(payload)
		additional = _decodificar_tlv(campos["62"])

		self.assertEqual(additional["05"], "PEDIDO123")

	def test_acentos_sao_removidos(self):
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="José São João", cidade_recebedor="São Paulo"
		)
		campos = _decodificar_tlv(payload)

		self.assertEqual(campos["59"], "Jose Sao Joao")
		self.assertEqual(campos["60"], "Sao Paulo")

	def test_nome_truncado_em_25_caracteres(self):
		nome_longo = "Empresa Comercial Ltda de Produtos e Servicos"
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor=nome_longo, cidade_recebedor="Sao Paulo"
		)
		campos = _decodificar_tlv(payload)

		self.assertEqual(len(campos["59"]), 25)
		self.assertEqual(campos["59"], nome_longo[:25])

	def test_chave_vazia_e_erro(self):
		with self.assertRaises(PixInvalido):
			montar_payload(chave_pix="", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo")

	def test_nome_vazio_e_erro(self):
		with self.assertRaises(PixInvalido):
			montar_payload(chave_pix="52998224725", nome_recebedor="", cidade_recebedor="Sao Paulo")

	def test_crc_no_final_bate_com_o_recalculo(self):
		"""O CRC dos últimos 4 caracteres precisa bater com o CRC recalculado sobre
		tudo antes dele — prova de auto-consistência, não só de formato."""
		payload = montar_payload(
			chave_pix="52998224725",
			nome_recebedor="Maria Silva",
			cidade_recebedor="Sao Paulo",
			valor=Decimal("100.00"),
			txid="ABC123",
		)

		crc_no_payload = payload[-4:]
		recalculado = _crc16_ccitt_false(payload[:-4].encode("utf-8"))

		self.assertEqual(crc_no_payload, recalculado)

	def test_payload_comeca_com_000201(self):
		"""Todo payload Pix/EMV MPM válido começa com 000201 (Payload Format
		Indicator = versão 01) — confirmado por múltiplas fontes concordantes."""
		payload = montar_payload(
			chave_pix="52998224725", nome_recebedor="Maria Silva", cidade_recebedor="Sao Paulo"
		)

		self.assertTrue(payload.startswith("000201"))


if __name__ == "__main__":
	unittest.main()
