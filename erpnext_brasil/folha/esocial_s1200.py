# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-1200 (evtRemun): Remuneração de trabalhador vinculado ao RGPS.

Primeira fatia do eSocial modelada neste projeto — escolhida por ser o evento
periódico mais próximo do que `folha/` já calcula (`docs/rh-estado-esocial.md`
registrou por que o eSocial inteiro é grande demais para "só continuar" sem recortar
uma fatia primeiro).

O que esta fatia cobre, e o que não cobre
------------------------------------------------
Este módulo modela os grupos verificados contra o XSD literal do evento —
`ideEvento`, `ideEmpregador`, `ideTrabalhador` (com `infoComplem`), `ItemRemuneracao`,
`RemunPerApur`, `IdeEstabLot`, `InfoPerApur` e `DmDev` — a árvore inteira que aninha
uma linha de rubrica dentro do período/estabelecimento/lotação/categoria do
trabalhador. **Não modela**: `infoMV` (múltiplos vínculos empregatícios) e
`procJudTrab` (processos judiciais que afetam a tributação) dentro de
`ideTrabalhador` — grupos raros, deliberadamente fora de escopo, ver docstring de
`IdeTrabalhador`; `infoPerAnt`/`ideADC` dentro de `DmDev` (remuneração de período
anterior por acordo/convenção coletiva retroativos) — outro grupo raro, mesma
decisão; e a serialização para XML/assinatura/envio, que é a "camada de transporte",
uma fatia à parte (ver `docs/rh-estado-esocial.md`). O objetivo aqui é ter a árvore de
negócio pronta e testada antes de montar o envelope XML, mesmo espírito de
`fiscal/documento/nfe.py` ter modelado `Identificacao`/`montar_ide` antes de qualquer
assinatura ou envio.

Correção de 2026-12-22: o leiaute era o anterior
------------------------------------------------
A primeira versão deste módulo seguia um XSD mais antigo, e o evento seria recusado. A
árvore foi refeita contra o `evtRemun.xsd` de `v_S_01_03_00`: saíram `nisTrab` e `vrUnit`,
`codCBO` foi para `infoComplCont` (dentro de `dmDev`), `ideTabRubr` é obrigatório, e
`vrRubr` tem de ser maior que zero.

Fonte do XSD: não o oficial `gov.br/esocial` diretamente
------------------------------------------------------------------
A página oficial de leiautes (`gov.br/esocial/.../leiautes-esocial-v-1.3`) é HTML
acessível — ao contrário da maioria das fontes `gov.br` deste projeto — mas grande
demais para as ferramentas de busca extraírem o XSD literal sem perda (o resumo
devolvido generaliza tipos e omite `pattern`/`totalDigits`). O XSD usado para os
tipos e tamanhos abaixo veio de `github.com/tiagoravache/eSocial`
(`Exemplos/ACBrDFe/ACBreSocial2.0/Schemas/evtRemun.xsd`) — um projeto open-source de
integração fiscal brasileira (mesma família do `nfephp-org` já usado para os XSDs da
NF-e neste projeto), não a fonte primária. Tratado com a mesma cautela: os tamanhos e
padrões batem com o que a busca agregada por `codIncCP`/`codIncIRRF`/`codIncFGTS`
confirmou de forma independente, mas não houve leitura direta do XSD publicado pelo
próprio `gov.br/esocial`.

`tpAmb`: mesmos códigos da NF-e, rótulo diferente
--------------------------------------------------------
`1` = Produção, `2` = **Produção Restrita** (não "Homologação", o rótulo usado pela
NF-e para o mesmo código `2`) — mesma numeração, nome diferente. Confirmado via
`gov.br/esocial` (Perguntas Frequentes): "2-Produção restrita é válido apenas para
teste... 1-Produção deve ser usado quando o envio for efetivamente oficial".

Funções puras: nenhuma dependência do Frappe.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios
from erpnext_brasil.folha.esocial_s1010 import TABELA_DE_RUBRICAS_PADRAO

__all__ = [
	"AMBIENTE_PRODUCAO",
	"AMBIENTE_PRODUCAO_RESTRITA",
	"CATEGORIAS_SEM_CADASTRO",
	"INDICADOR_APURACAO_DECIMO_TERCEIRO",
	"INDICADOR_APURACAO_MENSAL",
	"DmDev",
	"EsocialInvalido",
	"IdeEmpregador",
	"IdeEstabLot",
	"IdeEvento",
	"IdeTrabalhador",
	"InfoComplCont",
	"InfoComplem",
	"InfoPerApur",
	"ItemRemuneracao",
	"RemunPerApur",
	"linhas_de_inss_irrf",
	"montar_evento_s1200",
	"validar_digito_unico",
]

AMBIENTE_PRODUCAO = 1
AMBIENTE_PRODUCAO_RESTRITA = 2

_PADRAO_NR_INSC_EMPREGADOR = re.compile(r"[A-Z0-9]{8}|\d{11}|[A-Z0-9]{12}\d{2}")
_PADRAO_NR_INSC_ESTABELECIMENTO = re.compile(r"\d{12}|[A-Z0-9]{12}\d{2}")


CATEGORIAS_SEM_CADASTRO = frozenset({701, 711, 712, 741})
"""Autônomos e MEI: não têm S-2200 e, em regra, nem S-2300.

Só para eles vão `infoComplem` e `infoComplCont`. Nos demais o leiaute **proíbe** o grupo,
porque os dados já estão no cadastro do trabalhador.
"""


class EsocialInvalido(ValueError):
	"""Dado que impede a montagem do evento — campo fora do padrão do XSD."""


def validar_digito_unico(valor: int, campo: str) -> None:
	"""Pública desde que ganhou uma segunda chamadora real (`esocial_s1299.py`) — mesmo
	motivo generalizar de `integracao/party.uf_da_parte`, não suposição de uso futuro."""
	if not (0 <= valor <= 9):
		raise EsocialInvalido(f"{campo} deve ser um dígito único (0-9), recebido {valor}")


def _validar_nr_insc(valor: str, padrao: re.Pattern, campo: str = "nrInsc") -> None:
	"""Só o formato do XSD, que já admite o CNPJ alfanumérico. O dígito verificador é
	responsabilidade de quem monta o evento."""
	if not padrao.fullmatch(valor):
		raise EsocialInvalido(f"{campo} fora do formato do leiaute, recebido {valor!r}")


# indApuracao — confirmado por busca agregada, ausente do XSD (que só declara
# xs:byte livre): 1 = apuração mensal normal (perApur em "AAAA-MM"), 2 = segunda
# parcela do décimo terceiro salário (perApur em "AAAA", só o ano). A 1ª parcela do
# 13º usa indApuracao=1 (vai junto da folha normal do mês em que foi paga) — só a
# 2ª parcela usa o valor 2, enviada separadamente.
INDICADOR_APURACAO_MENSAL = 1
INDICADOR_APURACAO_DECIMO_TERCEIRO = 2


@dataclass(frozen=True)
class IdeEvento:
	"""Grupo `ideEvento` do S-1200.

	`nr_recibo` é obrigatório quando `ind_retif == 2` (retificação) — o próprio XSD
	marca o campo como opcional (`minOccurs=0`), mas a regra de negócio (confirmada
	via busca agregada às Perguntas Frequentes do eSocial) o torna obrigatório nesse
	caso; verificado aqui como invariante, não deixado para a SEFAZ rejeitar depois.

	`ind_apuracao` decide o formato de `per_apur` — não são dois campos
	independentes: mensal (`INDICADOR_APURACAO_MENSAL`) exige "AAAA-MM" (7
	caracteres); décimo terceiro (`INDICADOR_APURACAO_DECIMO_TERCEIRO`) exige só o
	ano, "AAAA" (4 caracteres). Este campo tinha ficado de fora do primeiro
	incremento deste módulo — descoberto e corrigido ao montar a serialização XML
	completa, quando ficou claro que "perApur entre 4 e 7 caracteres" sozinho não
	bastava para saber qual dos dois formatos era exigido em cada caso.
	"""

	ind_retif: int
	ind_apuracao: int
	per_apur: str
	tp_amb: int
	proc_emi: int
	ver_proc: str
	nr_recibo: str | None = None

	def __post_init__(self):
		if self.ind_retif not in (1, 2):
			raise EsocialInvalido(
				f"indRetif deve ser 1 (original) ou 2 (retificação), recebido {self.ind_retif}"
			)

		if self.ind_retif == 2 and not self.nr_recibo:
			raise EsocialInvalido("nrRecibo é obrigatório quando indRetif=2 (retificação)")

		if self.ind_apuracao not in (INDICADOR_APURACAO_MENSAL, INDICADOR_APURACAO_DECIMO_TERCEIRO):
			raise EsocialInvalido(
				f"indApuracao deve ser 1 (mensal) ou 2 (décimo terceiro), recebido {self.ind_apuracao}"
			)

		if self.ind_apuracao == INDICADOR_APURACAO_MENSAL and len(self.per_apur) != 7:
			raise EsocialInvalido(
				f"perApur deve ter 7 caracteres (formato AAAA-MM) quando indApuracao=1, "
				f"recebido {self.per_apur!r}"
			)

		if self.ind_apuracao == INDICADOR_APURACAO_DECIMO_TERCEIRO and len(self.per_apur) != 4:
			raise EsocialInvalido(
				f"perApur deve ter 4 caracteres (formato AAAA) quando indApuracao=2, "
				f"recebido {self.per_apur!r}"
			)

		if self.tp_amb not in (AMBIENTE_PRODUCAO, AMBIENTE_PRODUCAO_RESTRITA):
			raise EsocialInvalido(
				f"tpAmb deve ser 1 (Produção) ou 2 (Produção Restrita), recebido {self.tp_amb}"
			)

		validar_digito_unico(self.proc_emi, "procEmi")

		if not (1 <= len(self.ver_proc) <= 20):
			raise EsocialInvalido(f"verProc deve ter entre 1 e 20 caracteres, recebido {self.ver_proc!r}")

		if self.nr_recibo is not None and not (1 <= len(self.nr_recibo) <= 40):
			raise EsocialInvalido(f"nrRecibo deve ter entre 1 e 40 caracteres, recebido {self.nr_recibo!r}")


@dataclass(frozen=True)
class IdeEmpregador:
	"""Grupo `ideEmpregador` (`TEmpregador`) — `tp_insc` 1=CNPJ, `tp_insc` 4=CPF (para
	o empregador doméstico), mesma convenção usada em outros eventos do eSocial —
	**enumeração não confirmada por leitura direta do XSD oficial nesta rodada**, só
	pelo padrão amplamente documentado em fontes de mercado; `nr_insc` em si é
	validado apenas pelo formato XSD (8 a 15 dígitos), não pelo dígito verificador de
	CNPJ/CPF — essa validação já existe em `fiscal/validators` e é responsabilidade
	de quem monta o evento, não deste módulo (mesma separação de `nfe.py` não validar
	de novo o que `party.py` já valida na gravação do cadastro)."""

	tp_insc: int
	nr_insc: str

	def __post_init__(self):
		validar_digito_unico(self.tp_insc, "tpInsc")
		_validar_nr_insc(self.nr_insc, _PADRAO_NR_INSC_EMPREGADOR)


@dataclass(frozen=True)
class ItemRemuneracao:
	"""Uma linha de `detVerbas`/`itensRemun` (`TItemRemuneracao`) — o valor de uma
	rubrica no período.

	`cod_rubr`/`ide_tab_rubr` vêm da tabela de rubricas do próprio empregador (evento
	S-1010, cadastro prévio): este módulo nunca infere um código de rubrica.

	`vr_rubr` tem de ser maior que zero (validação do campo em `T_itensRemun`). O sentido da
	verba, provento ou desconto, está no cadastro da rubrica e nunca no sinal do valor.
	"""

	cod_rubr: str
	vr_rubr: Decimal
	ide_tab_rubr: str = TABELA_DE_RUBRICAS_PADRAO
	qtd_rubr: Decimal | None = None
	fator_rubr: Decimal | None = None

	def __post_init__(self):
		if not (1 <= len(self.cod_rubr) <= 30):
			raise EsocialInvalido(f"codRubr deve ter entre 1 e 30 caracteres, recebido {self.cod_rubr!r}")

		if not (1 <= len(self.ide_tab_rubr) <= 8):
			raise EsocialInvalido(
				f"ideTabRubr deve ter entre 1 e 8 caracteres, recebido {self.ide_tab_rubr!r}"
			)

		for campo, valor in (
			("vrRubr", self.vr_rubr),
			("qtdRubr", self.qtd_rubr),
			("fatorRubr", self.fator_rubr),
		):
			if valor is not None and valor <= 0:
				raise EsocialInvalido(f"{campo} da rubrica {self.cod_rubr} deve ser maior que zero: {valor}")


@dataclass(frozen=True)
class InfoComplem:
	"""Grupo `infoComplem`: identifica o trabalhador que **não** está cadastrado no eSocial.

	Não preencher para quem tem admissão (S-2200) ou início de TSVE (S-2300): a condição do
	grupo no leiaute é "N" quando há cadastro ativo no período."""

	nm_trab: str
	dt_nascto: date

	def __post_init__(self):
		if not (2 <= len(self.nm_trab) <= 70):
			raise EsocialInvalido(f"nmTrab deve ter entre 2 e 70 caracteres, recebido {self.nm_trab!r}")


@dataclass(frozen=True)
class InfoComplCont:
	"""Grupo `infoComplCont` de `dmDev`: o CBO de quem não tem S-2300 correspondente."""

	cod_cbo: str
	nat_atividade: int | None = None

	def __post_init__(self):
		if not self.cod_cbo.isdigit() or len(self.cod_cbo) != 6:
			raise EsocialInvalido(f"codCBO deve ter 6 dígitos numéricos, recebido {self.cod_cbo!r}")

		if self.nat_atividade not in (None, 1, 2):
			raise EsocialInvalido(f"natAtividade deve ser 1 ou 2, recebido {self.nat_atividade}")


@dataclass(frozen=True)
class IdeTrabalhador:
	"""Grupo `ideTrabalhador` — cobre `cpfTrab`/`infoComplem`.

	**Fora de escopo, deliberadamente**: `infoMV` (o trabalhador tem outros vínculos
	simultâneos que afetam o teto do INSS) e `procJudTrab` (uma decisão judicial muda
	a tributação de alguma verba) — ambos raros e cada um exigiria sua própria tabela
	de domínio; incluí-los sem uma fonte tão bem verificada quanto o resto deste
	módulo arriscaria uma modelagem errada silenciosa, pior que não ter nenhuma."""

	cpf_trab: str
	info_complem: InfoComplem | None = None

	def __post_init__(self):
		if not self.cpf_trab.isdigit() or len(self.cpf_trab) != 11:
			raise EsocialInvalido(
				f"cpfTrab deve ter exatamente 11 dígitos numéricos, recebido {self.cpf_trab!r}"
			)


@dataclass(frozen=True)
class RemunPerApur:
	"""Grupo `remunPerApur` — as linhas de rubrica (`itensRemun`) de um período,
	dentro de um estabelecimento/lotação (`IdeEstabLot`). Limite do XSD: 1 a 200
	itens; `infoSaudeColet`/`infoAgNocivo` não modelados (grupos condicionais a
	situações específicas — plano de saúde coletivo, agente nocivo — fora de escopo
	pela mesma razão de `infoMV`/`procJudTrab`)."""

	itens_remun: tuple[ItemRemuneracao, ...]
	matricula: str | None = None
	ind_simples: int | None = None

	def __post_init__(self):
		if not self.itens_remun:
			raise EsocialInvalido("remunPerApur precisa de ao menos uma linha em itensRemun")

		if len(self.itens_remun) > 200:
			raise EsocialInvalido(f"itensRemun aceita no máximo 200 linhas, recebido {len(self.itens_remun)}")

		if self.matricula is not None and not (1 <= len(self.matricula) <= 30):
			raise EsocialInvalido(f"matricula deve ter entre 1 e 30 caracteres, recebido {self.matricula!r}")

		if self.ind_simples is not None:
			validar_digito_unico(self.ind_simples, "indSimples")


@dataclass(frozen=True)
class IdeEstabLot:
	"""Grupo `ideEstabLot` — identifica o estabelecimento/lotação tributária a que
	pertence cada `RemunPerApur`. Limite do XSD: até 500 lotações por período, até 8
	`RemunPerApur` por lotação (competências concorrentes, ex. mês normal + rescisão
	no mesmo período)."""

	tp_insc: int
	nr_insc: str
	cod_lotacao: str
	remun_per_apur: tuple[RemunPerApur, ...]
	qtd_dias_av: int | None = None

	def __post_init__(self):
		validar_digito_unico(self.tp_insc, "tpInsc")
		_validar_nr_insc(self.nr_insc, _PADRAO_NR_INSC_ESTABELECIMENTO)

		if not (1 <= len(self.cod_lotacao) <= 30):
			raise EsocialInvalido(
				f"codLotacao deve ter entre 1 e 30 caracteres, recebido {self.cod_lotacao!r}"
			)

		if not self.remun_per_apur:
			raise EsocialInvalido("ideEstabLot precisa de ao menos um remunPerApur")

		if len(self.remun_per_apur) > 8:
			raise EsocialInvalido(
				f"remunPerApur aceita no máximo 8 ocorrências, recebido {len(self.remun_per_apur)}"
			)

		if self.qtd_dias_av is not None and not (0 <= self.qtd_dias_av <= 99):
			raise EsocialInvalido(f"qtdDiasAv deve ter 1 ou 2 dígitos, recebido {self.qtd_dias_av}")


@dataclass(frozen=True)
class InfoPerApur:
	"""Grupo `infoPerApur` — a lista de estabelecimentos/lotações do período. Limite
	do XSD: até 500 `ideEstabLot`."""

	ide_estab_lot: tuple[IdeEstabLot, ...]

	def __post_init__(self):
		if not self.ide_estab_lot:
			raise EsocialInvalido("infoPerApur precisa de ao menos um ideEstabLot")

		if len(self.ide_estab_lot) > 500:
			raise EsocialInvalido(
				f"ideEstabLot aceita no máximo 500 ocorrências, recebido {len(self.ide_estab_lot)}"
			)


@dataclass(frozen=True)
class DmDev:
	"""Grupo `dmDev` — o "demonstrativo de valores devidos" de uma categoria de
	trabalhador no período. `cod_categ` é a categoria do eSocial (tabela de domínio
	própria — ex. 101 empregado geral; enumeração completa não modelada nesta rodada,
	só o formato de 3 dígitos é validado).

	**Fora de escopo, deliberadamente**: `infoPerAnt`/`ideADC` — remuneração de
	período anterior por acordo/convenção coletiva com efeito retroativo, um grupo
	raro com sua própria árvore aninhada (`idePeriodo`, análoga a `infoPerApur`); a
	mesma decisão de não modelar sem fonte tão verificada quanto o resto."""

	ide_dm_dev: str
	cod_categ: int
	info_per_apur: InfoPerApur | None = None
	info_compl_cont: InfoComplCont | None = None

	def __post_init__(self):
		if not (1 <= len(self.ide_dm_dev) <= 30):
			raise EsocialInvalido(f"ideDmDev deve ter entre 1 e 30 caracteres, recebido {self.ide_dm_dev!r}")

		if not (100 <= self.cod_categ <= 999):
			raise EsocialInvalido(f"codCateg deve ter exatamente 3 dígitos, recebido {self.cod_categ}")


def linhas_de_inss_irrf(
	inss: Decimal, irrf: Decimal, *, cod_rubrica_inss: str, cod_rubrica_irrf: str
) -> tuple[ItemRemuneracao, ...]:
	"""Ponte entre os valores já calculados por `folha/inss.py`/`folha/irrf.py` e as
	linhas de `detVerbas` do S-1200.

	`cod_rubrica_inss`/`cod_rubrica_irrf` vêm de quem chama — a tabela de rubricas
	(evento S-1010) é configuração do empregador, este módulo não a modela (ver
	docstring de `ItemRemuneracao`). Valor zero **não** gera linha: o leiaute exige
	`vrRubr` maior que zero, e uma linha zerada recusaria o evento inteiro.
	"""
	return tuple(
		ItemRemuneracao(cod_rubr=codigo, vr_rubr=valor)
		for codigo, valor in ((cod_rubrica_inss, inss), (cod_rubrica_irrf, irrf))
		if valor
	)


def _item_remuneracao(item: ItemRemuneracao) -> dict:
	return sem_vazios(
		{
			"codRubr": item.cod_rubr,
			"ideTabRubr": item.ide_tab_rubr,
			"qtdRubr": item.qtd_rubr,
			"fatorRubr": item.fator_rubr,
			"vrRubr": item.vr_rubr,
		}
	)


def _remun_per_apur(remun: RemunPerApur) -> dict:
	return sem_vazios(
		{
			"matricula": remun.matricula,
			"indSimples": remun.ind_simples,
			"itensRemun": [_item_remuneracao(item) for item in remun.itens_remun],
		}
	)


def _ide_estab_lot(estab: IdeEstabLot) -> dict:
	return sem_vazios(
		{
			"tpInsc": estab.tp_insc,
			"nrInsc": estab.nr_insc,
			"codLotacao": estab.cod_lotacao,
			"qtdDiasAv": estab.qtd_dias_av,
			"remunPerApur": [_remun_per_apur(remun) for remun in estab.remun_per_apur],
		}
	)


def _dm_dev(dm: DmDev) -> dict:
	grupo = {
		"ideDmDev": dm.ide_dm_dev,
		"codCateg": dm.cod_categ,
	}

	if dm.info_per_apur is not None:
		grupo["infoPerApur"] = {
			"ideEstabLot": [_ide_estab_lot(estab) for estab in dm.info_per_apur.ide_estab_lot]
		}

	if dm.info_compl_cont is not None:
		grupo["infoComplCont"] = sem_vazios(
			{
				"codCBO": dm.info_compl_cont.cod_cbo,
				"natAtividade": dm.info_compl_cont.nat_atividade,
			}
		)

	return grupo


def _info_complem(info: InfoComplem) -> dict:
	# O eSocial usa AAAA-MM-DD; o SPED usa DDMMAAAA. Trocá-los é rejeição que não diz qual
	# campo está errado.
	return {"nmTrab": info.nm_trab, "dtNascto": info.dt_nascto.isoformat()}


def montar_evento_s1200(
	id_evento: str,
	ide_evento: IdeEvento,
	ide_empregador: IdeEmpregador,
	ide_trabalhador: IdeTrabalhador,
	dm_dev: tuple[DmDev, ...],
) -> dict:
	"""Monta o evento `evtRemun` completo, na ordem do leiaute.

	Faltava: o S-1000 tinha `montar_evento_s1000` desde o início, e o S-1200 — o evento da
	**folha**, o mais transmitido de todos — só tinha as dataclasses. A varredura de costura
	que destravou a transmissão encontrou o buraco: dava para validar cada grupo e não dava
	para produzir o evento.

	Por que `ideEvento` do S-1200 é maior que o do S-1000
	------------------------------------------------------------
	O do S-1000 tem três campos (`tpAmb`, `procEmi`, `verProc`); este tem seis, porque um
	evento de folha é **de um período** e pode ser **retificação**: `indRetif`, `nrRecibo`,
	`indApuracao` e `perApur` não existem no evento de cadastro do empregador.

	Copiar a montagem do S-1000 e trocar o nome da raiz produziria um `evtRemun` sem
	período — aceito pelo serializador, recusado pelo eSocial. É a analogia entre eventos
	irmãos que este projeto trata como o erro mais caro.

	`nrRecibo` sai quando é `None`: o grupo já garante, no `__post_init__`, que ele existe
	quando `indRetif == 2`.
	"""
	if not dm_dev:
		raise EsocialInvalido("evtRemun precisa de ao menos um demonstrativo (dmDev)")

	return montar_raiz(
		"evtRemun",
		id_evento,
		{
			"ideEvento": sem_vazios(
				{
					"indRetif": ide_evento.ind_retif,
					"nrRecibo": ide_evento.nr_recibo,
					"indApuracao": ide_evento.ind_apuracao,
					"perApur": ide_evento.per_apur,
					"tpAmb": ide_evento.tp_amb,
					"procEmi": ide_evento.proc_emi,
					"verProc": ide_evento.ver_proc,
				}
			),
			"ideEmpregador": {
				"tpInsc": ide_empregador.tp_insc,
				"nrInsc": ide_empregador.nr_insc,
			},
			"ideTrabalhador": sem_vazios(
				{
					"cpfTrab": ide_trabalhador.cpf_trab,
					"infoComplem": _info_complem(ide_trabalhador.info_complem)
					if ide_trabalhador.info_complem is not None
					else None,
				}
			),
			"dmDev": [_dm_dev(dm) for dm in dm_dev],
		},
	)
