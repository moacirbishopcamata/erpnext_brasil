# Repetir sem duplicar: emissões, eventos e inutilização

O que acontece quando a SEFAZ não responde, o servidor cai durante o envio ou alguém clica duas vezes. Escrito em
2026-12-23.

## A regra

1. A tentativa é gravada e confirmada no banco (`commit`) **antes** de a requisição sair. Nas emissões, com a nota assinada.
2. O documento fica travado durante o envio. O segundo clique espera e encontra o desfecho do primeiro.
3. Ao repetir, o app **consulta a chave** antes de enviar qualquer coisa.
4. Se não dá para saber o que houve, nada é enviado, e a tentativa continua Pendente.

Pendente não afirma que houve envio: afirma que não se sabe. Quando há certeza de que nada saiu (falta de endereço,
justificativa inválida, bloqueio por consumo indevido), a tentativa é apagada.

## O que cada repetição faz

| Operação | Consta na SEFAZ | Não consta | A consulta não esclarece |
|---|---|---|---|
| NF-e, NFC-e, CT-e, MDF-e | Adota a chave e o protocolo | Reenvia **a mesma** nota | Recusa; na NFC-e com contingência, emite em contingência |
| Cancelamento, encerramento | Adota o evento e o protocolo | Envia de novo | Recusa |
| Carta de correção | Adota; a nova sai com a sequência seguinte | Envia de novo | Recusa |
| Inutilização | Não há consulta | Reenvia a mesma faixa, no mesmo registro | Continua Pendente |

- A nota reenviada tem de ser a mesma: a chave leva um código sorteado, e montar de novo produz outra.
- Reenviada e recusada, a nota antiga fica Rejeitada, e a emissão segue com uma nota nova e o mesmo número.
- Autorizada e já cancelada por fora: os dois fatos são registrados, e nada é emitido.
- A mesma venda com NFC-e pendente não emite NF-e, nem o contrário. Desde a 0.253.2, o mesmo vale entre a NFS-e e as duas:
  a nota sem resposta ainda não gravou a chave na fatura, e antes disso só a chave impedia a segunda.
- Uma carta com o mesmo texto da última aceita é recusada.
- A inutilização solta a trava da série durante o envio, para não parar os caixas; a tentativa gravada protege a faixa.

## O documento corrigido

Escrito em 2026-12-26 (versão 0.253.1). Cancelar a fatura no ERPNext não cancela a nota, e o "Corrigir" cria outro documento
para a mesma operação. O Frappe copia para ele até os campos `no_copy`. Antes desta versão, a corrigida herdava a chave e era
recusada como já emitida; se a nota da original estivesse sem resposta, saía uma segunda nota, sem aviso.

| A nota da original | A corrigida |
|---|---|
| Autorizada | recusa: cancele antes a nota, na original |
| Sem resposta da SEFAZ | recusa: retome antes a emissão, na original |
| NFC-e em contingência por resolver, ou com a primeira nota por conferir | recusa: resolva antes a `Pendencia Nfce` |
| Cancelada, recusada ou denegada | emite, com número novo |
| MDF-e encerrado | emite: a viagem anterior terminou |

- Vale para `Sales Invoice`, `POS Invoice`, `Delivery Note`, devolução em `Purchase Invoice` e `Shipment`, e para a cadeia
  inteira de correções. NF-e, NFC-e e NFS-e impedem umas às outras; o CT-e só olha o CT-e.
- A compra corrigida **guarda** a chave e o número do fornecedor. O mesmo vale para a chave de nota emitida fora do app.
- O número da nota recusada não é reaproveitado, porque pode já ter sido inutilizado. É uma escolha deste app: ele fica no
  relatório `Lacunas de Numeracao`, para inutilizar.
- O documento cancelado não emite nota nova. Na tela dele aparecem só o cancelamento da nota que vale e a retomada da que
  ficou sem resposta.
- Se o prazo de cancelamento já passou, a nota da original é a que vale, e a corrigida não emite.

## Onde está

| Módulo | Papel |
|---|---|
| `integracao/tentativa_fiscal.py` | Travar, gravar antes, concluir depois |
| `integracao/emissao_unica.py` | Emissão e retomada dos quatro documentos |
| `integracao/documento_corrigido.py` | A nota que impede outra: na própria fatura e na que ela corrige |
| `integracao/evento_unico.py` | Cancelamento, carta de correção e encerramento |
| `integracao/inutilizacao_fiscal.py` | Faixa de numeração |
| `fiscal/retomada.py` | O que a consulta quer dizer, sem rede nem Frappe |
| `fiscal/documento/situacao_na_sefaz.py` | Pedido e leitura da consulta pela chave |

## Ao atualizar um site

É preciso `bench migrate`: a `Transmissao Fiscal` ganhou o campo oculto `arvore_enviada`, que guarda a nota até haver
desfecho. As tentativas Pendentes antigas não o têm: se a chave não consta, são encerradas, e a emissão segue.

## Como foi provado

Testes de bench no site MariaDB, com transporte falso, em `test_emissao_unica.py`, `test_eventos_*.py`,
`test_inutilizacao_fiscal.py` e `test_contingencia_nfce.py`. Os de repetição falham com o código anterior. **Não
provado:** nada foi enviado a uma SEFAZ de verdade. No PostgreSQL (`v16pg`), passam com os patches de
[`contrib/erpnext`](../contrib/erpnext/README.md).

## O que falta

- **Fonte dos códigos.** 562, 563, 609, 613 e 132 vêm de fonte secundária; conferir no manual de cada documento.
- **Eventos na consulta.** `procEvento…` é opcional no leiaute. Se a SEFAZ não o devolver, o evento aceito parece não
  constar: o reenvio recebe 573, e o app recusa sem inventar protocolo.
- **563 sem protocolo.** A inutilização repetida que já constava segue Pendente: falta o protocolo, a obter no portal.
- **eSocial.** O segundo clique é barrado, e o protocolo é gravado assim que chega. Se a resposta se perder **antes** do
  protocolo, não fica registro da tentativa, e reenviar o lote pode receber recusa por evento duplicado.
