## 1. Fonte primária antes do código

- [x] 1.1 Registrar em `docs/nfce-contingencia.md` o tipo de emissão, o prazo de transmissão e
      o leiaute do QR Code em contingência, cada um com a fonte nomeada — **feito em
      2026-09-09**: `tpEmis = 9`, prazo de 24 h, chave e código numérico mantidos, sem série
      distinta, "NFC-e EMITIDA EM CONTINGÊNCIA" no DANFE, e o leiaute v3 literal da NT
      2025.001 v1.03
- [x] 1.1a (concluída em 2026-12-27 com o manual 6.0; antes: em 2026-12-22 o Ajuste SINIEF 19/16 confirmou prazo e série, o XSD `PL_010i`, `tpEmis = 9`, e o manual do DANFE NFC-e 4.2, a expressão; falta a versão 6.0 do manual) Reconferir os cinco parâmetros de contingência contra o MOC federal ou a SEFAZ-RO —
      hoje vêm da SEFAZ-PE (estadual oficial), porque o portal nacional responde com
      redirecionamento em loop; verificar antes de a contingência ir a produção
- [ ] 1.1b **Sem resposta pública, não bloqueia:** o app usa a v2, válida para CNPJ; a pergunta está em `docs/roteiro-de-homologacao.md`. Confirmar se a SEFAZ-RO já aceita o QR Code versão 3 — verificar na SEFAZ-RO, porque
      mandar v3 para UF não migrada é rejeição 407, e a v2 implementada continua correta para
      Pessoa Jurídica enquanto não migrar
- [x] 1.2 Conferir no site v16 o nome real da tabela-filha de itens do `POS Invoice` e os campos
      que o POS já preenche — **feito em 2026-09-09** no `bench console`: `items` →
      `POS Invoice Item`; nenhum campo `br_*` no cabeçalho nem no item; o POS consolida em
      `Sales Invoice` via `consolidated_invoice` (Link somente-leitura) e `POS Invoice Merge Log`
- [x] 1.2a (feito em 2026-12-22: `emissao_nfe._recusar_consolidada`, `tests_bench/test_emissao_nfe.py`) Recusar emissão sobre `Sales Invoice` com `is_consolidated = 1` — verificar com teste
      de bench que a recusa nomeia o motivo e que uma fatura de venda comum continua emitindo
- [x] 1.3 (feito em 2026-12-23: a emissão não lê `POS Profile` nem o fechamento; `POS Invoice` recebe campos e hook nossos, e `test_nenhum_lido_tem_campo_ou_hook_nosso` impede declará-lo como leitura) Levantar quais DocTypes do POS a emissão vai ler (`POS Invoice`, `POS Profile`,
      fechamento de caixa) — verificar que cada um entrou em `setup/leituras_do_erpnext.py` com
      os campos exatos

## 2. Decisão de contingência, pura

- [x] 2.1 Criar `fiscal/contingencia_nfce.py` com o tipo de resultado da transmissão
      (`AUTORIZADA` / `REJEITADA` / `SEM_RESPOSTA` / `BLOQUEADO`) e a função que devolve a ação
      — **feito**, `test_arquitetura.py` verde: nenhum import de `frappe`
- [x] 2.2 Escrever `tests/test_contingencia_nfce.py` cobrindo os três casos que se parecem —
      **feito**, 10 testes; provado por mutação: fazer a rejeição cair em contingência quebra
      dois testes, um deles nomeando `REJEITADA`
- [x] 2.3 Acrescentar os códigos de erro novos em `fiscal/codigos_de_erro.py` — **feito**:
      `DOCUMENTO_CONSOLIDADO_NAO_EMITE = 1204` e
      `DOCUMENTO_CONTINGENCIA_INDISPONIVEL_PARA_PESSOA_FISICA = 1205`

## 3. Campos e ligação do POS

- [x] 3.1 (já estava no código em 2026-12-22) Incluir `POS Invoice` na lista de entrada do laço de `setup/campos_documento.py` —
      verificar que os campos aparecem no formulário após `bench migrate` e que a geração
      continua num laço só, sem bloco duplicado
- [x] 3.2 (já estava no código em 2026-12-22) Ligar `POS Invoice` no `hooks.py` às validações fiscais **e** migrar a entrada
      `POS Invoice: indNFCe` de `INDICADOR_QUANDO_LIGARMOS` para `INDICADOR_POR_DOCUMENTO`, no
      mesmo commit — verificar que `tests/test_indicador_por_documento.py` passa nos dois eixos
- [x] 3.3 (feito em 2026-12-22: `tests_bench/test_pos_invoice.py`) Teste de bench que salva um `POS Invoice` real, relê do banco e confere que os campos
      fiscais persistiram — verificar declarando `MODULOS_COBERTOS` e que a cobertura de bench
      sobe (`scripts/cobertura_de_bench.py`)

- [x] 3.4 (`POS Invoice` completado em 2026-12-23: `tests_bench/test_pos_invoice.py`) **Decidido em 2026-12-22: começar pelo `Sales Invoice` do caixa.** No ERPNext 16 o padrão de fábrica do caixa
      (`POS Settings.invoice_type`) é gerar `Sales Invoice` com `is_pos = 1`, não `POS Invoice`. Além disso faltam no
      `POS Invoice` os campos `br_cst_icms` (item), `br_indicador_ie` e `br_natureza_operacao`, sem os quais não há
      NFC-e; o `Sales Invoice` já os tem. Recomendação: emitir primeiro a partir do `Sales Invoice` do caixa, e
      depois completar o `POS Invoice`, que só serve a quem mudou a configuração

## 4. Emissão normal, sem contingência

- [ ] 4.1 **Etapa de implantação, não executada:** `docs/roteiro-de-homologacao.md`. (código e teste em site real feitos em 2026-12-22 a partir do `Sales Invoice`; **falta homologação**, que exige certificado) Emitir NFC-e a partir do `POS Invoice` reusando `integracao/emissao_nfe.py` e o
      `TransporteSefaz` com `guarda`/`registrador` injetados — verificar em homologação que o
      documento é autorizado e que a chave gravada bate com a da camada pura
- [x] 4.2 (feito em 2026-12-22: `tests_bench/test_emissao_nfce.py`; protocolo e situação ficam em `Transmissao Fiscal`) Gravar no documento protocolo, chave e situação; apresentar código e motivo em pt-BR
      quando a SEFAZ rejeitar — verificar com teste de bench que relê do banco por caminho
      independente
- [x] 4.3 (feito em 2026-12-23: `test_cnpj_bloqueado_pela_sefaz_nao_gera_requisicao` vigia a rede e conta zero requisições) Confirmar que o bloqueio por consumo indevido recusa a transmissão do POS **antes** de
      chamar a SEFAZ — verificar com teste que conta as chamadas ao transporte (zero)
- [x] 4.3a (feito em 2026-12-22) Chamar `garantir_relogio_confiavel()` (mudança `fonte-de-tempo-ntp-br`) como **primeira
      instrução** da emissão da NFC-e, antes de alocar número — verificar incluindo a função de emissão
      em `tests/test_guarda_de_relogio.py::EMISSOES`, que trava a posição da chamada
- [x] 4.4 (feito: `emissao_nfce` e `nfce_documento` separados) Fatorar em módulos se `integracao/` passar de 320 linhas — verificar com a conferência
      de tamanho já existente

- [x] 4.5 (feito em 2026-12-22 com padrão no `Item`; ver `docs/tributacao-do-item.md`) CST do ICMS no caixa: a tela do ponto de venda não o pede e o item não tem padrão, então a NFC-e só emite
      depois de preenchê-lo na fatura. Definir de onde ele vem antes de usar no balcão

## 5. Fila de pendências

> **Mudança de desenho (2026-12-22):** o Ajuste SINIEF 19/16 veda reusar em contingência o número já transmitido como
> "Normal". Ao cair em contingência depois de uma tentativa sem resposta, aloque número novo e deixe a primeira nota
> para consulta e eventual cancelamento.

- [x] 5.1 Criar o DocType `Pendencia Nfce` em `registros_fiscais/doctype/` com chave, momento de
      entrada, motivo, situação e tentativas — **estrutura feita**: `test_doctypes_estrutura`
      verde (classe `PendenciaNfce`, três arquivos, `field_order`, `options`), e
      `test_pendencia_nfce` trava as opções do Select contra o enum do domínio
- [x] 5.1a (feito em 2026-12-22: `tests_bench/test_contingencia_nfce.py` relê do banco depois de `rollback`) Confirmar no bench que o registro sobrevive a reinício, relendo pelo `bench console`
      — **bloqueado**: atualizar o clone do app dentro do bench exige `git` no WSL, recusado
      nesta sessão
- [x] 5.2 (feito em 2026-12-22 **com desvio**: se a pendência não gravar, a venda continua gravada mas a nota não sai, porque um cupom sem registro nunca seria transmitido) Registrar a pendência ao emitir em contingência, num caminho que **não** derruba a
      venda se a gravação falhar (try/except + `frappe.log_error`, como em
      `integracao/consumo_indevido.py`) — verificar com teste que força a falha de gravação e
      confere que a venda conclui e o erro é registrado
- [x] 5.3 (feito em 2026-12-22: `fila_nfce.resumo_de_pendencias`, no alto da lista) Consulta que devolve quantos documentos estão pendentes e há quanto tempo — verificar
      com teste de bench sobre registros criados no próprio teste

## 6. Autorização posterior

- [x] 6.1 (feito em 2026-12-22: `integracao/fila_nfce.py`) Processar a fila por `scheduler_events`, consultando a chave antes de reemitir —
      verificar com teste que roda o processamento duas vezes sobre a mesma pendência e confere
      que só há uma emissão
- [x] 6.2 (feito em 2026-12-22) Tratar os três desfechos distintamente: autorizada fecha a pendência, rejeitada marca
      tratamento humano, denegada idem — verificar um teste por desfecho
- [x] 6.3 (feito em 2026-12-22) Alerta quando a pendência ultrapassa o prazo do MOC (tarefa 1.1) — verificar com
      relógio injetado, sem `sleep`
- [x] 6.4 (feito em 2026-12-22: `br_contingencia_nfce` na empresa, desligado; sem ele não nasce pendência e a fila fica vazia) Deixar o agendador desligado por configuração até a conferência em bench — verificar
      que a instalação limpa não processa fila nenhuma sem o operador ligar
- [x] 6.5 (acrescentada e feita em 2026-12-22: `integracao/primeira_nota_nfce.py`) Consultar a primeira nota sem resposta e
      cancelá-la por substituição ou inutilizar o número
- [x] 6.6 (feito em 2026-12-23: `integracao/regeracao_nfce.py`) Regerar com o mesmo número e a mesma chave a nota rejeitada depois da contingência

## 7. Cupom

- [x] 7.1 (feito em 2026-12-22: `Print Format` "Cupom NFC-e", que o caixa usa pelo `POS Profile`; a tela do caixa em si não foi aberta) Decidir entre *Print Format* do Frappe e o caminho de impressão do próprio POS
      (pergunta aberta do `design.md`) e registrar a escolha na docstring — verificar que o
      cupom sai pela tela do caixa
- [ ] 7.2 **Etapa de implantação, não executada:** `docs/roteiro-de-homologacao.md`. (cupom feito em 2026-12-22 e QR Code lido de volta da imagem; falta conferi-lo no portal de homologação, que exige certificado e CSC) Cupom de venda autorizada com chave em texto, QR Code e endereço de consulta da SEFAZ
      da UF do emitente — verificar conferindo o QR Code gerado contra o portal de homologação
- [x] 7.3 (feito em 2026-12-22, com a expressão do manual do ENCAT, versão 4.2) Cupom de venda em contingência com a expressão "NFC-e EMITIDA EM CONTINGÊNCIA" e o
      QR Code versão 2 (`montar_qrcode_offline`) — verificar que a expressão sai impressa e que
      a chave do cupom é a mesma que a fila vai retransmitir
- [x] 7.4 (feito em 2026-12-22: erro 1205) Recusar explicitamente a contingência quando o emitente for Pessoa Física (CPF) —
      verificar com teste: a v2 é rejeição 444 nesse caso, e a v3 depende do algoritmo de
      assinatura ainda não confirmado; silêncio aqui produziria cupom irrecuperável

## 8. Fechamento

- [x] 8.1 (feito em 2026-12-23; o gap 5.5 passou a ser só a homologação) Documentar a frente em `docs/nfce-pos.md` e marcar o gap como pago em `docs/gaps.md` —
      verificar que o gap deixa de constar como aberto
- [x] 8.2 (feito em 2026-12-23, versão 0.233.0: suíte pura, `ruff` e os sete módulos de bench tocados) Rodar a suíte pura, a de bench e o `ruff`, e conferir o bump de versão em
      `erpnext_brasil/__init__.py` no mesmo commit — verificar que tudo está verde antes do
      commit local
