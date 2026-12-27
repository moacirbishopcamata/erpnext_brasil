# fiscal/informacoes-complementares Specification

## Purpose
Leva para a NF-e e a NFC-e o texto de informações complementares escrito na venda, como referência a contrato ou observação ao comprador, conferindo-o antes de gastar uma transmissão.

## Requirements

### Requirement: O texto complementar da venda sai na nota
O sistema SHALL oferecer na venda um campo de informações complementares e SHALL incluir o seu conteúdo na NF-e ou na NFC-e emitida a partir dela. Com o campo vazio ou só com espaços, a nota MUST sair sem o grupo.

#### Scenario: Texto preenchido
- **WHEN** a venda tem informações complementares e a nota é emitida
- **THEN** o XML enviado contém o texto no campo do contribuinte

#### Scenario: Campo vazio
- **WHEN** a venda não tem informações complementares
- **THEN** o XML não contém o grupo

### Requirement: O limite do leiaute é conferido antes da emissão
O sistema SHALL mostrar o limite de tamanho do leiaute no campo e SHALL recusar, antes de reservar número e transmitir, o texto que o ultrapasse ou que tenha conteúdo que o leiaute não aceita.

#### Scenario: Texto longo demais
- **WHEN** o texto passa do limite do leiaute
- **THEN** a emissão é recusada com o limite e o tamanho atual, e nenhum número é consumido

### Requirement: O texto não é copiado para outra venda
O sistema SHALL manter o texto na própria venda, e uma venda duplicada MUST começar com o campo vazio.

#### Scenario: Fatura duplicada
- **WHEN** o usuário duplica uma fatura com informações complementares
- **THEN** a cópia vem com o campo vazio
