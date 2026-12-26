# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Do que o usuário preenche (rótulos, várias linhas) ao que a DPS aceita (códigos, um serviço só).

Fonte dos rótulos: `tiposSimples_v1.02.xsd` da NFS-e nacional, tipos `TSRegimeApuracaoSimpNac`, `TSRegEspTrib`,
`TSTribISSQN` e `TSTipoImunidadeISSQN` (primária; hashes em `docs/nfse-fontes.md`).

**Um serviço por nota.** O grupo `serv` da DPS é único: um código de tributação, uma NBS e um indicador. Itens com
códigos diferentes são recusados, porque escolher um deles tributaria os outros errado.

**A discriminação** segue um modelo fixo: quantidade, nome do item no cadastro e competência. Nada do que se digita na
fatura entra nela, nem o nome nem a descrição da linha: numa clínica eles podem trazer diagnóstico ou resultado, dado
sensível (LGPD, Lei nº 13.709/2018, art. 5º, II), e a nota vai para a Receita e para a prefeitura. Vale para todo serviço,
e não só para a saúde, porque a fatura não diz com certeza qual é qual. O modelo é escolha do projeto.

Funções puras: nenhuma dependência do Frappe.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.codigos.tabelas_nfse import CodigoForaDaTabela, TabelaNfse, consultar
from erpnext_brasil.fiscal.documento.caminho_nfse import REGIMES
from erpnext_brasil.fiscal.documento.dps_dados import (
	CargaTributaria,
	DpsInvalida,
	RegimeEspecial,
	SimplesNacional,
	TributacaoIss,
)

__all__ = [
	"APURACOES_DO_SIMPLES",
	"REGIMES_ESPECIAIS",
	"SIMPLES_POR_REGIME",
	"TIPOS_DE_IMUNIDADE",
	"TRIBUTACOES_DO_ISS",
	"LinhaDeServico",
	"carga_da_empresa",
	"discriminacao",
	"edicao_do_indicador",
	"recusa_sem_cobranca",
	"servico_unico",
]

SIMPLES_POR_REGIME = dict(
	zip(
		REGIMES,
		(SimplesNacional.ME_EPP, SimplesNacional.ME_EPP, SimplesNacional.MEI, SimplesNacional.NAO_OPTANTE),
		strict=True,
	)
)
"""`br_regime_tributario` da empresa → `opSimpNac`."""

APURACOES_DO_SIMPLES = {
	"Tributos federais e ISS pelo Simples": "1",
	"Tributos federais pelo Simples e ISS por fora": "2",
	"Tributos federais e ISS por fora do Simples": "3",
}

REGIMES_ESPECIAIS = {
	"Ato cooperado": RegimeEspecial.ATO_COOPERADO,
	"Estimativa": RegimeEspecial.ESTIMATIVA,
	"Microempresa municipal": RegimeEspecial.MICROEMPRESA_MUNICIPAL,
	"Notário ou registrador": RegimeEspecial.NOTARIO_OU_REGISTRADOR,
	"Profissional autônomo": RegimeEspecial.PROFISSIONAL_AUTONOMO,
	"Sociedade de profissionais": RegimeEspecial.SOCIEDADE_DE_PROFISSIONAIS,
	"Outros": RegimeEspecial.OUTROS,
}

TRIBUTACOES_DO_ISS = {
	"Tributável": TributacaoIss.TRIBUTAVEL,
	"Imune": TributacaoIss.IMUNE,
	"Não incidência": TributacaoIss.NAO_INCIDENCIA,
}
"""A exportação fica de fora: `montar_dps` ainda não a cobre."""

TIPOS_DE_IMUNIDADE = {
	"Entes públicos, uns dos outros (CF, art. 150, VI, a)": "1",
	"Templos de qualquer culto (CF, art. 150, VI, b)": "2",
	"Partidos, sindicatos, educação e assistência social (CF, art. 150, VI, c)": "3",
	"Livros, jornais, periódicos e papel (CF, art. 150, VI, d)": "4",
	"Fonogramas e videofonogramas brasileiros (CF, art. 150, VI, e)": "5",
}


@dataclass(frozen=True)
class LinhaDeServico:
	item: str
	nome: str
	"""O do cadastro do item, e não o da linha da fatura, que é livre."""
	quantidade: Decimal
	codigo_nacional: str
	codigo_municipal: str = ""
	nbs: str = ""
	indicador_operacao: str = ""
	cst_ibs_cbs: str = ""
	classificacao: str = ""
	de_estoque: bool = False


_DEVEM_COINCIDIR = {
	"codigo_nacional": "código de tributação nacional",
	"codigo_municipal": "código de tributação municipal",
	"nbs": "código NBS",
	"indicador_operacao": "indicador da operação",
	"cst_ibs_cbs": "CST do IBS e da CBS",
	"classificacao": "cClassTrib",
}


def servico_unico(linhas: Sequence[LinhaDeServico]) -> LinhaDeServico:
	"""A linha que representa todas, ou `DpsInvalida` dizendo qual item impede a nota."""
	if not linhas:
		raise DpsInvalida("A fatura não tem itens", "servico")

	for linha in linhas:
		if linha.de_estoque:
			raise DpsInvalida(f"O item {linha.item} é mercadoria de estoque, e não serviço", "servico")

		if not linha.codigo_nacional:
			raise DpsInvalida(
				f"O item {linha.item} não tem o Código de tributação nacional (NFS-e) no cadastro", "servico"
			)

	primeira = linhas[0]

	for linha in linhas[1:]:
		for campo, rotulo in _DEVEM_COINCIDIR.items():
			if getattr(linha, campo) != getattr(primeira, campo):
				raise DpsInvalida(
					f"A NFS-e declara um serviço só, e os itens {primeira.item} e {linha.item} diferem no "
					f"{rotulo}. Fature-os em separado",
					"servico",
				)

	return primeira


def so_tem_servicos(itens: Sequence[tuple[bool, str]]) -> bool:
	"""`itens`: se é de estoque, e o código de tributação nacional.

	Basta um item com o código: o que falta nos outros é dito pela emissão. Sem código nenhum não dá para saber, porque
	o cadastro do ERPNext também tem mercadoria fora do estoque.
	"""
	return any(codigo for _estoque, codigo in itens) and not any(estoque for estoque, _codigo in itens)


def recusa_sem_cobranca(fatura: str, total: Decimal) -> str:
	"""Por que a fatura sem valor a pagar não gera nota, ou vazio se ela tem cobrança.

	`total` é o da fatura, já com desconto. O que o convênio paga continua nele: isso é cobrança, e não gratuidade.
	"""
	if total > 0:
		return ""

	return (
		f"{fatura} não tem cobrança, como o atendimento pelo SUS ou a dispensação gratuita: não há operação tributável a "
		"documentar em NFS-e"
	)


def discriminacao(linhas: Sequence[LinhaDeServico], competencia: date) -> str:
	"""Os serviços, com a quantidade quando ela não é 1, e o mês da competência. O dia já vai em `dCompet`."""
	servicos = "; ".join(
		linha.nome if linha.quantidade == 1 else f"{_quantidade(linha.quantidade)} x {linha.nome}"
		for linha in linhas
	)

	return f"{servicos} - Competência {competencia:%m/%Y}"


def _quantidade(valor: Decimal) -> str:
	texto = f"{valor:f}"

	return (texto.rstrip("0").rstrip(".") if "." in texto else texto).replace(".", ",")


def carga_da_empresa(
	simples: SimplesNacional, percentual_simples: Decimal, percentuais: tuple[Decimal, Decimal, Decimal]
) -> CargaTributaria:
	"""O total aproximado de tributos (Lei nº 12.741/2012), em fração, na forma que cabe ao regime.

	Tudo zerado é "não preenchido": o campo de percentual não distingue os dois, e `montar_dps` recusa a falta. O MEI
	não informa.
	"""
	if simples is SimplesNacional.MEI:
		return CargaTributaria()

	if simples is SimplesNacional.ME_EPP and percentual_simples:
		return CargaTributaria(percentual_simples=percentual_simples)

	return CargaTributaria(percentuais=percentuais) if any(percentuais) else CargaTributaria()


def edicao_do_indicador(codigo: str) -> TabelaNfse:
	"""Em qual edição da tabela conferir o indicador: a do Anexo C, ou a do Anexo VII se só ela tem o código.

	O Anexo I v1.02 não diz a data da troca. A escolha só afeta a conferência feita aqui, e não o XML: o pior caso é a
	Sefin recusar um código que passou, com o motivo registrado.
	"""
	try:
		consultar(TabelaNfse.INDOP_ANEXO_C, codigo)
	except CodigoForaDaTabela:
		return TabelaNfse.INDOP_ANEXO_VII

	return TabelaNfse.INDOP_ANEXO_C
