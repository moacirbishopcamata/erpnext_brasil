# Split payment: simulação

Botão **Brasil → Simular split payment** na nota de venda salva. Mostra, por parcela, quanto iria para IBS, CBS e fornecedor. Não grava, não lança e não transmite.

## Regra usada

LC 214/2025, arts. 31 a 35, com a redação da LC 227/2026. **Confiança baixa**: os artigos foram lidos só em resumo, não no texto literal.

| Procedimento | O que é retido |
|---|---|
| Padrão (art. 32) | Débito de IBS/CBS do documento menos o já extinto |
| Simplificado (art. 33) | Percentual do pagamento, informado por quem simula |
| Parcelado (art. 34, II) | Proporcional em cada parcela |

## Limites

- Os percentuais do simplificado dependem de ato do Comitê Gestor e da RFB; nenhum está embutido.
- O cronograma de implantação também depende de ato conjunto, e as fontes secundárias divergem.
- O valor pago é o da nota: sem contas de IBS e CBS configuradas na empresa, o total não soma os tributos por fora, e a retenção sai de um total menor.
- Devoluções ficam de fora.

## Adiantamento

O ERPNext já desconta o adiantamento das parcelas, mas o tributo é o da nota inteira. A simulação mostra o adiantamento
como o primeiro pagamento, com a parte proporcional de IBS e CBS.
