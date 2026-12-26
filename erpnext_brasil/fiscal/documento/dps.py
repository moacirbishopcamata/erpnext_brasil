# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Monta e assina a DPS, a declaração que o emissor nacional transforma em NFS-e.

Fonte
-----
XSD `DPS_v1.02.xsd` e `tiposComplexos_v1.02.xsd` (08/12/2026) e Anexo I v1.02 (10/12/2026), lidos em 2026-12-26; hashes em
`docs/nfse-fontes.md`. Cada recusa que antecipa uma rejeição cita o código dela. Só o leiaute `1.02` é montado: no `1.01`
os grupos são outros, e emitir nele não está previsto.

O que é montado
---------------
A nota regular (`finNFSe` 0) emitida pelo **próprio prestador** (`tpEmit` 1), de serviço prestado no Brasil a tomador com
CPF ou CNPJ, ou sem tomador identificado. O destinatário é sempre o tomador (`indDest` 0).

O que é recusado, por exigir grupo que ainda não existe aqui
------------------------------------------------------------
Exportação, obra, evento, operação com imóvel, diferimento de IBS e CBS, e o item 99 da lista (serviço sem ISSQN nem
ICMS). Substituição, dedução da base, benefício municipal, exigibilidade suspensa e intermediário não têm sequer campo
nos dados: não há como pedi-los sem que alguém os escreva antes.

O que só a Sefin confere
------------------------
Cadastros da Receita e do município, CEP e convênio. Um caso merece atenção: quando o **ISSQN é do município do
tomador**, ele precisa de CPF ou CNPJ e de endereço (`E0241`, item 1). A tabela que diz quais serviços são esses não está
no app, então a falta só aparece na rejeição. O caso equivalente do IBS e da CBS (`E0239` e `E0243`) é conferido.

A assinatura
------------
O perfil é o mesmo da NF-e: *enveloped*, C14N, SHA-1 e RSA-SHA1, só com o certificado final em `X509Certificate`. Fonte:
Manual Integrado do Sistema Nacional NFS-e v1.00.02 (set/2022), item 6.1.4, lido em 2026-12-26. É o único texto oficial
encontrado que nomeia os algoritmos; os manuais de 2025 e 2026 pedem a assinatura sem dizer quais são. A aceitação pela
Sefin só se confirma na homologação.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from datetime import datetime, timedelta

from erpnext_brasil.fiscal.codigos.tabelas_nfse import (
	CodigoForaDaTabela,
	TabelaNfse,
	consultar,
	consultar_local_da_prestacao,
)
from erpnext_brasil.fiscal.contrato import garantir
from erpnext_brasil.fiscal.documento.assinatura import Assinador, montar_signature
from erpnext_brasil.fiscal.documento.dps_dados import (
	DadosDps,
	DpsInvalida,
	EnderecoNacional,
	PrestadorDps,
	RegimeEspecial,
	ServicoDps,
	SimplesNacional,
	TomadorDps,
	ValoresDps,
)
from erpnext_brasil.fiscal.documento.dps_tributos import (
	APURACAO_TUDO_PELO_SIMPLES,
	APURACOES_DO_SIMPLES,
	dinheiro,
	exigir,
	grupo_ibs_cbs,
	grupo_trib,
)
from erpnext_brasil.fiscal.documento.identificador_nfse import (
	TIPO_INSCRICAO_CNPJ,
	TIPO_INSCRICAO_CPF,
	IdentificadorInvalido,
	ler_identificador_dps,
	montar_identificador_dps,
	serie_do_aplicativo,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.servico_do_item import codigo_municipal_valido
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute, texto_livre
from erpnext_brasil.fiscal.leiaute_nfse import LeiauteNfse
from erpnext_brasil.fiscal.validators import ValidacaoFiscalError, limpar, validar_cpf_cnpj

__all__ = ["NAMESPACE_NFSE", "assinar_dps", "conferir_fuso", "montar_dps"]

NAMESPACE_NFSE = "http://www.sped.fazenda.gov.br/nfse"

_LEIAUTE = LeiauteNfse.V1_02
_EMITENTE_PRESTADOR = "1"
_FINALIDADE_REGULAR = "0"
_DESTINATARIO_E_O_TOMADOR = "0"

_MAXIMO_DO_NOME = 150
"""O Anexo I diz 150 e o XSD, 300. Vale o menor, que passa nos dois."""
_MAXIMO_DA_DESCRICAO = 2000

_SERVICOS_COM_OBRA = (
	"070201",
	"070202",
	"070401",
	"070501",
	"070502",
	"070601",
	"070602",
	"070701",
	"070801",
	"071701",
	"071901",
	"141403",
	"141404",
)
"""Regra `E0370`."""
_SERVICOS_COM_EVENTO = ("12", "1710")
"""Regra `E0390`: o item 12 inteiro e o subitem 17.10."""

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_MAXIMO_DO_EMAIL = 80


def montar_dps(dados: DadosDps, numero: str) -> tuple[dict, str]:
	"""A árvore `DPS` **não assinada** e o identificador dela, de 45 posições.

	O `numero` chega pronto: alocá-lo é de quem conhece o banco. Nada é consumido aqui, e uma recusa (`DpsInvalida`)
	nunca devolve uma DPS pela metade.
	"""
	exigir(
		dados.ambiente in ("1", "2"), f"O ambiente deve ser 1 ou 2, recebido {dados.ambiente!r}", "ambiente"
	)
	_conferir_datas(dados)
	versao = texto_do_leiaute(dados.versao_aplicativo, 20)
	exigir(bool(versao), "Falta a versão do aplicativo", "versao_aplicativo")
	_consultar(TabelaNfse.MUNICIPIOS, dados.municipio_emissor, "municipio_emissor", "E0037")

	prestador = _prestador(dados.prestador)
	documento = prestador.get("CNPJ") or prestador["CPF"]
	identificador = _identificador(dados, documento, numero)
	lido = ler_identificador_dps(identificador, leiaute=_LEIAUTE)

	inf_dps = {
		"@Id": identificador,
		"tpAmb": dados.ambiente,
		"dhEmi": dados.emissao.isoformat(timespec="seconds"),
		"verAplic": versao,
		"serie": str(int(lido.serie)),
		"nDPS": str(int(lido.numero)),
		"dCompet": dados.competencia.isoformat(),
		"tpEmit": _EMITENTE_PRESTADOR,
		"finNFSe": _FINALIDADE_REGULAR,
		"cLocEmi": dados.municipio_emissor,
		"prest": prestador,
		"toma": _tomador(dados.tomador, documento),
		"indDest": _DESTINATARIO_E_O_TOMADOR,
		"serv": _servico(dados.servico, dados.prestador.simples),
		"valores": {**_valores(dados.valores), "trib": grupo_trib(dados)},
		"IBSCBS": grupo_ibs_cbs(dados),
	}
	# A Sefin compara o identificador com estes campos (`E0004`); divergir seria defeito desta função.
	garantir(
		(lido.codigo_municipio, lido.inscricao_federal) == (inf_dps["cLocEmi"], documento),
		"o identificador da DPS não corresponde ao emitente",
	)

	return {"DPS": {"@xmlns": NAMESPACE_NFSE, "@versao": _LEIAUTE.value, "infDPS": inf_dps}}, identificador


def assinar_dps(dps: dict, assinador: Assinador) -> dict:
	"""A árvore de `montar_dps` com `Signature` depois de `infDPS`. A árvore recebida não muda.

	A Sefin exige a assinatura no envio pela API (`E0717`). Ela cobre `infDPS`: qualquer mudança posterior nele a
	invalida (`E0714`). Se o certificado é do emitente ou de quem o representa (`E0718`), só a Sefin confere.
	"""
	identificador = dps["DPS"]["infDPS"]["@Id"]
	material = assinador.assinar(para_xml(dps).encode("utf-8"), identificador)

	return {"DPS": {**dps["DPS"], **montar_signature(identificador, material)}}


def _consultar(tabela: TabelaNfse, codigo: str, campo: str, regra: str) -> None:
	try:
		consultar(tabela, codigo)
	except CodigoForaDaTabela as erro:
		raise DpsInvalida(str(erro), campo, regra) from erro


def conferir_fuso(momento: datetime, campo: str) -> None:
	"""O fuso que `TSDateTimeUTC` aceita. Vale para a DPS e para o evento."""
	fuso = momento.utcoffset()
	exigir(fuso is not None, "A data de emissão precisa trazer o fuso horário", campo)
	exigir(
		timedelta(hours=-11) <= fuso <= timedelta(hours=12) and not fuso % timedelta(hours=1),
		f"O leiaute só aceita fuso de hora cheia, de -11:00 a +12:00; recebido {fuso}. Confira o fuso horário nas configurações do sistema",
		campo,
	)


def _conferir_datas(dados: DadosDps) -> None:
	exigir(isinstance(dados.emissao, datetime), "A emissão precisa ter data e hora", "emissao")
	conferir_fuso(dados.emissao, "emissao")
	# `datetime` é subclasse de `date`, e a hora sairia escrita em `dCompet`.
	exigir(
		not isinstance(dados.competencia, datetime) and hasattr(dados.competencia, "isoformat"),
		"A competência é uma data, sem hora",
		"competencia",
	)
	exigir(
		dados.competencia <= dados.emissao.date(),
		"A competência não pode ser posterior à emissão",
		"competencia",
		"E0015",
	)


def _identificador(dados: DadosDps, documento: str, numero: str) -> str:
	tipo = TIPO_INSCRICAO_CNPJ if len(documento) == 14 else TIPO_INSCRICAO_CPF

	try:
		return montar_identificador_dps(
			dados.municipio_emissor,
			tipo,
			documento,
			serie_do_aplicativo(dados.serie),
			numero,
			leiaute=_LEIAUTE,
		)
	except IdentificadorInvalido as erro:
		raise DpsInvalida(str(erro), erro.campo) from erro


def _documento(valor: str, campo: str, quem: str, regras: tuple[str, str]) -> dict:
	"""`{"CNPJ": ...}` ou `{"CPF": ...}`, com o dígito conferido."""
	try:
		documento = validar_cpf_cnpj(valor)
	except ValidacaoFiscalError as erro:
		regra = regras[0] if len(limpar(valor)) == 14 else regras[1]
		raise DpsInvalida(f"Documento do {quem}: {erro}", campo, regra) from erro

	return {"CNPJ" if len(documento) == 14 else "CPF": documento}


def _prestador(prestador: PrestadorDps) -> dict:
	campo = "prestador"
	simples, apuracao = prestador.simples, prestador.apuracao_simples

	if simples is SimplesNacional.ME_EPP:
		exigir(
			apuracao in APURACOES_DO_SIMPLES,
			"ME e EPP do Simples precisam do regime de apuração dos tributos (1, 2 ou 3)",
			campo,
			"E0166",
		)
	else:
		exigir(not apuracao, "O regime de apuração do Simples é só de ME e EPP", campo, "E0162")

	if prestador.regime_especial is not RegimeEspecial.NENHUM:
		exigir(simples is not SimplesNacional.MEI, "O MEI não tem regime especial de ISS", campo, "E0174")
		exigir(
			apuracao != APURACAO_TUDO_PELO_SIMPLES,
			"Quem apura o ISS pelo Simples não tem regime especial",
			campo,
			"E0175",
		)

	return {
		**_documento(prestador.documento, campo, "prestador", ("E0080", "E0096")),
		"IM": _inscricao_municipal(prestador.inscricao_municipal, campo),
		"regTrib": {
			"opSimpNac": simples.value,
			"regApTribSN": apuracao or None,
			"regEspTrib": prestador.regime_especial.value,
		},
	}


def _inscricao_municipal(valor: str, campo: str) -> str | None:
	inscricao = (valor or "").strip()
	# Código não se corta: os 15 primeiros dígitos seriam a inscrição de outro contribuinte.
	exigir(len(inscricao) <= 15, f"A inscrição municipal tem até 15 posições, recebido {inscricao!r}", campo)

	return inscricao or None


def _tomador(tomador: TomadorDps | None, documento_do_prestador: str) -> dict | None:
	if tomador is None:
		return None

	campo = "tomador"
	documento = _documento(tomador.documento, campo, "tomador", ("E0188", "E0206"))
	exigir(documento.get("CNPJ") != documento_do_prestador, "O tomador é o próprio prestador", campo, "E0202")
	nome = texto_do_leiaute(tomador.nome, _MAXIMO_DO_NOME)
	exigir(bool(nome), "Falta o nome do tomador", campo, "E0233")

	telefone = re.sub(r"[\s()+.-]", "", tomador.telefone or "")
	exigir(
		not telefone or bool(re.fullmatch(r"[0-9]{6,20}", telefone)),
		f"O telefone do tomador deve ter de 6 a 20 dígitos, recebido {tomador.telefone!r}",
		campo,
	)
	email = (tomador.email or "").strip()
	exigir(
		not email or (len(email) <= _MAXIMO_DO_EMAIL and bool(_EMAIL.fullmatch(email))),
		f"E-mail do tomador inválido ou com mais de {_MAXIMO_DO_EMAIL} posições: {email!r}",
		campo,
		"E0247",
	)

	return {
		**documento,
		"IM": _inscricao_municipal(tomador.inscricao_municipal, campo),
		"xNome": nome,
		"end": _endereco(tomador.endereco) if tomador.endereco else None,
		"fone": telefone or None,
		"email": email or None,
	}


def _endereco(endereco: EnderecoNacional) -> dict:
	campo = "tomador"
	_consultar(TabelaNfse.MUNICIPIOS, endereco.municipio, campo, "E0238")
	cep = re.sub(r"[\s.-]", "", endereco.cep or "")
	exigir(
		bool(re.fullmatch(r"[0-9]{8}", cep)), f"O CEP deve ter 8 dígitos, recebido {endereco.cep!r}", campo
	)

	partes = {
		"xLgr": texto_do_leiaute(endereco.logradouro, 255),
		"nro": texto_do_leiaute(endereco.numero, 60),
		"xCpl": texto_do_leiaute(endereco.complemento, 156) or None,
		"xBairro": texto_do_leiaute(endereco.bairro, 60),
	}

	for tag, rotulo in (("xLgr", "logradouro"), ("nro", "número"), ("xBairro", "bairro")):
		exigir(bool(partes[tag]), f"Falta o {rotulo} no endereço do tomador", campo)

	return {"endNac": {"cMun": endereco.municipio, "CEP": cep}, **partes}


def _servico(servico: ServicoDps, simples: SimplesNacional) -> dict:
	campo = "servico"
	codigo = servico.codigo_nacional
	_consultar(TabelaNfse.SERVICOS, codigo, campo, "E0310")
	exigir(
		not codigo.startswith("99"),
		f"O serviço {codigo} é do item 99, sem ISS nem ICMS, que ainda não é montado",
		campo,
	)
	exigir(
		codigo not in _SERVICOS_COM_OBRA,
		f"O serviço {codigo} exige os dados da obra, que ainda não são montados",
		campo,
		"E0370",
	)
	exigir(
		not codigo.startswith(_SERVICOS_COM_EVENTO),
		f"O serviço {codigo} exige os dados do evento, que ainda não são montados",
		campo,
		"E0390",
	)

	try:
		consultar_local_da_prestacao(servico.municipio_prestacao)
	except CodigoForaDaTabela as erro:
		raise DpsInvalida(str(erro), campo, "E0302") from erro

	if servico.codigo_municipal:
		exigir(
			simples is not SimplesNacional.MEI,
			"O MEI não informa o código municipal do serviço",
			campo,
			"E0313",
		)
		exigir(
			codigo_municipal_valido(servico.codigo_municipal),
			f"O código municipal do serviço tem 3 dígitos e não é 000, recebido {servico.codigo_municipal!r}",
			campo,
			"E0315",
		)

	if servico.nbs:
		_consultar(TabelaNfse.NBS, servico.nbs, campo, "E0316")

	descricao = texto_livre(servico.descricao)
	exigir(bool(descricao), "Falta a descrição do serviço", campo)
	# Recusada, e não cortada: o fim da descrição pode ser justamente o que o contrato exige declarar.
	exigir(
		len(descricao) <= _MAXIMO_DA_DESCRICAO,
		f"A descrição do serviço tem {len(descricao)} posições; o limite é {_MAXIMO_DA_DESCRICAO}",
		campo,
	)

	return {
		"locPrest": {"cLocPrestacao": servico.municipio_prestacao},
		"cServ": {
			"cTribNac": codigo,
			"cTribMun": servico.codigo_municipal or None,
			"cNBS": servico.nbs or None,
			"xDescServ": descricao,
		},
	}


def _valores(valores: ValoresDps) -> dict:
	campo = "valores"
	servico = dinheiro(valores.servico, "O valor do serviço", campo)
	# O XSD aceita zero; a recusa é do projeto: atendimento sem cobrança não gera NFS-e.
	exigir(valores.servico > 0, "O valor do serviço precisa ser maior que zero", campo)

	return {
		"vServPrest": {"vServ": servico},
		"vDescCondIncond": _descontos(valores),
	}


def _descontos(valores: ValoresDps) -> dict | None:
	grupo = {}

	for tag, valor, rotulo, regra in (
		("vDescIncond", valores.desconto_incondicionado, "O desconto incondicionado", "E0431"),
		("vDescCond", valores.desconto_condicionado, "O desconto condicionado", "E0432"),
	):
		escrito = dinheiro(valor, rotulo, "valores")

		if valor:
			exigir(
				valor < valores.servico, f"{rotulo} deve ser menor que o valor do serviço", "valores", regra
			)
			grupo[tag] = escrito

	return grupo or None
