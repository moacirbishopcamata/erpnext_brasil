# fiscal/ecf-arquivo Specification

## Purpose
Permite gerar o arquivo de importação da ECF de uma empresa e de um período, para o programa da Receita Federal (PVA) recuperar a ECD, calcular a apuração e validar o resultado, recusando com motivo o que a ECF não alcança e o dado que falta.

## Requirements

### Requirement: A ECF só é gerada para quem a Receita obriga

O sistema SHALL recusar a geração, antes de montar qualquer registro, para a empresa que o manual da ECF dispensa — optante do Simples Nacional, órgão público, autarquia, fundação pública e pessoa jurídica inativa durante todo o ano-calendário — nomeando o motivo da dispensa, e SHALL NOT tratar a imunidade ou a isenção, por si só, como motivo de dispensa.

#### Scenario: Órgão público não gera ECF

- **WHEN** a empresa está cadastrada como órgão público, autarquia ou fundação pública
- **THEN** o sistema recusa a geração e informa que a ECF não alcança essa natureza jurídica

#### Scenario: Optante do Simples Nacional não gera ECF

- **WHEN** a empresa é optante do Simples Nacional
- **THEN** o sistema recusa a geração e informa a dispensa

#### Scenario: Entidade imune ou isenta continua obrigada

- **WHEN** a empresa é entidade imune ou isenta e não está em nenhuma hipótese de dispensa
- **THEN** o sistema não a recusa pela condição de imune ou isenta

### Requirement: O arquivo é de importação e deixa os cálculos para o PVA

O sistema SHALL gerar apenas o que o PVA exige na entrada — o Bloco 0 e as aberturas e encerramentos dos blocos que o próprio PVA preenche —, e SHALL NOT incluir os registros que o PVA calcula a partir da ECD recuperada (balanço e demonstração do resultado de cada regime, o Bloco E e o controle de saldos da Parte B), nem apurar IRPJ ou CSLL.

#### Scenario: Balanço e resultado não vão no arquivo

- **WHEN** o arquivo é gerado para uma empresa que recupera a ECD
- **THEN** ele não contém os registros de balanço patrimonial e de demonstração do resultado de nenhum regime

#### Scenario: Blocos preenchidos pelo PVA saem vazios

- **WHEN** o arquivo é gerado
- **THEN** os Blocos C e E aparecem apenas com abertura e encerramento, ambos indicando bloco sem dados informados

### Requirement: Pergunta regulatória sem resposta recusa a geração

O sistema SHALL exigir resposta explícita da empresa, para o ano-calendário, a cada indicador obrigatório de `0010` e de `0020` que o manual declare obrigatório, e SHALL NOT gravar valor padrão para indicador sem resposta.

#### Scenario: Indicador sem resposta

- **WHEN** há indicador obrigatório sem resposta registrada para a empresa e o ano-calendário
- **THEN** o sistema recusa a geração e lista os indicadores pendentes pelo nome que o usuário vê

#### Scenario: Todas as respostas presentes

- **WHEN** todos os indicadores obrigatórios têm resposta registrada
- **THEN** o Bloco 0 é montado com exatamente as respostas registradas

### Requirement: Os parâmetros de tributação são coerentes entre si

O sistema SHALL recusar a combinação de parâmetros que o manual declara inválida — como a forma de tributação por trimestre incompatível com a forma de tributação do ano, o critério de escrituração faltando para quem tributa pelo Lucro Presumido, ou a qualificação da pessoa jurídica preenchida para imune ou isenta —, nomeando os dois campos em conflito, e SHALL NOT escolher a forma de tributação quando ela não foi informada.

#### Scenario: Forma de tributação não informada

- **WHEN** a forma de tributação do ano-calendário não está informada
- **THEN** o sistema recusa a geração e pede a informação, sem escolher um regime

#### Scenario: Forma de tributação por trimestre incoerente

- **WHEN** a empresa é Lucro Presumido e a forma de tributação por trimestre inclui Lucro Real
- **THEN** o sistema recusa a geração e nomeia os dois campos em conflito

### Requirement: Entidade de saúde, assistência social ou educacional informa o CEBAS

O sistema SHALL exigir, para entidade imune ou isenta do tipo saúde, assistência social ou educacional, a resposta sobre possuir o Certificado de Entidade Beneficente de Assistência Social e, se possuir, o número do certificado.

#### Scenario: Entidade de saúde sem resposta sobre o CEBAS

- **WHEN** a entidade imune ou isenta é do tipo saúde e a resposta sobre o CEBAS não foi registrada
- **THEN** o sistema recusa a geração e nomeia o dado faltante

#### Scenario: Possui o certificado sem informar o número

- **WHEN** a entidade informa que possui o CEBAS e não informa o número
- **THEN** o sistema recusa a geração

### Requirement: O arquivo é íntegro e no formato do leiaute

O sistema SHALL emitir os registros na ordem dos blocos, fechar cada bloco com a contagem de linhas correta, emitir o Bloco 9 com a contagem de cada tipo de registro e o total do arquivo, e escrever o texto delimitado por barra vertical, com data `ddmmaaaa`, decimal com vírgula e fim de linha CR LF, de modo que a contagem recalculada a partir do texto gerado coincida com a declarada.

#### Scenario: Contagens conferem

- **WHEN** o arquivo é gerado
- **THEN** a contagem de cada tipo de registro no Bloco 9 e a de cada encerramento de bloco coincidem com as linhas presentes no texto

#### Scenario: Registro de abertura com a versão do leiaute

- **WHEN** o arquivo é gerado para um ano-calendário
- **THEN** o registro de abertura leva o nome fixo do tipo de escrituração e o código da versão do leiaute vigente para o ano-calendário, e o sistema recusa um ano-calendário sem leiaute conhecido

#### Scenario: Caractere fora do alfabeto do arquivo

- **WHEN** um campo de texto contém o caractere de barra vertical ou um caractere que o arquivo não representa
- **THEN** o sistema recusa o campo, nomeando-o, em vez de trocá-lo em silêncio

### Requirement: A geração respeita a permissão do usuário e fica registrada

O sistema SHALL exigir do usuário permissão de leitura da empresa e de criação do registro do arquivo antes de ler qualquer dado, gravar o arquivo gerado como `Arquivo SPED` do tipo ECF vinculado à empresa e ao período, e SHALL NOT gravá-lo com permissão contornada.

#### Scenario: Usuário sem permissão

- **WHEN** um usuário sem permissão de criar `Arquivo SPED` pede a geração da ECF
- **THEN** o sistema recusa com erro de permissão e nenhum registro é criado

#### Scenario: Geração autorizada

- **WHEN** um usuário autorizado gera a ECF de uma empresa e período
- **THEN** existe um `Arquivo SPED` do tipo ECF com o conteúdo gerado, relido por uma segunda leitura do registro e igual ao devolvido

### Requirement: O sistema declara o que está fora do sistema

O sistema SHALL informar, junto do arquivo gerado, que o arquivo precisa ser importado no PVA, que a ECD do período deve estar transmitida para ser recuperada, que no Lucro Real a ECF do período anterior também é recuperada, e que a validação e a transmissão são do PVA, e SHALL NOT marcar o arquivo como entregue.

#### Scenario: Aviso junto do resultado

- **WHEN** a geração termina com sucesso
- **THEN** o resultado lista essas etapas fora do sistema
