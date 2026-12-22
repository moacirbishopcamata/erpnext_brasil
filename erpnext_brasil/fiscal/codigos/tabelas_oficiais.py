# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CNAE (subclasses) e CBO (ocupações), embarcadas a partir das fontes oficiais.

Diferente de NCM e CFOP (ver `tabelas.py`), estas duas mudam raramente, então a cópia não
envelhece em meses. A versão registra a data em que foi baixada:

- CNAE: API do IBGE, `servicodados.ibge.gov.br/api/v2/cnae/subclasses`. A resposta não informa
  a versão da classificação; são as subclasses de 7 dígitos.
- CBO: `cbo2002-ocupacao.csv`, do portal do Ministério do Trabalho e Emprego.

Para atualizar, troque o CSV e a versão: a próxima migração recarrega a lista.
"""

from dataclasses import dataclass
from pathlib import Path

__all__ = ["COLUNA_CODIGO", "COLUNA_TITULO", "TABELAS_OFICIAIS", "TabelaOficial"]

COLUNA_CODIGO = "CODIGO"
COLUNA_TITULO = "TITULO"

_DADOS = Path(__file__).parent / "dados"


@dataclass(frozen=True)
class TabelaOficial:
	nome: str
	arquivo: str
	versao: str

	def conteudo(self) -> str:
		"""CSV separado por ponto e vírgula, o mesmo que `importar_csv` recebe."""
		return (_DADOS / self.arquivo).read_text(encoding="utf-8")


TABELAS_OFICIAIS = (
	TabelaOficial("CNAE", "cnae_subclasses.csv", "IBGE 2026-12-22"),
	TabelaOficial("CBO", "cbo_ocupacoes.csv", "CBO 2002, MTE 2026-12-22"),
)
