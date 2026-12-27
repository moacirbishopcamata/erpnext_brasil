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

### Requirement: Cálculo do ICMS-ST na venda

O sistema SHALL calcular o ICMS-ST e o FCP retidos nas linhas com CST 10 ou 70, ou CSOSN 201 ou 202, SHALL somá-los ao total
cobrado e SHALL guardar na linha o cadastro e os números usados.

#### Scenario: Venda interestadual com margem ajustada

- **WHEN** a venda é de R$ 1.000,00, a margem é 40%, a alíquota interestadual é 12%, a interna é 18% e o FCP, somado no ajuste, é 2%
- **THEN** a base é R$ 1.540,00, o ICMS-ST é R$ 157,20, o FCP retido é R$ 30,80 e o total cobrado é R$ 1.188,00

#### Scenario: Falta um dado do cálculo

- **WHEN** falta a margem, a alíquota interna, a origem da mercadoria ou a conta do tributo
- **THEN** o rascunho avisa o que falta e o envio é recusado

#### Scenario: Nota que ainda não leva o imposto

- **WHEN** a emissão da NF-e ainda não monta os grupos com ICMS-ST
- **THEN** o envio da venda com ICMS-ST é recusado
