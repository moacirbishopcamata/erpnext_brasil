# Análise de acessos com o Google Analytics 4

O app envia ao GA4 quais telas do Desk são usadas. Vem **desligado**: sem as duas chaves abaixo, nada sai do servidor.

## Ligar

1. No Google Analytics, crie um fluxo de dados da Web e copie o **ID de métricas** (`G-…`).
2. No mesmo fluxo, em *Chaves secretas da API do Measurement Protocol*, crie uma chave.
3. No servidor:

```sh
bench --site <site> set-config br_ga4_measurement_id G-XXXXXXXXXX
bench --site <site> set-config br_ga4_api_secret <chave>
```

A primeira rodada só marca o ponto de partida: o passado não é enviado. Os acessos aparecem de 4 a 5 horas depois.
Para desligar, remova as chaves do `site_config.json`.

## O que vai e o que não vai

| Vai | Não vai |
|---|---|
| Tipo de tela (`List/Sales Invoice`, `query-report/Notas por Situacao`) | Nome do registro, cliente, número de nota, filtros |
| Hora do acesso | Endereço do site e IP do usuário |
| Número anônimo e estável por usuário | Nome e e-mail |

O uso para publicidade vai negado. O número anônimo ainda é dado de uso de funcionário: pela LGPD, avise a equipe e
registre a finalidade antes de ligar.

## Por que pelo servidor

- Um script do Google no Desk poderia ler nota, cliente e certificado na sessão de quem está logado.
- O endereço das telas traz nome de cliente e número de nota, e o script o envia sozinho.
- O campo *Google Analytics ID* do Frappe usa o `analytics.js`, do Universal Analytics, que o Google desligou. Não serve
  para GA4.

## Limites

- O Frappe não grava a abertura de formulário no `Route History`: medem-se listas, relatórios e áreas de trabalho.
- Sem sessão, tempo de permanência nem origem do acesso: o Google pede para não inventar a sessão no servidor. Use
  *Visualizações* e *Total de usuários*.
- Até 2.500 acessos por hora; o excedente é descartado.
- Falha de rede perde aquela rodada, para não contar em dobro, e fica no *Error Log*.
- O Google responde "recebido" mesmo a uma chave errada. Confira os primeiros dados no painel.
- **Não testado com uma conta real**: os testes usam um servidor simulado.

## Portal e site público

Para páginas públicas, cole a tag do GA4 em *Website Settings > `<head>` HTML*. Ela grava cookies: exige aviso e
consentimento do visitante.

Fonte: [Measurement Protocol, referência](https://developers.google.com/analytics/devguides/collection/protocol/ga4/reference)
e [envio de eventos](https://developers.google.com/analytics/devguides/collection/protocol/ga4/sending-events), lidas em
2026-12-22.
