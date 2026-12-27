# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Pix: payload BR Code ("Pix Copia e Cola"), TLV + CRC16.

Por que existe
--------------
`payments` (o app de gateways de pagamento do ecossistema Frappe) tem PayPal,
Stripe, Razorpay, Braintree, Mpesa, Paytm, Paymob, GoCardless — **nenhum Pix**
(conferido no código-fonte do app, não suposto). Este módulo cobre a parte que é
matemática pura, sem rede: montar a string de "Pix Copia e Cola"/QR Code estático
que qualquer app de pagamento pode gerar sem precisar de credencial de banco nem
API de PSP — mesma categoria de `boleto.py` (código de barras/linha digitável são
cálculo puro; registrar o título no banco é integração à parte, não coberta aqui).

O padrão é EMV® QRCPS-MPM, adaptado pelo Banco Central (BR Code)
------------------------------------------------------------------------------------------
Estrutura TLV (Tag-Length-Value): cada campo é `<ID de 2 dígitos><tamanho de 2 dígitos><valor>`.

Fonte primária, lida em 2026-12-27: **Manual de Padrões para Iniciação do Pix, Banco Central, versão 2.11.0**. Dele vêm o
formato das chaves (seção 2.5.1), a chave de até 77 caracteres (2.6.1), o txid de até 25 letras e dígitos, com `***`
quando não há (2.6.2), e o exemplo completo da seção 2.6.3, que o teste-âncora reproduz caractere a caractere, CRC
incluído. As expressões de cada chave vêm da **API do DICT, versão 2.13.0**. Confiança alta nos dois.

Os limites de nome (25) e cidade (15) **não** estão nesse manual: vêm de busca agregada, e o manual diz que o aplicativo
do pagador mostra o nome registrado no DICT, e não este.

Campos cobertos, e o que fica de fora
------------------------------------------
`00` (versão, fixo), `26` (GUI + chave), `52` (categoria, `0000`), `53` (moeda, `986`), `54` (valor, opcional), `58`
(`BR`), `59` (nome), `60` (cidade), `62` (só o txid) e `63` (CRC16). O campo `01` não sai: é opcional, e o exemplo
oficial do QR estático não o traz.

**Fora de escopo, deliberadamente**: Pix dinâmico com endpoint de cobrança
(subcampo `25` do `26`, que aponta para uma API — exige backend de PSP, não é
cálculo puro), QR Code como imagem (só a string do payload, não o desenho do
QR — geração de imagem é biblioteca externa, fora do padrão deste projeto de não
introduzir dependência nova sem necessidade), validação de chave Pix contra o
DICT (Diretório de Identificadores de Contas Transacionais — exige consulta ao
Banco Central em tempo real, não é cálculo local).

Sanitização de texto: só ASCII, sem acento
------------------------------------------------
O padrão EMV MPM exige texto sem acentuação nos campos de nome/cidade — este
módulo remove diacríticos (`á`→`a`) via normalização Unicode antes de truncar no
tamanho máximo do campo, para não gerar um payload que a maioria dos leitores de
QR Code Pix rejeitaria silenciosamente.

Funções puras: nenhuma dependência do Frappe, nenhuma chamada de rede.
"""

import re
import unicodedata
from decimal import Decimal

from erpnext_brasil.fiscal.validators import ValidacaoFiscalError, limpar, validar_cnpj, validar_cpf

__all__ = [
	"CODIGO_PAIS",
	"GUI_PIX",
	"MOEDA_REAL",
	"PixInvalido",
	"chave_no_formato_do_dict",
	"montar_payload",
	"txid_do_documento",
]

GUI_PIX = "br.gov.bcb.pix"
MOEDA_REAL = "986"
CODIGO_PAIS = "BR"

_TAMANHO_MAXIMO_CHAVE = 77
_TAMANHO_MAXIMO_NOME = 25
_TAMANHO_MAXIMO_CIDADE = 15
_TAMANHO_MAXIMO_TXID = 25
_SEM_TXID = "***"
_CENTAVO = Decimal("0.01")

_TXID = re.compile(rf"[a-zA-Z0-9]{{1,{_TAMANHO_MAXIMO_TXID}}}")
_TELEFONE = re.compile(r"\+[1-9][0-9]{1,14}")
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_ALEATORIA = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class PixInvalido(ValueError):
	"""Dado que impede a montagem do payload."""


def _tlv(id_campo: str, valor: str) -> str:
	return f"{id_campo}{len(valor):02d}{valor}"


def _sanitizar(texto: str, tamanho_maximo: int, campo: str) -> str:
	"""Remove diacríticos (o padrão EMV MPM só aceita ASCII) e trunca."""
	if not texto or not texto.strip():
		raise PixInvalido(f"{campo} não pode ser vazio")

	sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")

	if not sem_acento.strip():
		raise PixInvalido(f"{campo} não tem nenhum caractere que o Pix aceite: {texto}")

	return sem_acento.strip()[:tamanho_maximo]


def _crc16_ccitt_false(dados: bytes) -> str:
	"""CRC-16/CCITT-FALSE — polinômio `0x1021`, inicial `0xFFFF`, sem XOR final.
	Confere com o vetor de teste da variante (`123456789` → `29B1`) e com o exemplo do manual do Banco Central."""
	crc = 0xFFFF

	for byte in dados:
		crc ^= byte << 8

		for _ in range(8):
			if crc & 0x8000:
				crc = ((crc << 1) ^ 0x1021) & 0xFFFF
			else:
				crc = (crc << 1) & 0xFFFF

	return format(crc, "04X")


def chave_no_formato_do_dict(chave: str | None) -> str:
	"""A chave como o Banco Central a registra: CPF e CNPJ sem pontuação, telefone com `+55`, e-mail e aleatória em
	minúsculas. Escrita de outro jeito, o banco do pagador não a encontra.

	Telefone sem `+` é recusado, e não completado: onze dígitos também são um CPF.
	"""
	texto = (chave or "").strip()
	minusculas = texto.lower()

	if not texto:
		raise PixInvalido("A chave Pix está vazia")

	if len(texto) > _TAMANHO_MAXIMO_CHAVE:
		raise PixInvalido(f"A chave Pix tem {len(texto)} caracteres, e o limite é {_TAMANHO_MAXIMO_CHAVE}")

	if "@" in texto:
		if not _EMAIL.fullmatch(minusculas):
			raise PixInvalido(f"A chave Pix não é um e-mail válido: {texto}")

		return minusculas

	if _ALEATORIA.fullmatch(minusculas):
		return minusculas

	if texto.startswith("+"):
		telefone = re.sub(r"[\s().-]", "", texto)

		if not _TELEFONE.fullmatch(telefone):
			raise PixInvalido(f"A chave Pix não é um telefone válido: {texto}")

		return telefone

	return _documento_ou_recusa(texto)


def _documento_ou_recusa(texto: str) -> str:
	tamanho = len(limpar(texto))

	try:
		if tamanho == 14:
			return validar_cnpj(texto)

		if tamanho == 11:
			return validar_cpf(texto)
	except ValidacaoFiscalError as erro:
		dica = ". Se for telefone, escreva com +55 na frente" if tamanho == 11 else ""
		raise PixInvalido(f"Chave Pix {texto}: {erro}{dica}") from erro

	raise PixInvalido(
		f"A chave Pix {texto} não tem o formato de CPF, CNPJ, e-mail, telefone com +55 nem chave aleatória"
	)


def txid_do_documento(nome: str) -> str:
	"""Identificador do Pix a partir do nome do documento, para achar a fatura no extrato.

	Nome longo perde o começo, porque o número fica no fim. Ajuda a conciliar, mas não garante unicidade.
	"""
	sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode("ascii")

	return re.sub(r"[^a-zA-Z0-9]", "", sem_acento)[-_TAMANHO_MAXIMO_TXID:] or _SEM_TXID


def montar_payload(
	chave_pix: str,
	nome_recebedor: str,
	cidade_recebedor: str,
	valor: Decimal | None = None,
	txid: str = _SEM_TXID,
) -> str:
	"""Monta o código Pix estático ("Copia e Cola"), o mesmo texto que o QR Code codifica.

	Só o estático: o dinâmico leva um endereço do banco no lugar da chave.
	"""
	if valor is not None:
		valor = valor.quantize(_CENTAVO)

		if valor < _CENTAVO:
			raise PixInvalido(f"valor, quando informado, deve ser de ao menos um centavo, recebido {valor}")

	if txid != _SEM_TXID and not _TXID.fullmatch(txid):
		raise PixInvalido(f"txid só aceita de 1 a {_TAMANHO_MAXIMO_TXID} letras sem acento e dígitos: {txid}")

	nome = _sanitizar(nome_recebedor, _TAMANHO_MAXIMO_NOME, "nome_recebedor")
	cidade = _sanitizar(cidade_recebedor, _TAMANHO_MAXIMO_CIDADE, "cidade_recebedor")
	conta = _tlv("00", GUI_PIX) + _tlv("01", chave_no_formato_do_dict(chave_pix))

	campos = [_tlv("00", "01"), _tlv("26", conta), _tlv("52", "0000"), _tlv("53", MOEDA_REAL)]

	if valor is not None:
		campos.append(_tlv("54", str(valor)))

	campos += [
		_tlv("58", CODIGO_PAIS),
		_tlv("59", nome),
		_tlv("60", cidade),
		_tlv("62", _tlv("05", txid)),
	]

	payload_sem_crc = "".join(campos) + "6304"

	return payload_sem_crc + _crc16_ccitt_false(payload_sem_crc.encode("ascii"))
