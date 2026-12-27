# fiscal/trilha-de-registros Specification

## Purpose
Preserva os registros que provam o que o sistema enviou ao fisco e o que ainda falta tratar, para que nenhum usuário apague uma obrigação em aberto e todo evento possa ser reconstituído.

## Requirements

### Requirement: Pendência em aberto não pode ser apagada
O sistema SHALL recusar a exclusão de pendência de NFC-e que não esteja autorizada, ou cuja primeira nota ainda não esteja resolvida, para qualquer usuário, inclusive o administrador, e SHALL dizer o que falta fazer.

#### Scenario: Pendência rejeitada
- **WHEN** o administrador tenta apagar uma pendência rejeitada
- **THEN** a exclusão é recusada, com a informação de que o cupom entregue ainda não tem nota válida

#### Scenario: Pendência denegada
- **WHEN** qualquer usuário tenta apagar uma pendência denegada
- **THEN** a exclusão é recusada

#### Scenario: Pendência autorizada e sem nada em aberto
- **WHEN** um usuário com permissão apaga uma pendência já autorizada, cuja primeira nota não existiu ou está resolvida
- **THEN** a exclusão é aceita

#### Scenario: Pendência autorizada com a primeira nota por resolver
- **WHEN** qualquer usuário tenta apagar uma pendência autorizada cuja primeira nota ainda precisa ser consultada, cancelada, inutilizada ou conferida
- **THEN** a exclusão é recusada, com a situação da primeira nota na mensagem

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
