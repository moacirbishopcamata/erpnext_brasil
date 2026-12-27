# qualidade/alcance-dos-modulos Specification

## Purpose
Garante que regra fiscal, contábil ou de folha pronta no código chegue a uma tela, rotina ou relatório, ou que a falta disso esteja declarada, com motivo e destino, em vez de aparecer como "pronto".

## Requirements

### Requirement: Módulo de regra sem entrada é reprovado
A verificação automática do projeto SHALL reprovar todo módulo de regra, de integração ou de instalação que nenhum ponto de entrada alcance, direta ou indiretamente, e que não tenha pendência declarada. Uso apenas por testes MUST NOT contar como alcance.

#### Scenario: Módulo novo que ninguém chama
- **WHEN** um módulo de regra é acrescentado e só os testes o usam
- **THEN** a verificação falha e nomeia o módulo

#### Scenario: Módulo usado só por outro que também não é alcançado
- **WHEN** dois módulos se usam entre si e nenhum ponto de entrada chega a eles
- **THEN** a verificação aponta os dois

#### Scenario: Módulo alcançado por cadeia
- **WHEN** uma tela chama uma integração que chama o módulo
- **THEN** o módulo é considerado alcançado

### Requirement: A pendência declarada tem motivo e destino
Cada declaração de módulo sem entrada SHALL informar o motivo e a change ou o documento que trata dele, e o destino informado MUST existir no repositório.

#### Scenario: Declaração sem destino válido
- **WHEN** uma declaração cita uma change ou um documento que não existe
- **THEN** a verificação falha e nomeia a declaração

### Requirement: Declaração velha é reprovada
A verificação SHALL falhar quando um módulo declarado como pendente passa a ser alcançado, ou deixa de existir.

#### Scenario: O módulo foi ligado a uma tela
- **WHEN** um módulo declarado como pendente passa a ser alcançado
- **THEN** a verificação falha e pede a retirada da declaração

### Requirement: A situação publicada vem da verificação
A documentação de situação por módulo SHALL ser gerada a partir da mesma verificação, e a suíte MUST falhar quando o documento publicado divergir dela.

#### Scenario: Documento desatualizado
- **WHEN** o alcance de um módulo muda e a matriz não é gerada de novo
- **THEN** a suíte falha e diz como atualizar

#### Scenario: Recurso anunciado como pronto sem entrada
- **WHEN** o leitor consulta no `README.md` um recurso cujos módulos estão declarados como pendentes
- **THEN** o texto diz que falta a entrada e aponta para a matriz, sem afirmar que está pronto
