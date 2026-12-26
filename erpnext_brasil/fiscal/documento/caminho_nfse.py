# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Por qual emissor sai a NFS-e: o nacional, o do município, ou não se sabe.

Emitir pelo caminho errado não é detalhe: desde 01/11/2026 o ambiente nacional rejeita a nota de ME ou EPP do
Simples gerada pelo sistema da prefeitura, e o emissor nacional barra a competência antiga de município com sistema
próprio. Por isso a dúvida é uma resposta (`DESCONHECIDO`), e quem emite recusa.

As regras, e de onde vêm (lidas em 2026-12-23; ver `docs/nfse-fontes.md`)
-------------------------------------------------------------------------
1. **ME e EPP do Simples, competência a partir de 01/11/2026: nacional**, tenha ou não o município sistema próprio.
   Resolução CGSN nº 191/2026, art. 1º (nova redação do art. 59, § 1º, da Resolução CGSN nº 140/2018) e art. 3º, I.
   Texto integral lido numa cópia do sistema Normas da Receita hospedada pelo governo do DF, que se declara não
   oficial; **o original no DOU de 10/08/2026 não foi aberto**. A notícia da Receita Federal de 14/08/2026, primária,
   confirma a obrigação e a data.
2. **Quem excedeu o sublimite também**: § 1º-A, II, do mesmo artigo (impedimento do art. 12 da Resolução nº 140).
3. **A data que decide é a de competência**, não a de emissão. Notícia do CGNFS-e de 29/10/2026, primária: competência
   anterior a novembro continua no sistema da prefeitura, quando ela tem um.
4. **MEI, a partir de 01/09/2023: nacional**, independentemente do município. Nota Técnica SE/CGNFS-e 2023.001,
   primária, sobre a Resolução CGSN nº 169/2022. A nota fala em notas *emitidas* a partir dessa data; aqui se compara
   a competência, leitura nossa, sem efeito em nota nova.
5. **Os demais casos dependem do município.** Só entra em `MUNICIPIOS_COM_EMISSOR_PROPRIO` o que tem fonte; nos
   outros a resposta é `DESCONHECIDO`.

O que este módulo não decide
----------------------------
- **Se cabe NFS-e.** O § 1º-B veda a emissão em operação sujeita só ao ICMS; isso é da natureza da operação.
- **Se o caminho está implementado.** Só o nacional está; quem recusa o outro é `integracao/dps_documento.py`.
- **A opção pelo Simples pendente ou em discussão** (§ 1º-A, I), que também vai pelo nacional: o cadastro da empresa
  não tem esse estado.
- **A adesão antecipada**: desde 28/09/2026 a prefeitura pode liberar o emissor nacional ao Simples antes de novembro.
  É configuração do painel municipal, que o app não consulta; nesse caso o sistema da prefeitura continua valendo.

Funções puras: nenhuma dependência do Frappe.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from erpnext_brasil.fiscal.codigos.municipio import validar_municipio

__all__ = [
	"ESCOLHAS",
	"INICIO_NACIONAL_MEI",
	"INICIO_NACIONAL_SIMPLES",
	"MUNICIPIOS_COM_EMISSOR_PROPRIO",
	"REGIMES",
	"CaminhoIncoerente",
	"CaminhoNfse",
	"DecisaoDeCaminho",
	"caminho_com_escolha",
	"decidir_caminho",
]

INICIO_NACIONAL_MEI = date(2023, 9, 1)
INICIO_NACIONAL_SIMPLES = date(2026, 11, 1)

_MEI = "Simples Nacional - MEI"
_ME_EPP = ("Simples Nacional", "Simples Nacional - excesso de sublimite de receita bruta")
_NORMAL = "Regime Normal"

REGIMES = (*_ME_EPP, _MEI, _NORMAL)
"""Os rótulos de `br_regime_tributario` na empresa."""

MUNICIPIOS_COM_EMISSOR_PROPRIO = {"1100205": "Porto Velho"}
"""Municípios em que o não optante do Simples continua no sistema da prefeitura.

Porto Velho: nota da Semec transcrita em `docs/nfse-estado.md` (levantamento de 2026-09-06), segundo a qual todos,
exceto o MEI, seguem no emissor próprio. Para ME e EPP ela foi superada pela regra 1."""


class CaminhoNfse(Enum):
	NACIONAL = "nacional"
	MUNICIPAL = "municipal"
	DESCONHECIDO = "desconhecido"


ESCOLHAS = {
	"Emissor nacional": CaminhoNfse.NACIONAL,
	"Emissor do município": CaminhoNfse.MUNICIPAL,
}
"""Os rótulos de `br_caminho_nfse` na empresa: a resposta de quem perguntou à prefeitura."""


class CaminhoIncoerente(ValueError):
	"""A empresa escolheu um emissor que a regra com fonte contradiz."""


@dataclass(frozen=True)
class DecisaoDeCaminho:
	caminho: CaminhoNfse
	motivo: str
	"""Em português, para a tela: a regra aplicada ou o que falta saber."""


def _dia(competencia: date) -> date:
	if isinstance(competencia, datetime):
		return competencia.date()

	if not isinstance(competencia, date):
		raise TypeError(f"a competência deve ser uma data, recebido {competencia!r}")

	return competencia


def decidir_caminho(codigo_municipio: str, regime: str, competencia: date) -> DecisaoDeCaminho:
	"""O emissor da NFS-e de um prestador, para um serviço daquela competência.

	Levanta `MunicipioInvalido` se o código não é de município, porque aí o erro é do cadastro e não falta de regra.
	"""
	validar_municipio(codigo_municipio)
	dia = _dia(competencia)

	if regime not in REGIMES:
		return DecisaoDeCaminho(
			CaminhoNfse.DESCONHECIDO,
			f"O regime tributário da empresa não está definido ou não é reconhecido: {regime or 'vazio'}.",
		)

	if regime == _MEI and dia >= INICIO_NACIONAL_MEI:
		return DecisaoDeCaminho(
			CaminhoNfse.NACIONAL,
			"O MEI emite pelo emissor nacional desde 01/09/2023 (Resolução CGSN nº 169/2022).",
		)

	if regime in _ME_EPP and dia >= INICIO_NACIONAL_SIMPLES:
		return DecisaoDeCaminho(
			CaminhoNfse.NACIONAL,
			"ME e EPP do Simples emitem pelo emissor nacional para competência a partir de 01/11/2026 "
			"(Resolução CGSN nº 191/2026).",
		)

	municipio = MUNICIPIOS_COM_EMISSOR_PROPRIO.get(codigo_municipio)

	if municipio and regime != _MEI:
		return DecisaoDeCaminho(
			CaminhoNfse.MUNICIPAL,
			f"{municipio} mantém emissor próprio para este regime e esta competência.",
		)

	return DecisaoDeCaminho(
		CaminhoNfse.DESCONHECIDO,
		f"Não há regra com fonte para o município {codigo_municipio}, regime {regime}, "
		f"competência {dia:%m/%Y}. Confirme com a prefeitura qual emissor usar.",
	)


def caminho_com_escolha(
	codigo_municipio: str, regime: str, competencia: date, escolha: str = ""
) -> DecisaoDeCaminho:
	"""O caminho, com a escolha do cadastro da empresa preenchendo só o que a regra não sabe.

	Levanta `CaminhoIncoerente` se a escolha contradiz a regra: seguir qualquer uma das duas em silêncio emitiria por
	um emissor que alguém acredita errado. Sem regime reconhecido a escolha não vale, porque é o regime que diz se
	havia regra a contradizer.
	"""
	decisao = decidir_caminho(codigo_municipio, regime, competencia)
	escolha = (escolha or "").strip()

	if not escolha:
		return decisao

	if escolha not in ESCOLHAS:
		raise ValueError(f"caminho da NFS-e deve ser um de {', '.join(ESCOLHAS)}, recebido {escolha!r}")

	if regime not in REGIMES or decisao.caminho is ESCOLHAS[escolha]:
		return decisao

	if decisao.caminho is CaminhoNfse.DESCONHECIDO:
		return DecisaoDeCaminho(ESCOLHAS[escolha], f"Definido no cadastro da empresa: {escolha}.")

	raise CaminhoIncoerente(
		f"O cadastro da empresa diz {escolha}, mas a regra é outra: {decisao.motivo} "
		"Deixe o campo em branco para seguir a regra."
	)
