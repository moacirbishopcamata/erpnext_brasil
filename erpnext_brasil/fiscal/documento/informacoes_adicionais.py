# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Grupo `infAdic` — informações complementares e observações.

Diferença entre `infCpl` e `obsCont`/`obsFisco`
------------------------------------------------
`infCpl` é texto livre único, o que aparece no campo "Informações Complementares" do
DANFE — mensagem promocional, condição de pagamento por extenso, referência a contrato.

`obsCont` e `obsFisco` são **estruturados**: cada observação tem um identificador
(`@xCampo`) e um texto (`xTexto`). Existem para sistemas trocarem dado semiestruturado
sem inventar convenção própria dentro de `infCpl` — um contador que precisa localizar
"a observação de desconto" faz isso pelo `xCampo`, não fazendo parsing de texto livre.

O que o leiaute aceita
----------------------
Lido em 2026-12-27 no `PL_010i`: `leiauteNFe_v4.00.xsd`, linhas 6379 (`infAdFisco`), 6390 (`infCpl`), 6401 (`obsCont`) e
6428 (`obsFisco`); `tiposBasico_v4.00.xsd`, linha 519 (`TString`). As linhas valem para essa versão do arquivo.

O `TString` não admite quebra de linha, espaço nas pontas nem caractere fora do Latin-1. Quebra de linha vira espaço, e
travessão e aspas curvas viram a forma simples, porque nada do que foi escrito se perde. O resto é **recusado**, e não
apagado: quem escreveu precisa saber que "€" ou um emoji não vai sair na nota. Texto longo também é recusado, sem corte.

Funções puras: nenhuma dependência do Frappe.
"""

from erpnext_brasil.fiscal.documento.texto import caracteres_recusados, em_uma_linha

__all__ = ["MAXIMO_COMPLEMENTARES", "InformacaoAdicionalInvalida", "montar_infadic"]

MAXIMO_COMPLEMENTARES = 5000
MAXIMO_AO_FISCO = 2000
MAXIMO_NOME_DA_OBSERVACAO = 20
MAXIMO_TEXTO_DA_OBSERVACAO = 60
MAXIMO_DE_OBSERVACOES = 10


class InformacaoAdicionalInvalida(ValueError):
	"""Texto que o leiaute não aceita. `campo` é a tag da NF-e."""

	def __init__(self, mensagem: str, campo: str):
		super().__init__(mensagem)
		self.campo = campo


def _conferido(valor, maximo: int, nome: str, campo: str) -> str:
	"""O texto como vai na nota, ou a recusa. Vazio continua vazio: quem chama decide se pode."""
	texto = em_uma_linha(valor)

	if recusados := caracteres_recusados(texto):
		lista = ", ".join(c if c.isprintable() else ascii(c).strip("'") for c in recusados)
		raise InformacaoAdicionalInvalida(f"{nome}: a nota não aceita estes caracteres: {lista}", campo)

	if len(texto) > maximo:
		raise InformacaoAdicionalInvalida(
			f"{nome}: o limite é de {maximo} caracteres, e o texto tem {len(texto)}", campo
		)

	return texto


def _observacoes(pares: dict[str, str] | None, campo: str) -> list[dict] | None:
	if not pares:
		return None

	if len(pares) > MAXIMO_DE_OBSERVACOES:
		raise InformacaoAdicionalInvalida(
			f"a nota aceita até {MAXIMO_DE_OBSERVACOES} observações em {campo}, e há {len(pares)}", campo
		)

	observacoes = []

	for identificador, texto in pares.items():
		observacao = {
			"@xCampo": _conferido(identificador, MAXIMO_NOME_DA_OBSERVACAO, "nome da observação", campo),
			"xTexto": _conferido(texto, MAXIMO_TEXTO_DA_OBSERVACAO, f"observação {identificador!r}", campo),
		}

		if not all(observacao.values()):
			raise InformacaoAdicionalInvalida(f"observação {identificador!r} sem nome ou sem texto", campo)

		observacoes.append(observacao)

	return observacoes


def montar_infadic(
	informacoes_complementares: str = "",
	informacoes_ao_fisco: str = "",
	observacoes_contribuinte: dict[str, str] | None = None,
	observacoes_fisco: dict[str, str] | None = None,
) -> dict | None:
	"""Monta `infAdic`. Devolve `None` quando não há nada a informar — o grupo inteiro
	é opcional, e um `infAdic` vazio não deveria existir no documento.

	Levanta `InformacaoAdicionalInvalida` para o que o leiaute recusaria."""
	# Só espaços conta como vazio: a tag presente e sem conteúdo é recusada pelo XSD.
	informacoes_ao_fisco = _conferido(
		informacoes_ao_fisco, MAXIMO_AO_FISCO, "informações ao fisco", "infAdFisco"
	)
	informacoes_complementares = _conferido(
		informacoes_complementares, MAXIMO_COMPLEMENTARES, "informações complementares", "infCpl"
	)

	grupo: dict = {}

	if informacoes_ao_fisco:
		grupo["infAdFisco"] = informacoes_ao_fisco

	if informacoes_complementares:
		grupo["infCpl"] = informacoes_complementares

	obs_cont = _observacoes(observacoes_contribuinte, "obsCont")

	if obs_cont:
		grupo["obsCont"] = obs_cont

	obs_fisco = _observacoes(observacoes_fisco, "obsFisco")

	if obs_fisco:
		grupo["obsFisco"] = obs_fisco

	return {"infAdic": grupo} if grupo else None
