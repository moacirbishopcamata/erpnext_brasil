# financeiro/cobranca-pix Specification

## Purpose
Entrega ao usuário, na fatura em aberto, o código Pix "Copia e Cola" da empresa com o valor devido, sem que ele monte o código em outro sistema.

## Requirements

### Requirement: A fatura em aberto oferece o código Pix
O sistema SHALL oferecer, na fatura de venda enviada e com saldo a receber em reais, a geração do código Pix com a chave da empresa e o saldo em aberto. A ação MUST NOT aparecer em rascunho, fatura cancelada, quitada, devolução ou fatura em outra moeda.

#### Scenario: Fatura com saldo
- **WHEN** o usuário pede o Pix de uma fatura enviada com saldo de R$ 150,00
- **THEN** a tela mostra o código pronto para copiar, com esse valor

#### Scenario: Pagamento parcial
- **WHEN** parte da fatura já foi paga
- **THEN** o código usa o saldo, e não o total

#### Scenario: Fatura quitada
- **WHEN** a fatura não tem saldo
- **THEN** a ação não aparece, e a chamada direta é recusada

### Requirement: Os dados do recebedor vêm do cadastro
O sistema SHALL usar a chave e o nome do cadastro da empresa e SHALL sugerir a cidade do endereço dela, identificada como sugestão. Sem chave ou sem cidade, o sistema MUST NOT gerar código e SHALL dizer o que falta.

#### Scenario: Empresa sem chave Pix
- **WHEN** a empresa não tem chave Pix cadastrada
- **THEN** nenhum código é gerado, e a mensagem indica o campo a preencher

#### Scenario: Empresa sem endereço
- **WHEN** a empresa não tem endereço com cidade
- **THEN** o usuário informa a cidade antes de gerar

### Requirement: Gerar o código não registra pagamento
O sistema MUST NOT marcar a fatura como paga nem criar lançamento ao gerar o código, e SHALL dizer na tela que o recebimento precisa ser conferido e lançado.

#### Scenario: Código gerado
- **WHEN** o código é mostrado
- **THEN** o saldo da fatura continua o mesmo e a tela informa que o recebimento não é confirmado pelo sistema

### Requirement: A geração respeita a permissão
O sistema SHALL exigir permissão de leitura da fatura e da empresa para gerar o código.

#### Scenario: Usuário sem acesso
- **WHEN** um usuário sem permissão sobre a fatura chama a geração
- **THEN** o pedido é recusado com erro de permissão
