# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Montagem do documento NF-e: os grupos `ide`, `emit`, `dest` e `infNFe`.

O que este módulo devolve
-------------------------
Uma árvore de dicionários com os nomes oficiais das tags — não XML pronto. Mesmo motivo
de `ibs_cbs_xml.py`: o ACBrLib consome INI, a ACBr API consome JSON, e emitir XML aqui
obrigaria todo adaptador a desmontá-lo de volta. Dicionário ainda se testa por igualdade.

A consistência que o módulo garante
-----------------------------------
A chave de acesso **repete** dados que também vivem em `ide` — UF, ano/mês, CNPJ do
emitente, modelo, série, número, tipo de emissão e código numérico. Duas fontes para o
mesmo dado é onde divergência silenciosa nasce: um sistema que gere a chave de um lado e
preencha o `ide` de outro acaba emitindo documento cuja chave não corresponde ao próprio
conteúdo.

Aqui a chave é **derivada** do `ide`, nunca informada em paralelo, e o `cDV` do `ide` sai
do mesmo cálculo. Não há como divergirem.

Regras de validação implementadas
---------------------------------
- **Rejeição 897 (regra B03-10)**: o `cNF` não pode ser igual ao `nNF`, nem ter todos os
  dígitos iguais. Vigora em produção desde 02/09/2019, e existe para dificultar código de
  segurança fraco.
- **Emitente é sempre pessoa jurídica com CNPJ**; destinatário aceita CNPJ, CPF ou
  identificação de estrangeiro — o XSD modela isso como escolha exclusiva.

Funções puras: nenhuma dependência do Frappe.
"""

import random
import re
from dataclasses import dataclass, field, replace
from datetime import datetime

from erpnext_brasil.fiscal.documento.assinatura import Assinador, montar_signature
from erpnext_brasil.fiscal.documento.autorizadores_sefaz import UF_CONTINGENCIA_SVC
from erpnext_brasil.fiscal.documento.chave_acesso import calcular_dv, montar_chave, validar_chave
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute, texto_livre
from erpnext_brasil.fiscal.ufs import resolver_uf
from erpnext_brasil.fiscal.validators import limpar, validar_cnpj, validar_cpf_cnpj

__all__ = [
	"MODELO_NFCE",
	"MODELO_NFE",
	"NAMESPACE_NFE",
	"TIPO_EMISSAO_NORMAL",
	"TIPO_EMISSAO_OFFLINE",
	"TIPO_EMISSAO_SVCAN",
	"TIPO_EMISSAO_SVCRS",
	"Destinatario",
	"Emitente",
	"Identificacao",
	"NFeInvalida",
	"assinar_nfe",
	"ativar_contingencia_svc",
	"montar_dest",
	"montar_emit",
	"montar_endereco",
	"montar_ide",
	"montar_infnfe",
	"montar_nfe",
	"sortear_codigo_numerico",
]

NAMESPACE_NFE = "http://www.portalfiscal.inf.br/nfe"

MODELO_NFE = "55"
MODELO_NFCE = "65"

# Textos que a SEFAZ exige fora de produção, sem acento: 598 (NT 2011/002, `xNome` do destinatário) e 373 (`xProd` do
# primeiro item da NFC-e). Sem eles todo teste em homologação é rejeitado.
DESTINATARIO_EM_HOMOLOGACAO = "NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"
PRODUTO_EM_HOMOLOGACAO = "NOTA FISCAL EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"

AMBIENTE_HOMOLOGACAO = "2"
FINALIDADE_DEVOLUCAO = "4"

MAXIMO_DO_TEXTO = 60
"""Nome, logradouro, bairro e município: o mesmo `maxLength` no XSD."""

# `tpImp`: 1 = DANFE retrato; 4 = DANFE NFC-e, o único formato impresso que o modelo 65 aceita (rejeição 709).
IMPRESSAO_POR_MODELO = {MODELO_NFE: "1", MODELO_NFCE: "4"}

# Identificador de local de destino da operação (campo `idDest`).
DESTINO_INTERNA = "1"
DESTINO_INTERESTADUAL = "2"
DESTINO_EXTERIOR = "3"

# Forma de emissão (campo `tpEmis`). Só as usadas neste app têm nome — os demais valores
# do XSD (2/3/4/5/8, contingências deprecadas ou fora de escopo) seguem como literal.
TIPO_EMISSAO_NORMAL = "1"
TIPO_EMISSAO_SVCAN = "6"
TIPO_EMISSAO_SVCRS = "7"
TIPO_EMISSAO_OFFLINE = "9"  # "Contingência off-line da NFC-e" (XSD PL_010i)

# `xJust` (ide) reusa o mesmo tipo/limite de caracteres do `xJust` de cancelamento
# (evento.py) — confirmado no XSD para o campo de cancelamento, e corroborado aqui por
# `nfephp-org/sped-nfe`'s `Factories/Contingency.php`, que valida a mesma faixa para a
# justificativa de entrada em contingência.
JUSTIFICATIVA_CONTINGENCIA_MINIMA = 15
JUSTIFICATIVA_CONTINGENCIA_MAXIMA = 256

_SEQUENCIA_TRIVIAL = re.compile(r"^(\d)\1*$")


class NFeInvalida(ValueError):
	"""Dado que impediria a autorização do documento."""

	def __init__(self, mensagem: str, campo: str = ""):
		super().__init__(mensagem)
		self.campo = campo


def _obrigatorio(valor, campo: str) -> str:
	texto = str(valor or "").strip()

	if not texto:
		raise NFeInvalida(f"O campo {campo} é obrigatório na NF-e", campo)

	return texto


DIGITOS_DO_CODIGO_NUMERICO = 8


def sortear_codigo_numerico(numero: str) -> str:
	"""`cNF`: oito dígitos que não repetem o `nNF` nem são todos iguais.

	As duas restrições são da rejeição 897 (regra B03-10), e `Identificacao.validar`
	confere de novo — este gerador existe para não produzir o que aquela validação
	recusaria, não para substituí-la.

	Sortear não é inventar dado de negócio: o leiaute pede um número cuja única exigência
	é ser ruído. Pedi-lo ao usuário transferiria uma restrição de formato a quem não tem
	como respondê-la.
	"""
	proibido = (numero or "").lstrip("0") or "0"

	for _ in range(100):
		candidato = f"{random.randrange(10**DIGITOS_DO_CODIGO_NUMERICO):08d}"

		if candidato.lstrip("0") != proibido and len(set(candidato)) > 1:
			return candidato

	raise NFeInvalida("não foi possível sortear um cNF válido em 100 tentativas", "codigo_numerico")


def _natureza(valor) -> str:
	"""`natOp` com o limite de 60 caracteres do XSD, não só a checagem de vazio.

	Até a varredura de 2026-09-04 este campo passava por `_obrigatorio`, que só recusa
	vazio. Uma natureza mais longa era montada, assinada, transmitida — e recusada pela
	SEFAZ no fim da cadeia, que é o pior momento possível para descobrir.
	"""
	from erpnext_brasil.fiscal.natureza_operacao import NaturezaInvalida, validar_natureza

	try:
		return validar_natureza(str(valor or ""))
	except NaturezaInvalida as e:
		raise NFeInvalida(str(e), "natureza_operacao") from e


@dataclass(frozen=True)
class Identificacao:
	"""Dados que identificam o documento — origem do grupo `ide` e da chave."""

	uf: str
	municipio_fato_gerador: str
	natureza_operacao: str
	serie: str
	numero: str
	codigo_numerico: str
	emissao: datetime
	tipo_operacao: str = "1"
	"""0 = entrada, 1 = saída."""
	destino: str = DESTINO_INTERNA
	modelo: str = MODELO_NFE
	tipo_emissao: str = "1"
	ambiente: str = "2"
	"""1 = produção, 2 = homologação. O padrão é homologação de propósito: emitir em
	produção precisa ser escolha consciente, não o que acontece se o campo for esquecido."""
	finalidade: str = "1"
	consumidor_final: str = "0"
	presenca: str = "1"
	contingencia_desde: datetime | None = None
	"""`dhCont` — só preenchido quando `tipo_emissao != "1"`. Ver `ativar_contingencia_svc`."""
	justificativa_contingencia: str = ""
	"""`xJust` — obrigatório junto de `contingencia_desde`, 15 a 256 caracteres."""
	nota_devolvida: str = ""
	"""Chave da nota que esta devolve (`NFref/refNFe`). Só na devolução; ver `documento/devolucao.py`."""

	def validar(self) -> None:
		"""Pré-condições do grupo `ide`, incluindo a regra da rejeição 897."""
		if self.emissao.tzinfo is None:
			# `dhEmi` é `TDateTimeUTC` no XSD: o deslocamento (`-03:00`) faz parte do valor, e uma
			# data ingênua serializa sem ele. A integração entregava `get_datetime(posting_date)`
			# e só um teste que olhava a presença de um "T" a deixava passar.
			raise NFeInvalida(
				"A data de emissão (dhEmi) precisa trazer o fuso horário — o XSD recusa a data sem deslocamento",
				"emissao",
			)

		numero = limpar(self.numero).lstrip("0") or "0"
		codigo = limpar(self.codigo_numerico).lstrip("0") or "0"

		if numero == codigo:
			raise NFeInvalida(
				"O código numérico (cNF) não pode ser igual ao número da nota (nNF) — "
				"rejeição 897, regra B03-10",
				"codigo_numerico",
			)

		if _SEQUENCIA_TRIVIAL.match(limpar(self.codigo_numerico)):
			raise NFeInvalida(
				"O código numérico (cNF) não pode ter todos os dígitos iguais — rejeição 897, regra B03-10",
				"codigo_numerico",
			)

		if self.modelo not in (MODELO_NFE, MODELO_NFCE):
			raise NFeInvalida(
				f"Modelo deve ser {MODELO_NFE} (NF-e) ou {MODELO_NFCE} (NFC-e), recebido {self.modelo!r}",
				"modelo",
			)

		# Só na NF-e: na NFC-e a finalidade 4 nem existe, e `nfce.py` a recusa com o motivo próprio.
		if self.modelo == MODELO_NFE and (self.finalidade == FINALIDADE_DEVOLUCAO) != bool(
			self.nota_devolvida
		):
			raise NFeInvalida(
				"A devolução (finNFe 4) exige a chave da nota devolvida, e só ela a informa — rejeição 321",
				"nota_devolvida",
			)

		if self.nota_devolvida:
			validar_chave(self.nota_devolvida)

		if self.tipo_emissao in (TIPO_EMISSAO_SVCAN, TIPO_EMISSAO_SVCRS) and self.modelo != MODELO_NFE:
			raise NFeInvalida(
				"Contingência SVC-AN/SVC-RS é exclusiva de NF-e (modelo 55), nunca de NFC-e",
				"tipo_emissao",
			)

		if self.tipo_emissao == TIPO_EMISSAO_OFFLINE and self.modelo != MODELO_NFCE:
			raise NFeInvalida(
				"Contingência off-line é exclusiva de NFC-e (modelo 65), nunca de NF-e", "tipo_emissao"
			)

		if self.tipo_emissao != TIPO_EMISSAO_NORMAL:
			# "Ao ativar qualquer contingência o XML deve ser remontado com tpEmis,
			# dhCont e xJust" — vale para toda forma de emissão diferente da normal, não
			# só SVC-AN/SVC-RS (ver docs/Contingency.md).
			if self.contingencia_desde is None:
				raise NFeInvalida(
					"tipo_emissao diferente de '1' exige contingencia_desde (dhCont)",
					"contingencia_desde",
				)

			texto = texto_livre(self.justificativa_contingencia)

			if not (JUSTIFICATIVA_CONTINGENCIA_MINIMA <= len(texto) <= JUSTIFICATIVA_CONTINGENCIA_MAXIMA):
				raise NFeInvalida(
					f"A justificativa de contingência deve ter de {JUSTIFICATIVA_CONTINGENCIA_MINIMA} a "
					f"{JUSTIFICATIVA_CONTINGENCIA_MAXIMA} caracteres, recebidos {len(texto)}",
					"justificativa_contingencia",
				)


def ativar_contingencia_svc(
	identificacao: Identificacao, justificativa: str, desde: datetime | None = None
) -> Identificacao:
	"""Devolve uma nova `Identificacao` em contingência SVC-AN/SVC-RS.

	`Identificacao` é imutável (`frozen`) — ativar contingência não muda a original, é
	uma variante nova (mesma disciplina de fronteira usada no resto do app: quem lê
	sempre recebe algo fresco, ninguém muta por conta própria). O chamador precisa
	remontar o `infNFe` a partir do resultado (`montar_infnfe`) e assinar de novo — a
	chave de acesso muda, porque `tpEmis` é uma das suas 44 posições (ver
	`chave_acesso.py`); o documento com a chave antiga deixa de valer.

	O tipo de SVC (`SVC-AN` ou `SVC-RS`) não é escolha do chamador: é fixo pela UF do
	emitente (`UF_CONTINGENCIA_SVC`) — mesma disciplina de "modelo sempre derivado de uma
	única fonte" usada em `TransporteSefaz` para NFC-e. `identificacao.uf` guarda o
	código IBGE (`cUF`), não a sigla; a tabela de contingência é indexada por sigla, daí a
	conversão via `CODIGO_UF_POR_SIGLA` (import local: `inutilizacao.py` importa deste
	módulo, e o import no topo do arquivo criaria um ciclo).
	"""
	from erpnext_brasil.fiscal.documento.inutilizacao import CODIGO_UF_POR_SIGLA

	if identificacao.modelo != MODELO_NFE:
		raise NFeInvalida(
			"Contingência SVC-AN/SVC-RS é exclusiva de NF-e (modelo 55), nunca de NFC-e", "modelo"
		)

	sigla_por_codigo = {codigo: sigla for sigla, codigo in CODIGO_UF_POR_SIGLA.items()}
	sigla = sigla_por_codigo.get(identificacao.uf)
	grupo = UF_CONTINGENCIA_SVC.get(sigla or "")

	if grupo is None:
		raise NFeInvalida(f"UF de código {identificacao.uf!r} não consta no mapa de contingência SVC", "uf")

	tipo_emissao = TIPO_EMISSAO_SVCAN if grupo == "SVCAN" else TIPO_EMISSAO_SVCRS

	nova = replace(
		identificacao,
		tipo_emissao=tipo_emissao,
		contingencia_desde=desde or datetime.now().astimezone(),
		justificativa_contingencia=justificativa,
	)
	nova.validar()

	return nova


@dataclass(frozen=True)
class Emitente:
	"""Quem emite. Sempre pessoa jurídica com CNPJ e Inscrição Estadual."""

	cnpj: str
	nome: str
	inscricao_estadual: str
	regime_tributario: str
	"""CRT: 1 = Simples Nacional, 2 = Simples com excesso de sublimite, 3 = Regime Normal."""
	endereco: dict = field(default_factory=dict)
	nome_fantasia: str = ""
	inscricao_municipal: str = ""
	cnae: str = ""
	regime_ibs_cbs: str = ""
	"""`tpRegimeIBSCBS` (NT 2026.005): só no optante com regime regular ou com opção pendente."""


@dataclass(frozen=True)
class Destinatario:
	"""Para quem se emite. CNPJ, CPF ou identificação de estrangeiro — nunca dois."""

	nome: str
	indicador_ie: str
	"""1 = contribuinte, 2 = isento, 9 = não contribuinte."""
	cnpj_cpf: str = ""
	identificacao_estrangeiro: str = ""
	inscricao_estadual: str = ""
	endereco: dict = field(default_factory=dict)
	suframa: str = ""


def montar_ide(identificacao: Identificacao, chave: str) -> dict:
	"""Monta o grupo `ide`.

	Recebe a chave já pronta para extrair dela o `cDV`, garantindo que os dois nunca
	divirjam — o dígito publicado no `ide` é sempre o da chave que acompanha o documento.

	`dhCont`/`xJust` só entram quando `tipo_emissao != "1"` — posição confirmada no
	construtor de referência (`nfephp-org/sped-nfe`): são os dois últimos elementos do
	grupo, depois de `verProc`, não logo após `tpEmis`.
	"""
	identificacao.validar()

	grupo = {
		"cUF": identificacao.uf,
		"cNF": str(identificacao.codigo_numerico).rjust(8, "0"),
		"natOp": _natureza(identificacao.natureza_operacao),
		"mod": identificacao.modelo,
		"serie": str(identificacao.serie).lstrip("0") or "0",
		"nNF": str(identificacao.numero).lstrip("0") or "0",
		# O XSD (`TDateTimeUTC`) exige o fuso e recusa fração de segundo.
		"dhEmi": identificacao.emissao.isoformat(timespec="seconds"),
		"tpNF": identificacao.tipo_operacao,
		"idDest": identificacao.destino,
		"cMunFG": _obrigatorio(identificacao.municipio_fato_gerador, "município do fato gerador"),
		"tpImp": IMPRESSAO_POR_MODELO[identificacao.modelo],
		"tpEmis": identificacao.tipo_emissao,
		"cDV": chave[-1],
		"tpAmb": identificacao.ambiente,
		"finNFe": identificacao.finalidade,
		"indFinal": identificacao.consumidor_final,
		"indPres": identificacao.presenca,
		"procEmi": "0",
		"verProc": "erpnext_brasil",
	}

	if identificacao.tipo_emissao != TIPO_EMISSAO_NORMAL:
		grupo["dhCont"] = identificacao.contingencia_desde.isoformat(timespec="seconds")
		grupo["xJust"] = texto_livre(identificacao.justificativa_contingencia)

	# Depois da contingência e antes de `gCompraGov`: é a posição do `NFref` no XSD.
	if identificacao.nota_devolvida:
		grupo["NFref"] = {"refNFe": validar_chave(identificacao.nota_devolvida)}

	return grupo


def montar_endereco(
	logradouro: str, numero: str, bairro: str, codigo_municipio: str, municipio: str, uf: str, cep: str
) -> dict:
	"""O conteúdo de `enderEmit` e `enderDest` no Brasil. O estado pode vir por extenso, como o ERPNext o guarda."""
	sigla = resolver_uf(uf)
	cep_limpo, municipio_limpo = limpar(cep), limpar(codigo_municipio)

	if not sigla:
		raise NFeInvalida(f"UF do endereço não reconhecida: {uf!r}", "uf")

	if not (cep_limpo.isdigit() and len(cep_limpo) == 8):
		raise NFeInvalida(f"CEP deve ter 8 dígitos, recebido {cep!r}", "cep")

	if not (municipio_limpo.isdigit() and len(municipio_limpo) == 7):
		raise NFeInvalida(
			f"Código do município no IBGE deve ter 7 dígitos, recebido {codigo_municipio!r}",
			"codigo_municipio",
		)

	return {
		"xLgr": _obrigatorio(texto_do_leiaute(logradouro, MAXIMO_DO_TEXTO), "logradouro"),
		"nro": _obrigatorio(texto_do_leiaute(numero, MAXIMO_DO_TEXTO), "número do endereço"),
		"xBairro": _obrigatorio(texto_do_leiaute(bairro, MAXIMO_DO_TEXTO), "bairro"),
		"cMun": municipio_limpo,
		"xMun": _obrigatorio(texto_do_leiaute(municipio, MAXIMO_DO_TEXTO), "município"),
		"UF": sigla,
		"CEP": cep_limpo,
	}


def montar_emit(emitente: Emitente) -> dict:
	"""Monta o grupo `emit`. O CNPJ é validado aqui — inclusive alfanumérico."""
	try:
		cnpj = validar_cnpj(emitente.cnpj)
	except ValueError as e:
		raise NFeInvalida(f"CNPJ do emitente inválido: {e}", "cnpj") from e

	# Na ordem do `xs:sequence`, inclusive os opcionais.
	grupo = {
		"CNPJ": cnpj,
		"xNome": _obrigatorio(texto_do_leiaute(emitente.nome, MAXIMO_DO_TEXTO), "razão social do emitente"),
		"xFant": texto_do_leiaute(emitente.nome_fantasia, MAXIMO_DO_TEXTO),
		"enderEmit": dict(emitente.endereco),
		"IE": _obrigatorio(limpar(emitente.inscricao_estadual), "Inscrição Estadual do emitente"),
		"IM": emitente.inscricao_municipal,
		"CNAE": emitente.cnae,
		"CRT": _obrigatorio(emitente.regime_tributario, "regime tributário (CRT)"),
		"tpRegimeIBSCBS": emitente.regime_ibs_cbs,
	}

	# Campos opcionais entram só quando preenchidos: tag vazia é rejeição, não omissão.
	return {tag: valor for tag, valor in grupo.items() if valor or tag == "enderEmit"}


def montar_dest(destinatario: Destinatario) -> dict:
	"""Monta o grupo `dest`.

	CNPJ, CPF e identificação de estrangeiro são mutuamente exclusivos no XSD — informar
	mais de um é rejeição. A escolha é feita pelo que veio preenchido, e informar os dois
	é erro explícito em vez de escolha silenciosa.
	"""
	tem_documento = bool(limpar(destinatario.cnpj_cpf))
	tem_estrangeiro = bool(destinatario.identificacao_estrangeiro.strip())

	if tem_documento and tem_estrangeiro:
		raise NFeInvalida(
			"Destinatário não pode ter CNPJ/CPF e identificação de estrangeiro ao mesmo "
			"tempo: o layout admite apenas um",
			"cnpj_cpf",
		)

	if not tem_documento and not tem_estrangeiro:
		raise NFeInvalida("Destinatário precisa de CNPJ, CPF ou identificação de estrangeiro", "cnpj_cpf")

	grupo: dict = {}

	if tem_documento:
		try:
			documento = validar_cpf_cnpj(destinatario.cnpj_cpf)
		except ValueError as e:
			raise NFeInvalida(f"CPF/CNPJ do destinatário inválido: {e}", "cnpj_cpf") from e

		grupo["CNPJ" if len(documento) == 14 else "CPF"] = documento
	else:
		grupo["idEstrangeiro"] = destinatario.identificacao_estrangeiro.strip()

	grupo["xNome"] = _obrigatorio(
		texto_do_leiaute(destinatario.nome, MAXIMO_DO_TEXTO), "nome do destinatário"
	)

	if destinatario.endereco:
		grupo["enderDest"] = dict(destinatario.endereco)

	grupo["indIEDest"] = _obrigatorio(destinatario.indicador_ie, "indicador de IE do destinatário")

	# A IE só é informada quando o destinatário é contribuinte; informá-la para isento
	# ou não contribuinte é rejeição.
	if destinatario.indicador_ie == "1":
		grupo["IE"] = _obrigatorio(
			limpar(destinatario.inscricao_estadual), "Inscrição Estadual do destinatário"
		)

	if destinatario.suframa:
		grupo["ISUF"] = destinatario.suframa

	return grupo


def montar_infnfe(
	identificacao: Identificacao,
	emitente: Emitente,
	destinatario: Destinatario | None,
	itens: list[dict],
	totais: dict,
	transp: dict | None = None,
	pag: dict | None = None,
	cobr: dict | None = None,
	infadic: dict | None = None,
	compra_governamental: dict | None = None,
	compra: dict | None = None,
	versao: str = "4.00",
) -> dict:
	"""Monta `infNFe` completo, com a chave derivada da identificação.

	A chave **não** é parâmetro: é calculada a partir do `ide` e do CNPJ do emitente. Duas
	fontes para o mesmo dado produziriam documento cuja chave não corresponde ao conteúdo,
	e o erro só apareceria na validação da SEFAZ.

	O atributo `Id` é a chave prefixada por "NFe", como o layout exige.

	`destinatario` só pode ser `None` na NFC-e, em que o consumidor pode não se identificar.
	"""
	if not itens:
		raise NFeInvalida("A NF-e precisa de ao menos um item", "itens")

	if destinatario is None and identificacao.modelo != MODELO_NFCE:
		raise NFeInvalida("A NF-e exige destinatário; só a NFC-e admite consumidor não identificado", "dest")

	# transp e pag são obrigatórios no XSD (sem minOccurs="0") — mesmo quando não há
	# transporte real (modFrete="9") ou pagamento a destacar (tPag="90"), o grupo precisa
	# existir. Inventar um valor aqui seria decidir por conta própria dado de negócio que
	# não é nosso; falhar alto e pedir ao chamador é a alternativa correta.
	if not transp:
		raise NFeInvalida(
			"O grupo transp é obrigatório — use montar_transp('9', ...) quando não há transporte a relatar",
			"transp",
		)

	if not pag:
		raise NFeInvalida(
			"O grupo pag é obrigatório — use montar_pag([{'forma': '90', 'valor': None}]) "
			"quando não há pagamento a destacar",
			"pag",
		)

	identificacao.validar()

	chave = montar_chave(
		uf=identificacao.uf,
		ano_mes=identificacao.emissao.strftime("%y%m"),
		cnpj=emitente.cnpj,
		modelo=identificacao.modelo,
		serie=identificacao.serie,
		numero=identificacao.numero,
		tipo_emissao=identificacao.tipo_emissao,
		codigo_numerico=identificacao.codigo_numerico,
	)

	# Pós-condição: o dígito publicado no `ide` tem de ser o da chave montada.
	if chave[-1] != calcular_dv(chave[:-1]):
		raise NFeInvalida("Inconsistência interna: o dígito da chave não confere", "chave")

	detalhes = [{"@nItem": str(indice), **item} for indice, item in enumerate(itens, start=1)]

	corpo = {
		"@versao": versao,
		"@Id": f"NFe{chave}",
		"ide": montar_ide(identificacao, chave),
		"emit": montar_emit(emitente),
		**({"dest": montar_dest(destinatario)} if destinatario else {}),
		"det": detalhes,
		"total": dict(totais),
		# A ordem destas linhas é a ordem do XSD (`xs:sequence`), não escolha estética:
		# `infNFe` é serializado depois, e trocar a ordem produziria XML válido para
		# outras ferramentas mas rejeitado pelo validador da SEFAZ. Confirmado no
		# `leiauteNFe_v4.00.xsd`: total → transp → cobr → pag → infAdic.
		"transp": _conteudo("transp", transp),
	}

	if identificacao.ambiente == AMBIENTE_HOMOLOGACAO:
		_marcar_homologacao(corpo, identificacao.modelo)

	# Venda a ente público: `gCompraGov` fecha o `ide`, e `compra` (empenho) vem depois de `infAdic`.
	if compra_governamental:
		corpo["ide"]["gCompraGov"] = dict(compra_governamental)

	# `cobr` (fatura e duplicatas) é opcional no XSD e entra **entre** `transp` e `pag`.
	# Venda à vista não tem duplicata, e inventar uma seria declarar um título de crédito
	# que não existe — por isso o grupo só aparece quando há parcelamento de verdade.
	if cobr:
		corpo["cobr"] = _conteudo("cobr", cobr)

	corpo["pag"] = _conteudo("pag", pag)

	if infadic:
		corpo["infAdic"] = _conteudo("infAdic", infadic)

	if compra:
		corpo["compra"] = dict(compra)

	return {"infNFe": corpo}


def _conteudo(nome: str, grupo: dict) -> dict:
	"""O conteúdo do grupo, venha ele puro ou já com o próprio nome, como `montar_transp` e `montar_pag` devolvem.

	Sem isto a emissão gerava `<transp><transp>` e `<pag><pag>`, que o XSD recusa: os testes puros desembrulhavam o
	grupo à mão, e a integração não.
	"""
	return dict(grupo.get(nome, grupo))


def _marcar_homologacao(corpo: dict, modelo: str) -> None:
	"""Troca os textos que a SEFAZ confere em homologação. Os itens recebidos não são alterados."""
	if "dest" in corpo:
		corpo["dest"]["xNome"] = DESTINATARIO_EM_HOMOLOGACAO

	if modelo == MODELO_NFCE:
		primeiro = corpo["det"][0]
		primeiro["prod"] = {**primeiro["prod"], "xProd": PRODUTO_EM_HOMOLOGACAO}


def montar_nfe(infnfe: dict) -> dict:
	"""Envolve `infNFe` na raiz `NFe`, com o namespace do leiaute.

	É neste nível — não dentro de `infNFe` — que a assinatura entra como elemento
	**irmão**: a NF-e usa assinatura *enveloped* (o `Signature` fica dentro do
	elemento que contém o que foi assinado, mas fora do próprio conteúdo assinado).
	`assinar_nfe` é quem acrescenta esse irmão depois.
	"""
	return {"NFe": {"@xmlns": NAMESPACE_NFE, **infnfe}}


def assinar_nfe(nfe: dict, assinador: Assinador) -> dict:
	"""Assina o documento e devolve a árvore completa, com `Signature` anexado.

	A costura entre três módulos que, até aqui, não se conheciam: `serializacao.py`
	(dict → XML, para o assinador poder canonicalizar), `assinatura.py` (estrutura do
	envelope) e a porta `Assinador` (a criptografia em si, local ou remota). O documento
	final tem exatamente a forma que a SEFAZ espera: `NFe > (infNFe, Signature)`.

	Recebe `nfe`, não `infnfe`: o `Id` a assinar é o de `infNFe`, mas o que se
	serializa para calcular o digest é a árvore com o namespace já aplicado — assinar
	antes de aplicar o namespace produziria um digest que não bate com o XML final.
	"""
	id_elemento = nfe["NFe"]["infNFe"]["@Id"]
	xml = para_xml(nfe).encode("utf-8")

	material = assinador.assinar(xml, id_elemento)
	signature = montar_signature(id_elemento, material)

	return {"NFe": {**nfe["NFe"], **signature}}
