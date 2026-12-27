# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grupo `imposto` do item: ICMS, IPI, PIS, COFINS, ISSQN, e o encaixe do IBS/CBS.

Escopo deste módulo — leia antes de estender
---------------------------------------------
O XSD define **cerca de 20 variantes de ICMS** por CST/CSOSN (`ICMS00`, `ICMS10`,
`ICMS20`, ..., `ICMSSN900`), cada uma com seu próprio conjunto de campos. Modelar as 20
não cabia neste incremento, e fazê-lo pela metade seria pior que ser explícito sobre o
recorte. Estão cobertas as variantes que `fiscal/impostos/icms.py` já sabe calcular:

- **ICMS00** — tributação integral;
- **ICMS20** — redução de base;
- **ICMS40/41/60** — isenta / não tributada / cobrado anteriormente por ST (mesma forma,
  o que muda é só o CST e a eventual desoneração);
- **ICMSSN101/102/500** — Simples Nacional: com crédito, sem crédito (o grupo 102 também leva 103, 300 e 400)
  e ICMS cobrado anteriormente por ST.

**Fora do escopo, e não finja que está coberto**: ICMS-ST nas variantes próprias
(`ICMSPart`, `ICMSST`), `PISST`/`COFINSST`, `II` (imposto de importação). Adicionar
precisa vir acompanhado do cálculo correspondente — este módulo só monta o que a
apuração sabe calcular, nunca o contrário.

DIFAL (`ICMSUFDest`) já está coberto — não é mais gap
------------------------------------------------------------
`fiscal/impostos/icms.calcular_difal` já calculava o diferencial de alíquotas (EC
87/2015) desde antes, mas este módulo não sabia montar o grupo `ICMSUFDest` da
NF-e — o cálculo existia sem ter como entrar no XML. `montar_icms_uf_dest`
(`_grupo_icms_uf_dest`) fecha essa lacuna: monta os nove campos do grupo,
confirmados contra a NT 2015.003 (`vBCUFDest`, `vBCFCPUFDest`, `pFCPUFDest`,
`pICMSUFDest`, `pICMSInter`, `pICMSInterPart`, `vFCPUFDest`, `vICMSUFDest`,
`vICMSUFRemet`, nesta ordem).

`vICMSUFRemet` existe no leiaute, mas é **sempre zero desde 2019**
------------------------------------------------------------------------------
A partilha do DIFAL entre origem e destino foi um regime de transição (EC 87/2015):
a partir de 2019, 100% do diferencial vai para o destino — não há mais parcela para
a UF de origem. O campo continua existindo no XSD (não foi removido), só que seu
valor é estruturalmente zero a partir dessa data. Este módulo não hardcoda esse
"sempre 100%" — `percentual_partilha_destino` é parâmetro obrigatório, calculado
por quem chama a partir da data da operação, mesma disciplina de nunca supor uma
alíquota legalmente faseada (ver `ibs_cbs.py`/`ANO_TESTE`, `boleto.py`/bases de
fator de vencimento).

A escolha de qual variante montar (mercadoria × serviço, qual CST de ICMS) é do
chamador — este módulo não infere natureza de operação a partir de dado incompleto.

IBS/CBS já está pronto
-----------------------
`fiscal/documento/ibs_cbs_xml.py` já monta o grupo `IBSCBS`. Este módulo só o encaixa
como irmão de `ICMS`/`ISSQN` dentro de `imposto` — não duplica a lógica.
"""

from decimal import Decimal

from erpnext_brasil.fiscal.codigos.tabelas import ORIGEM_MERCADORIA
from erpnext_brasil.fiscal.documento.ibs_cbs_xml import grupo_ibscbs_item
from erpnext_brasil.fiscal.impostos.apuracao import ApuracaoItem
from erpnext_brasil.fiscal.impostos.icms import arredondar

__all__ = [
	"CSOSN_COM_CREDITO",
	"CSOSN_SUPORTADOS",
	"CST_COM_ICMS_DESONERADO",
	"CST_ICMS_SUPORTADOS",
	"ImpostoInvalido",
	"grupo_do_difal",
	"montar_icms_uf_dest",
	"montar_imposto_item",
]

CST_ICMS_SUPORTADOS = ("00", "20", "40", "41", "60")
"""Os CSTs que `montar_imposto_item` sabe montar — não a tabela inteira do leiaute.

Exposto porque o Select de `br_cst_icms` precisa oferecer **exatamente** estes: um valor
a mais na tela produziria `ImpostoInvalido` no meio da emissão, depois de o usuário já ter
escolhido; um a menos esconderia caso que o código cobre.

Fora daqui ficam, entre outros, o `10`/`70` (ICMS-ST na própria operação) e o `51`
(diferimento) — cada um exige grupo XML próprio, com campos que este projeto ainda não
modela. Ampliar a lista sem implementar o grupo é o erro que a constante evita.
"""

CSOSN_COM_CREDITO = "101"

_GRUPO_DO_CSOSN = {
	CSOSN_COM_CREDITO: "ICMSSN101",
	"102": "ICMSSN102",
	"103": "ICMSSN102",
	"300": "ICMSSN102",
	"400": "ICMSSN102",
	"500": "ICMSSN500",
}

CSOSN_SUPORTADOS = tuple(_GRUPO_DO_CSOSN)
"""Os CSOSN que `montar_imposto_item` monta. Fora ficam 201 a 203 (ST na própria operação) e 900 (outros).

O 900 da devolução de compra não passa por aqui: `devolucao.py` o monta a partir do grupo do fornecedor.
"""

ORIGENS_VALIDAS = tuple(ORIGEM_MERCADORIA.codigos)

_GRUPO_DO_CST_SEM_IMPOSTO = {"40": "ICMS40", "41": "ICMS40", "60": "ICMS60"}
"""O leiaute não tem `ICMS41`: a não tributada vai no grupo `ICMS40`, com CST 41 (`leiauteNFe_v4.00.xsd`)."""

EXIGIBILIDADES_DO_ISS = ("1", "2", "3", "4", "5", "6", "7")
"""Valores de `indISS` no `leiauteNFe_v4.00.xsd`."""

_P_ICMS_INTER = {Decimal("0.04"): "4.00", Decimal("0.07"): "7.00", Decimal("0.12"): "12.00"}
"""`pICMSInter` é enumeração no `leiauteNFe_v4.00.xsd`, com duas casas: `12.0000` é recusado."""

CENQ_TRIBUTACAO_NORMAL = "999"

# CSTs em que `vICMSDeson`/`motDesICMS` fazem sentido — desoneração condicional
# (ex.: isenção de IPVA/ICMS para taxista). Confirmado no leiaute e no guia de uso.
CST_COM_ICMS_DESONERADO = ("20", "30", "40", "41", "70", "90")

# Motivos de desoneração do ICMS (campo `motDesICMS`), tabela do leiaute.
MOTIVO_DESONERACAO = {
	"1": "Táxi",
	"3": "Produtor Agropecuário",
	"9": "Outros",
	"12": "Órgão de fomento e desenvolvimento agropecuário",
}


class ImpostoInvalido(ValueError):
	def __init__(self, mensagem: str, campo: str = ""):
		super().__init__(mensagem)
		self.campo = campo


def _valor(quantia) -> str:
	return str(arredondar(Decimal(str(quantia or 0))))


def _percentual(fracao: Decimal) -> str:
	"""Alíquota do ICMS/IPI/PIS/COFINS no XML é percentual com até 4 casas."""
	return str((fracao * 100).quantize(Decimal("0.0001")))


def _grupo_icms_integral(apuracao: ApuracaoItem, origem: str) -> dict:
	"""ICMS00 — tributação integral. Também serve de base para as demais variantes."""
	return {
		"orig": origem,
		"CST": "00",
		"modBC": "3",  # valor da operação — as demais modalidades não são calculadas aqui
		"vBC": _valor(apuracao.base_icms),
		"pICMS": _percentual(apuracao.icms.aliquota),
		"vICMS": _valor(apuracao.icms.valor),
	}


def _grupo_icms_reduzido(apuracao: ApuracaoItem, origem: str) -> dict:
	"""ICMS20 — redução de base. `pRedBC` é obrigatório nesta variante."""
	if apuracao.item.reducao_icms <= 0:
		raise ImpostoInvalido("ICMS20 exige percentual de redução de base maior que zero", "reducao_icms")

	return {
		"orig": origem,
		"CST": "20",
		"modBC": "3",
		"pRedBC": _percentual(apuracao.item.reducao_icms),
		"vBC": _valor(apuracao.icms.base),
		"pICMS": _percentual(apuracao.icms.aliquota),
		"vICMS": _valor(apuracao.icms.valor),
	}


def _grupo_icms_isento_ou_nao_tributado(cst: str, origem: str) -> dict:
	"""ICMS40/41/60 — isenta, não tributada, ou ST cobrada anteriormente.

	Sem base nem alíquota: por definição não há ICMS a destacar. `vICMSDeson` e
	`motDesICMS` ficam fora — são para desoneração condicional, que este app não calcula.
	"""
	if cst not in ("40", "41", "60"):
		raise ImpostoInvalido(f"CST {cst} não é isenção/não tributação/ST anterior", "cst")

	return {"orig": origem, "CST": cst}


def _grupo_icms_simples_nacional(apuracao: ApuracaoItem, csosn: str, origem: str) -> dict:
	"""Os grupos do CSOSN. O crédito do 101 não é ICMS destacado: não soma em `vICMS` nem entra na apuração."""
	grupo = {"orig": origem, "CSOSN": csosn}

	if csosn == CSOSN_COM_CREDITO:
		aliquota = apuracao.item.aliquota_credito_sn

		if aliquota <= 0:
			raise ImpostoInvalido(
				"CSOSN 101 exige a alíquota do crédito de ICMS (cadastro da empresa ou linha)",
				"aliquota_credito_sn",
			)

		grupo["pCredSN"] = _percentual(aliquota)
		grupo["vCredICMSSN"] = _valor(apuracao.item.valor_liquido * aliquota)

	return grupo


def _grupo_ipi(apuracao: ApuracaoItem, tributado: bool) -> dict:
	"""Grupo IPI: `IPITrib` quando há incidência, `IPINT` quando não (fora do campo).

	`cEnq` é obrigatório no grupo; 999 é "Tributação normal IPI; Outros" (Anexo XIV do MOC,
	por fonte secundária). Enquadramento especial (isenção, suspensão) não é modelado.
	"""
	cst = "50" if tributado else "53"

	if not tributado:
		return {"cEnq": CENQ_TRIBUTACAO_NORMAL, "IPINT": {"CST": cst}}

	return {
		"cEnq": CENQ_TRIBUTACAO_NORMAL,
		"IPITrib": {
			"CST": cst,
			"vBC": _valor(apuracao.ipi.base),
			"pIPI": _percentual(apuracao.item.aliquota_ipi),
			"vIPI": _valor(apuracao.ipi.valor),
		},
	}


def _grupo_pis(apuracao: ApuracaoItem) -> dict:
	"""PIS: `PISAliq`, ou `PISOutr` com CST 99 zerado para o optante do Simples.

	O 99 segue a orientação da SEFAZ-PB aos optantes (que remete à NT 2009/004); há quem use 49. Declarar CST 01
	afirmaria uma contribuição destacada, que o optante não tem.
	"""
	if apuracao.pis_cofins.no_das:
		return {"PISOutr": {"CST": "99", "vBC": "0.00", "pPIS": "0.0000", "vPIS": "0.00"}}

	return {
		"PISAliq": {
			"CST": "01",
			"vBC": _valor(apuracao.pis_cofins.base),
			"pPIS": _percentual(apuracao.pis_cofins.aliquota_pis),
			"vPIS": _valor(apuracao.pis_cofins.pis),
		}
	}


def _grupo_cofins(apuracao: ApuracaoItem) -> dict:
	"""COFINS, mesmo padrão do PIS."""
	if apuracao.pis_cofins.no_das:
		return {"COFINSOutr": {"CST": "99", "vBC": "0.00", "pCOFINS": "0.0000", "vCOFINS": "0.00"}}

	return {
		"COFINSAliq": {
			"CST": "01",
			"vBC": _valor(apuracao.pis_cofins.base),
			"pCOFINS": _percentual(apuracao.pis_cofins.aliquota_cofins),
			"vCOFINS": _valor(apuracao.pis_cofins.cofins),
		}
	}


def _grupo_issqn(
	base: Decimal,
	aliquota: Decimal,
	municipio: str,
	item_lista_servico: str,
	exigibilidade: str,
	incentivo_fiscal: bool,
) -> dict:
	"""ISSQN — para item de serviço. Mutuamente exclusivo com ICMS no mesmo item.

	`exigibilidade` (`indISS`, 1 a 7) e `incentivo_fiscal` (`indIncentivo`) são obrigatórios no leiaute e não têm
	padrão aqui: supor "exigível, sem incentivo" afirmaria ao fisco algo que ninguém informou.
	"""
	if exigibilidade not in EXIGIBILIDADES_DO_ISS:
		raise ImpostoInvalido(
			f"Exigibilidade do ISS {exigibilidade!r} não existe no leiaute (1 a 7)", "exigibilidade"
		)

	if not municipio:
		raise ImpostoInvalido("Município de incidência do ISSQN é obrigatório", "municipio")

	if not item_lista_servico:
		raise ImpostoInvalido(
			"Item da lista de serviços (LC 116) é obrigatório para ISSQN", "item_lista_servico"
		)

	valor_iss = arredondar(base * aliquota)

	return {
		"vBC": _valor(base),
		"vAliq": _percentual(aliquota),
		"vISSQN": _valor(valor_iss),
		# O nome oficial é cMunFG (mesmo nome do grupo ide), não cMunFGISS — nome que
		# pareceria natural por analogia com cMunFGIBS, mas não existe no leiaute.
		"cMunFG": municipio,
		"cListServ": item_lista_servico,
		"indISS": exigibilidade,
		"indIncentivo": "1" if incentivo_fiscal else "2",
	}


def montar_icms_uf_dest(
	resultado_difal: dict,
	aliquota_interestadual: Decimal,
	aliquota_interna_destino: Decimal,
	percentual_partilha_destino: Decimal,
	aliquota_fcp: Decimal = Decimal(0),
) -> dict:
	"""Grupo `ICMSUFDest` — partilha do DIFAL (EC 87/2015) entre origem e destino.

	`resultado_difal` é a saída de `fiscal/impostos/icms.calcular_difal` (mesmo
	`aliquota_fcp` usado nos dois, para que `resultado_difal["fcp"]` e os campos de
	FCP aqui montados venham da mesma base). `percentual_partilha_destino` nunca é
	suposto — ver docstring do módulo sobre por que `vICMSUFRemet` não é hardcodado
	como zero, mesmo sendo estruturalmente zero desde 2019.
	"""
	if not (Decimal("0") <= percentual_partilha_destino <= Decimal("1")):
		raise ImpostoInvalido(
			"percentual_partilha_destino deve ser uma fração entre 0 e 1",
			"percentual_partilha_destino",
		)

	if aliquota_interestadual not in _P_ICMS_INTER:
		raise ImpostoInvalido(
			f"Alíquota interestadual {aliquota_interestadual} não existe no leiaute (4%, 7% ou 12%)",
			"aliquota_interestadual",
		)

	difal = resultado_difal["difal"]
	v_icms_uf_dest = arredondar(difal * percentual_partilha_destino)
	v_icms_uf_remet = arredondar(difal - v_icms_uf_dest)

	grupo = {"vBCUFDest": _valor(resultado_difal["base_destino"])}

	if aliquota_fcp:
		grupo["vBCFCPUFDest"] = _valor(resultado_difal["base_destino"])
		grupo["pFCPUFDest"] = _percentual(aliquota_fcp)

	grupo.update(
		{
			"pICMSUFDest": _percentual(aliquota_interna_destino),
			"pICMSInter": _P_ICMS_INTER[aliquota_interestadual],
			"pICMSInterPart": _percentual(percentual_partilha_destino),
		}
	)

	if aliquota_fcp:
		grupo["vFCPUFDest"] = _valor(resultado_difal["fcp"])

	grupo["vICMSUFDest"] = _valor(v_icms_uf_dest)
	grupo["vICMSUFRemet"] = _valor(v_icms_uf_remet)

	return grupo


def grupo_do_difal(apuracao: ApuracaoItem) -> dict | None:
	"""O `ICMSUFDest` do item apurado, ou `None`. O destino fica com 100% desde 2019 (ADCT, art. 99, V)."""
	if not apuracao.difal:
		return None

	return montar_icms_uf_dest(
		apuracao.difal,
		aliquota_interestadual=apuracao.item.aliquota_icms,
		aliquota_interna_destino=apuracao.item.aliquota_interna_destino,
		percentual_partilha_destino=Decimal(1),
		aliquota_fcp=apuracao.item.aliquota_fcp_destino,
	)


def montar_imposto_item(
	apuracao: ApuracaoItem,
	cst_icms: str | None = None,
	csosn: str | None = None,
	icms_tributado: bool = True,
	ipi_tributado: bool | None = None,
	issqn: dict | None = None,
	icms_uf_dest: dict | None = None,
	origem: str = "0",
) -> dict:
	"""Monta o grupo `imposto` de um item.

	    `cst_icms` e `csosn` são mutuamente exclusivos: regime normal informa CST, Simples
	    Nacional informa CSOSN. Informar ISSQN torna o item de serviço, e é incompatível com
	    ICMS/IPI no mesmo item — mercadoria e serviço não se misturam no mesmo detalhe.

	    `icms_uf_dest` (saída de `montar_icms_uf_dest`) entra como `ICMSUFDest`, irmão de `ICMS`, depois da
	    `COFINS` e antes do `IBSCBS` (sequência do `leiauteNFe_v4.00.xsd`, conferida em 2026-12-24; até então ia
	    dentro de `ICMS`, e o esquema recusa). Incompatível com ISSQN pela mesma razão que ICMS em si é.

	    `origem` é o dígito da Tabela A (`ORIGEM_MERCADORIA`). Quem emite tem de informá-lo: o padrão "0" afirma
	    que a mercadoria é nacional.

	    O grupo IBS/CBS entra sempre que a apuração o tiver calculado, independente do item
	ser mercadoria ou serviço: a reforma tributária alcança os dois.
	"""
	if icms_uf_dest and issqn:
		raise ImpostoInvalido(
			"Item de serviço (ISSQN) não tem ICMSUFDest: mercadoria e serviço não se misturam no mesmo item",
			"icms_uf_dest",
		)
	if cst_icms and csosn:
		raise ImpostoInvalido("Informe CST ou CSOSN, nunca os dois", "cst_icms")

	if issqn and (cst_icms or csosn):
		raise ImpostoInvalido(
			"Item de serviço (ISSQN) não tem ICMS: mercadoria e serviço não se misturam no mesmo item",
			"issqn",
		)

	if origem not in ORIGENS_VALIDAS:
		raise ImpostoInvalido(f"Origem da mercadoria {origem!r} não existe na Tabela A", "origem")

	if csosn and csosn not in CSOSN_SUPORTADOS:
		raise ImpostoInvalido(f"CSOSN {csosn!r} não é montado por este módulo", "csosn")

	grupo: dict = {}

	if issqn:
		grupo["ISSQN"] = _grupo_issqn(**issqn)
	elif csosn:
		grupo["ICMS"] = {_GRUPO_DO_CSOSN[csosn]: _grupo_icms_simples_nacional(apuracao, csosn, origem)}
	elif cst_icms == "00":
		grupo["ICMS"] = {"ICMS00": _grupo_icms_integral(apuracao, origem)}
	elif cst_icms == "20":
		grupo["ICMS"] = {"ICMS20": _grupo_icms_reduzido(apuracao, origem)}
	elif cst_icms in _GRUPO_DO_CST_SEM_IMPOSTO:
		grupo["ICMS"] = {
			_GRUPO_DO_CST_SEM_IMPOSTO[cst_icms]: _grupo_icms_isento_ou_nao_tributado(cst_icms, origem)
		}
	else:
		raise ImpostoInvalido(
			f"CST de ICMS {cst_icms!r} não é montado por este módulo — ver docstring para o escopo coberto",
			"cst_icms",
		)

	if not issqn:
		# Sem indicação, a própria apuração responde: o total soma este mesmo valor.
		tributado = bool(apuracao.ipi.valor) if ipi_tributado is None else ipi_tributado
		grupo["IPI"] = _grupo_ipi(apuracao, tributado)

	# Contribuição extinta não vai ao XML nem zerada: `PISAliq` com CST 01 afirmaria
	# uma operação tributada que não existe. ICMSTot continua com vPIS/vCOFINS 0.00.
	# Os grupos são opcionais no XSD (PL_010i), e a NT 2025.002-RTC v1.61 (Q01-20 e S01-20, rejeições 745 e 748)
	# dispensa-os na NF-e emitida em 2027 ou depois.
	if not issqn and not apuracao.pis_cofins.extinto:
		grupo["PIS"] = _grupo_pis(apuracao)
		grupo["COFINS"] = _grupo_cofins(apuracao)

	# A posição importa: o esquema é uma sequência, e o DIFAL vem depois da COFINS e antes do IBS/CBS.
	if icms_uf_dest:
		grupo["ICMSUFDest"] = icms_uf_dest

	ibscbs = grupo_ibscbs_item(
		apuracao.ibs_cbs,
		cst=apuracao.item.cst_ibs_cbs,
		classificacao_tributaria=apuracao.item.classificacao_tributaria,
	)
	grupo.update(ibscbs)

	return {"imposto": grupo}
