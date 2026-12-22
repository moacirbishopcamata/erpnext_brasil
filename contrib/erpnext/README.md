# Correções para o ERPNext — a devolver ao projeto

Patch feito sobre o ERPNext **16.64.0** (tag `v16.64.0`), no clone do bench-16
(`~/frappe-bench-16/apps/erpnext`, branch `erpnext-v16.64-pg-patches`).

| Arquivo | O que corrige | Prova |
|---|---|---|
| `0001-fix-patch-use-UPDATE-FROM-on-PostgreSQL.patch` | O patch `v16_0.set_outstanding_for_zero_portion_payment_terms` usa `UPDATE ... JOIN`, que só existe no MariaDB, e derruba o `bench migrate` em site PostgreSQL. No PostgreSQL passa a usar `UPDATE ... FROM`; o caminho do MariaDB não muda | `v16pg.localhost`: a migração falhava, passa. Com cinco linhas sintéticas (alvo, rascunho, com parcela, já em aberto, quitada), PostgreSQL e MariaDB dão o mesmo resultado e só a linha alvo muda; tudo desfeito com `rollback` |

## Como aplicar num bench

O arquivo é um `git diff`, sem cabeçalho de e-mail: use `git apply`, não `git am`.

```sh
cd ~/frappe-bench-16/apps/erpnext
git apply --check /caminho/para/erpnext_brasil/contrib/erpnext/0001-fix-patch-use-UPDATE-FROM-on-PostgreSQL.patch
git apply /caminho/para/erpnext_brasil/contrib/erpnext/0001-fix-patch-use-UPDATE-FROM-on-PostgreSQL.patch
```

Se o `--check` falhar, o upstream já mudou o trecho: confira antes de forçar.

## Texto sugerido para o PR (em inglês, como o projeto pede)

> **fix(patch): use UPDATE ... FROM on PostgreSQL for zero portion payment terms**
>
> `set_outstanding_for_zero_portion_payment_terms` builds an `UPDATE ... JOIN`, which is MariaDB
> syntax. On PostgreSQL `bench migrate` stops with `syntax error at or near "JOIN"`.
> Use `UPDATE ... FROM` there and keep the MariaDB query as is.
>
> Reproduced on ERPNext 16.64.0 / Frappe 16.68.0 / PostgreSQL 18.

O PR ainda não foi aberto: exige um fork do `frappe/erpnext` na conta do usuário.
