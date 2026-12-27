# fiscal/virada-tributaria-2027 Specification

## Purpose
Define quais tributos sobre o consumo o sistema apura conforme o ano de competência do documento a partir de 2027. O regime de 2027 começa em 01/03/2027: o acordo homologado no STF em 21/12/2026 (ADIs 8.053 e 8.071) manteve em janeiro e fevereiro as regras de 2026.

## Requirements

### Requirement: PIS e COFINS extintos a partir de 2027
O sistema SHALL NOT apurar, destacar no documento fiscal nem lançar valor de PIS ou COFINS em documento com data de 01/03/2027 em diante, independentemente do regime cadastrado.

#### Scenario: Venda a partir de março de 2027
- **WHEN** um documento com data de 01/03/2027 em diante é apurado com regime de PIS/COFINS cumulativo ou não cumulativo
- **THEN** os valores de PIS e COFINS são zero no documento, no XML e nos lançamentos

#### Scenario: Venda de janeiro ou fevereiro de 2027
- **WHEN** um documento com data entre 01/01/2027 e 28/02/2027 é apurado
- **THEN** PIS e COFINS são calculados pelas regras de 2026, e o XML leva os dois grupos em cada item de mercadoria

#### Scenario: Competência de 2026 reprocessada em 2027
- **WHEN** um documento com competência em 2026 é apurado em qualquer data
- **THEN** PIS e COFINS são calculados como em 2026

### Requirement: Alíquota-padrão de CBS e IBS de 2027
Para empresa do regime normal e item de tributação integral, o sistema SHALL apurar 2027 com as alíquotas-padrão fixadas em norma quando nenhuma for informada, e SHALL tratar os valores como devidos.

#### Scenario: Tributação integral sem alíquota informada
- **WHEN** um item de tributação integral, de empresa do regime normal, é apurado em 2027 sem alíquotas
- **THEN** CBS e IBS são calculados pelas alíquotas-padrão de 2027 e marcados como devidos

#### Scenario: Alíquota informada
- **WHEN** o item traz alíquotas de CBS e IBS informadas
- **THEN** o sistema usa as informadas

#### Scenario: Tratamento que o sistema não conhece
- **WHEN** o item de 2027 tem outra classificação tributária, ou a empresa não é do regime normal, e não há alíquota informada
- **THEN** a apuração é recusada com mensagem que diz o que informar

#### Scenario: Zero previsto na tabela oficial
- **WHEN** a venda de 01/03/2027 em diante não traz alíquota e a tabela de classificação importada diz que o código não tem tributação ou tem redução de 100%
- **THEN** o documento é aceito com CBS e IBS zerados

#### Scenario: Tabela oficial não importada
- **WHEN** a venda de 01/03/2027 em diante não traz alíquota, o código não é o da tributação integral e a tabela não foi importada
- **THEN** o documento é recusado com mensagem que pede a importação ou as alíquotas

#### Scenario: Ano sem alíquota embutida
- **WHEN** um documento com competência de 2028 em diante não traz alíquotas
- **THEN** a apuração é recusada com mensagem que diz o ano

### Requirement: Aviso de IPI a partir de 2027
O sistema SHALL avisar quando um item com competência de 2027 em diante tiver alíquota de IPI maior que zero, e MUST NOT alterar o valor informado.

#### Scenario: Item com IPI em 2027
- **WHEN** um item com alíquota de IPI é apurado em 2027
- **THEN** o usuário recebe o aviso de conferir a exceção e o IPI é calculado pela alíquota informada
