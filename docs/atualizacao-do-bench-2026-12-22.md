# Atualização do bench de teste — 2026-12-22

Bench `~/frappe-bench-16` (WSL2), quatro sites: `v16` (MariaDB) e `v16pg`, `fr16pg`, `hc16pg` (PostgreSQL).

| App | Depois | Observação |
|---|---|---|
| Frappe | 16.68.0 | branch `frappe-v16.68-pg-patches`, com 2 patches de PostgreSQL |
| ERPNext | 16.64.0 | branch `erpnext-v16.64-pg-patches`, com 1 patch novo |
| HRMS | 16.61.0 | |
| healthcare, sus_brasil | sem mudança | |
| erpnext_brasil | branch `teste-virada-2027` | igual à branch do PR; ver abaixo |

A situação anterior está em [atualizacao-do-bench-2026-10-26.md](atualizacao-do-bench-2026-10-26.md).

## Backup e volta

- `~/backups-bench-20261222` no WSL, com cópia em `C:\Users\ninte\frappe-backups-20261222`: sites, configuração,
  `pip-freeze.txt` e um `bundle` do git por app.
- Tag `antes-da-atualizacao-20261222` em `frappe`, `erpnext` e `hrms`. Para voltar: restaure o código pela tag **e** os
  bancos pelo backup; só o código não basta, porque a migração altera o banco.

## Migração

As quatro terminaram com sucesso e sem patch pendente no `Patch Log`. A primeira tentativa em `v16pg` falhou: um patch
do ERPNext usa `UPDATE ... JOIN`, que o PostgreSQL não aceita. Correção e prova em
[`contrib/erpnext`](../contrib/erpnext/README.md); o PR ao projeto não foi aberto.

- `synchronous_commit` ficou desligado nos três bancos PostgreSQL durante a migração, para acelerar, e foi religado.
- Foram removidos registros órfãos de DocTypes que saíram do HRMS (`Daily Work Summary` e relacionados) em `v16` e
  `v16pg`. No backup do `v16` essas tabelas estavam vazias; no do `v16pg` isso não foi conferido.

## Testes do Frappe em `fr16pg`

| Módulo | Resultado | Leitura |
|---|---|---|
| `test_query` | 74 testes, 1 falha e 22 erros | isolados, um por processo: 21 passam e **2 falham** |
| `test_doctype` | 50 testes, 9 erros | sobras de execuções de 26/10 no banco e um timeout de fila |
| `test_file` | 102 testes, 1 falha e 3 erros | as mesmas 4 de outubro |

As duas falhas reais de `test_query`:

- `test_match_conditions_escape_hook_values`: defeito do Frappe no PostgreSQL (`modify_query` altera números dentro de
  texto). O código é igual ao da 16.53; o teste é que é novo.
- `test_drop_unique_constraint_and_indexes_for_deleted_fields_postgres`: sobra de um DocType de teste de 26/10.

## Segurança

`scripts/auditar_pilha.py`: **10 → 3 falhas**. Atualizados `oauthlib` 4.0.1, `pyasn1` 0.6.5, `soupsieve` 4.1.6 e
`opentelemetry-api` 1.46.2.

- 🔴 `orjson` 3.11.9: CVE-2026-120506 (crítica) e CVE-2026-111182 (alta). A crítica não tinha correção publicada na
  auditoria.
- 🔴 `pdfkit` 1.0.0: CVE-2025-26240 (alta), sem correção.

## `erpnext_brasil` atualizado e testado no `v16`

O clone tinha 443 arquivos alterados e outros não versionados. Antes da troca, tudo foi guardado na branch
`trabalho-local-20261222` e em `app-antes-do-teste/erpnext_brasil-completo.tar.gz`, dentro da pasta de backup, junto com
um backup novo do `v16`. Os únicos cinco arquivos cujo conteúdo não aparecia na branch nova não têm nenhuma linha
própria: são versões anteriores.

A migração do `v16` levou 116 s. Na primeira execução, 23 dos 28 módulos de `tests_bench/` passaram. As cinco falhas
eram dos testes, não do app:

| Módulo | Causa |
|---|---|
| `test_folha` | esperava os R$ 23,77 de IRRF do cálculo antigo; o site calcula zero para R$ 5.000,00 |
| `test_mdfe_documento`, `test_emissao_mdfe`, `test_eventos_mdfe` | o ERPNext 16.64 só aceita no `Shipment` nota de entrega submetida e endereço do próprio participante |
| `test_depreciacao_ativo` | o ERPNext 16.64 exige taxa ou valor residual em *Written Down Value* |

Corrigidos os cinco, foram acrescentados testes em banco real para: PIS e COFINS até 28/02/2027 e zero a partir de
01/03, devolução em 2027 de venda de 2026, dependentes no IRRF, carga de CNAE e CBO e falha de gravação na carga.

⚠️ Consequência para o uso: o MDF-e agora só parte de nota de entrega **submetida**, por regra do ERPNext.

## O que não foi feito

- **Testes do app no `v16pg`:** o site foi migrado com o app novo no mesmo dia, em 95 s, depois de um backup com `pg_dump`
  18, mas a suíte de bench só rodou no `v16`.
- **Interface:** o `bench build` terminou, mas nenhuma tela foi aberta com `bench start`.
- **Infraestrutura:** MariaDB, Python, Node, Redis e o próprio `bench` seguem em versões menores atrasadas.

A carga de CNAE e CBO foi provada no `v16` com o código novo e desfeita: 4.026 códigos em 36 s na primeira vez, nada na
segunda.
