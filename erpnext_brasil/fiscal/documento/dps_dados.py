# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os dados de que a DPS da NFS-e nacional é feita, já lidos do cadastro.

São só dados: quem confere e monta é `fiscal/documento/dps.py` e `fiscal/documento/dps_tributos.py`. Alíquota é
fração (`0.05`), como no resto do app; a conversão para percentual acontece na montagem.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from erpnext_brasil.fiscal.codigos.classificacao import ClassificacaoTributaria, CstIbsCbs
from erpnext_brasil.fiscal.codigos.tabelas_nfse import TabelaNfse

__all__ = [
	"CargaTributaria",
	"DadosDps",
	"DpsInvalida",
	"EnderecoNacional",
	"IbsCbsDps",
	"IssDps",
	"PisCofinsDps",
	"PrestadorDps",
	"RegimeEspecial",
	"RetencoesFederais",
	"ServicoDps",
	"SimplesNacional",
	"TomadorDps",
	"TributacaoIss",
	"ValoresDps",
]


class DpsInvalida(ValueError):
	"""Dado que a Sefin recusaria, ou que esta montagem ainda não cobre."""

	def __init__(self, mensagem: str, campo: str = "", regra: str = ""):
		super().__init__(f"{mensagem} (regra {regra})" if regra else mensagem)
		self.campo = campo
		self.regra = regra
		"""O código de rejeição do Anexo I que a recusa antecipa; vazio quando não há um."""


class SimplesNacional(Enum):
	"""`opSimpNac`. O optante pendente (`4`, NT 009) ainda não está no XSD de produção."""

	NAO_OPTANTE = "1"
	MEI = "2"
	ME_EPP = "3"


class RegimeEspecial(Enum):
	"""`regEspTrib`: o regime especial de tributação do ISSQN."""

	NENHUM = "0"
	ATO_COOPERADO = "1"
	ESTIMATIVA = "2"
	MICROEMPRESA_MUNICIPAL = "3"
	NOTARIO_OU_REGISTRADOR = "4"
	PROFISSIONAL_AUTONOMO = "5"
	SOCIEDADE_DE_PROFISSIONAIS = "6"
	OUTROS = "9"


class TributacaoIss(Enum):
	"""`tribISSQN`."""

	TRIBUTAVEL = "1"
	IMUNE = "2"
	EXPORTACAO = "3"
	NAO_INCIDENCIA = "4"


@dataclass(frozen=True)
class EnderecoNacional:
	municipio: str
	"""Código IBGE de 7 dígitos."""
	cep: str
	logradouro: str
	numero: str
	bairro: str
	complemento: str = ""


@dataclass(frozen=True)
class PrestadorDps:
	"""Quem presta o serviço e emite a DPS.

	Não tem nome nem endereço porque a Sefin os recusa quando o emitente é o próprio prestador (`E0121` e `E0128`):
	ela os lê do cadastro da Receita.
	"""

	documento: str
	simples: SimplesNacional
	apuracao_simples: str = ""
	"""`regApTribSN`, só para ME/EPP: `1` tudo pelo Simples; `2` ISSQN fora dele; `3` tributos federais e ISSQN fora."""
	regime_especial: RegimeEspecial = RegimeEspecial.NENHUM
	inscricao_municipal: str = ""
	"""Só se o município a registrou no cadastro nacional: com registro ela é exigida (`E0116`), sem ele é recusada
	(`E0120`). O app não consulta esse cadastro; a decisão é de quem chama."""


@dataclass(frozen=True)
class TomadorDps:
	documento: str
	nome: str
	endereco: EnderecoNacional | None = None
	inscricao_municipal: str = ""
	telefone: str = ""
	email: str = ""


@dataclass(frozen=True)
class ServicoDps:
	codigo_nacional: str
	"""`cTribNac`, 6 dígitos."""
	descricao: str
	municipio_prestacao: str
	codigo_municipal: str = ""
	nbs: str = ""
	"""Exigido junto com o grupo de IBS e CBS (`E0322`)."""


@dataclass(frozen=True)
class ValoresDps:
	servico: Decimal
	desconto_incondicionado: Decimal = Decimal(0)
	desconto_condicionado: Decimal = Decimal(0)


@dataclass(frozen=True)
class IssDps:
	tributacao: TributacaoIss = TributacaoIss.TRIBUTAVEL
	retido_pelo_tomador: bool = False
	aliquota: Decimal | None = None
	"""Fração. Em geral vai vazia, porque a Sefin a lê da parametrização do município; quando é exigida depende do
	convênio dele, que o app não consulta (`E0617` e `E0619`)."""
	tipo_imunidade: str = ""
	"""`tpImunidade`, de `1` a `5`, só na operação imune."""


@dataclass(frozen=True)
class PisCofinsDps:
	"""PIS e COFINS da apuração própria do prestador, e não os retidos."""

	cst: str
	base: Decimal | None = None
	aliquota_pis: Decimal | None = None
	aliquota_cofins: Decimal | None = None


@dataclass(frozen=True)
class RetencoesFederais:
	previdencia: Decimal = Decimal(0)
	irrf: Decimal = Decimal(0)
	contribuicoes: Decimal = Decimal(0)
	"""`vRetCSLL`. Apesar do nome da tag, é a **soma** de CSLL, PIS e COFINS retidos (Anexo I v1.02, linha 354)."""
	tipo_contribuicoes: str = ""
	"""`tpRetPisCofins`: quais delas compõem a soma."""


@dataclass(frozen=True)
class CargaTributaria:
	"""O total aproximado de tributos da Lei nº 12.741/2012. No máximo uma das três formas; nenhuma só vale ao MEI."""

	valores: tuple[Decimal, Decimal, Decimal] | None = None
	"""Em reais: federal, estadual e municipal."""
	percentuais: tuple[Decimal, Decimal, Decimal] | None = None
	"""Em fração: federal, estadual e municipal."""
	percentual_simples: Decimal | None = None
	"""Em fração: a alíquota efetiva do Simples, só para ME/EPP."""


@dataclass(frozen=True)
class IbsCbsDps:
	"""O que o emitente declara de IBS e CBS. Os valores quem calcula é a Sefin."""

	cst: CstIbsCbs
	classificacao: ClassificacaoTributaria
	indicador_operacao: str = ""
	"""`cIndOp`, exigido quando o CST tem tributação de IBS e CBS (`E0860`)."""
	tabela_do_indicador: TabelaNfse | None = None
	"""Em qual das duas edições procurar o indicador; ver `fiscal/codigos/tabelas_nfse.py`."""


@dataclass(frozen=True)
class DadosDps:
	ambiente: str
	"""`1` produção, `2` homologação."""
	emissao: datetime
	"""Com fuso horário."""
	competencia: date
	"""O dia da prestação do serviço."""
	versao_aplicativo: str
	serie: str
	municipio_emissor: str
	prestador: PrestadorDps
	tomador: TomadorDps | None
	"""Sem valor-padrão: a nota sem tomador é permitida, mas tem de ser decisão de quem chama, e não esquecimento."""
	servico: ServicoDps
	valores: ValoresDps
	iss: IssDps
	carga_tributaria: CargaTributaria
	ibs_cbs: IbsCbsDps | None
	"""Sem valor-padrão, pelo mesmo motivo: esquecê-lo faria a Sefin recusar a nota (`E0855`)."""
	pis_cofins: PisCofinsDps | None = None
	retencoes: RetencoesFederais = RetencoesFederais()
