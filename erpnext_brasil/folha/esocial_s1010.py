# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""eSocial S-1010 (evtTabRubrica): Tabela de Rubricas.

A peça que faltava para o S-1200 funcionar de verdade
------------------------------------------------------------
Todo módulo do bloco S-1200 (`esocial_s1200.py`, `esocial_lote.py`) recebeu
`cod_rubr`/`ide_tab_rubr` como dado pronto de quem chama, documentando
explicitamente que "a tabela de rubricas (evento S-1010) é configuração do
empregador, este projeto não a modela". Isto modela a estrutura do **evento** que
cria essa configuração — não substitui a decisão de que os códigos em si são
próprios de cada empregador (continuam vindo de fora, aqui só a forma do evento que
os cadastra).

O que este módulo cobre, e o que fica de fora
--------------------------------------------------
Cobre `ideRubrica` e os campos confirmados de `dadosRubrica` — incluindo os quatro
códigos de incidência com enumeração real do XSD (`codIncCP`, `codIncFGTS`,
`codIncCPRP`, `codIncPisPasep`; `codIncIRRF` é só um inteiro livre, sem enum
declarada). Fora de escopo, deliberadamente:

- **`ideProcessoCP`/`ideProcessoIRRF`/`ideProcessoFGTS`/`ideProcessoPisPasep`** —
  processos judiciais que suspendem a incidência de uma rubrica, cada um com sua
  própria tabela de código de suspensão (`codSusp`) — mesma decisão de excluir
  `procJudTrab` do S-1200: grupo raro, tabela de domínio própria não modelada.
- **`novaValidade`** (alteração de vigência numa alteração de rubrica) — variante
  rara do fluxo de alteração.
- **`natRubr`** ("natureza da rubrica") é aceito como string sem validar contra a
  Tabela 3 do eSocial (centenas de códigos mantidos pela RFB/nomenclatura nacional)
  — só o formato solto é conferido, o domínio em si não foi trazido para este
  projeto.
- **Operação `exclusao`** (só `ideRubrica`, sem `dadosRubrica`) — não modelada como
  variante separada; `IdeRubrica` sozinho já serve para montá-la, mas não há uma
  função dedicada tipo `montar_exclusao_rubrica`.

Códigos de incidência: tabelas de domínio confirmadas, não reinventadas
------------------------------------------------------------------------------------
`codIncCP` (24 valores), `codIncFGTS` (8 valores), `codIncCPRP` (7 valores),
`codIncPisPasep` (5 valores) — todos enumerados diretamente pelo XSD
(`evtTabRubrica.xsd`, `nfephp-org/sped-esocial`), não uma lista feita à mão. Note
que `codIncFGTS` aqui é a mesma tabela referenciada por uma regra de validação do
S-1200 já citada em `docs/rh-esocial-s1200.md` ("rubrica com codIncFGTS em [21, 93]
só pode ser usada em eventos de rescisão") — a mesma tabela nacional, vista de dois
ângulos diferentes.

Fonte do XSD: mesma família já usada no resto do bloco eSocial
------------------------------------------------------------------------------
`github.com/nfephp-org/sped-esocial`, `schemes/v_S_01_03_00/evtTabRubrica.xsd` — não
a fonte primária oficial, mesma advertência já registrada para os outros módulos.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass

from erpnext_brasil.folha.esocial_evento import montar_raiz, sem_vazios

__all__ = [
	"CODIGOS_INCIDENCIA_CP",
	"CODIGOS_INCIDENCIA_CPRP",
	"CODIGOS_INCIDENCIA_FGTS",
	"CODIGOS_INCIDENCIA_PIS_PASEP",
	"TABELA_DE_RUBRICAS_PADRAO",
	"TIPO_RUBRICA_DESCONTO",
	"TIPO_RUBRICA_INFORMATIVA",
	"TIPO_RUBRICA_INFORMATIVA_DEDUTORA",
	"TIPO_RUBRICA_VENCIMENTO",
	"DadosRubrica",
	"EsocialS1010Invalido",
	"IdeRubrica",
	"montar_evento_s1010",
]

# Confirmados diretamente no XSD (evtTabRubrica.xsd) — não uma lista feita à mão.
CODIGOS_INCIDENCIA_CP = frozenset(
	{
		"00", "01", "11", "12", "13", "14", "15", "16", "21", "22", "25", "26",
		"31", "32", "34", "35", "51", "91", "92", "93", "94", "95", "96", "97", "98",
	}
)  # fmt: skip
CODIGOS_INCIDENCIA_FGTS = frozenset({"00", "11", "12", "21", "31", "91", "92", "93"})
CODIGOS_INCIDENCIA_CPRP = frozenset({"00", "11", "12", "31", "32", "91", "92"})
CODIGOS_INCIDENCIA_PIS_PASEP = frozenset({"00", "11", "12", "91", "92"})

TABELA_DE_RUBRICAS_PADRAO = "ERPNEXT"
"""`ideTabRubr` usado quando o componente não informa outro.

O identificador é livre, escolhido pelo empregador, e obrigatório no S-1010 e no S-1200. O
que importa é os dois usarem o mesmo: por isso a constante é uma só.
"""

TIPO_RUBRICA_VENCIMENTO = 1
TIPO_RUBRICA_DESCONTO = 2
TIPO_RUBRICA_INFORMATIVA = 3
TIPO_RUBRICA_INFORMATIVA_DEDUTORA = 4

_TIPOS_RUBRICA_VALIDOS = (
	TIPO_RUBRICA_VENCIMENTO,
	TIPO_RUBRICA_DESCONTO,
	TIPO_RUBRICA_INFORMATIVA,
	TIPO_RUBRICA_INFORMATIVA_DEDUTORA,
)


class EsocialS1010Invalido(ValueError):
	"""Dado que impede a montagem do evento — campo fora do padrão do XSD."""


@dataclass(frozen=True)
class IdeRubrica:
	"""`ideRubrica` — identifica a rubrica dentro da tabela do próprio empregador.

	`cod_rubr`/`ide_tab_rubr` são exatamente o que `esocial_s1200.ItemRemuneracao`
	espera receber pronto — este evento é quem os cria/mantém."""

	cod_rubr: str
	ide_tab_rubr: str
	ini_valid: str
	fim_valid: str | None = None

	def __post_init__(self):
		if not (1 <= len(self.cod_rubr) <= 30):
			raise EsocialS1010Invalido(
				f"codRubr deve ter entre 1 e 30 caracteres, recebido {self.cod_rubr!r}"
			)

		if not (1 <= len(self.ide_tab_rubr) <= 8):
			raise EsocialS1010Invalido(
				f"ideTabRubr deve ter entre 1 e 8 caracteres, recebido {self.ide_tab_rubr!r}"
			)

		if not self.ini_valid:
			raise EsocialS1010Invalido("iniValid não pode ser vazio")


@dataclass(frozen=True)
class DadosRubrica:
	"""`dadosRubrica` — a definição da rubrica em si: descrição, natureza e como ela
	incide sobre INSS/IRRF/FGTS/PIS-PASEP.

	`cod_inc_irrf` não tem enumeração no XSD (são de 1 a 4 dígitos, da Tabela 21) —
	só o formato é validado, não um domínio de valores (diferente dos outros três
	códigos de incidência, que têm tabela fechada confirmada)."""

	dsc_rubr: str
	nat_rubr: str
	tp_rubr: int
	cod_inc_cp: str
	cod_inc_irrf: str
	cod_inc_fgts: str
	cod_inc_cprp: str | None = None
	cod_inc_pis_pasep: str | None = None
	teto_remun: str | None = None
	observacao: str | None = None

	def __post_init__(self):
		if not (1 <= len(self.dsc_rubr) <= 100):
			raise EsocialS1010Invalido(
				f"dscRubr deve ter entre 1 e 100 caracteres, recebido {self.dsc_rubr!r}"
			)

		if not self.nat_rubr.isdigit() or len(self.nat_rubr) != 4:
			raise EsocialS1010Invalido(f"natRubr deve ter 4 dígitos, recebido {self.nat_rubr!r}")

		if self.tp_rubr not in _TIPOS_RUBRICA_VALIDOS:
			raise EsocialS1010Invalido(f"tpRubr deve ser 1, 2, 3 ou 4, recebido {self.tp_rubr}")

		if self.cod_inc_cp not in CODIGOS_INCIDENCIA_CP:
			raise EsocialS1010Invalido(
				f"codIncCP {self.cod_inc_cp!r} não está na tabela de domínio conhecida"
			)

		if not self.cod_inc_irrf.isdigit() or len(self.cod_inc_irrf) > 4:
			raise EsocialS1010Invalido(
				f"codIncIRRF deve ter de 1 a 4 dígitos, recebido {self.cod_inc_irrf!r}"
			)

		if self.cod_inc_fgts not in CODIGOS_INCIDENCIA_FGTS:
			raise EsocialS1010Invalido(
				f"codIncFGTS {self.cod_inc_fgts!r} não está na tabela de domínio conhecida"
			)

		if self.cod_inc_cprp is not None and self.cod_inc_cprp not in CODIGOS_INCIDENCIA_CPRP:
			raise EsocialS1010Invalido(
				f"codIncCPRP {self.cod_inc_cprp!r} não está na tabela de domínio conhecida"
			)

		if self.cod_inc_pis_pasep is not None and self.cod_inc_pis_pasep not in CODIGOS_INCIDENCIA_PIS_PASEP:
			raise EsocialS1010Invalido(
				f"codIncPisPasep {self.cod_inc_pis_pasep!r} não está na tabela de domínio conhecida"
			)

		if self.teto_remun is not None and self.teto_remun not in ("S", "N"):
			raise EsocialS1010Invalido(f"tetoRemun deve ser 'S' ou 'N', recebido {self.teto_remun!r}")


def montar_evento_s1010(
	id_evento: str,
	ide_evento,
	ide_empregador,
	ide_rubrica: IdeRubrica,
	dados: DadosRubrica,
	operacao: str = "inclusao",
) -> dict:
	"""Monta `evtTabRubrica` completo.

	`ide_evento` e `ide_empregador` são os do S-1000: todo evento de tabela usa os mesmos.
	`operacao` é `inclusao` ou `alteracao`; a exclusão não é modelada.
	"""
	if operacao not in ("inclusao", "alteracao"):
		raise EsocialS1010Invalido(f"operação deve ser inclusao ou alteracao, recebido {operacao!r}")

	return montar_raiz(
		"evtTabRubrica",
		id_evento,
		{
			"ideEvento": ide_evento.como_grupo(),
			"ideEmpregador": ide_empregador.como_grupo(),
			"infoRubrica": {
				operacao: {
					"ideRubrica": sem_vazios(
						{
							"codRubr": ide_rubrica.cod_rubr,
							"ideTabRubr": ide_rubrica.ide_tab_rubr,
							"iniValid": ide_rubrica.ini_valid,
							"fimValid": ide_rubrica.fim_valid,
						}
					),
					"dadosRubrica": sem_vazios(
						{
							"dscRubr": dados.dsc_rubr,
							"natRubr": dados.nat_rubr,
							"tpRubr": dados.tp_rubr,
							"codIncCP": dados.cod_inc_cp,
							"codIncIRRF": dados.cod_inc_irrf,
							"codIncFGTS": dados.cod_inc_fgts,
							"codIncCPRP": dados.cod_inc_cprp,
							"codIncPisPasep": dados.cod_inc_pis_pasep,
							"tetoRemun": dados.teto_remun,
							"observacao": dados.observacao,
						}
					),
				}
			},
		},
	)
