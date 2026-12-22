# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""IBS e CBS — os tributos da reforma (EC 132/2023), e o cronograma de transição.

Isto não é preparação para o futuro: **já está em vigor**. Desde 3 de agosto de 2026,
encerrado o período de tolerância do Ato Conjunto RFB/CGIBS nº 1/2025, documento fiscal
eletrônico sem os campos de IBS e CBS **é rejeitado pelo autorizador** para empresas do
regime regular. A Nota Técnica 2025.002 rege NF-e e NFC-e.

Consequência para quem integra: emitir NF-e sem estes campos não gera nota com imposto
errado — gera nota que não existe.

Diferença estrutural em relação ao que veio antes
-------------------------------------------------
O ICMS é calculado **por dentro**: integra a própria base, e por isso `icms.py` precisa
do gross-up por `(1 - alíquota)`. IBS e CBS são **por fora**: não integram a própria base
nem a base um do outro. É uma escolha deliberada da reforma, em nome da transparência —
o valor destacado é o que se paga, sem embutimento.

Portanto **não reutilize `base_por_dentro` aqui**. Se alguém "unificar" os dois cálculos
numa refatoração futura, o imposto sai errado nos dois.

Cronograma
----------
- **2026** — alíquota-teste de 1% no total (0,9% CBS + 0,1% IBS). A apuração é
  *meramente informativa*: não há recolhimento, desde que cumpridas as obrigações
  acessórias. Os campos, porém, são obrigatórios no documento.
- **2027** — CBS plena; PIS e COFINS extintos; IPI reduzido a zero (salvo Zona Franca
  de Manaus); entra o Imposto Seletivo.
- **2029 a 2032** — IBS sobe gradualmente enquanto ICMS e ISS descem.
- **2033** — ICMS e ISS extintos; IBS pleno.

Valores embutidos: a alíquota-teste de 2026 e, para 2027, só a tributação integral
(cClassTrib 000001) de empresa do regime normal (CRT 3):

- CBS 10,4% = referência de 10,5% (Resolução do Senado nº 61/2026) menos 0,1 ponto
  (LC 214/2025, art. 347). Premissa: a União não fixou alíquota própria diferente da de
  referência (art. 14, § 2º);
- IBS 0,05% estadual e 0,05% municipal (LC 214/2025, art. 344).

Qualquer outro caso e qualquer ano seguinte **não são inventados**: entram por parâmetro.

Funções puras, `Decimal`, alíquota como fração — mesmas regras de `icms.py`.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from erpnext_brasil.fiscal.impostos.icms import arredondar

__all__ = [
	"ALIQUOTA_TESTE_CBS_2026",
	"ALIQUOTA_TESTE_IBS_2026",
	"ANO_TESTE",
	"IBSCBSDoSimples",
	"ResultadoIBSCBS",
	"aliquotas_do_ano",
	"aviso_sem_aliquota",
	"calcular_ibs_cbs",
	"exige_campos_no_documento",
]

ANO_TESTE = 2026

ALIQUOTA_TESTE_CBS_2026 = Decimal("0.009")
ALIQUOTA_TESTE_IBS_2026 = Decimal("0.001")

# O IBS é dual: parte estadual e parte municipal, destacadas separadamente no XML
# (`pIBSUF`/`vIBSUF` e `pIBSMun`/`vIBSMun`). Tratá-lo como alíquota única é o erro que a
# rejeição 1026 acusa.
#
# Para 2026, a regra UB18-10 da NT 2025.002 exige `pIBSUF` igual a 0,1% — ou seja, toda a
# alíquota-teste do IBS está na parcela estadual. A parcela municipal em zero é inferência
# nossa, e não leitura direta da norma: se ela fosse positiva, o IBS total superaria os
# 0,1% que compõem o teste de 1%. Confirmar contra a NT antes de emitir em produção.
ALIQUOTA_TESTE_IBS_UF_2026 = Decimal("0.001")
ALIQUOTA_TESTE_IBS_MUN_2026 = Decimal("0")

ANO_CBS_PLENA = 2027
ALIQUOTA_CBS_2027 = Decimal("0.104")
ALIQUOTA_IBS_UF_2027 = Decimal("0.0005")
ALIQUOTA_IBS_MUN_2027 = Decimal("0.0005")
CRT_REGIME_NORMAL = "3"
CCLASSTRIB_INTEGRAL = "000001"

# Data em que terminou a tolerância e o autorizador passou a rejeitar documento sem os
# campos de IBS e CBS (Ato Técnico Conjunto RFB/CGIBS, NT 2025.002).
INICIO_OBRIGATORIEDADE = (2026, 8, 3)


@dataclass(frozen=True)
class IBSCBSDoSimples:
	"""A parcela de IBS e CBS recolhida no DAS (`gTribSN`). Não se soma ao preço: já está nele."""

	aliquota_ibs: Decimal | None
	"""`None` quando o IBS saiu do DAS (excesso de sublimite)."""
	aliquota_cbs: Decimal
	ibs: Decimal
	cbs: Decimal
	incompleto: bool = False
	"""True quando falta a alíquota efetiva no cadastro; a nota não pode ser montada."""


@dataclass(frozen=True)
class ResultadoIBSCBS:
	base: Decimal
	aliquota_ibs_uf: Decimal
	aliquota_ibs_mun: Decimal
	aliquota_cbs: Decimal
	ibs_uf: Decimal
	ibs_mun: Decimal
	cbs: Decimal
	informativo: bool
	"""True enquanto a apuração não gera recolhimento (ano-teste)."""
	fora_da_nota: bool = field(default=False, kw_only=True)
	"""True quando a nota não leva o grupo `IBSCBS` (`simples_nacional.py`)."""
	sem_grupo_regular: bool = field(default=False, kw_only=True)
	"""True quando IBS e CBS estão inteiros no DAS: a nota leva `gTribSN` e não `gIBSCBS`."""
	simples: IBSCBSDoSimples | None = field(default=None, kw_only=True)

	@property
	def aliquota_ibs(self) -> Decimal:
		"""Alíquota consolidada do IBS. O XML destaca as parcelas, nunca esta soma."""
		return self.aliquota_ibs_uf + self.aliquota_ibs_mun

	@property
	def ibs(self) -> Decimal:
		"""Valor consolidado do IBS — corresponde a `vIBS` no XML."""
		return self.ibs_uf + self.ibs_mun

	@property
	def total(self) -> Decimal:
		return self.ibs + self.cbs


def aliquotas_do_ano(ano: int, crt: str = "", classificacao: str = "") -> tuple[Decimal, Decimal, Decimal]:
	"""Devolve (IBS UF, IBS município, CBS) para o ano, quando fixadas em norma.

	2026 vale para qualquer operação (alíquota-teste). 2027 vale só para CRT 3 com
	tributação integral: redução, regime específico e Simples mudam o número, e inventá-lo
	seria pior que exigir que o usuário informe o vigente.
	"""
	if ano == ANO_TESTE:
		return (
			ALIQUOTA_TESTE_IBS_UF_2026,
			ALIQUOTA_TESTE_IBS_MUN_2026,
			ALIQUOTA_TESTE_CBS_2026,
		)

	if ano == ANO_CBS_PLENA and crt == CRT_REGIME_NORMAL and classificacao == CCLASSTRIB_INTEGRAL:
		return ALIQUOTA_IBS_UF_2027, ALIQUOTA_IBS_MUN_2027, ALIQUOTA_CBS_2027

	raise ValueError(
		f"As alíquotas de IBS/CBS para {ano} não estão embutidas para este caso (só a "
		f"alíquota-teste de {ANO_TESTE} e a tributação integral, cClassTrib {CCLASSTRIB_INTEGRAL}, "
		f"do regime normal em {ANO_CBS_PLENA}). Informe as alíquotas vigentes."
	)


def aviso_sem_aliquota(classificacao: str, resultado: ResultadoIBSCBS) -> str | None:
	"""Texto do aviso quando a tributação integral saiu zerada; `None` quando não há o que dizer.

	Acontece na compra (o regime do fornecedor não é conhecido) e no emitente fora do regime
	normal: o Frappe entrega alíquota vazia como zero. Zero pode ser o certo, por isso avisa.
	"""
	aliquotas = resultado.aliquota_ibs + resultado.aliquota_cbs

	if classificacao != CCLASSTRIB_INTEGRAL or aliquotas or not resultado.base:
		return None

	return (
		"IBS e CBS ficaram zerados em item de tributação integral. Se o documento os destaca, "
		"informe as alíquotas na linha."
	)


def _recusar_aliquota_de_teste(ano: int, integral_do_normal: bool, uf, mun, cbs) -> None:
	"""Nota duplicada de 2026 traz as alíquotas de teste, dez vezes menores que as de 2027."""
	teste = (ALIQUOTA_TESTE_IBS_UF_2026, ALIQUOTA_TESTE_IBS_MUN_2026, ALIQUOTA_TESTE_CBS_2026)
	copiada = (uf or 0, mun or 0, cbs or 0) == teste

	if ano > ANO_TESTE and (copiada or (integral_do_normal and cbs == ALIQUOTA_TESTE_CBS_2026)):
		raise ValueError(
			f"As alíquotas de IBS/CBS do item são as de teste de {ANO_TESTE} e não valem em {ano}. "
			"Apague-as para usar as do ano ou informe as vigentes."
		)


def exige_campos_no_documento(ano: int, mes: int, dia: int) -> bool:
	"""Indica se o documento fiscal já precisa trazer os campos de IBS e CBS.

	Antes de 3 de agosto de 2026 a ausência era tolerada; a partir dela, o autorizador
	rejeita o documento.
	"""
	return (ano, mes, dia) >= INICIO_OBRIGATORIEDADE


def calcular_ibs_cbs(
	base: Decimal,
	ano: int = ANO_TESTE,
	aliquota_ibs_uf: Decimal | None = None,
	aliquota_ibs_mun: Decimal | None = None,
	aliquota_cbs: Decimal | None = None,
	imposto_seletivo: Decimal = Decimal(0),
	crt: str = "",
	classificacao: str = "",
) -> ResultadoIBSCBS:
	"""Calcula IBS e CBS **por fora** sobre a base da operação.

	As parcelas estadual e municipal do IBS são calculadas em separado porque é assim
	que o XML as exige (`vIBSUF` e `vIBSMun`); somá-las antes perderia a informação que
	o documento precisa destacar.

	O Imposto Seletivo, quando incidir, integra a base de IBS e CBS — por isso entra
	como parcela somada, e não como tributo calculado à parte e ignorado aqui.

	Nenhum dos dois integra a própria base nem a base do outro: é aplicação direta da
	alíquota, sem o gross-up que o ICMS exige.
	"""
	# O Frappe entrega campo de alíquota vazio como zero. Na tributação integral do regime
	# normal não existe alíquota zero, então zero ali é "não informado".
	integral_do_normal = crt == CRT_REGIME_NORMAL and classificacao == CCLASSTRIB_INTEGRAL
	_recusar_aliquota_de_teste(ano, integral_do_normal, aliquota_ibs_uf, aliquota_ibs_mun, aliquota_cbs)

	if integral_do_normal:
		aliquota_ibs_uf = aliquota_ibs_uf or None
		aliquota_ibs_mun = aliquota_ibs_mun or None
		aliquota_cbs = aliquota_cbs or None

	if aliquota_ibs_uf is None or aliquota_ibs_mun is None or aliquota_cbs is None:
		padrao_uf, padrao_mun, padrao_cbs = aliquotas_do_ano(ano, crt, classificacao)
		aliquota_ibs_uf = padrao_uf if aliquota_ibs_uf is None else aliquota_ibs_uf
		aliquota_ibs_mun = padrao_mun if aliquota_ibs_mun is None else aliquota_ibs_mun
		aliquota_cbs = padrao_cbs if aliquota_cbs is None else aliquota_cbs

	aliquotas = (
		("aliquota_ibs_uf", aliquota_ibs_uf),
		("aliquota_ibs_mun", aliquota_ibs_mun),
		("aliquota_cbs", aliquota_cbs),
	)

	for nome, valor in aliquotas:
		if not (Decimal(0) <= valor < Decimal(1)):
			raise ValueError(f"{nome} deve ser fração entre 0 e 1, recebido {valor}")

	if imposto_seletivo < 0:
		raise ValueError("imposto_seletivo não pode ser negativo")

	base_final = arredondar(base + imposto_seletivo)

	if base_final < 0:
		raise ValueError("A base de IBS/CBS ficou negativa")

	return ResultadoIBSCBS(
		base=base_final,
		aliquota_ibs_uf=aliquota_ibs_uf,
		aliquota_ibs_mun=aliquota_ibs_mun,
		aliquota_cbs=aliquota_cbs,
		ibs_uf=arredondar(base_final * aliquota_ibs_uf),
		ibs_mun=arredondar(base_final * aliquota_ibs_mun),
		cbs=arredondar(base_final * aliquota_cbs),
		informativo=ano == ANO_TESTE,
	)
