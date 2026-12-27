# fiscal/split-payment-simulacao Specification

## Purpose
Permite praticar o split payment antes da obrigatoriedade, mostrando quanto de cada pagamento iria ao fisco e quanto ao fornecedor.

## Requirements

### Requirement: Simulação sem efeito
O sistema SHALL simular o split payment de uma nota de venda que o usuário pode ler, e MUST NOT gravar, lançar ou transmitir valor algum.

#### Scenario: Simular uma nota parcelada
- **WHEN** o usuário simula uma nota com várias parcelas no procedimento padrão
- **THEN** vê IBS, CBS e líquido do fornecedor por parcela, proporcionais, com totais que fecham no centavo

### Requirement: Procedimento padrão
O sistema SHALL reter o débito de IBS e CBS do documento menos o valor informado como já extinto, nunca negativo.

#### Scenario: Parte já extinta
- **WHEN** há 104,00 de CBS e 100,00 já extintos
- **THEN** a simulação retém 4,00

### Requirement: Procedimento simplificado
O sistema SHALL aplicar os percentuais informados pelo usuário sobre cada pagamento e MUST NOT supor percentual.

#### Scenario: Sem percentual
- **WHEN** o usuário escolhe o simplificado sem informar os percentuais
- **THEN** a simulação é recusada com mensagem que diz o que falta
