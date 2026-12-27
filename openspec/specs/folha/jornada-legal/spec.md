# folha/jornada-legal Specification

## Purpose
Informa o limite legal de jornada semanal e de descanso vigente em cada data e avisa quando o contrato de um empregado o excede.

## Requirements

### Requirement: Limite legal por data
O sistema SHALL considerar, conforme a data: até 15/12/2026, 44 horas semanais e um descanso semanal; de 16/12/2026 a 15/12/2027, 42 horas e dois descansos; a partir de 16/12/2027, 40 horas e dois descansos.

#### Scenario: Véspera da primeira etapa
- **WHEN** a data avaliada é 15/12/2026
- **THEN** o limite é de 44 horas e um descanso

#### Scenario: Primeira etapa
- **WHEN** a data avaliada é 16/12/2026
- **THEN** o limite é de 42 horas e dois descansos

#### Scenario: Segunda etapa
- **WHEN** a data avaliada é 16/12/2027
- **THEN** o limite é de 40 horas e dois descansos

### Requirement: Aviso de jornada acima do limite
O sistema SHALL avisar, ao salvar o empregado de empresa brasileira, quando a jornada contratual informada exceder o limite de horas ou não garantir os descansos do limite vigente, e MUST NOT impedir o salvamento.

#### Scenario: Escala 6x1 de 44 horas
- **WHEN** um empregado com 44 horas e um descanso semanal é salvo em 2027
- **THEN** o registro é salvo e o aviso diz o limite vigente

#### Scenario: Jornada não informada ou excepcionada
- **WHEN** os campos de jornada estão vazios, ou o empregado está marcado como fora da regra
- **THEN** nenhum aviso de excesso é emitido
