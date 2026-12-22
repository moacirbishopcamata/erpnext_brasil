# Reanálise — Docker, instalador e segredos

Lido em 2026-12-22: `Dockerfile`, `docker-compose.yml`, `docker/construir.py`, `docker/preparar.py`, `docker/compose*.yaml`, `docker/apps.json` e `scripts/instalar_app_brasil.sh`. Nenhuma imagem foi construída.

### RA-09 — segredo e histórico iam para a imagem — **Alto → corrigido**

O `Dockerfile` da raiz faz `COPY . ` e não havia `.dockerignore`. Quem tivesse rodado `docker/preparar.py` levaria `docker/segredos/`, `docker/.env`, `docker/apps.local.json` (que pode ter credencial) e `.git` para uma camada da imagem. Corrigido com `.dockerignore`; trava em `tests/test_docker.py`. A imagem de `docker/construir.py` não tem o problema: usa receita remota e *build secret*. **Quem já construiu e publicou uma imagem pela raiz deve trocar essas senhas.**

### RA-10 — ERP de desenvolvimento aberto na rede com senha `admin` — **Alto → corrigido**

`docker-compose.yml` publicava `8080:8080`, em todas as interfaces, com `admin/admin`. Agora publica em `127.0.0.1`; trava em `tests/test_docker.py`.

### RA-11 — o instalador desligava a proteção de dono do Git — **Médio → corrigido**

`instalar_app_brasil.sh` gravava `safe.directory '*'` na configuração global. Agora registra só a fonte local, uma vez. Quem já rodou a versão antiga pode remover a entrada com `git config --global --unset-all safe.directory '\*'`.

### RA-12 — senhas em argumento na criação do site — **Baixo, aceito**

O `create-site` lê os segredos de arquivo, mas os passa como argumento ao `bench new-site`, visíveis na lista de processos do contêiner. O `bench` não oferece outro caminho; o contêiner é de execução única.

### RA-13 — `apps.json` aponta para ramo móvel — **Baixo, aberto**

`main` e `version-16` andam; só a receita está fixada por commit. A imagem não é reproduzível.

## O que `docs/docker.md` promete e o teste prova

`test_docker.py` resolve o Compose de verdade (bancos, portas, segredos, ordem de subida). Construir a imagem e abrir o ERP (tarefas 3.3 e 3.4 de `configuracao-docker`) **não** foi provado.
