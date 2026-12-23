# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que vai impresso no cupom da NFC-e (DANFE NFC-e), lido do XML da própria nota.

Fonte: Manual de Padrões Técnicos do DANFE NFC-e e QR Code, ENCAT, versão 4.2 (março/2017), seções 2 e 3. A versão
vigente é a 6.0 (março/2025), que não foi possível ler: o que mudou entre as duas está por conferir (`docs/gaps.md`).

A seção 2 proíbe no cupom qualquer informação que não conste do XML, exceto o protocolo de autorização. Por isso a
entrada aqui é o XML transmitido, e nunca a venda ou o cadastro, que podem ter mudado depois da emissão.

Os campos saem **prontos para imprimir** (vírgula decimal, máscara de CNPJ, hora local): o modelo de impressão só os
posiciona. São texto cru do XML, e quem monta HTML precisa escapá-los.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from erpnext_brasil.fiscal.documento.chave_acesso import formatar as formatar_chave
from erpnext_brasil.fiscal.documento.leitura_nfe import NotaLida, ler_nfe
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE, TIPO_EMISSAO_OFFLINE
from erpnext_brasil.fiscal.documento.pagamento import FORMAS_PAGAMENTO
from erpnext_brasil.fiscal.documento.xml_seguro import ler_xml
from erpnext_brasil.fiscal.endereco_cep import formatar_cep
from erpnext_brasil.fiscal.validators import formatar_cnpj, formatar_cpf

__all__ = ["CupomInvalido", "CupomNfce", "ItemDoCupom", "ler_cupom"]

CONSUMIDOR_NAO_IDENTIFICADO = "CONSUMIDOR NÃO IDENTIFICADO"
VIA_DO_CONSUMIDOR = "Via consumidor"
VIA_DO_ESTABELECIMENTO = "Via do Estabelecimento"

_HOMOLOGACAO = "2"
_OUTROS = "99"
_CENTAVOS = 2


class CupomInvalido(ValueError):
	"""A nota não pode virar cupom: não é NFC-e, não tem QR Code ou não foi autorizada."""


@dataclass(frozen=True)
class ItemDoCupom:
	codigo: str
	descricao: str
	quantidade: str
	unidade: str
	valor_unitario: str
	valor_total: str


@dataclass(frozen=True)
class CupomNfce:
	"""As nove divisões da seção 3.1 do manual, na ordem em que são impressas."""

	cnpj: str
	razao_social: str
	endereco: str
	itens: tuple[ItemDoCupom, ...]
	totais: tuple[tuple[str, str], ...]
	pagamentos: tuple[tuple[str, str], ...]
	troco: str
	url_consulta: str
	chave: str
	qrcode: str
	consumidor: str
	numero: str
	serie: str
	emissao: str
	protocolo: str
	autorizacao: str
	contingencia: bool
	homologacao: bool
	mensagem_fiscal: str
	mensagem_do_contribuinte: str
	tributos: str

	@property
	def pendente(self) -> bool:
		"""Emitida em contingência e ainda sem autorização."""
		return self.contingencia and not self.protocolo

	@property
	def vias(self) -> tuple[str, ...]:
		"""Enquanto pendente são duas: a do estabelecimento fica à disposição do Fisco até a autorização (3.1.8)."""
		return (VIA_DO_CONSUMIDOR, VIA_DO_ESTABELECIMENTO) if self.pendente else ("",)


def _numero(valor: Decimal, casas: int = _CENTAVOS) -> str:
	"""Vírgula nos decimais e ponto no milhar (3.1.2). Casas além de `casas` só aparecem se não forem zero."""
	inteiro, _, decimais = f"{valor:,f}".partition(".")
	decimais = decimais.rstrip("0").ljust(casas, "0")

	return inteiro.replace(",", ".") + (f",{decimais}" if decimais else "")


def _hora_local(texto: str) -> str:
	"""`dhEmi` traz o fuso do emitente, então a hora escrita nele já é a local que o manual pede (3.1.7)."""
	return _data_e_hora(datetime.fromisoformat(texto))


def _data_e_hora(momento: datetime) -> str:
	return momento.strftime("%d/%m/%Y %H:%M:%S")


class _Leitor:
	"""O texto de um caminho do XML a partir de `infNFe` ou `infNFeSupl`; vazio se não houver."""

	def __init__(self, xml: str):
		self._raiz = ler_xml(xml.encode("utf-8"))

	def nos(self, caminho: str) -> list:
		passos = "/".join(f"*[local-name()='{nome}']" for nome in caminho.split("/"))

		return self._raiz.xpath(f"//{passos}")

	def texto(self, caminho: str) -> str:
		nos = self.nos(caminho)

		return (nos[0].text or "").strip() if nos else ""

	def valor(self, caminho: str) -> Decimal:
		return Decimal(self.texto(caminho) or "0")


def _endereco(leitor: _Leitor, grupo: str) -> str:
	"""Endereço completo, sem o país (3.1.1)."""
	partes = [leitor.texto(f"{grupo}/{campo}") for campo in ("xLgr", "nro", "xCpl", "xBairro", "xMun", "UF")]
	cep = leitor.texto(f"{grupo}/CEP")

	return ", ".join([p for p in partes if p] + ([f"CEP {formatar_cep(cep)}"] if cep else []))


def _consumidor(leitor: _Leitor, nota: NotaLida) -> str:
	parte = nota.destinatario
	estrangeiro = leitor.texto("dest/idEstrangeiro")

	if parte.cnpj:
		identificacao = f"CONSUMIDOR CNPJ: {formatar_cnpj(parte.cnpj)}"
	elif parte.cpf:
		identificacao = f"CONSUMIDOR CPF: {formatar_cpf(parte.cpf)}"
	elif estrangeiro:
		identificacao = f"CONSUMIDOR Id. Estrangeiro: {estrangeiro}"
	else:
		return CONSUMIDOR_NAO_IDENTIFICADO

	return " - ".join(p for p in (identificacao, parte.nome, _endereco(leitor, "dest/enderDest")) if p)


def _totais(leitor: _Leitor, nota: NotaLida) -> tuple[tuple[str, str], ...]:
	"""Acréscimos, desconto e valor a pagar só aparecem se existirem (3.1.3).

	O manual lista frete, seguro e outras despesas. IPI e ICMS-ST também somam ao total da nota e entram pelo mesmo
	motivo: sem eles, as linhas impressas não fechariam com o valor a pagar.
	"""
	total = nota.totais
	ajustes = (
		("Frete R$", total.valor_frete),
		("Seguro R$", total.valor_seguro),
		("Outras despesas R$", total.valor_outras_despesas),
		("IPI R$", total.valor_ipi),
		("ICMS-ST R$", leitor.valor("ICMSTot/vST")),
		("Desconto R$", total.valor_desconto),
	)
	existentes = [(rotulo, _numero(valor)) for rotulo, valor in ajustes if valor]
	linhas = [
		# Itens distintos, e não a soma das quantidades: é a observação do próprio manual.
		("Qtde. total de itens", str(len(nota.itens))),
		("Valor total R$", _numero(total.valor_produtos)),
		*existentes,
	]

	if existentes or total.valor_nota != total.valor_produtos:
		linhas.append(("Valor a Pagar R$", _numero(total.valor_nota)))

	return tuple(linhas)


def _pagamentos(leitor: _Leitor) -> tuple[tuple[str, str], ...]:
	linhas = []

	for detalhe in leitor.nos("pag/detPag"):
		campos = {no.tag.rpartition("}")[2]: (no.text or "").strip() for no in detalhe}
		forma = campos.get("tPag", "")
		nome = FORMAS_PAGAMENTO.get(forma, forma)

		if forma == _OUTROS:
			nome = campos.get("xPag") or nome

		linhas.append((nome, _numero(Decimal(campos.get("vPag") or "0"))))

	return tuple(linhas)


def ler_cupom(xml: str, protocolo: str = "", autorizada_em: datetime | None = None) -> CupomNfce:
	"""O cupom da NFC-e `xml`. `protocolo` e `autorizada_em` (hora local) vêm de fora porque o XML enviado não os tem.

	Recusa a nota normal sem protocolo: antes de autorizada ela não existe, e o cupom faria o consumidor crer que sim.
	Só a contingência vale sem ele.
	"""
	nota = ler_nfe(xml)
	leitor = _Leitor(xml)
	contingencia = leitor.texto("ide/tpEmis") == TIPO_EMISSAO_OFFLINE
	qrcode = leitor.texto("infNFeSupl/qrCode")

	if nota.modelo != MODELO_NFCE:
		raise CupomInvalido(f"O cupom é só da NFC-e, e a nota {nota.chave_acesso} é modelo {nota.modelo}")

	if not qrcode:
		raise CupomInvalido(f"A NFC-e {nota.chave_acesso} não tem QR Code")

	if not protocolo and not contingencia:
		raise CupomInvalido(f"A NFC-e {nota.chave_acesso} não foi autorizada")

	troco = leitor.valor("pag/vTroco")
	tributos = leitor.valor("ICMSTot/vTotTrib")

	return CupomNfce(
		cnpj=formatar_cnpj(nota.emitente.cnpj),
		razao_social=nota.emitente.nome,
		endereco=_endereco(leitor, "emit/enderEmit"),
		itens=tuple(
			ItemDoCupom(
				codigo=item.codigo,
				descricao=item.descricao,
				quantidade=_numero(item.quantidade, 0),
				unidade=item.unidade,
				valor_unitario=_numero(item.valor_unitario),
				valor_total=_numero(item.valor_total),
			)
			for item in nota.itens
		),
		totais=_totais(leitor, nota),
		pagamentos=_pagamentos(leitor),
		troco=_numero(troco) if troco else "",
		url_consulta=leitor.texto("infNFeSupl/urlChave"),
		chave=formatar_chave(nota.chave_acesso),
		qrcode=qrcode,
		consumidor=_consumidor(leitor, nota),
		numero=nota.numero,
		serie=nota.serie,
		emissao=_hora_local(nota.data_emissao),
		protocolo=protocolo,
		autorizacao=_data_e_hora(autorizada_em) if protocolo and autorizada_em else "",
		contingencia=contingencia,
		homologacao=leitor.texto("ide/tpAmb") == _HOMOLOGACAO,
		mensagem_fiscal=leitor.texto("infAdic/infAdFisco"),
		mensagem_do_contribuinte=leitor.texto("infAdic/infCpl"),
		tributos=_numero(tributos) if tributos else "",
	)
