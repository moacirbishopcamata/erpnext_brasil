# fiscal/inutilizacao-de-numeracao Specification

## Purpose
Permite que o usuário inutilize, pela tela da série, uma faixa de números de NF-e ou NFC-e que não foi usada, sabendo sempre o que a SEFAZ respondeu ou que ela não respondeu.

## Requirements

### Requirement: A inutilização é pedida na tela da série
O sistema SHALL oferecer a inutilização na tela da série fiscal, somente a quem pode alterá-la e somente para os modelos que a admitem, pedindo a faixa e a justificativa e informando os limites antes do envio.

#### Scenario: Faixa válida
- **WHEN** o usuário informa uma faixa não usada e uma justificativa dentro do tamanho exigido, e confirma
- **THEN** o pedido é enviado e a tela mostra a situação, o protocolo e o registro criado

#### Scenario: Faixa com número já usado
- **WHEN** a faixa inclui número que já tem desfecho
- **THEN** o pedido é recusado antes do envio, com o motivo

#### Scenario: Usuário sem permissão
- **WHEN** um usuário que não pode alterar a série abre a tela
- **THEN** a ação não aparece, e a chamada direta é recusada

### Requirement: Todo desfecho fica registrado
O sistema SHALL gravar um registro da tentativa quando a SEFAZ aceita, quando recusa e quando não responde. O registro sem resposta MUST ficar como pendente e MUST NOT afirmar que a faixa foi inutilizada nem recusada.

#### Scenario: SEFAZ não responde
- **WHEN** o envio termina sem resposta conclusiva
- **THEN** fica gravado um registro pendente com a faixa e a justificativa, e a mensagem pede a conferência no portal da SEFAZ

#### Scenario: Falha antes do envio
- **WHEN** o pedido nem chega a ser enviado, por certificado ausente ou configuração inválida
- **THEN** o erro é mostrado e nenhum registro diz que houve transmissão

### Requirement: Faixa pendente só se repete igual
O sistema SHALL tratar o novo pedido da mesma faixa pendente como repetição da mesma tentativa, no mesmo registro, e SHALL recusar faixa diferente que inclua algum número pendente.

#### Scenario: Repetição da mesma faixa
- **WHEN** o usuário pede de novo a faixa que ficou sem resposta
- **THEN** o pedido é reenviado e o desfecho fica no registro já existente

#### Scenario: Faixa que cruza com a pendente
- **WHEN** o usuário pede outra faixa que inclui número de uma tentativa pendente
- **THEN** o pedido é recusado e a mensagem diz qual faixa repetir

#### Scenario: Relatório de lacunas
- **WHEN** existe tentativa pendente sobre uma faixa
- **THEN** o relatório de lacunas mostra os números como pendentes, e não como inutilizados
