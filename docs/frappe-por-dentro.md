# O Frappe por dentro, e o que isso muda neste app

Estudo de 2026-12-23, feito no código instalado no bench: Frappe 16.68.0 (`667654cc63`), MariaDB 10.11.19 e RQ 2.6.1.
Os caminhos citados são relativos a `apps/frappe/frappe/`. O que está marcado com **provado** foi executado no site
`v16.localhost`; o resto foi lido no código.

## O que levar daqui

1. Uma requisição é uma transação. Um erro desfaz tudo, menos o que já teve `commit`.
2. Depois de esperar uma trava, só a leitura **com trava** mostra o dado novo.
3. `commit` dentro de `doc_events` não grava nada.
4. `except Exception` num laço de tarefa agendada engole o limite de tempo.
5. `get_all` e `get_doc` não conferem permissão.
6. Tarefa agendada nova só existe depois do `bench migrate`.

## A requisição

`app.py`, função `application`:

```
init_request --> validate_auth --> /api/... --> resposta
                                      |
                     sem erro: POST, PUT, DELETE --> commit
                               GET               --> rollback
                     com erro:                       rollback
```

- **Gravar num `GET` não persiste**, a menos que o código dê `commit`. Por isso as ações do app que gravam são
  `@frappe.whitelist(methods=["POST"])`.
- `frappe.throw` é um erro como outro qualquer: desfaz a transação. Para guardar a recusa da SEFAZ antes do erro, o app
  dá `commit` explícito (`registro_de_transmissao.recusar_nao_autorizado`).
- O `commit` executa a fila `before_commit`, grava e depois executa `after_commit`. Falha em `after_commit` só vai para o
  log: o dado já está gravado.
- `rollback(save_point=...)` desfaz só o banco. Arquivo escrito em disco continua lá.

## Transação e trava

O isolamento é `REPEATABLE READ` nos dois bancos. A primeira leitura comum tira um retrato do banco, e as seguintes
veem esse retrato até o fim da transação.

**Provado**, com outra conexão gravando 2 no meio:

| Leitura, na mesma transação | Valor |
|---|---|
| `select ... for update` | 2 (o atual) |
| `select` comum, logo depois | 1 (o do retrato) |

Consequência para a emissão: no segundo clique, `frappe.get_doc(..., for_update=True)` espera o primeiro terminar e lê a
chave nova. Já um `frappe.db.get_value("Transmissao Fiscal", ...)` feito em seguida pode não ver o registro que o primeiro
gravou. **A decisão tem de sair de um campo lido com trava.** `recusar_ja_autorizado` e `alocar_numero` já fazem assim;
código novo deve seguir os dois.

`get_doc(for_update=True)` trava também as linhas filhas. A espera máxima por uma trava é de 50 segundos nesse bench.

No PostgreSQL o isolamento é o mesmo, mas o comportamento da trava não foi testado aqui.

## O ciclo do documento

`model/document.py`, na ordem em que rodam:

| Ação | Antes de gravar | Depois de gravar |
|---|---|---|
| Criar | `before_insert`, `before_validate`, `validate`, `before_save` | `after_insert`, `on_update`, `on_change` |
| Salvar | `before_validate`, `validate`, `before_save` | `on_update`, `on_change` |
| Enviar | `before_validate`, `validate`, `before_submit` | `on_update`, `on_submit`, `on_change` |
| Cancelar | `before_cancel` | `on_cancel`, `on_change` |

Em cada evento, `run_method` chama primeiro o método da classe, depois os `doc_events` do DocType, depois os de `"*"`. Em
seguida vêm notificações, webhooks, server scripts e automações.

- **Os campos obrigatórios são conferidos depois de `validate`.** Dá para preenchê-los no gancho, como fazem as
  sugestões de CFOP e de tributação.
- **Os links são conferidos antes de `validate`.** Um link inválido posto pelo gancho não é apanhado nessa gravação.
- `flags.ignore_validate` pula `validate`, e com ele toda a apuração fiscal do app.
- `db_set` grava sem `validate`. Serve para carimbar a chave e o protocolo, não para mudar o que afeta imposto.
- **`commit` dentro de `doc_events` é ignorado**, com um aviso. **Provado**: o valor voltou no `rollback`. Transmissão, que
  precisa de `commit`, não pode morar num gancho; no app ela sai de botão ou da fila.

## Permissão

**Provado**, como `Guest`: `get_all` devolveu as 28 empresas e `get_doc` abriu uma delas; `get_list` foi recusado.

- `get_all` e `get_doc` são para código interno. Função exposta à tela precisa de `check_permission`, `has_permission` ou
  `only_for`. Um teste da suíte pura já vigia isso em `integracao/`.
- Os tipos anotados numa função `@frappe.whitelist()` são conferidos na requisição. Das 43 do app, duas têm parâmetro
  sem tipo: `corrigir_cte` e `simular_split`. Nelas o Frappe não confere o que chega.

## Cache

`get_cached_doc` lê do Redis, com validade de uma hora, e guarda também em memória durante a requisição. Salvar o
documento limpa a entrada.

**Provado**: duas chamadas na mesma requisição devolvem o **mesmo objeto**. Alterar um deles altera o que todo o resto da
requisição lê. Documento de cache é só para leitura; para mudar, use `get_doc`.

## Filas e agendador

| Fila | Limite |
|---|---|
| `short`, `default` | 300 s |
| `long` | 1500 s |

- Impasse e espera de trava esgotada fazem o job recomeçar, até cinco vezes. **Um job que transmite à SEFAZ tem de
  aguentar rodar de novo.**
- `enqueue_after_commit=True` evita que o worker comece antes de o dado existir. `deduplicate` exige `job_id` fixo. O app
  usa os dois ([`fila-e-jobs.md`](fila-e-jobs.md)).
- Tarefas `cron`, `hourly` e `daily` vão para a fila `default`. As de nome `*_long` e `*_maintenance` vão para a `long`.
- Uma tarefa que ainda está na fila não é enfileirada de novo.
- Tarefa do tipo `cron` não gera `Scheduled Job Log`, a menos que `create_log` esteja marcado.

### O limite de tempo pode ser engolido

O RQ interrompe o job levantando `JobTimeoutException`, que é uma `Exception` comum, e a levanta **uma vez só**.
**Provado**: com limite de 1 segundo, um laço com `except Exception` engoliu o erro e deu as três voltas, em 3,4 segundos.
O RQ mata o processo à força cerca de um minuto depois do limite.

`fila_nfce._rodada` tem esse laço, com até 30 notas por rodada e até 30 segundos por chamada à SEFAZ. Com a SEFAZ
respondendo devagar:

- a nota em andamento é desfeita e volta na rodada seguinte; se já estiver autorizada, a duplicidade (204) leva à
  consulta, e a nota **não** sai em dobro;
- se o processo for morto, a rodada acaba antes dos avisos de prazo vencido, que atrasam.

Está em `docs/gaps.md`, seção 5.6.

## Migração

`migrate.py` segue esta ordem: `before_migrate`, patches `pre_model_sync`, DocTypes, patches `post_model_sync`, tarefas
agendadas, fixtures, customizações e `after_migrate`.

- Os Custom Fields do app são criados em `after_migrate`, o último passo. **Um patch não pode contar com um campo novo da
  mesma versão**: ele ainda não existe.
- Mudar `scheduler_events` no `hooks.py` não basta. **Visto neste bench**: `processar_pendencias` está no `hooks.py`, mas o
  site só tem as três tarefas antigas, porque não houve `migrate` depois. Em produção, isso deixaria as notas em
  contingência sem transmissão automática.

## Dependências

O Frappe declara 93 pacotes Python; com ERPNext e HRMS, o ambiente tem 205. Todos os instalados estão dentro das faixas
declaradas.

| Pacote | Versão | Papel | Observação |
|---|---|---|---|
| Werkzeug | 3.1.9 | HTTP | versão fixa |
| gunicorn | 23.0.0 | servidor | cópia mantida pelo Frappe |
| PyPika | commit fixo | monta SQL | cópia mantida pelo Frappe |
| mysqlclient, PyMySQL | 2.2.7, 1.1.2 | MariaDB | o Frappe usa partes internas do PyMySQL |
| RQ | 2.6.1 | filas | o Frappe usa partes internas; não atualizar à parte |
| redis | 7.1.1 | cache e filas | |
| WeasyPrint, pdfkit | 70.0, 1.0.0 | PDF | pdfkit tem CVE sem correção |
| cryptography | 50.0.1 | certificado A1 | usado pelo app |
| requests | 2.33.1 | SEFAZ, eSocial | usado pelo app |
| PyQRCode | faixa `~=1.2.1` | cupom da NFC-e | usado pelo app |
| **lxml** | 6.1.3 | todo o XML do app | **o Frappe não declara** |

**O `lxml` chega por acaso.** Ele vem de `premailer` e de `python-docx`, dependências do Frappe, e o `pyproject.toml` do app
tem `dependencies = []`. Se o Frappe trocar essas duas, o app perde a leitura de XML e a assinatura sem que nada avise na
instalação. Está em `docs/gaps.md`, seção 5.6.

No navegador, o Desk usa jQuery 3.7.1, Bootstrap 4.6.2 e Vue 3, empacotados com esbuild.

O Frappe lista 34 funções a remover (`deprecation_dumpster.py`), várias já na versão 17. **O app não chama nenhuma pelo
nome completo.** A busca não cobre métodos chamados por uma variável.

## O que este estudo não cobriu

Impressão e Web Forms, `website/`, `flow/`, `studio/`, o motor de automações, o tempo real e a execução do app em
PostgreSQL. Segurança e versões ficam em [`auditoria-da-pilha.md`](auditoria-da-pilha.md), e consultas em
[`consultas-ao-banco.md`](consultas-ao-banco.md).
