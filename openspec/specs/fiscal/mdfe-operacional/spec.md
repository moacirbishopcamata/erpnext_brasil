# MDF-e Operacional Specification

## Purpose

Permite que a viagem registrada no `Shipment` do ERPNext gere um MDF-e (modelo 58)
autorizado, agregando as referências fiscais da carga por município de descarga, com
encerramento e os demais eventos acionáveis de uma tela.

## Requirements

### Requirement: O manifesto agrega as cargas de um Shipment

O sistema SHALL montar um MDF-e (modelo 58) a partir de um `Shipment` do ERPNext, reunindo as
chaves de acesso dos documentos fiscais transportados agrupadas por município de descarga, com
os dados da viagem (veículo, motorista e totalizadores) e os demais grupos obrigatórios do
leiaute.

#### Scenario: Cargas agrupadas por município de descarga

- **WHEN** um `Shipment` transporta documentos fiscais com chave de acesso para mais de um
  município de descarga
- **THEN** o manifesto referencia cada documento no grupo do seu município de descarga

#### Scenario: Referência sem município conhecido recusa a emissão

- **WHEN** um `Shipment` tem documentos fiscais com chave de acesso, mas o endereço de entrega
  não informa o município de descarga
- **THEN** o sistema recusa a emissão do manifesto antes de transmitir, nomeando o dado faltante

#### Scenario: Manifesto sem carga não é manifesto

- **WHEN** um `Shipment` não reúne nenhum documento fiscal com chave de acesso
- **THEN** o sistema recusa a emissão do manifesto com erro e mensagem em pt-BR

### Requirement: A numeração do MDF-e é sequencial por série

O sistema SHALL alocar para cada MDF-e um número sequencial na série do modelo 58 da empresa,
sem lacuna, antes de transmitir, e o número SHALL entrar na chave de acesso do documento.

#### Scenario: Número alocado na emissão

- **WHEN** um MDF-e é emitido
- **THEN** o número do manifesto é alocado na série do modelo 58 e integra a chave de acesso

### Requirement: A transmissão do MDF-e registra o desfecho e não se repete

O sistema SHALL transmitir o MDF-e assinado ao autorizador (lote e recibo), registrar o
resultado em estado persistido em todos os desfechos — autorizado, rejeitado e denegado — e
SHALL NOT reenviar um MDF-e já autorizado.

#### Scenario: Autorização

- **WHEN** a SEFAZ autoriza o MDF-e
- **THEN** o sistema grava a situação "autorizada", o protocolo, o XML enviado e a resposta
- **AND** a chave de acesso e o protocolo ficam registrados no documento de origem

#### Scenario: Rejeição pela SEFAZ

- **WHEN** a SEFAZ rejeita o MDF-e
- **THEN** o sistema apresenta o código de rejeição e o motivo em pt-BR
- **AND** a rejeição fica registrada em estado persistido com o XML da resposta

#### Scenario: Emitente bloqueado por consumo indevido

- **WHEN** o CNPJ emitente está em janela de bloqueio por consumo indevido (cStat 656)
- **THEN** o sistema recusa a transmissão localmente, informando quanto tempo falta para a
  liberação
- **AND** não envia requisição à SEFAZ

### Requirement: Eventos operacionais do MDF-e são acionáveis a partir do documento

O sistema SHALL permitir acionar os eventos do MDF-e — encerramento da viagem e cancelamento, no
mínimo — a partir do documento autorizado, e SHALL registrar o desfecho de cada evento em estado
persistido.

#### Scenario: Encerramento da viagem

- **WHEN** o operador encerra um MDF-e autorizado
- **THEN** o sistema monta o evento de encerramento, transmite e registra o resultado

#### Scenario: Cancelamento do MDF-e

- **WHEN** o operador cancela um MDF-e autorizado
- **THEN** o sistema monta o evento de cancelamento, transmite e registra o resultado
- **AND** um MDF-e já encerrado não é cancelado

### Requirement: O MDF-e é emitido nos modais aquaviário, aéreo e ferroviário

O sistema SHALL montar o MDF-e com o grupo do modal da viagem — aquaviário, aéreo ou
ferroviário, além do rodoviário —, com os dados do modal vindos do `Shipment` e validados
contra o leiaute oficial, e SHALL recusar com mensagem em pt-BR o modal que o MDF-e não prevê,
em vez de reaproveitar a codificação do CT-e.

#### Scenario: Viagem fluvial

- **WHEN** o `Shipment` é uma viagem aquaviária e traz os dados obrigatórios da embarcação e da
  viagem
- **THEN** o MDF-e contém o grupo do modal aquaviário e as referências fiscais da carga

#### Scenario: Dado do modal ausente

- **WHEN** o `Shipment` é de um modal implementado, mas falta um dado obrigatório do modal
- **THEN** o sistema recusa a emissão antes de transmitir e nomeia o dado e o modal

#### Scenario: Código de modal do CT-e não vale no MDF-e

- **WHEN** a viagem usa um modal que o MDF-e não prevê (por exemplo, dutoviário)
- **THEN** o sistema recusa a emissão e informa que o MDF-e não tem esse modal

### Requirement: A emissão do MDF-e é uma ação do usuário, nunca automática

O sistema SHALL emitir o MDF-e somente por ação explícita do usuário sobre o `Shipment`, e
SHALL NOT emiti-lo por efeito colateral de outra operação, inclusive de despacho de armazém,
porque a obrigatoriedade do manifesto em cada transporte depende da legislação da unidade
federada e do contribuinte.

#### Scenario: Despacho de armazém não emite manifesto

- **WHEN** uma carga é despachada por rota fluvial
- **THEN** nenhum MDF-e é emitido até o usuário pedir a emissão
