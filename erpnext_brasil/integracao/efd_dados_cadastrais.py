# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Monta `Identificacao`/`DadosComplementares`/`Contabilista`/`Item` (`contabil/efd_bloco_0.py`) a partir de
`Company`/`Address`/`Contabilista`/`Item` — mesma disciplina de `integracao/ecf_dados_empresa.py` e
`integracao/certificado_a1.py`. Os participantes ficam em `efd_participantes.py`.

Por que existe — lembrete direto do usuário: "não esqueça das configurações"
------------------------------------------------------------------------------------------
Os módulos do EFD (`efd_bloco_0`, `efd_bloco_c`, `efd_bloco_9`, ...) são funções puras:
corretas para testar sem bench, mas exigiriam de quem chama datilografar CNPJ, nome,
inscrição estadual, código IBGE, NCM de novo — dados que já estão cadastrados no
ERPNext. Este módulo fecha essa lacuna do lado do Frappe.

Campos novos que a EFD exigiu (`setup/custom_fields.py`)
--------------------------------------------------------------
Nenhum destes existia; sem eles o registro correspondente não tem de onde vir:

- **`Company.br_efd_perfil`** (`IND_PERFIL` do `0000`) — A, B ou C. Não é escolha da
  empresa: a SEFAZ do estado define, e o perfil decide quais registros o arquivo precisa
  conter. Por isso é cadastro, não parâmetro de chamada.
- **`Company.br_efd_atividade`** (`IND_ATIV` do `0000`) — industrial/equiparado ou
  outros.
- **`Company.br_efd_versao_leiaute`** (`COD_VER` do `0000`) — vale a versão vigente na
  data final da escrituração, e muda com o tempo; constante no código envelheceria em
  silêncio.
- **`Company.suframa`** (`SUFRAMA` do `0000`) — **achado real**: `Customer`/`Supplier`
  já tinham o campo (`_campos_de_parte`), a `Company` não. A EFD o exige de quem é
  inscrito, e o `0150` já o exigia do participante — a lacuna era só do lado da própria
  empresa.
- **`Item.br_efd_tipo_item`** (`TIPO_ITEM` do `0200`, obrigatório) — **sem equivalente
  nativo**. `producao_propria` e `finalidade_compra`, que este projeto já tinha,
  respondem a outra pergunta (qual CFOP usar), não a esta classificação de estoque do
  Fisco: um item pode ser de produção própria e ser "04 - Produto Acabado" ou "05 -
  Subproduto", e a compra para industrialização pode virar "01 - Matéria-Prima", "02 -
  Embalagem" ou "10 - Outros insumos". Reaproveitar um pelo outro erraria.
- **`Company.br_efd_classificacao_ipi`** (`0002`) — só para quem é industrial ou equiparado. Quem passa a "Outros" pode
  deixar o valor antigo no campo: ele é ignorado, porque o registro não existe nesse caso.
- **DocType `Contabilista`** (`0100`), um por empresa, e não campos na `Company`: seriam mais doze colunas numa tabela que
  já esbarrou no limite de largura do MariaDB (`setup/larguras.py`).
- **`Item.br_efd_codigo_genero`** (`COD_GEN`) e **`Item.br_ex_ipi`** (`EX_IPI`).

As opções do Select de `br_efd_tipo_item` saem da **mesma tabela** que
`efd_bloco_0.TIPOS_ITEM` usa para validar o registro — se fossem duas listas escritas
separadamente, um valor aceito na tela seria recusado na montagem do arquivo, e ninguém
descobriria até o Fisco recusar.

O Select guarda `"código - descrição"`, o registro quer só o código
--------------------------------------------------------------------------
Convenção já usada em `ORIGENS_MERCADORIA`: a tela mostra `"04 - Produto Acabado"`
(legível), e `_codigo_do_select` extrai o `"04"` na fronteira. A extração fica aqui, num
lugar só, em vez de cada chamador fatiar a string do seu jeito.

O que continua **não** vindo do cadastro
-----------------------------------------------
`data_inicial`/`data_final` (o período escriturado) e `finalidade` (arquivo original ou
substituto) continuam parâmetros explícitos: são decisões de cada entrega, não dado
cadastral estável — mesmo raciocínio de `ecf_dados_empresa.montar_identificacao_0000`.

Estado de verificação: exercitada em site real por `tests_bench/test_efd_cadastros.py`.
"""

from datetime import date

import frappe
from frappe import _

from erpnext_brasil.contabil.efd_bloco_0 import (
	ATIVIDADE_INDUSTRIAL,
	ATIVIDADE_OUTROS,
	FINALIDADE_ORIGINAL,
	PERFIS_QUE_EXIGEM_CONTABILISTA,
	Contabilista,
	DadosComplementares,
	Identificacao,
	Item,
)
from erpnext_brasil.contabil.efd_bloco_1 import PERGUNTAS, montar_bloco_1
from erpnext_brasil.contabil.efd_cadastros import reunir, tabela_de_unidades, texto_do_cadastro
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.integracao.efd_participantes import inscricao_estadual, so_letras_e_digitos
from erpnext_brasil.integracao.leitura_em_lote import ler_por_nome
from erpnext_brasil.integracao.unidade_de_medida import codigo_da_unidade

__all__ = [
	"bloco_1_da_empresa",
	"contabilista_do_cadastro",
	"itens_citados",
	"montar_complemento_0005",
	"montar_contabilista_0100",
	"montar_identificacao_0000",
	"respostas_do_bloco_1",
]

TIPO_SERVICO = "09"

_CAMPOS_DO_ITEM = (
	"item_name",
	"stock_uom",
	"br_efd_tipo_item",
	"br_ncm",
	"br_ex_ipi",
	"br_efd_codigo_genero",
	"br_codigo_servico_lc116",
	"br_cest",
)
"""O que o `0200` lê do `Item`. Campo novo entra aqui também, ou chega vazio ao registro."""


def _codigo_do_select(valor: str) -> str:
	"""Extrai o código de um valor de Select no formato `"código - descrição"`.

	Devolve string vazia quando o campo está em branco — ausência de configuração é
	estado normal (o registro é que vai recusar, com mensagem própria), não erro desta
	função.
	"""
	if not valor:
		return ""

	return valor.split(" - ", 1)[0].strip()


def montar_identificacao_0000(
	company: str,
	address: str,
	data_inicial: date | str,
	data_final: date | str,
	finalidade: str = FINALIDADE_ORIGINAL,
) -> Identificacao:
	"""Monta `Identificacao` (registro `0000`) lendo `Company` e o `Address` fiscal.

	`address` é passado explicitamente, não deduzido: a `Company` pode ter vários
	`Address` vinculados e o ERPNext nativo não tem um "endereço fiscal" único sem
	ambiguidade — quem chama decide, mesma disciplina de
	`ecf_dados_empresa.montar_dados_cadastrais_0030`.
	"""
	empresa = frappe.get_doc("Company", company)
	endereco = frappe.get_doc("Address", address)

	if not empresa.get("br_efd_atividade"):
		# Vazio não é "Outros": a indústria que não preencheu sairia como comércio e sem o `0002`, sem aviso.
		raise EfdInvalido("preencha o Tipo de Atividade (EFD) no cadastro da empresa")

	industrial = empresa.br_efd_atividade.startswith("Industrial")

	return Identificacao(
		codigo_versao=empresa.get("br_efd_versao_leiaute") or "",
		finalidade=finalidade,
		data_inicial=data_inicial,
		data_final=data_final,
		nome=texto_do_cadastro(empresa.company_name, 100),
		# O guia recusa a máscara ("não informar caracteres de formatação"), e o cadastro costuma tê-la.
		cnpj=so_letras_e_digitos(empresa.tax_id),
		uf=(endereco.get("state") or "").strip(),
		inscricao_estadual=inscricao_estadual(empresa.get("br_inscricao_estadual")),
		codigo_municipio=endereco.get("br_codigo_municipio_ibge") or "",
		inscricao_municipal=empresa.get("br_inscricao_municipal") or "",
		suframa=empresa.get("br_suframa") or "",
		perfil=empresa.get("br_efd_perfil") or "",
		atividade=ATIVIDADE_INDUSTRIAL if industrial else ATIVIDADE_OUTROS,
		classificacao_industrial=_codigo_do_select(empresa.get("br_efd_classificacao_ipi"))
		if industrial
		else "",
	)


def montar_complemento_0005(company: str, address: str) -> DadosComplementares:
	"""Monta o registro `0005`, com o mesmo `Address` do `0000`.

	Sem nome de fantasia no cadastro, o guia manda usar parte da razão social.
	"""
	endereco = frappe.get_doc("Address", address)

	return DadosComplementares(
		nome_fantasia=texto_do_cadastro(frappe.get_cached_value("Company", company, "company_name"), 60),
		cep=so_letras_e_digitos(endereco.get("pincode")),
		endereco=texto_do_cadastro(endereco.get("address_line1"), 60),
		numero=texto_do_cadastro(endereco.get("br_numero_endereco"), 10),
		complemento=texto_do_cadastro(endereco.get("address_line2"), 60),
		bairro=texto_do_cadastro(endereco.get("br_bairro"), 60),
		telefone=_telefone(endereco.get("phone")),
		fax=_telefone(endereco.get("fax")),
		email=texto_do_cadastro(endereco.get("email_id")),
	)


def respostas_do_bloco_1(company: str) -> dict:
	"""A linha única da tabela da empresa, ou vazio sem ela. Com duas, não há como saber qual vale."""
	linhas = frappe.get_all(
		"Resposta do Bloco 1",
		filters={"parenttype": "Company", "parent": company, "parentfield": "br_efd_bloco_1"},
		fields=[pergunta.coluna for pergunta in PERGUNTAS],
	)

	if len(linhas) > 1:
		raise EfdInvalido("deixe uma linha só nas respostas do Bloco 1 da EFD")

	return linhas[0] if linhas else {}


def bloco_1_da_empresa(company: str, address: str) -> list[dict]:
	"""O Bloco 1 com as respostas do cadastro. A UF é a do endereço fiscal, a mesma do `0000`."""
	uf = (frappe.db.get_value("Address", address, "state") or "").strip()

	return montar_bloco_1(respostas_do_bloco_1(company), uf)


def montar_contabilista_0100(company: str) -> Contabilista | None:
	"""O contabilista da empresa. No perfil C o registro é condicional, e a falta dele vira `None`."""
	nome = frappe.db.get_value("Contabilista", {"company": company})
	perfil = frappe.get_cached_value("Company", company, "br_efd_perfil")

	if nome:
		return contabilista_do_cadastro(frappe.get_doc("Contabilista", nome))

	if perfil in PERFIS_QUE_EXIGEM_CONTABILISTA:
		raise EfdInvalido(f"cadastre o Contabilista desta empresa: o perfil {perfil} exige")

	return None


def contabilista_do_cadastro(cadastro) -> Contabilista:
	"""O `0100` a partir do DocType. O próprio DocType usa esta função para validar o que é digitado."""
	return Contabilista(
		nome=texto_do_cadastro(cadastro.nome, 100),
		cpf=so_letras_e_digitos(cadastro.cpf),
		crc=texto_do_cadastro(cadastro.crc),
		email=texto_do_cadastro(cadastro.email),
		codigo_municipio=(cadastro.codigo_municipio_ibge or "").strip(),
		cnpj_escritorio=so_letras_e_digitos(cadastro.cnpj_escritorio),
		cep=so_letras_e_digitos(cadastro.cep),
		endereco=texto_do_cadastro(cadastro.logradouro, 60),
		numero=texto_do_cadastro(cadastro.numero, 10),
		complemento=texto_do_cadastro(cadastro.complemento, 60),
		bairro=texto_do_cadastro(cadastro.bairro, 60),
		telefone=_telefone(cadastro.telefone),
	)


def _telefone(valor) -> str:
	"""DDD e número, até 11 dígitos. O que não couber sai vazio: cortado, seria o telefone de outra pessoa."""
	numero = "".join(c for c in str(valor or "") if c.isdigit())

	if len(numero) > 11 and numero.startswith("55"):
		numero = numero[2:]

	return numero if len(numero) <= 11 else ""


def itens_citados(codigos: frozenset[str]) -> tuple[list[Item], dict[str, str], list[str]]:
	"""Os cadastros dos itens (`0200`), as unidades deles (`0190`) e o que falta corrigir."""
	cadastros = ler_por_nome("Item", codigos, _CAMPOS_DO_ITEM).values()
	itens, faltas = reunir((f"{_('Item')} {item.name}", lambda item=item: _item(item)) for item in cadastros)
	tabelas, repetidas = reunir([(_("Unidade de medida"), lambda: _unidades(cadastros))])

	return itens, tabelas[0] if tabelas else {}, faltas + repetidas


def _unidades(cadastros) -> dict[str, str]:
	nomes = {item.stock_uom for item in cadastros if item.stock_uom}

	return tabela_de_unidades((codigo_da_unidade(nome), texto_do_cadastro(nome)) for nome in sorted(nomes))


def _item(item) -> Item:
	"""Monta o registro `0200`.

	`UNID_INV` sai de `stock_uom`, a unidade em que o estoque é contado, que é o que o campo pede. `COD_BARRA` fica
	vazio: a NF-e deste app também não informa GTIN, e as duas declarações têm de concordar.
	"""
	tipo = _codigo_do_select(item.get("br_efd_tipo_item") or "")

	if not tipo:
		raise EfdInvalido("preencha o Tipo do Item (EFD) no cadastro")

	servico = tipo == TIPO_SERVICO

	return Item(
		codigo=item.name,
		descricao=texto_do_cadastro(item.item_name or item.name),
		unidade_inventario=codigo_da_unidade(item.stock_uom or ""),
		tipo=tipo,
		# "Não existe COD-NCM para serviços", e o código da LC 116 só existe para eles.
		codigo_ncm="" if servico else so_letras_e_digitos(item.get("br_ncm")),
		ex_ipi=so_letras_e_digitos(item.get("br_ex_ipi")),
		codigo_genero=so_letras_e_digitos(item.get("br_efd_codigo_genero")),
		codigo_lista_servico=texto_do_cadastro(item.get("br_codigo_servico_lc116")) if servico else "",
		cest=so_letras_e_digitos(item.get("br_cest")),
	)
