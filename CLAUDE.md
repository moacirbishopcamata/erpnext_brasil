# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Localização fiscal brasileira para o ERPNext, distribuída como **app Frappe separado** (`erpnext_brasil`) — o ERPNext/Frappe nunca é forkado nem editado. Prosa, docstrings, commits e artefatos OpenSpec são em **pt-BR**, com acentuação correta.

## Comandos

A suíte pura roda em qualquer máquina, sem bench, site ou banco (é o que o CI executa):

```sh
pip install lxml                                                          # única dependência da suíte pura; sem ela ~80 testes dão ModuleNotFoundError
python -m unittest discover -s erpnext_brasil/tests -t .                 # tudo
python -m unittest erpnext_brasil.tests.test_cfop                         # um módulo
python -m unittest erpnext_brasil.tests.test_cfop.NomeDaClasse.test_x     # um teste

pip install ruff
ruff check erpnext_brasil/ scripts/
ruff format --check erpnext_brasil/ scripts/       # `ruff format` para aplicar

# Cherry (scripts/cherry): suíte própria, fora do discover acima; test_app.py precisa de display/Tk (no CI, xvfb)
python -m unittest scripts.cherry.test_config scripts.cherry.test_perfis scripts.cherry.test_instancias scripts.cherry.test_app
```

`tests/test_docker.py` só resolve o Compose de verdade se houver `docker compose`; sem Docker esses casos são pulados (o CI exige Docker para não pular em silêncio). **No Windows, rode a suíte com `python -X utf8 -m unittest ...`**: sem isso o `subprocess` decodifica a saída do `docker compose` como `cp1252` e um teste falha 7 vezes (RA-01 em `docs/reanalise/arquitetura-ci-docs.md`); no CI (Ubuntu) não acontece.

Estilo (em `pyproject.toml`): linha de 110, **tabulação**, aspas duplas — o mesmo do erpnext. Cabeçalho de arquivo: `# Copyright (c) 2026, ERPNext Brasil contributors` / `# License: MIT. See license.txt`.

Testes de bench (`erpnext_brasil/tests_bench/`) exigem site real e **só rodam em WSL2/Linux** (o `bench` não funciona nativo no Windows):

```sh
bash scripts/subir.sh                     # MariaDB + Redis + servidor, sem sudo/Docker; BENCH=~/frappe-bench-16 é o padrão
SO_SERVICOS=1 bash scripts/subir.sh       # só serviços — use antes de `bench migrate`/`bench execute`
bench --site <site> run-tests --app erpnext_brasil [--module <dotted.path>]
python scripts/cobertura_de_bench.py      # quais módulos ligados no hooks.py ainda não têm teste de bench
```

Cada arquivo de `tests_bench/` declara `MODULOS_COBERTOS`; o script de cobertura lê essa declaração (não infere por nome nem por import). Ao criar um teste de bench, declare-a. Ambiente e armadilhas: `docs/ambiente-dev-bench.md`, `docs/como-rodar.md`, `docs/banco-do-bench-v16.md`.

## Arquitetura

Duas camadas, dependência em **uma direção só** (`integracao/` → `fiscal/`):

- `fiscal/`, `contabil/`, `folha/` — regra pura (funções + `dataclass`, `Decimal`), **nunca importam `frappe`**. Cobrem NF-e/NFC-e, NFS-e nacional, CT-e, MDF-e, impostos (ICMS/IPI/PIS/COFINS/IBS-CBS), SPED/EFD/ECD/ECF/Reinf, boleto/CNAB, eSocial, folha.
- `integracao/` — camada fina que conhece `frappe`, monta o contexto e chama a regra pura; não contém regra fiscal. Há um `repositorio_frappe.py` implementando `Protocol`s da camada pura (inversão de dependência: a regra depende de `RepositorioClassificacao`/`TransporteFiscal`, não do Frappe).
- `setup/` — Custom Fields (`campos.py`, `campos_documento.py`) e instalação (`after_install`/`after_migrate`). `registros_fiscais/doctype/` — DocTypes do app. `hooks.py` liga tudo (doc_events, `doctype_js`, `regional_overrides` para o `hrms`).

Um terceiro grupo puro sustenta as **ferramentas de operação** (Cherry, Soda, Chantilly — complementos desktop em Python só com biblioteca padrão, rodando ao lado do ERP): `persistencia/`, `sistema/`, `bancos/`, `soda/` (e `chantilly/`, quando existir). Esses pacotes não importam `frappe`, `tkinter` nem `integracao/`; a interface Tk fica fora deles (ex.: `scripts/cherry/app.py`).

`tests/test_arquitetura.py` faz a regra valer com `ast`: falha se `fiscal/` importar `frappe` ou `integracao/`, se um pacote das ferramentas importar `frappe`/`tkinter`/`integracao`, se um teste importar `frappe`, ou se um módulo de `integracao/` passar de **320 linhas** (regra migrando para o lugar errado: extraia para o lado puro). `contabil/` e `folha/` também são vigiados (nenhum importa `frappe` nem `integracao/`). `tests/test_alcance_dos_modulos.py` falha se um módulo de regra não for alcançado por tela, rotina ou relatório nem estiver em `PENDENTES`, com motivo, em `scripts/alcance_dos_modulos.py`; ao criar, ligar ou remover módulo, rode `python scripts/alcance_dos_modulos.py --gravar` para refazer `docs/matriz-dos-modulos.md`. `tests/test_ordem_dos_campos.py` falha se a seção de um Custom Field depender da ordem em que o banco devolve os campos. Ao criar código, respeite isso em vez de contornar.

Fluxo típico: documento do ERPNext (ex.: `Sales Invoice`) → hook/ação em `integracao/` → montagem do XML e regra em `fiscal/documento/` → assinatura A1 → transmissão SOAP à SEFAZ (autorizador por UF em `autorizadores_*`) → estado/eventos gravados de volta. Falha alto onde o silêncio daria dado errado; degrada onde a ausência é estado normal (ver `docs/arquitetura.md`).

## Convenções do projeto

- **Fonte normativa citada**: docstrings registram de onde veio cada regra fiscal e o nível de confiança. Não afirme regra fiscal sem fonte; o que está incompleto vai em `docs/gaps.md`. Cada incremento tem doc próprio indexado em `docs/README.md`; `tests/test_links_dos_documentos.py` cobra o índice e os links locais.
- **Bench alvo é `version-16`** (Frappe 16 / ERPNext 16); o piso declarado é `>=15`. O bench de teste (`~/frappe-bench-16`, WSL2) está em Frappe 16.68.0 / ERPNext 16.64.0 / HRMS 16.61.0 desde 2026-12-22 (`docs/atualizacao-do-bench-2026-12-22.md`); o clone do `erpnext_brasil` dentro dele está na branch `teste-virada-2027`, e o trabalho local antigo, na branch `trabalho-local-20261222` — não apague nenhuma das duas sem perguntar. Os sites `v16` e `v16pg` foram migrados com esse código. Backup dos sites PostgreSQL exige `pg_dump` 18 (o do WSL é 16).
- **Trabalho aberto está em `openspec/changes/`**: `openspec list` mostra as propostas e o progresso. A `nfse-e-modais-de-transporte` foi arquivada em 2026-12-26 (NFS-e nacional e modais de CT-e/MDF-e prontos, sem homologação; o emissor de Porto Velho está bloqueado, ver `docs/nfse-estado.md`); a `finalizar-ecf` e a `reanalise-do-sistema` também foram concluídas (`docs/ecf-estado.md` e `docs/reanalise.md`). Leia o `tasks.md` antes de começar.
- **Custom Field tem que ser declarado em `setup/`** — já houve 31 campos que a integração lia e a instalação nunca criava. Use a skill `frappe-bench` ao mexer em Custom Field, DocType, hooks, patches.
- **Mudanças de planejamento** vão por OpenSpec (`openspec/changes/*`, specs em `openspec/specs/fiscal`; comandos em `.claude/commands/opsx` e skills `openspec-*`). Artefatos em pt-BR; cabeçalhos estruturais e `SHALL/MUST` em inglês.
- Bugs encontrados em frappe/erpnext/hrms viram patches em `contrib/` para devolver ao upstream; faça `git pull` desses repositórios no bench antes de corrigir.
- O CI (`.github/workflows/ci.yml`) roda a suíte pura, `ruff` (check e format, em `erpnext_brasil/` e `scripts/`) e os testes do Cherry (`scripts/cherry`, piso de cobertura de 95% no núcleo `config`/`perfis`/`instancias` e 89% em `app.py`); ele não prova nada sobre Custom Field, hook ou DocType. Isso é do `.github/workflows/bench.yml`, que a cada push de código, em qualquer branch, monta Frappe, ERPNext, HRMS e o app do zero em PostgreSQL e em MariaDB e roda `tests_bench/` (`docs/ci-de-bench.md`).
- `Dockerfile`/`docker-compose.yml` (com `docker/`) dão a pilha em contêiner, apontando para `frappe/erpnext:version-16`; ver `docs/docker.md` e `docs/docker-compose.md`. É uma alternativa ao bench do WSL2, não o caminho de teste.
- O diretório `.claude/worktrees/` é de worktrees de sessões paralelas — não edite fora do seu.
