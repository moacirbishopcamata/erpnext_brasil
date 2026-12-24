## Purpose

Preserva os registros que provam o que o sistema enviou ao fisco e o que ainda falta tratar, para que nenhum usuário apague uma obrigação em aberto e todo evento possa ser reconstituído.

## ADDED Requirements

### Requirement: Pendência em aberto não pode ser apagada
O sistema SHALL recusar a exclusão de pendência de NFC-e que não esteja autorizada, para qualquer usuário, inclusive o administrador, e SHALL dizer o que falta fazer.

#### Scenario: Pendência rejeitada
- **WHEN** o administrador tenta apagar uma pendência rejeitada
- **THEN** a exclusão é recusada, com a informação de que o cupom entregue ainda não tem nota válida

#### Scenario: Pendência denegada
- **WHEN** qualquer usuário tenta apagar uma pendência denegada
- **THEN** a exclusão é recusada

#### Scenario: Pendência autorizada
- **WHEN** um usuário com permissão apaga uma pendência já autorizada
- **THEN** a exclusão é aceita

### Requirement: O evento guarda o que foi enviado
O sistema SHALL guardar, no registro de cada evento de NF-e, NFC-e, CT-e e MDF-e, o XML assinado que foi enviado, em todos os desfechos em que houve envio, inclusive na falta de resposta.

#### Scenario: Cancelamento aceito
- **WHEN** um cancelamento é homologado
- **THEN** o registro contém o XML assinado do evento e a resposta

#### Scenario: Evento sem resposta
- **WHEN** a SEFAZ não responde a um evento enviado
- **THEN** o registro pendente contém o XML assinado que foi enviado

#### Scenario: Segredo fora do registro
- **WHEN** o XML do evento é guardado
- **THEN** ele não contém a chave privada nem a senha do certificado
