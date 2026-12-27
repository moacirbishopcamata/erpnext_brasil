## ADDED Requirements

### Requirement: Margem do ICMS-ST por produto e estado

O sistema SHALL guardar a margem de valor agregado por empresa, estado, CEST e, opcionalmente, início do NCM, com vigência e
fundamento legal, e SHALL escolher a de NCM mais específico e vigência mais recente na data da operação.

#### Scenario: Margem específica encerrada

- **WHEN** a margem mais específica do produto já terminou e há outra mais geral em vigor
- **THEN** nenhuma margem é aplicada, porque o produto saiu do regime

#### Scenario: Cadastro impossível

- **WHEN** o CEST não tem 7 dígitos, a margem é negativa ou a vigência termina antes de começar
- **THEN** o cadastro é recusado com o motivo

### Requirement: Margem ajustada na operação interestadual

O sistema SHALL ajustar a margem pela diferença entre as alíquotas interestadual e interna quando o cadastro o pedir, e SHALL
usar a margem original na operação interna, na venda por optante do Simples Nacional e quando a alíquota interna não superar a
interestadual.

#### Scenario: Exemplo publicado pela SEFAZ-PE

- **WHEN** a margem original é 40%, a alíquota interestadual é 7% e a interna é 17%
- **THEN** a margem ajustada é 56,8675%

#### Scenario: Remetente do Simples Nacional

- **WHEN** o remetente é optante do Simples Nacional
- **THEN** vale a margem original, sem ajuste
