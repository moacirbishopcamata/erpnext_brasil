## Why

A ECF é a única obrigação da família SPED que o app ainda não consegue entregar: há registros avulsos dos Blocos 0, J e K, e os Blocos L, M, N e P só com abertura e encerramento, mas nada monta um arquivo. A primeira rodada da change supunha que fechar a ECF era **calcular** balanço, DRE, controle da Parte B do LALUR e IRPJ/CSLL dentro do app, e listava três bloqueios para isso (catálogo de códigos, domínio da Parte B, indicadores do Bloco 0).

A leitura do Manual do Leiaute 12 na fonte oficial (`docs/ecf-fontes.md`, primeira vez que o projeto o lê direto) **desfez essa premissa**: o programa da ECF (PVA) *recupera* a ECD e a ECF anterior, *calcula* `L100`/`L300`/`P100`/`P150`/`U100`/`U150`, o Bloco E e o controle de saldos da Parte B, e os registros dos Blocos J a P são, em sua quase totalidade, *facultativos na entrada* (seção 4.2). O manual manda **não** incluir `L100`, `L300`, `P100`, `P150`, `U100` e `U150` no arquivo importado por quem recupera a ECD (seção 1.12), porque o programa não os calcularia. Os bloqueios 1 e 2 deixam de existir para a entrega; o bloqueio 3 (indicadores do Bloco 0) é o que sobra, e ele é real: `0010` e `0020` são obrigatórios na entrada e dependem de respostas que só a empresa dá.

Além disso, o código existente do Bloco 0 tem defeitos que a leitura revelou: `NOME_ESC` sai `ECF` em vez do texto fixo `LECF`, e os padrões `retificadora="0"` e `situacao_especial=""` não são valores válidos. Um arquivo gerado hoje seria recusado pelo PVA.

## What Changes

- **Gerar o arquivo de importação da ECF**: `0000`, `0001`, `0010`, `0020`, `0030`, `0990`; `C001`/`C990` e `E001`/`E990` vazios (`IND_DAD` = `1`, pois "o bloco C não é preenchido pela empresa" nem o E: o sistema os preenche na recuperação); Bloco 9 calculado; texto ISO‑8859‑1, `|`‑delimitado, linhas em CR LF, data `ddmmaaaa`, decimal com vírgula.
- **Corrigir o Bloco 0 existente** contra o manual (`LECF`, valores válidos de `RETIFICADORA`, `SIT_ESPECIAL`, `IND_SIT_INI_PER`, `TIP_ECF`, `COD_VER` `0012`) e acrescentar `0010` e `0020` (e `0021`, que só existe com `IND_PJ_HAB` = `S`).
- **Porta de aplicabilidade** pela regra da seção 1.1 do manual: dispensados Simples Nacional, órgão público, autarquia, fundação pública e pessoa jurídica inativa o ano todo; **imunes e isentas continuam obrigadas**. A geração recusa os dispensados com o motivo.
- **Respostas regulatórias explícitas**: as perguntas de `0010` e `0020` viram configuração por empresa e ano‑calendário, sem valor padrão; a geração recusa enquanto houver pergunta sem resposta e aplica as regras de consistência do próprio manual (por exemplo, `FORMA_TRIB_PER` coerente com `FORMA_TRIB`).
- **Saúde**: entidade imune ou isenta de saúde (`TIP_ENT` = `16`), assistência social ou educacional informa `POSSUI_CEBAS` e, se tiver, o número do CEBAS; o laboratório municipal do SUS, sendo órgão público, **não gera ECF**.
- **O que fica de fora, por decisão fundamentada na fonte**: calcular o balanço, a DRE, a apuração do IRPJ/CSLL ou o controle da Parte B. Esses cálculos são do PVA. **Entradas facultativas de valor** (lançamentos de adição, exclusão e compensação do e‑Lalur, receita por atividade do Presumido) ficam para changes próprias, a propor depois que o arquivo mínimo estiver validado no PVA.
- **Os registros de J e K já existentes** permanecem no código, mas deixam de fazer parte do arquivo padrão: o PVA os constrói da ECD recuperada, e na opção sem ECD (`TIP_ESC_PRE` = `L`) o manual diz que os Blocos C, E, J e K não são preenchidos.
- **Sem prova de aceitação**: o PVA valida e transmite. O app confere a estrutura e declara, no resultado, que a validação do PVA e a recuperação da ECD (e da ECF anterior, no Lucro Real) são etapas fora do sistema.

## Capabilities

### New Capabilities

- `fiscal/ecf-arquivo`: geração do arquivo de importação da ECF a partir da empresa e do período — aplicabilidade, respostas regulatórias, Bloco 0, aberturas de bloco, Bloco 9, formato do texto, registro no `Arquivo SPED`, permissão e recusa explícita de dado ou indicador faltante.

### Modified Capabilities

Nenhuma.

## Impact

- Código em `erpnext_brasil/contabil/` (Bloco 0 corrigido e ampliado, aplicabilidade, montagem do arquivo — sem `frappe`) e `erpnext_brasil/integracao/` (geração a partir da empresa; fina, abaixo do limite de 320 linhas por módulo).
- Um DocType novo em `registros_fiscais/` para as respostas regulatórias por empresa e ano‑calendário; Custom Fields declarados em `setup/`; `ecf_dados_empresa.py` ganha teste de bench.
- A ECD (já gerada pelo app) passa a ser pré‑requisito declarado: o PVA só recupera ECD transmitida e ativa na base do SPED.
- Risco regulatório: leiaute e tabelas mudam todo ano (o manual baixado é de maio/2026 e há notícia secundária de atualização posterior); cada arquivo gerado fixa a versão do leiaute.
