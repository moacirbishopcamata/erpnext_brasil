# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A `Company` vista pelo eSocial: inscrição, ambiente e cadastro que os eventos repetem.

Um lugar só para ler e recusar: todo evento cita o empregador, e cada montador lendo o CNPJ
por conta própria foi o que deixou o S-1200 com 14 posições onde o leiaute pede a raiz.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from erpnext_brasil.folha.esocial_evento import normalizar_inscricao, nr_insc_do_empregador
from erpnext_brasil.folha.esocial_s1000 import TIPO_INSCRICAO_CNPJ, IdeEmpregador, IdeEvento, IdePeriodo
from erpnext_brasil.integracao.configuracao_fiscal import (
	ambiente_esocial_da_empresa,
	classificacao_tributaria_esocial,
)

__all__ = [
	"AMBIENTE_POR_CODIGO",
	"PROCESSO_EMISSOR",
	"VERSAO_PROCESSO",
	"EmpregadorEsocial",
	"empregador_da_empresa",
]

AMBIENTE_POR_CODIGO = {1: "Produção", 2: "Produção restrita"}
"""`tpAmb` → rótulo do `Select` de `Lote eSocial`."""

PROCESSO_EMISSOR = 1
"""`procEmi`: aplicativo do empregador."""

VERSAO_PROCESSO = "erpnext_brasil"
"""`verProc`: o nome do app, sem a versão.

O campo admite 20 caracteres, e amarrar a versão faria cada `bump` mudar o conteúdo de
eventos idênticos.
"""


@dataclass(frozen=True)
class EmpregadorEsocial:
	"""Identificação do empregador nos eventos. `nr_insc` é a raiz do CNPJ, salvo exceção."""

	company: str
	cnpj: str
	nr_insc: str
	ambiente: int
	class_trib: str
	inicio: str

	@property
	def ide_evento(self) -> IdeEvento:
		return IdeEvento(tp_amb=self.ambiente, proc_emi=PROCESSO_EMISSOR, ver_proc=VERSAO_PROCESSO)

	@property
	def ide_empregador(self) -> IdeEmpregador:
		return IdeEmpregador(tp_insc=TIPO_INSCRICAO_CNPJ, nr_insc=self.nr_insc)

	@property
	def validade(self) -> IdePeriodo:
		"""`iniValid` das tabelas. Recusa aqui, e não na leitura: só as tabelas precisam dele."""
		if not self.inicio:
			frappe.throw(
				_("Preencha o início de validade no eSocial (AAAA-MM) na empresa {0}.").format(self.company)
			)

		return IdePeriodo(ini_valid=self.inicio)


def empregador_da_empresa(company: str) -> EmpregadorEsocial:
	"""Lê a `Company`. Recusa a que não tem CNPJ válido."""
	dados = frappe.db.get_value(
		"Company", company, ["tax_id", "br_natureza_juridica", "br_esocial_inicio_validade"], as_dict=True
	)

	if not dados:
		frappe.throw(_("Empresa {0} não encontrada.").format(company))

	try:
		nr_insc = nr_insc_do_empregador(dados.tax_id, dados.br_natureza_juridica)
	except ValueError as e:
		frappe.throw(_("Empresa {0}: {1}").format(company, e))

	return EmpregadorEsocial(
		company=company,
		cnpj=normalizar_inscricao(dados.tax_id),
		nr_insc=nr_insc,
		ambiente=ambiente_esocial_da_empresa(company),
		class_trib=classificacao_tributaria_esocial(company),
		inicio=(dados.br_esocial_inicio_validade or "").strip(),
	)
