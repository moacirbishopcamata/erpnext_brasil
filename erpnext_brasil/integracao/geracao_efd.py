# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Gera o arquivo EFD-ICMS/IPI de um período e o registra no `Arquivo SPED`.

Fecha o último trecho da cadeia do SPED, que existia inteira em pedaços incomunicáveis:

```text
efd_dados_cadastrais   Bloco 0: a empresa, os itens e as unidades; Bloco 1: as respostas da empresa
efd_participantes      Bloco 0: clientes e fornecedores que o Bloco C cita
efd_cadastros          confere o Bloco 0 contra o que os demais citam
efd_escrituracao       Bloco C a partir dos documentos do período
efd_transporte         Bloco D: CT-e emitidos e fretes comprados
efd_apuracao           Bloco E: débitos e créditos de ICMS do período
efd_inventario         Bloco H: saldo de estoque nas datas de inventário
efd_producao           Bloco K: saldos escriturados e produção do período
efd_arquivo            junta os blocos, calcula o Bloco 9, serializa
Arquivo SPED           guarda o texto, o hash e o período
```

Cada peça estava testada e **nenhuma chamava a outra** — três módulos órfãos em
`docs/gaps.md`. Este é o adaptador que os liga, exposto por `@frappe.whitelist()` para que
exista um caminho de uso, não só de biblioteca.

O endereço é escolhido por quem chama, não deduzido
------------------------------------------------------------
`montar_identificacao_0000` já registra o porquê: a `Company` pode ter vários `Address`
vinculados e o ERPNext não tem "endereço fiscal" único sem ambiguidade. Aqui a decisão é
repassada — este módulo não sabe mais do que aquele, e escolher o primeiro da lista seria
inventar critério.

O que ainda **não** entra no arquivo
--------------------------------------------
Os blocos **B** (ISS, só do Distrito Federal) e **G** (crédito de ICMS do ativo, CIAP) não
são lidos do site e saem sem dados, e o Bloco 1 leva as respostas da empresa sem os registros que um "Sim"
obriga. O arquivo gerado aqui é, portanto, **incompleto para entrega**: serve para conferir
a montagem contra o PVA, não para transmitir.

O **Bloco E** deixou de estar nessa lista em 2026-09-05 (`integracao/efd_apuracao.py`) —
e era o mais urgente dos quatro, porque é o único que não admite ser declarado vazio.

Isso está dito também na mensagem de retorno, e não só aqui: quem clica precisa saber o
que recebeu. Prometer arquivo entregável e devolver parcial seria o tipo de silêncio que
este projeto trata como pior que erro.

Estado de verificação: geração completa exercitada em site (`tests_bench/test_permissoes.py`, 2026-12-22), que achou
a data saindo como `2026-01-01` na abertura e a gravação recusada. O arquivo **não** foi validado no PVA.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from erpnext_brasil.contabil.arquivo_sped_registro import FINALIDADE_ORIGINAL, TIPO_EFD_ICMS_IPI
from erpnext_brasil.contabil.efd_arquivo import montar_arquivo_efd, serializar_arquivo_efd
from erpnext_brasil.contabil.efd_bloco_1 import registros_a_completar
from erpnext_brasil.contabil.efd_cadastros import montar_bloco_0, referencias_dos_blocos, reunir
from erpnext_brasil.integracao.efd_apuracao import bloco_e_do_periodo
from erpnext_brasil.integracao.efd_dados_cadastrais import (
	bloco_1_da_empresa,
	itens_citados,
	montar_complemento_0005,
	montar_contabilista_0100,
	montar_identificacao_0000,
)
from erpnext_brasil.integracao.efd_difal import aviso_do_difal
from erpnext_brasil.integracao.efd_escrituracao import bloco_c_do_periodo
from erpnext_brasil.integracao.efd_inventario import bloco_h_do_periodo
from erpnext_brasil.integracao.efd_participantes import participantes_citados
from erpnext_brasil.integracao.efd_producao import bloco_k_do_periodo
from erpnext_brasil.integracao.efd_transporte import aviso_do_transporte, bloco_d_do_periodo

__all__ = ["BLOCOS_SEM_LEITURA_DO_SITE", "gerar_efd"]

BLOCOS_SEM_LEITURA_DO_SITE = ("B", "G")
"""Blocos que saem sem dados porque ninguém os lê — ver docstring do módulo."""

FALTAS_NA_MENSAGEM = 50
"""Escolha deste projeto: uma tela de cadastros por vez. O total aparece no fim da lista."""


def _juntar_cadastros(company: str, address: str, data_inicial, data_final, blocos: dict) -> None:
	"""Acrescenta a `blocos` o que sai do cadastro: o Bloco 1 e o 0, que declara o que os já montados citam.

	Cadastro incompleto recusa o arquivo, com todas as faltas numa mensagem só: o PVA recusaria do mesmo jeito, e uma
	por vez obrigaria a gerar de novo a cada correção.
	"""
	citados = referencias_dos_blocos(blocos.values())
	onde = f"{_('Company')} {company}, {_('Address')} {address}"
	(*empresa,), faltas = reunir(
		[
			(onde, lambda: montar_identificacao_0000(company, address, data_inicial, data_final)),
			(onde, lambda: montar_complemento_0005(company, address)),
			(onde, lambda: montar_contabilista_0100(company)),
		]
	)
	participantes, sem_participante = participantes_citados(
		company, data_inicial, data_final, citados.participantes
	)
	itens, unidades, sem_item = itens_citados(citados.itens)
	bloco_1, sem_resposta = reunir(
		[(f"{_('Company')} {company}", lambda: bloco_1_da_empresa(company, address))]
	)
	faltas += sem_resposta + sem_participante + sem_item

	if faltas:
		_recusar(faltas)

	blocos["0"] = montar_bloco_0(*empresa, participantes, unidades, itens, citados)
	(blocos["1"],) = bloco_1


def _exigir_endereco_da_empresa(company: str, address: str) -> None:
	"""A tela só oferece os endereços da empresa, mas o valor vem do cliente.

	Sem isto, o arquivo levaria logradouro, telefone e e-mail de qualquer endereço do site, inclusive o de quem o usuário
	não pode ver, e a escrituração sairia com o estabelecimento errado.
	"""
	vinculo = {"parenttype": "Address", "parent": address, "link_doctype": "Company", "link_name": company}

	if not address or not frappe.db.exists("Dynamic Link", vinculo):
		frappe.throw(_("O endereço fiscal escolhido não está ligado à empresa {0}.").format(company))


def _recusar(faltas: list[str]) -> None:
	# Os nomes vêm do cadastro e a mensagem é HTML.
	linhas = [f"<li>{frappe.utils.escape_html(falta)}</li>" for falta in faltas[:FALTAS_NA_MENSAGEM]]

	if len(faltas) > FALTAS_NA_MENSAGEM:
		linhas.append(f"<li>{_('e mais {0}').format(len(faltas) - FALTAS_NA_MENSAGEM)}</li>")

	frappe.throw(
		_("O arquivo não foi gerado. Corrija antes:") + f"<ul>{''.join(linhas)}</ul>",
		title=_("Cadastro incompleto para a EFD"),
	)


def _aviso_do_bloco_1(bloco_1: list[dict]) -> str:
	registros = registros_a_completar(bloco_1)

	if not registros:
		return ""

	return " " + _("Pelas respostas do Bloco 1, complete no PVA os registros: {0}.").format(
		", ".join(registros)
	)


@frappe.whitelist(methods=["POST"])
# Lê o período inteiro dentro do pedido: repetida sem limite, ocuparia todos os processos do servidor.
@rate_limit(limit=10, seconds=60)
def gerar_efd(company: str, address: str, data_inicial: str, data_final: str) -> dict:
	"""Gera o arquivo do período e cria o `Arquivo SPED` correspondente.

	Devolve `{"registro", "linhas", "blocos_ausentes", "aviso"}`. O aviso não é decoração:
	os blocos de `BLOCOS_SEM_LEITURA_DO_SITE` saem sem dados, e quem clica
	precisa saber disso antes de tentar transmitir.
	"""
	# Antes de ler qualquer bloco: o método é whitelisted e `company` vem do cliente. Sem isto, qualquer usuário
	# autenticado gerava e gravava a EFD de qualquer empresa (RT-02 da revisão total).
	frappe.has_permission("Company", "read", company, throw=True)
	frappe.has_permission("Arquivo SPED", "create", throw=True)

	if not data_inicial or not data_final:
		# `getdate` de vazio devolve hoje: sem isto, o período saía inventado.
		frappe.throw(_("Informe a data inicial e a data final do período."))

	# A tela manda texto (`2026-01-31`); a abertura do arquivo e o registro precisam de data.
	data_inicial, data_final = frappe.utils.getdate(data_inicial), frappe.utils.getdate(data_final)

	if data_final < data_inicial:
		frappe.throw(_("A data final do período é anterior à data inicial."))

	if (data_inicial.year, data_inicial.month) != (data_final.year, data_final.month):
		# Validação do `DT_FIN` no guia. Um trimestre num arquivo só também pularia o inventário de fevereiro.
		frappe.throw(_("A EFD é mensal: as duas datas do período têm de ser do mesmo mês."))

	_exigir_endereco_da_empresa(company, address)

	blocos = {
		"C": bloco_c_do_periodo(company, data_inicial, data_final),
		"D": bloco_d_do_periodo(company, data_inicial, data_final),
		# O Bloco E entra sempre: é o único que não admite ser declarado vazio, e sem ele
		# nenhum EFD é aceito.
		"E": bloco_e_do_periodo(company, data_inicial, data_final),
		"H": bloco_h_do_periodo(company, data_final),
		"K": bloco_k_do_periodo(company, data_inicial, data_final),
	}

	# Por último: ele declara os cadastros que os outros citaram.
	_juntar_cadastros(company, address, data_inicial, data_final, blocos)

	linhas = montar_arquivo_efd(blocos)
	texto = serializar_arquivo_efd(linhas)

	registro = frappe.get_doc(
		{
			"doctype": "Arquivo SPED",
			"company": company,
			"tipo": TIPO_EFD_ICMS_IPI,
			"finalidade": FINALIDADE_ORIGINAL,
			"data_inicial": data_inicial,
			"data_final": data_final,
			"situacao": "Gerado",
			"gerado_em": frappe.utils.now(),
		}
	)
	registro.registrar_conteudo(texto)
	registro.insert()
	registro.anexar_conteudo(texto)

	return {
		"registro": registro.name,
		"linhas": len(linhas),
		"blocos_ausentes": list(BLOCOS_SEM_LEITURA_DO_SITE),
		"aviso": _(
			"Arquivo parcial: os blocos {0} (ISS do Distrito Federal e crédito de ICMS do ativo) saem sem dados, porque "
			"ainda não são lidos do site. Serve para conferir a montagem no PVA, não para transmitir."
		).format(_(" e ").join(BLOCOS_SEM_LEITURA_DO_SITE))
		+ (
			""
			if any(linha["REG"] == "0100" for linha in blocos["0"])
			else " " + _("Saiu sem o registro 0100: se houver contabilista, cadastre-o em Contabilista.")
		)
		+ (f" {difal}" if (difal := aviso_do_difal(blocos["E"])) else "")
		+ (f" {transporte}" if (transporte := aviso_do_transporte(blocos["D"])) else "")
		+ _aviso_do_bloco_1(blocos["1"]),
	}
