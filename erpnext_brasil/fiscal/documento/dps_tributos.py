# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os grupos de tributos da DPS: ISSQN, federais, carga aproximada, IBS e CBS.

Fonte
-----
XSD `tiposComplexos_v1.02.xsd` (08/12/2026) para a ordem e os formatos, e o Anexo I v1.02 (10/12/2026) para as regras de
rejeição, citadas pelo código em cada recusa. Lidos em 2026-12-26; hashes em `docs/nfse-fontes.md`.

O que só a Sefin sabe, e por isso não se confere aqui
-----------------------------------------------------
- **Se o município da incidência tem convênio ativo.** Disso depende a alíquota do ISSQN ser exigida ou proibida para
  quem não apura o ISSQN pelo Simples (`E0617`, `E0619`, `E0635`, `E0640`). Quem apura pelo Simples não depende disso, e
  esse caso é conferido.
- **Se a classificação tributária exige a tributação regular** (`gTribRegular`, `E0965`): o indicador não está nas
  tabelas que o app importa, e o grupo não é montado.

Funções puras: nenhuma dependência do Frappe.
"""

import re
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from erpnext_brasil.fiscal.codigos.tabelas_nfse import (
	AGUAS_MARITIMAS,
	CodigoForaDaTabela,
	TabelaNfse,
	consultar,
)
from erpnext_brasil.fiscal.documento.dps_dados import (
	CargaTributaria,
	DadosDps,
	DpsInvalida,
	IbsCbsDps,
	PisCofinsDps,
	RegimeEspecial,
	RetencoesFederais,
	SimplesNacional,
	TributacaoIss,
)

__all__ = ["dinheiro", "exigir", "grupo_ibs_cbs", "grupo_trib", "ibs_cbs_obrigatorio"]

APURACAO_TUDO_PELO_SIMPLES = "1"
APURACOES_DO_SIMPLES = (APURACAO_TUDO_PELO_SIMPLES, "2", "3")

ALIQUOTA_MAXIMA_ISS = Decimal("0.05")
ALIQUOTA_MINIMA_RETIDA_NO_SIMPLES = Decimal("0.018")
"""Observação das regras `E0621` e `E0628`."""

INICIO_IBS_CBS_PERMITIDO = date(2026, 1, 1)
INICIO_IBS_CBS = date(2026, 10, 1)
"""Competência a partir da qual o grupo é obrigatório a quem não é do Simples (`E0855`)."""
INICIO_IBS_CBS_SIMPLES = date(2027, 1, 1)
INICIO_IBS_CBS_SIMPLES_ADIADO = date(2027, 3, 1)
SUBITENS_ADIADOS = ("0103", "0105", "0109", "1601")
"""Notícia do CGNFS-e de 13/11/2026 sobre o Ato Conjunto RFB/CGIBS nº 7/2026; o ato não foi lido. O adiamento também
vale às plataformas digitais, que o app não identifica: para elas o grupo é cobrado dois meses antes do exigido."""

_TIPOS_DE_IMUNIDADE = ("1", "2", "3", "4", "5")
_SEM_CONTRIBUICAO_RETIDA = "0"
_CONTRIBUICAO_RETIDA_OPCIONAL = "2"
_TIPOS_DE_CONTRIBUICAO = tuple("0123456789")
_CST_PIS_COFINS = frozenset(
	"00 01 02 03 04 05 06 07 08 09 49 50 51 52 53 54 55 56 60 61 62 63 64 65 66 67 70 71 72 73 74 75 98 99".split()
)

_INDICADORES_DE_IMOVEL = ("020101", "020201", "020202", "020301", "020401")
"""Exigem o grupo de imóvel (`E0932`), que não é montado."""
_INDICADORES_DE_AGUAS_MARITIMAS = (
	"100101",
	"100102",
	"100201",
	"100301",
	"100302",
	"100401",
	"100501",
	"100502",
	"100601",
)
_TABELAS_DE_INDICADOR = (TabelaNfse.INDOP_ANEXO_C, TabelaNfse.INDOP_ANEXO_VII)

_NO_ENDERECO_DO_TOMADOR = re.compile(
	r"(local do domicílio( principal)?|endereço) do (adquirente|destinatário)\b", re.IGNORECASE
)
"""Como as duas edições da tabela começam a descrever a incidência no endereço de quem compra. Aqui o destinatário é
sempre o tomador, e por isso os dois casos são um."""

_CENTAVOS = Decimal("0.01")
_TETO = Decimal(10) ** 15


def exigir(condicao: bool, mensagem: str, campo: str, regra: str = "") -> None:
	if not condicao:
		raise DpsInvalida(mensagem, campo, regra)


def _decimal(valor, rotulo: str, campo: str) -> Decimal:
	exigir(
		isinstance(valor, Decimal) and valor.is_finite() and valor >= 0,
		f"{rotulo} deve ser um Decimal não negativo, recebido {valor!r}",
		campo,
	)

	return valor


def dinheiro(valor: Decimal, rotulo: str, campo: str) -> str:
	"""`TSDec15V2`. Fração de centavo é recusada: arredondar aqui faria a nota divergir da fatura sem aviso."""
	_decimal(valor, rotulo, campo)
	exigir(valor < _TETO, f"{rotulo} passa de 15 dígitos inteiros", campo)
	exigir(valor == valor.quantize(_CENTAVOS), f"{rotulo} tem mais de duas casas decimais: {valor}", campo)

	return f"{valor:.2f}"


def _percentual(fracao: Decimal, rotulo: str, campo: str) -> str:
	"""De fração a percentual com duas casas, sem arredondar: a alíquota declarada é a que o fisco confere."""
	exigir(
		_decimal(fracao, rotulo, campo) < 1, f"{rotulo} deve ser fração menor que 1, recebido {fracao}", campo
	)
	percentual = fracao * 100
	exigir(
		percentual == percentual.quantize(_CENTAVOS),
		f"{rotulo} admite só duas casas no percentual, recebido {percentual}",
		campo,
	)

	return f"{percentual:.2f}"


def _percentual_aproximado(fracao: Decimal, rotulo: str) -> str:
	"""Como `_percentual`, mas arredonda: a Lei nº 12.741/2012 pede valor aproximado."""
	campo = "carga_tributaria"
	arredondada = _decimal(fracao, rotulo, campo).quantize(Decimal("0.0001"), ROUND_HALF_EVEN)

	return _percentual(arredondada, rotulo, campo)


def _tributo(base: Decimal, aliquota: Decimal) -> Decimal:
	"""Meio para o par: é o arredondamento que o Anexo I v1.02 anota nos valores, com tolerância de um centavo."""
	return (base * aliquota).quantize(_CENTAVOS, ROUND_HALF_EVEN)


def grupo_trib(dados: DadosDps) -> dict:
	"""O grupo `trib` de `valores`, na ordem do XSD."""
	grupo = {
		"tribMun": _tributos_municipais(dados),
		"tribFed": _tributos_federais(dados),
		"totTrib": _carga_tributaria(dados.carga_tributaria, dados.prestador.simples, dados.valores.servico),
	}
	# Por último: com uma parcela errada, "a soma passa do valor" esconderia qual delas é.
	_conferir_soma(dados)

	return grupo


def _conferir_soma(dados: DadosDps) -> None:
	valores, retencoes, iss = dados.valores, dados.retencoes, dados.iss
	retido = Decimal(0)

	if iss.retido_pelo_tomador and iss.aliquota is not None:
		retido = _tributo(
			valores.servico - valores.desconto_incondicionado,
			_decimal(iss.aliquota, "A alíquota do ISS", "iss"),
		)

	soma = (
		valores.desconto_incondicionado
		+ valores.desconto_condicionado
		+ _decimal(retencoes.previdencia, "A retenção da previdência", "retencoes")
		+ _decimal(retencoes.irrf, "A retenção do IRRF", "retencoes")
		+ _decimal(retencoes.contribuicoes, "A retenção de CSLL, PIS e COFINS", "retencoes")
		+ retido
	)
	exigir(
		soma <= valores.servico,
		f"Os descontos e as retenções somam {soma}, mais que o valor do serviço ({valores.servico})",
		"valores",
		"E0428",
	)


def _tributos_municipais(dados: DadosDps) -> dict:
	iss = dados.iss
	campo = "iss"
	exigir(
		iss.tributacao is not TributacaoIss.EXPORTACAO,
		"A exportação de serviço exige o grupo de comércio exterior, que ainda não é montado",
		campo,
	)
	tributavel = iss.tributacao is TributacaoIss.TRIBUTAVEL
	imune = iss.tributacao is TributacaoIss.IMUNE

	exigir(
		tributavel or dados.prestador.regime_especial is RegimeEspecial.NENHUM,
		"Serviço imune ou sem incidência do ISS não admite regime especial de tributação",
		campo,
		"E0172",
	)

	if imune:
		exigir(
			iss.tipo_imunidade in _TIPOS_DE_IMUNIDADE,
			f"O serviço imune exige o tipo de imunidade, de 1 a 5; recebido {iss.tipo_imunidade!r}",
			campo,
			"E0592",
		)
	else:
		exigir(not iss.tipo_imunidade, "O tipo de imunidade só cabe no serviço imune", campo, "E0592")

	if iss.retido_pelo_tomador:
		_conferir_retencao_do_iss(dados, tributavel)

	return {
		"tribISSQN": iss.tributacao.value,
		"tpImunidade": iss.tipo_imunidade or None,
		"tpRetISSQN": "2" if iss.retido_pelo_tomador else "1",
		"pAliq": _aliquota_do_iss(dados, tributavel),
	}


def _conferir_retencao_do_iss(dados: DadosDps, tributavel: bool) -> None:
	campo = "iss"
	exigir(tributavel, "Serviço imune ou sem incidência do ISS não admite retenção", campo, "E0580")
	exigir(
		dados.prestador.simples is not SimplesNacional.MEI, "O MEI não sofre retenção de ISS", campo, "E0583"
	)
	exigir(
		dados.prestador.regime_especial is RegimeEspecial.NENHUM,
		"O prestador com regime especial não sofre retenção de ISS",
		campo,
		"E0588",
	)
	exigir(
		dados.tomador is not None and dados.tomador.endereco is not None,
		"Com o ISS retido, o tomador precisa ser identificado e ter o endereço informado",
		"tomador",
		"E0241",
	)


def _aliquota_do_iss(dados: DadosDps, tributavel: bool) -> str | None:
	campo = "iss"
	iss, prestador = dados.iss, dados.prestador
	pelo_simples = prestador.apuracao_simples == APURACAO_TUDO_PELO_SIMPLES

	if iss.aliquota is None:
		exigir(
			not (pelo_simples and iss.retido_pelo_tomador),
			"O ISS retido de quem apura pelo Simples exige a alíquota efetiva",
			campo,
			"E0621",
		)
		return None

	exigir(prestador.simples is not SimplesNacional.MEI, "O MEI não informa alíquota de ISS", campo, "E0600")
	exigir(tributavel, "Serviço imune ou sem incidência do ISS não tem alíquota", campo, "E0602")
	exigir(
		prestador.regime_especial is RegimeEspecial.NENHUM,
		"O prestador com regime especial não informa alíquota de ISS",
		campo,
		"E0604",
	)
	aliquota = _percentual(iss.aliquota, "A alíquota do ISS", campo)
	exigir(
		iss.aliquota <= ALIQUOTA_MAXIMA_ISS, f"A alíquota do ISS não passa de 5%: {aliquota}", campo, "E0595"
	)

	if pelo_simples:
		exigir(
			iss.retido_pelo_tomador,
			"Quem apura o ISS pelo Simples só informa a alíquota quando há retenção",
			campo,
			"E0625",
		)
		exigir(
			iss.aliquota >= ALIQUOTA_MINIMA_RETIDA_NO_SIMPLES,
			f"A alíquota do ISS retido no Simples é de pelo menos 1,8%: {aliquota}",
			campo,
			"E0621",
		)

	return aliquota


def _tributos_federais(dados: DadosDps) -> dict | None:
	pis_cofins, retencoes = dados.pis_cofins, dados.retencoes

	if pis_cofins is None and retencoes == RetencoesFederais():
		return None

	exigir(
		dados.prestador.simples is not SimplesNacional.MEI,
		"O MEI não informa tributos federais na NFS-e",
		"retencoes",
		"E0676",
	)
	servico = dados.valores.servico

	return {
		"piscofins": _pis_cofins(pis_cofins, retencoes, servico),
		"vRetCP": _retencao(retencoes.previdencia, "A retenção da previdência", servico, "E0699"),
		"vRetIRRF": _retencao(retencoes.irrf, "A retenção do IRRF", servico, "E0700"),
		"vRetCSLL": _retencao(retencoes.contribuicoes, "A retenção de CSLL, PIS e COFINS", servico, "E0701"),
	}


def _retencao(valor: Decimal, rotulo: str, servico: Decimal, regra: str) -> str | None:
	"""Zero é "não houve": a tag sai vazia de fora, porque informada ela tem de ser maior que zero."""
	if not valor:
		return None

	exigir(valor < servico, f"{rotulo} deve ser menor que o valor do serviço", "retencoes", regra)

	return dinheiro(valor, rotulo, "retencoes")


def _pis_cofins(
	pis_cofins: PisCofinsDps | None, retencoes: RetencoesFederais, servico: Decimal
) -> dict | None:
	tipo = retencoes.tipo_contribuicoes
	exigir(
		not tipo or tipo in _TIPOS_DE_CONTRIBUICAO,
		f"O tipo de retenção de PIS, COFINS e CSLL vai de 0 a 9, recebido {tipo!r}",
		"retencoes",
	)

	if retencoes.contribuicoes:
		exigir(
			bool(tipo),
			"A retenção de CSLL, PIS e COFINS exige dizer quais delas foram retidas",
			"retencoes",
		)
		exigir(
			tipo != _SEM_CONTRIBUICAO_RETIDA,
			"Há valor de CSLL, PIS e COFINS retidos, mas o tipo diz que nada foi retido",
			"retencoes",
			"E0720",
		)
	else:
		exigir(
			tipo in ("", _SEM_CONTRIBUICAO_RETIDA, _CONTRIBUICAO_RETIDA_OPCIONAL),
			"O tipo diz que houve retenção de CSLL, PIS ou COFINS, mas falta o valor",
			"retencoes",
			"E0724",
		)

	if pis_cofins is None:
		exigir(
			not tipo,
			"O tipo de retenção vai no grupo de PIS e COFINS, que exige o CST deles",
			"pis_cofins",
		)
		return None

	return {**_apuracao_propria(pis_cofins, servico), "tpRetPisCofins": tipo or None}


def _apuracao_propria(pis_cofins: PisCofinsDps, servico: Decimal) -> dict:
	campo = "pis_cofins"
	exigir(pis_cofins.cst in _CST_PIS_COFINS, f"CST de PIS e COFINS desconhecido: {pis_cofins.cst!r}", campo)
	partes = (pis_cofins.base, pis_cofins.aliquota_pis, pis_cofins.aliquota_cofins)

	if partes == (None, None, None):
		return {"CST": pis_cofins.cst}

	exigir(None not in partes, "Informe a base e as duas alíquotas de PIS e COFINS, ou nenhuma delas", campo)
	base, aliquota_pis, aliquota_cofins = partes
	valor_da_base = dinheiro(base, "A base de PIS e COFINS", campo)
	exigir(base <= servico, "A base de PIS e COFINS passa do valor do serviço", campo, "E0677")

	return {
		"CST": pis_cofins.cst,
		"vBCPisCofins": valor_da_base,
		"pAliqPis": _percentual(aliquota_pis, "A alíquota do PIS", campo),
		"pAliqCofins": _percentual(aliquota_cofins, "A alíquota da COFINS", campo),
		"vPis": f"{_tributo(base, aliquota_pis):.2f}",
		"vCofins": f"{_tributo(base, aliquota_cofins):.2f}",
	}


def _carga_tributaria(carga: CargaTributaria, simples: SimplesNacional, servico: Decimal) -> dict:
	campo = "carga_tributaria"
	formas = [f for f in (carga.valores, carga.percentuais, carga.percentual_simples) if f is not None]
	exigir(len(formas) <= 1, "Informe a carga tributária de uma forma só", campo)

	if carga.percentual_simples is not None:
		exigir(
			simples is SimplesNacional.ME_EPP,
			"A alíquota do Simples como carga tributária é só de ME e EPP",
			campo,
			"E0710" if simples is SimplesNacional.MEI else "E0713",
		)
		return {"pTotTribSN": _percentual_aproximado(carga.percentual_simples, "A alíquota do Simples")}

	esferas = ("Fed", "Est", "Mun")

	if carga.valores is not None:
		exigir(
			len(carga.valores) == 3,
			"A carga tributária tem três valores: federal, estadual e municipal",
			campo,
		)
		grupo = {
			f"vTotTrib{esfera}": dinheiro(valor, "A carga tributária", campo)
			for esfera, valor in zip(esferas, carga.valores, strict=True)
		}
		exigir(max(carga.valores) <= servico, "A carga tributária passa do valor do serviço", campo, "E0702")
		return {"vTotTrib": grupo}

	if carga.percentuais is not None:
		exigir(
			len(carga.percentuais) == 3,
			"A carga tributária tem três percentuais: federal, estadual e municipal",
			campo,
		)
		return {
			"pTotTrib": {
				f"pTotTrib{esfera}": _percentual_aproximado(valor, "A carga tributária")
				for esfera, valor in zip(esferas, carga.percentuais, strict=True)
			}
		}

	exigir(
		simples is SimplesNacional.MEI,
		"Falta a carga tributária aproximada (Lei nº 12.741/2012): só o MEI pode deixar de informá-la",
		campo,
		"E0712" if simples is SimplesNacional.ME_EPP else "E0713",
	)

	return {"indTotTrib": "0"}


def ibs_cbs_obrigatorio(simples: SimplesNacional, competencia: date, codigo_nacional: str) -> bool:
	"""Se a Sefin recusa a DPS sem o grupo de IBS e CBS.

	A regra `E0855` não distingue o regime; quem o faz é a nota do leiaute no Anexo I v1.02 (linha 366): para o Simples,
	só a partir de 2027.
	"""
	if simples is SimplesNacional.NAO_OPTANTE:
		return competencia >= INICIO_IBS_CBS

	adiado = codigo_nacional.startswith(SUBITENS_ADIADOS)

	return competencia >= (INICIO_IBS_CBS_SIMPLES_ADIADO if adiado else INICIO_IBS_CBS_SIMPLES)


def grupo_ibs_cbs(dados: DadosDps) -> dict | None:
	"""O grupo `IBSCBS`, ou `None` quando ele ainda não é obrigatório e não foi informado."""
	campo = "ibs_cbs"
	ibs_cbs = dados.ibs_cbs

	if ibs_cbs is None:
		exigir(
			not ibs_cbs_obrigatorio(
				dados.prestador.simples, dados.competencia, dados.servico.codigo_nacional
			),
			f"A competência {dados.competencia:%m/%Y} exige os dados de IBS e CBS",
			campo,
			"E0855",
		)
		return None

	exigir(
		dados.competencia >= INICIO_IBS_CBS_PERMITIDO,
		"IBS e CBS só podem ser informados para competência a partir de 01/01/2026",
		campo,
		"E0850",
	)
	exigir(bool(dados.servico.nbs), "Com IBS e CBS, o serviço precisa do código NBS", "servico", "E0322")
	_conferir_classificacao(ibs_cbs)

	return {
		"cIndOp": _indicador_da_operacao(ibs_cbs, dados),
		"valores": {"trib": {"CST": ibs_cbs.cst.codigo, "cClassTrib": ibs_cbs.classificacao.codigo}},
	}


def _conferir_classificacao(ibs_cbs: IbsCbsDps) -> None:
	campo = "ibs_cbs"
	cst, classificacao = ibs_cbs.cst, ibs_cbs.classificacao
	exigir(
		classificacao.vale_para("indNFSe"),
		f"A classificação tributária {classificacao.codigo} não vale para a NFS-e",
		campo,
		"E0958",
	)
	exigir(
		classificacao.codigo[:3] == cst.codigo,
		f"A classificação tributária {classificacao.codigo} não é do CST {cst.codigo}",
		campo,
		"E0959",
	)
	exigir(
		not cst.exige("ind_gDif"),
		f"O CST {cst.codigo} exige o grupo de diferimento, que ainda não é montado",
		campo,
		"E0972",
	)


def _indicador_da_operacao(ibs_cbs: IbsCbsDps, dados: DadosDps) -> str | None:
	campo = "ibs_cbs"
	cst, codigo = ibs_cbs.cst, ibs_cbs.indicador_operacao

	if cst.proibe("ind_gIBSCBS"):
		exigir(not codigo, f"O CST {cst.codigo} não admite o indicador da operação", campo, "E0859")
		return None

	exigir(
		cst.exige("ind_gIBSCBS"),
		f"A tabela de CST importada não diz se o {cst.codigo} tem tributação de IBS e CBS. Importe-a de novo",
		campo,
	)
	exigir(bool(codigo), f"O CST {cst.codigo} exige o indicador da operação", campo, "E0860")
	exigir(
		ibs_cbs.tabela_do_indicador in _TABELAS_DE_INDICADOR,
		"Falta dizer em qual edição da tabela está o indicador da operação",
		campo,
	)

	try:
		linha = consultar(ibs_cbs.tabela_do_indicador, codigo)
	except CodigoForaDaTabela as erro:
		raise DpsInvalida(str(erro), campo, "E0901") from erro

	exigir(
		codigo not in _INDICADORES_DE_IMOVEL,
		f"O indicador {codigo} exige o grupo de imóvel, que ainda não é montado",
		campo,
		"E0932",
	)
	exigir(
		dados.servico.municipio_prestacao != AGUAS_MARITIMAS or codigo in _INDICADORES_DE_AGUAS_MARITIMAS,
		f"O indicador {codigo} não vale para serviço prestado em águas marítimas",
		campo,
		"E0915",
	)
	incide_no_tomador = _NO_ENDERECO_DO_TOMADOR.match(linha.local)
	exigir(
		not incide_no_tomador or (dados.tomador is not None and dados.tomador.endereco is not None),
		f"Pelo indicador {codigo}, o IBS e a CBS são do município do tomador, que precisa ser identificado e ter o "
		"endereço informado",
		"tomador",
		"E0243" if incide_no_tomador and incide_no_tomador.group(3).lower() == "destinatário" else "E0239",
	)

	return codigo
