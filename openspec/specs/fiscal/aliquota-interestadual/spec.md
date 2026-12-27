# fiscal/aliquota-interestadual Specification

## Purpose
Preenche, na venda para outro estado, a alíquota de ICMS que o Senado Federal fixa para o par de UF, para que o usuário não a digite linha a linha nem erre entre 4%, 7% e 12%.

## Requirements

### Requirement: A alíquota interestadual é sugerida na lacuna
Na venda de empresa do regime normal para outro estado, o sistema SHALL preencher a alíquota de ICMS das linhas cuja situação tributária exige alíquota e que estejam sem ela, conforme a UF de origem e a de destino. O sistema MUST NOT alterar alíquota maior que zero já informada. Zero SHALL ser tratado como vazio, porque nessas situações tributárias a alíquota zero não é válida.

#### Scenario: Rondônia para São Paulo
- **WHEN** uma empresa de RO vende a um cliente de SP mercadoria nacional tributada, com a alíquota em branco
- **THEN** a linha recebe 12%

#### Scenario: São Paulo para Rondônia
- **WHEN** uma empresa de SP vende a um cliente de RO nas mesmas condições
- **THEN** a linha recebe 7%

#### Scenario: Alíquota digitada
- **WHEN** a linha já tem alíquota informada
- **THEN** ela é mantida

### Requirement: A origem da mercadoria decide os 4%
O sistema SHALL sugerir 4% quando a origem da mercadoria na linha a enquadra na resolução do Senado sobre importados, e MUST NOT aplicar 4% às origens que a resolução exclui. Sem origem informada, o sistema SHALL deixar a alíquota em branco.

#### Scenario: Mercadoria importada
- **WHEN** a linha tem origem de importação direta sem exceção
- **THEN** a linha recebe 4%, qualquer que seja o par de estados

#### Scenario: Importada sem similar nacional
- **WHEN** a origem da linha é uma das que a resolução exclui
- **THEN** a linha recebe a alíquota do par de estados, e não 4%

#### Scenario: Origem não informada
- **WHEN** a linha não tem a origem da mercadoria
- **THEN** a alíquota continua em branco e o usuário é avisado do motivo

### Requirement: A sugestão se limita ao que a regra cobre
O sistema SHALL avisar em quais linhas preencheu a alíquota, e MUST NOT sugerir situação tributária, nem alíquota em venda dentro do estado, exportação, devolução, transferência ou empresa do Simples Nacional.

#### Scenario: Aviso de conferência
- **WHEN** o sistema preenche a alíquota de uma ou mais linhas
- **THEN** a tela informa as linhas e pede conferência antes do envio

#### Scenario: Devolução interestadual
- **WHEN** a venda é uma devolução
- **THEN** nenhuma alíquota é sugerida
