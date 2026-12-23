# Split payment: simulação

Botão **Brasil → Simular split payment** na nota de venda salva. Mostra, por parcela, quanto iria para IBS, CBS e fornecedor. Não grava, não lança e não transmite.

## Regra usada

LC 214/2025, arts. 31 a 35, com a redação da LC 227/2026. **Conferida no texto literal** do Planalto em 2026-12-22: art. 32, § 3º (diferença positiva entre o débito e o já extinto), art. 33, § 1º (percentual preestabelecido) e art. 34, II (proporcional em todas as parcelas).

| Procedimento | O que é retido |
|---|---|
| Padrão (art. 32) | Débito de IBS/CBS do documento menos o já extinto |
| Simplificado (art. 33) | Percentual do pagamento, informado por quem simula |
| Parcelado (art. 34, II) | Proporcional em cada parcela |

## Verificação

Botão clicado no navegador em 2026-12-23, no site `v16`, com uma venda de R$ 1.000,00 à vista e outra em duas parcelas: nas
duas, IBS de R$ 0,82 e CBS de R$ 85,80, metade em cada parcela da segunda. Só o procedimento padrão foi conferido na tela.

## Limites

- Os percentuais do simplificado dependem de ato do Comitê Gestor e da RFB; nenhum está embutido.
- O cronograma de implantação também depende de ato conjunto, e as fontes secundárias divergem.
- O valor pago é o da nota: sem contas de IBS e CBS configuradas na empresa, o total não soma os tributos por fora, e a retenção sai de um total menor.
- Transação sem os valores de IBS e CBS identificados implica opção pelo simplificado (art. 33, § 2º-A); a simulação não escolhe por você.
- No simplificado, o adquirente do regime regular não toma crédito pelo valor retido (art. 33, § 7º, II).
- Devoluções ficam de fora.

## Adiantamento

O ERPNext já desconta o adiantamento das parcelas, mas o tributo é o da nota inteira. A simulação mostra o adiantamento
como o primeiro pagamento, com a parte proporcional de IBS e CBS.
