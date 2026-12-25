# Testes de bench no CI

`.github/workflows/bench.yml` monta um site do zero e roda `erpnext_brasil/tests_bench/`, em PostgreSQL 16 e em
MariaDB 10.11. Dispara a cada push que mexa em algo além de `.md`, em qualquer branch, e em PR de fork. A lógica está em
`scripts/ci_bench.sh`, que se recusa a rodar fora do CI.

## O que faz

1. Instala Frappe 16.68.0, ERPNext 16.64.0 e HRMS 16.61.0, as versões do bench de desenvolvimento.
2. No PostgreSQL, aplica os patches de `contrib/`. Se um deixar de se aplicar, o job falha.
3. Cria o site, instala os apps e roda `migrate`: instalar e atualizar percorrem caminhos diferentes.
4. Cria os cadastros do assistente de configuração (`tests_bench/_cadastros.py`, `preparar_site_novo`).
5. Roda cada módulo num processo próprio. Módulo que não executa nenhum teste conta como falha.

O resumo da execução, no GitHub, mostra o resultado módulo a módulo.

## Ao atualizar o Frappe

As versões são fixas de propósito: com a branch `version-16`, um commit do Frappe reprovaria o nosso. Ao atualizar o bench
de desenvolvimento, troque também as três no início de `scripts/ci_bench.sh`.

## O que ele achou no primeiro dia (2026-12-24)

- O HRMS não se instala do zero no PostgreSQL (`contrib/hrms`).
- 17 módulos de teste dependiam de cadastros que só os sites de desenvolvimento tinham.

## O que não cobre

- A tela: nenhum teste abre o navegador.
- A SEFAZ: a transmissão é simulada. A homologação depende do certificado do cliente.
- A atualização a partir de uma versão antiga do app com dados: o site é sempre novo.
