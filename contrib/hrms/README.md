# Correções para o HRMS — a devolver ao projeto

| Arquivo | O que corrige | Base |
|---|---|---|
| `0001-fix-post-install-compare-amounts-explicitly-on-PostgreSQL.patch` | **O HRMS não se instala do zero no PostgreSQL**: `update_employee_advance_status` usa um valor numérico como condição, o que só o MariaDB aceita ("argument of AND must be type boolean, not type numeric") | HRMS 16.61.0 |

Achado em 2026-12-24 pelo job de bench do CI. O site `v16pg` não mostrava o defeito, porque recebeu o HRMS numa versão
anterior e nunca o reinstalou.

É um `git diff`, sem cabeçalho de e-mail: use `git apply`, não `git am`. O CI o aplica (`scripts/ci_bench.sh`). Não foi
enviado ao upstream.
