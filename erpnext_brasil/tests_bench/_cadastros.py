# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Cadastros que um site sem assistente de configuração não tem — compartilhados pelos testes
de bench (ver `docs/ambiente-dev-bench.md`, "Site sem assistente de configuração").

`garantir_ano_fiscal` existe por um achado de 2026-09-17: três suítes criavam o ano fiscal
**por nome** (`if not exists("Fiscal Year", ano)`), e num site que já rodou o `before_tests`
do ERPNext existe `_Test Fiscal Year <ano>` cobrindo o mesmo período — a criação é recusada
por sobreposição e a suíte inteira morre no `setUpClass`. Conferir por **cobertura de datas**
é o que se quer de verdade: qualquer ano fiscal que cubra o período serve.
"""

import frappe

from erpnext_brasil.contabil.efd_bloco_1 import NAO, PERGUNTAS


def garantir_ano_fiscal(ano: str) -> None:
	"""Cria o ano fiscal `ano` só se nenhum outro cobrir de 1º de janeiro a 31 de dezembro."""
	coberto = frappe.db.exists(
		"Fiscal Year",
		{"year_start_date": ("<=", f"{ano}-01-01"), "year_end_date": (">=", f"{ano}-12-31")},
	)

	if coberto:
		return

	frappe.get_doc(
		{
			"doctype": "Fiscal Year",
			"year": ano,
			"year_start_date": f"{ano}-01-01",
			"year_end_date": f"{ano}-12-31",
		}
	).insert(ignore_permissions=True)


def garantir_contabilista(company: str) -> str:
	"""O contabilista que os perfis A e B da EFD exigem. Pessoa e CRC inventados; o CPF só tem os dígitos certos."""
	if existente := frappe.db.get_value("Contabilista", {"company": company}):
		return existente

	return (
		frappe.get_doc(
			{
				"doctype": "Contabilista",
				"company": company,
				"nome": "_Teste Contabilista",
				"crc": "RO-001234/O-5",
				"cpf": "529.982.247-25",
				"email": "contabil@exemplo.com.br",
				"telefone": "(69) 3222-1000",
				"cnpj_escritorio": "11.222.333/0001-81",
				"cep": "76801-000",
				"logradouro": "Avenida Sete | sala",
				"bairro": "Centro",
				"codigo_municipio_ibge": "1100205",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def responder_bloco_1(company: str, **respostas: str) -> None:
	"""As respostas do registro `1010`: "Não" em tudo, menos no que vier em `respostas`."""
	linha = {"parenttype": "Company", "parent": company, "parentfield": "br_efd_bloco_1"}
	frappe.db.delete("Resposta do Bloco 1", linha)
	todas = {**{pergunta.coluna: NAO for pergunta in PERGUNTAS}, **respostas}
	frappe.get_doc({"doctype": "Resposta do Bloco 1", "idx": 1, **linha, **todas}).db_insert()


def preparar_site_novo() -> None:
	"""O que o assistente de configuração cria, para o site que o CI monta do zero (`scripts/ci_bench.sh`).

	Todo cliente passa pelo assistente. Os sites de desenvolvimento tinham estes cadastros, e 17 módulos de teste dependiam
	deles sem declarar: forma de pagamento, tipo de parte, gênero e ano fiscal. O CI mostrou, em 2026-12-24.
	"""
	from erpnext.setup.setup_wizard.operations.install_fixtures import install as cadastros_do_erpnext
	from frappe.desk.page.setup_wizard.install_fixtures import install as cadastros_do_frappe

	cadastros_do_frappe()
	cadastros_do_erpnext("Brazil")

	for ano in ("2025", "2026", "2027"):
		garantir_ano_fiscal(ano)

	frappe.db.commit()


def corrigir_documento(doctype: str, nome: str):
	"""O "Corrigir" da tela: cancela, copia tudo (inclusive os campos `no_copy`) e envia a cópia."""
	original = frappe.get_doc(doctype, nome)
	original.flags.ignore_permissions = True

	if original.docstatus == 1:
		original.cancel()

	corrigida = frappe.copy_doc(frappe.get_doc(doctype, nome))
	corrigida.amended_from = nome

	# Em teste, `copy_doc` mantém o `docstatus` da cancelada.
	for linha in (corrigida, *corrigida.get_all_children()):
		linha.docstatus = 0

	corrigida.flags.ignore_permissions = True
	corrigida.flags.ignore_mandatory = True
	corrigida.insert()
	corrigida.submit()
	frappe.db.commit()

	return corrigida
