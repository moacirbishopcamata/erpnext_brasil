# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS no CT-e: o grupo `imp/IBSCBS`, o total `imp/vTotDFe` e o `emit/tpRegimeIBSCBS`.

O tipo `TTribCTe` do esquema tem os mesmos filhos do grupo da NF-e que este app usa, e por isso o cálculo e as tags vêm
de `impostos/apuracao.py` e `documento/ibs_cbs_xml.py`. Aqui fica só o que é próprio do frete.

Fontes, lidas em 2026-12-24 nos PDF do portal nacional do CT-e
--------------------------------------------------------------
- NT 2025.001 v1.14b: `vTotDFe` é obrigatório sempre que houver `IBSCBS` (rejeição 360).
- NT 2026.002 v1.01: o grupo é exigido só do regime normal (rejeição 310). Vale em homologação desde 01/07/2026; em
  produção está marcada como implementação futura.
- NT 2027.001 v1.00: `vTotDFe = vTPrest + vIBS + vCBS`, mas igual a `vTPrest` enquanto não há cobrança (rejeição 365).
- NT 2026.004 v1.02: IBS e CBS são por fora, e `vTPrest` não os inclui.
- NT 2026.005 v1.02: grupos do Simples Nacional; a tabela por regime é a de `impostos/ibs_cbs_do_simples.py`.

Nenhuma dessas notas diz como se compõe a base. Ela segue a LC 214/2025, art. 12, § 2º, já aplicada em `apuracao.py`.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE
from erpnext_brasil.fiscal.cte import CteInvalido
from erpnext_brasil.fiscal.documento.ibs_cbs_xml import grupo_ibscbs_item, valor
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao, apurar
from erpnext_brasil.fiscal.impostos.compra_publica import INICIO as INICIO_DA_COMPRA_PUBLICA
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import composicao_do_regime
from erpnext_brasil.fiscal.impostos.transicao_reforma import conferir_ano_de_emissao

__all__ = ["IbsCbsCte", "grupos_de_ibs_cbs", "regime_no_emitente"]

CAMPO = "ibs_cbs"
TOLERANCIA_POR_LINHA = Decimal("0.02")
"""Arredondamento admitido entre a soma das linhas e a prestação inteira. Escolha deste app, não regra da SEFAZ."""

_IDENTIDADE_TRIBUTARIA = (
	"cst_ibs_cbs",
	"classificacao_tributaria",
	"aliquota_ibs_uf",
	"aliquota_ibs_mun",
	"aliquota_cbs",
	"aliquota_ibs_sn",
	"aliquota_cbs_sn",
	"atividade_sn",
)


@dataclass(frozen=True)
class IbsCbsCte:
	"""O que a fatura de frete diz sobre IBS e CBS."""

	linhas: tuple[ItemFiscal, ...]
	operacao: Operacao
	cobrado: Decimal = Decimal(0)
	"""IBS mais CBS já apurados na fatura; é o que o tomador paga por fora."""

	def prestacao(
		self, valor_prestacao: Decimal, aliquota_icms: Decimal, reducao_icms: Decimal
	) -> ItemFiscal:
		"""As linhas da fatura como um serviço só: o CT-e tem um único grupo de imposto."""
		if not self.linhas:
			raise CteInvalido(
				"a fatura não tem linha com a tributação de IBS e CBS",
				CAMPO,
				DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE,
			)

		# Somar linhas de classificações diferentes num grupo só declararia uma delas errada.
		if len({tuple(getattr(linha, nome) for nome in _IDENTIDADE_TRIBUTARIA) for linha in self.linhas}) > 1:
			raise CteInvalido(
				"as linhas da fatura têm tributações de IBS e CBS diferentes, e o CT-e leva uma só. Emita um CT-e "
				"por tributação",
				CAMPO,
			)

		tributacao = {nome: getattr(self.linhas[0], nome) for nome in _IDENTIDADE_TRIBUTARIA}

		return ItemFiscal(
			valor_produtos=valor_prestacao,
			aliquota_icms=aliquota_icms,
			reducao_icms=reducao_icms,
			**tributacao,
		)


def regime_no_emitente(operacao: Operacao) -> dict:
	"""`tpRegimeIBSCBS`, que só existe depois do início da cobrança e só para quem tem ligação com o Simples."""
	composicao = composicao_do_regime(operacao.crt, operacao.regime_ibs_cbs, operacao.ano)

	return (
		{"tpRegimeIBSCBS": operacao.regime_ibs_cbs}
		if composicao.atividade and operacao.regime_ibs_cbs
		else {}
	)


def grupos_de_ibs_cbs(
	dados: IbsCbsCte,
	crt: str,
	valor_prestacao: Decimal,
	icms: tuple[Decimal, Decimal],
	emissao: datetime,
) -> dict:
	"""`IBSCBS` e `vTotDFe`, na ordem do esquema; vazio para quem não informa o grupo (MEI, e o Simples em 2026).

	`icms` é (alíquota, redução da base) em **percentual**, como `IcmsCte` os guarda.
	"""
	operacao = replace(dados.operacao, crt=crt)

	try:
		conferir_ano_de_emissao(operacao.ano, emissao)

		if operacao.compra_publica and operacao.ano >= INICIO_DA_COMPRA_PUBLICA:
			raise CteInvalido(
				"o CT-e de frete prestado a ente público, com redutor e destinação de IBS e CBS, ainda não é "
				"montado por este sistema",
				CAMPO,
			)

		item = dados.prestacao(valor_prestacao, *(percentual / 100 for percentual in icms))
		resultado = apurar(item, operacao).ibs_cbs

		if resultado.fora_da_nota:
			return {}

		if not item.cst_ibs_cbs or not item.classificacao_tributaria:
			raise CteInvalido(
				"informe o CST e a classificação tributária (cClassTrib) de IBS e CBS na linha da fatura",
				CAMPO,
				DOCUMENTO_CTE_DADO_OBRIGATORIO_AUSENTE,
			)

		grupo = grupo_ibscbs_item(resultado, item.cst_ibs_cbs, item.classificacao_tributaria)
	except CteInvalido:
		raise
	except ValueError as erro:
		raise CteInvalido(str(erro), CAMPO) from erro

	devido = Decimal(0) if resultado.informativo else resultado.ibs + resultado.cbs
	_conferir_com_a_fatura(dados, devido)

	return {**grupo, "vTotDFe": valor(valor_prestacao + devido)}


def _conferir_com_a_fatura(dados: IbsCbsCte, devido: Decimal) -> None:
	"""Enquanto o tributo é só informativo ninguém paga por ele. Depois, o CT-e e a cobrança têm de dizer o mesmo."""
	if not devido and not dados.cobrado:
		return

	if abs(devido - dados.cobrado) > TOLERANCIA_POR_LINHA * len(dados.linhas):
		raise CteInvalido(
			f"o CT-e apura R$ {devido:.2f} de IBS e CBS, mas a fatura tem R$ {dados.cobrado:.2f}. Informe nas linhas "
			"a mesma alíquota e redução de ICMS do CT-e e salve a fatura de novo",
			CAMPO,
		)
