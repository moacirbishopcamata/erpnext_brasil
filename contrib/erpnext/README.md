# Correções para o ERPNext — a devolver ao projeto

**Licença: GPL-3.0**, a do ERPNext, porque os patches são trabalho derivado dele. O resto deste repositório é MIT.

Patches feitos sobre o ERPNext **16.64.0** (tag `v16.64.0`), no clone do bench-16
(`~/frappe-bench-16/apps/erpnext`, branch `erpnext-v16.64-pg-patches`).

| Arquivo | O que corrige | Prova |
|---|---|---|
| `0001-fix-patch-use-UPDATE-FROM-on-PostgreSQL.patch` | O patch `v16_0.set_outstanding_for_zero_portion_payment_terms` usa `UPDATE ... JOIN`, que só existe no MariaDB, e derruba o `bench migrate` em site PostgreSQL. No PostgreSQL passa a usar `UPDATE ... FROM`; o caminho do MariaDB não muda | `v16pg.localhost`: a migração falhava, passa. Com cinco linhas sintéticas (alvo, rascunho, com parcela, já em aberto, quitada), PostgreSQL e MariaDB dão o mesmo resultado e só a linha alvo muda; tudo desfeito com `rollback` |
| `0002-fix-postgres-shared-query-helpers.patch` | Funções comuns em `utilities/query.py` (diferença de datas, nome do mês, expressão regular, data vazia, primeira linha do grupo) e as buscas de `controllers`. **Os demais dependem dele** | todas as provas abaixo |
| `0003-fix-postgres-accounts-queries.patch` | **Fatura de venda não submetia no PostgreSQL**: a consulta do saldo em aberto seleciona colunas fora do `GROUP BY`. Também recebimento, conciliação bancária, reavaliação cambial, encerramento de período e relatórios contábeis | suíte de bench e ciclo; no `v16`, valores e contas de 1.460 documentos iguais aos de antes |
| `0004-fix-postgres-stock-queries.patch` | Reavaliação de estoque, lotes, séries, reserva, separação, inventário, quantidade reservada e relatórios | `test_efd_inventario` e ciclo |
| `0005-fix-postgres-manufacturing-queries.patch` | Ficha técnica, plano de produção e ordem de produção | ciclo |
| `0006-fix-postgres-assets-queries.patch` | A taxa de depreciação gravava booleano em coluna `smallint`; lista de bens a depreciar | `test_depreciacao_ativo` no `v16pg` |
| `0007-fix-postgres-selling-buying-and-other-queries.patch` | Vendas, compras, CRM, projetos, cadastros e o relatório 1099 | consultas executadas nos dois bancos, várias sem dados |
| `0008-fix-postgres-silent-differences.patch` | Diferenças que não eram recusa do banco: preço sem data inicial vencendo o vigente (venda e PDV), nota de fornecedor repetida em outra caixa, regra de imposto por cidade com outra caixa ou acento, e divisão por zero com saldo zerado. Depende do 0002 | `prova_silencio.py` |
| `0009-fix-postgres-duplicates-and-typed-text.patch` | **A busca de lotes da tela parava com erro.** Item, cliente, lead, cupom e código de barras passavam repetidos se mudasse a caixa; leitura de código de barras e procura de lead ou cliente por e-mail não achavam em outra caixa. Depende do 0002 e do 0008 | `prova_silencio.py` |
| `0010-fix-postgres-duplicate-suppliers-accounts-warehouses.patch` | Fornecedor, conta contábil (nome e número) e depósito passavam repetidos se mudasse a caixa ou o acento; as rotinas que procuram e criam conta ou fornecedor não achavam em outra caixa. **Corrige também um defeito do 0009**: valor enviado como número parava com erro. Depende do 0009 | `prova_silencio.py` |

São 83 arquivos. Onde o `develop` (lido em 2026-12-23) já trata o PostgreSQL, os patches seguem o código dele; o resto é
nosso, como os três `cint` da fila de reavaliação e a função `first_in_group`.

**No MariaDB** o ciclo dá o mesmo conteúdo com o ERPNext original e com o corrigido. Duas diferenças conhecidas, no
resumo de contas em aberto e no Trial Balance (Simple): o vencimento, que vinha de uma linha qualquer do grupo, e o
livro financeiro vazio, de nulo para `''`.

## Como repetir a prova

`prova_ciclo.py` cria compra, lote, série, produção, venda, recebimento, lançamento retroativo e inventário, executa
relatórios e funções e desfaz tudo. `prova_compara.py` compara duas saídas. Em 2026-12-23, 73 passos de 73 nos dois
bancos, com valores iguais; só mudam identificadores, o nome do exercício e itens que já existiam em cada site.

## Como aplicar num bench

O arquivo é um `git diff`, sem cabeçalho de e-mail: use `git apply`, não `git am`.

```sh
cd ~/frappe-bench-16/apps/erpnext
for p in /caminho/para/erpnext_brasil/contrib/erpnext/00*.patch; do git apply --check "$p" && git apply "$p"; done
bench --site <site> migrate      # recarrega o relatório Trial Balance (Simple)
```

Se o `--check` falhar, o upstream já mudou o trecho: confira antes de forçar.

## Como devolver

**Não há o que pedir ao ERPNext.** Em 2026-07-04 um mantenedor respondeu, na
[issue 56865](https://github.com/frappe/erpnext/issues/56865), que o PostgreSQL não tem suporte na v16, só no `develop`.
E o `develop` já está corrigido: a [issue 56241](https://github.com/frappe/erpnext/issues/56241) resume o trabalho.

| Correção | Situação no `develop`, lida em 2026-12-23 |
|---|---|
| 0001 | reescrita lá; há também o PR 71361, aberto |
| 0002 a 0007 | já tratado. Os `cint` da fila de reavaliação não são necessários: o Frappe do `develop` converte booleanos ao enviar a consulta |

A devolução é este diretório: público e sob a GPL-3.0, serve a quem mantém a v16 em PostgreSQL. O que ainda falta no
`develop` é do Frappe; ver [`contrib/frappe`](../frappe/README.md).

## Diferenças que não dão erro

A issue 56241 descreve casos em que o PostgreSQL responde sem erro, mas diferente do MariaDB. Auditados na 16.64.0 em
2026-12-23 e corrigidos pelos patches 0008 a 0010: os 27 casos de `prova_silencio.py` coincidem nos dois bancos.

**Limites:** a recusa de cadastro repetido no PostgreSQL é uma consulta antes de gravar, não um índice, e cobre só item, cliente,
fornecedor, conta, depósito, lead, cupom e código de barras.

Lista completa, limites e como repetir com `prova_silencio.py`:
[`docs/auditoria-postgresql-v16.md`](../../docs/auditoria-postgresql-v16.md).
