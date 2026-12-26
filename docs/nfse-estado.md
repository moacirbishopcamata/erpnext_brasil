# NFS-e: estado

Levantado em 2026-09-06, antes de implementar. **Revisto em 2026-12-26**: a premissa daquele levantamento caiu, e a emissão
existe. O que valia em setembro está em "O que se decidiu em setembro", no fim.

## Onde estamos

O app emite e cancela a NFS-e **pelo emissor nacional**, a partir da `Sales Invoice` de serviços, com botões na tela. Tudo foi
provado com a Sefin **simulada**. **Nenhuma nota foi autorizada de verdade**: isso exige o certificado A1 do cliente e a
homologação.

| Quem emite, e a competência | Emissor | No app |
|---|---|---|
| MEI, desde 01/09/2023 | nacional | emite |
| ME e EPP do Simples, desde 01/11/2026, com ou sem excesso de sublimite | nacional | emite |
| Os demais, em Porto Velho | da prefeitura | recusa: **bloqueado, manual não obtido** |
| Os demais, em outro município | não se sabe | recusa; emite se a empresa declarar o emissor nacional no campo **Emissor da NFS-e** |

A regra está em `fiscal/documento/caminho_nfse.py`, e as fontes em [nfse-fontes.md](nfse-fontes.md). A Resolução CGSN nº
191/2026 foi lida no DOU de 10/08/2026. O que o ambiente de teste exige está em
[nfse-fontes.md](nfse-fontes.md#o-ambiente-de-teste-e-o-que-ele-exige-tarefa-17-2026-12-26).

| Parte | Versão | Seção |
|---|---|---|
| Identificadores, leiaute `1.02`, caminho e tabelas oficiais | antes da 0.248.0 | [identificadores](#os-identificadores) e [achados](#achados-do-xsd-que-valem-registro) |
| Montagem e assinatura da DPS | 0.248.0 e 0.249.0 | [montagem](#a-montagem-da-dps) e [assinatura](#a-assinatura-da-dps) |
| Transporte | 0.250.0 | [transporte](#o-transporte) |
| Registro dos desfechos | 0.251.0 | [registro](#o-registro-de-cada-envio) |
| Emissão pela fatura | 0.252.0 | [emissão](#a-emissão-a-partir-da-fatura) |
| Cancelamento | 0.253.0 | [cancelamento](#o-cancelamento) |
| Tela | 0.254.0 | [tela](#a-tela-na-fatura) |
| Serviço do item, tomador e atendimento sem cobrança | 0.255.0 a 0.258.0 | [emissão](#a-emissão-a-partir-da-fatura) |

## O que falta

1. **Homologação**, com o certificado do cliente. É ela que confirma os nomes dos campos do JSON, o endereço da Produção
   Restrita e o algoritmo da assinatura, que hoje vêm de fonte secundária ou antiga.
2. **O caminho municipal de Porto Velho** (SOAP, padrão ABRASF). **Bloqueado: manual não obtido.** O leiaute está atrás do login
   de contribuinte, no portal da prefeitura.
3. **Substituição e pedido de análise fiscal**, os eventos para quando o prazo do município acabou.

As recusas, as fontes a reconferir e os limites menores estão em [gaps.md](gaps.md), seção "NFS-e nacional".

## Os dois emissores

**Não existe "emitir NFS-e" no singular.** São dois caminhos incompatíveis:

| Caminho | Protocolo | Documento |
|---|---|---|
| **Sefin Nacional** | REST/JSON + XML assinado | DPS → NFS-e |
| **Emissor municipal** | SOAP, padrão ABRASF | RPS → NFS-e |

O que decide é o regime do prestador, a competência e, para quem não é do Simples, o município. Emitir pelo errado é nota
rejeitada; por isso a dúvida é uma resposta (`DESCONHECIDO`), e a emissão recusa.

**Porto Velho** mantém emissor próprio. O texto da Semec, lido em 2026-09-06, dizia que todos, "exceto o Microempreendedor
Individual (MEI)", continuariam nele. Para ME e EPP isso foi superado pela Resolução nº 191; para os demais, continua valendo.

## A empresa e o item

A empresa tem a seção **NFS-e**, com dois campos, lidos por `integracao/configuracao_nfse.py`:

- **Emissor da NFS-e** (`br_caminho_nfse`): fica em branco quando a regra decide. Preenchido, só responde o que a regra não
  sabe; se a contradiz, é recusado ao salvar (código 1106) e de novo na leitura, pela competência.
- **Série da DPS** (`br_serie_nfse`): de 1 a 49999 (regra `E0010`), guardada sem zeros à esquerda, porque `1` e `00001` são a
  mesma série. Fora da faixa, é recusada (código 1105).

O código da lista nacional é escolhido no `Item`, e o app não sugere nem completa nenhum. Ao salvar,
`integracao/servico_do_item.py` recusa código nacional, NBS ou indicador fora da tabela oficial (código 1107) e mostra o nome
oficial do serviço, para conferência: na saúde, 4.02 e 4.03 se sobrepõem, e só o nome mostra qual foi escolhido. Do código
municipal só se confere o formato. Item sem código é salvo, e a emissão o recusa.

## Os identificadores

`fiscal/documento/identificador_nfse.py` monta e lê o identificador da DPS (45 posições) e o da NFS-e (53), conferidos contra
`TSIdDPS` e `TSIdNFSe` dos leiautes `1.01` e `1.02`. Para rodar a conformidade ao XSD oficial, aponte `XSD_NFSE_DIR` para a
pasta dos dois pacotes extraídos; sem ela, os testes de conformidade são pulados, e o CI não os roda.

## A montagem da DPS

Só o leiaute `1.02`, e só a nota regular emitida pelo próprio prestador, para tomador no Brasil ou não identificado. O que
exige outro grupo é recusado com mensagem; a lista está em [gaps.md](gaps.md), seção "NFS-e nacional".

Cada recusa que antecipa uma rejeição traz o código do Anexo I v1.02 (`DpsInvalida.regra`). As que mais mudam o que se
pede ao usuário:

| Regra | O que diz |
|---|---|
| `E0121`, `E0128` | o prestador que emite **não** manda nome nem endereço: a Sefin os lê da Receita |
| `E0855` | IBS e CBS são obrigatórios desde a competência de **01/10/2026** a quem não é do Simples; para o Simples, desde 01/01/2027 |
| `E0322` | com IBS e CBS, o código NBS passa a ser obrigatório |
| `E0239`, `E0243` | se o indicador da operação aponta o município do tomador, ele precisa ter endereço |
| `E0621`, `E0625` | quem apura o ISS pelo Simples só informa alíquota quando há retenção, e de pelo menos 1,8% |
| `E0712`, `E0713` | só o MEI pode omitir a carga tributária aproximada |

Escolhas do projeto, e não regras: serviço de valor zero é recusado também na montagem; fração de centavo é
recusada em vez de arredondada; descrição acima de 2.000 posições é recusada em vez de cortada; o nome do tomador é cortado
em 150, porque o Anexo I diz 150 e o XSD, 300.

Conferido em 2026-12-26 contra o `DPS_v1.02.xsd` oficial com oito notas (Simples, regime normal com retenções, MEI, imune,
CNPJ alfanumérico, pessoa física, carga em reais e tomador sem endereço). Sem `XSD_NFSE_DIR`, esse teste é pulado; o CI não
o roda. **Nenhuma DPS foi transmitida.**

## A assinatura da DPS

`assinar_dps` (em `dps.py`) usa o mesmo `AssinadorLocal` da NF-e: o perfil é igual (*enveloped*, C14N, SHA-1, RSA-SHA1, só o
certificado final). Fonte: Manual Integrado v1.00.02 (set/2022), item 6.1.4; os manuais mais novos que foram lidos não
nomeiam os algoritmos.

Conferido em 2026-12-26, com certificado autoassinado: a DPS assinada passa no `DPS_v1.02.xsd` oficial; digest e assinatura
conferem por um caminho que não usa as funções do app, e também no `SignedXml` do .NET (conferência manual, fora da suíte);
mudar um valor depois de assinar é acusado. A aceitação pela Sefin exige certificado ICP-Brasil e **não foi testada**.

## O transporte

`TransporteSefinNacional` (`integracao/transporte_nfse.py`) implementa a porta `TransporteNfse` (`fiscal/documento/porta_nfse.py`):
envia a DPS e o evento assinados, e consulta pela chave ou pelo identificador da DPS. O contrato está em
`fiscal/documento/sefin_nacional.py`. Quem o chama é `emitir_nfse`.

| Desfecho | Quando | O que fazer |
|---|---|---|
| `RespostaDps` autorizada | veio o XML, ele abre e é da DPS enviada | guardar a nota |
| `RespostaDps` rejeitada | HTTP 3xx ou 4xx com erro legível | corrigir e reenviar; se for `E0014`, recuperar a nota com `consultar_dps` |
| `NadaEnviado` | não conectou, ou a DPS não podia sair | reenviar |
| `SefinRecusou` | HTTP 3xx ou 4xx sem erro legível, ou certificado recusado | resolver a causa e reenviar |
| `DesfechoIncerto` | todo o resto: queda depois do envio, HTTP 5xx, resposta que não prova nada | **consultar antes de reenviar** |

O transporte não repete sozinho, não segue redirecionamento e recusa mandar DPS de um ambiente ao endereço do outro. Os
prazos (10 s para conectar, 60 s para responder) e o limite de 10 MB por documento são escolhas do projeto.

Conferido em 2026-12-26 contra um servidor HTTPS local que exige certificado de cliente. **A Sefin não foi chamada com
certificado.** O que falta confirmar na homologação está em [gaps.md](gaps.md).

## O registro de cada envio

`emitir_dps_uma_vez` (`integracao/transmissao_nfse.py`) grava cada envio no DocType `Transmissao Nfse`; a decisão está em
`fiscal/documento/desfecho_nfse.py`. O DocType é separado de `Transmissao Fiscal` porque a NFS-e não tem protocolo e
a chave dela tem 50 posições.

| Situação | O que afirma | Ao pedir a emissão de novo |
|---|---|---|
| Pendente | não se sabe se a nota existe | consulta; se a Sefin afirma que não há, reenvia a **mesma** DPS |
| Autorizada | a chave, o XML e a data estão gravados | devolve a nota existente, sem transmitir |
| Cancelada | há um evento registrado que cancela a nota; ela continua guardada | recusa: a fatura precisa ser corrigida |
| Rejeitada | a Sefin recusou; o código e as mensagens estão gravados | monta e envia outra |
| Não Processada | a DPS não saiu, ou a Sefin a barrou sem avaliar | monta e envia outra |

- O registro é confirmado no banco **antes** do envio: se o servidor cair, a pendência fica.
- Um desfecho gravado não muda para outro. A única exceção é Autorizada, que vira Cancelada com a prova do evento.
- O identificador da DPS é só série e número. Por isso, a nota que a consulta encontra só é adotada se o conteúdo for igual
  ao da DPS enviada; se for de outra venda, o registro fica Rejeitada e cita a chave dela.
- A nota de homologação não impede a de produção.

Provado em 2026-12-26 no bench, em PostgreSQL e em MariaDB, com a Sefin simulada e releitura por outra conexão
(`tests_bench/test_transmissao_nfse.py`).

## A emissão a partir da fatura

`emitir_nfse(name)` (`integracao/emissao_nfse.py`) emite a NFS-e de uma `Sales Invoice` enviada. É o que o
botão da [tela](#a-tela-na-fatura) chama. A permissão de enviar a fatura é conferida antes de qualquer leitura.

O que preencher (declarado em `setup/campos_nfse.py`):

| Onde | Campo | Quando é obrigatório |
|---|---|---|
| Item | Código de tributação nacional (6 dígitos) | sempre |
| Item | Código NBS e Indicador da operação | quando a nota leva IBS e CBS |
| Item | Código de tributação municipal | se o município tem código próprio |
| Empresa | Série da DPS | sempre |
| Empresa | Apuração do ISS no Simples | ME e EPP |
| Empresa | Alíquota efetiva do Simples, ou carga federal, estadual e municipal | todos, menos o MEI (Lei nº 12.741/2012) |
| Empresa | Regime especial do ISS; Informar a inscrição municipal | conforme a prefeitura |
| Fatura | Data da prestação; Município da prestação | em branco, valem a data da fatura e o município da empresa |
| Fatura | Tributação do ISS, tipo de imunidade, ISS retido e alíquota | conforme a operação |

- **Um serviço por nota.** Itens com códigos diferentes são recusados, com o pedido de faturar em separado.
- **Sem cobrança não há nota** (0.258.0): fatura com total zero, como a do SUS, a da dispensação gratuita ou a de desconto
  integral, é recusada antes de pedir certificado ou cadastro, sem registro e sem gastar número. A tela não oferece o botão e
  diz o motivo. O que o convênio paga é cobrança.
- **O tomador** é quem paga (0.257.0, `fiscal/documento/tomador_do_servico.py`). No Marley Health a fatura fica no nome do
  paciente, pelo valor cheio, mesmo com convênio. Se a operadora paga tudo, a nota sai no CNPJ dela; se paga uma parte, ou se
  há mais de uma, a emissão é recusada, porque a nota tem um tomador só. A tela diz em nome de quem a nota sai antes de emitir.
- **A discriminação** é a quantidade, o nome do item no cadastro e o mês da competência ("2 x Hemograma - Competência
  12/2026"). O nome e a descrição da linha da fatura não vão, porque são livres e podem ter dado de paciente. Até a 0.255.0 o
  nome da linha ia.
- **IBS e CBS** só vão quando a competência os exige.
- **Recusas** saem com o código 1209 e dizem qual dado falta. Nada é enviado, e o número não é consumido.
- **O número da DPS** (`br_numero_dps`) sai do mesmo contador das outras notas, no modelo `DPS`. Repetir a emissão usa o
  mesmo número. O relatório de lacunas ignora esse modelo, porque a inutilização de faixa é da SEFAZ.
- **A chave** fica em `br_chave_nfse`. A fatura com NFS-e não emite NF-e nem NFC-e, e a que tem outra chave não emite NFS-e.
- **O fuso do site** tem de ser de hora cheia. O de fábrica do Frappe, o da Índia (+05:30), é recusado.

Provado em 2026-12-26 no bench, em PostgreSQL e em MariaDB, com certificado de teste, a Sefin simulada e cada DPS conferida
no esquema oficial (`tests_bench/test_emissao_nfse.py`). **A Sefin não foi chamada.**

## O cancelamento

`cancelar_nfse(name, motivo, justificativa)` (`integracao/cancelamento_nfse.py`) envia o evento `101101` da nota autorizada.
É o que o botão da [tela](#a-tela-na-fatura) chama. Exige a permissão de cancelar a fatura.

- **Motivo**: 1 erro na emissão, 2 serviço não prestado, 9 outros. **Justificativa**: de 15 a 255 caracteres, sem corte.
- **Cada pedido** vira um registro em `Evento Nfse`; a decisão está em `fiscal/documento/cancelamento_nfse.py`.
- **Recusas** do app saem com o código 1210, e nada é enviado.

| Situação do pedido | O que afirma | A nota |
|---|---|---|
| Pendente | não se sabe se o cancelamento foi registrado | segue Autorizada até a consulta |
| Registrado | o evento existe, e o XML dele está guardado | Cancelada |
| Rejeitado | a Sefin recusou; o código e as mensagens estão gravados | Autorizada |
| Não Processado | o pedido não saiu, ou a Sefin o barrou sem avaliar | Autorizada |

- **A nota só vira Cancelada com o evento em mãos.** Depois de uma recusa, o app consulta os quatro eventos que cancelam:
  direto, por substituição, deferido em análise e de ofício. É assim que descobre a nota cancelada por fora.
- **`E0840` não prova o cancelamento**: a Sefin o devolve também à nota que só tem pedido de análise fiscal. Sem evento
  achado, o pedido fica Pendente.
- **Repetir um pedido Pendente** consulta antes, e reenvia o **mesmo** pedido, com o motivo e a justificativa originais.
- **Cancelar a fatura não cancela a nota**: o sistema avisa. A nota pode ser cancelada antes ou depois da fatura.
- **A fatura corrigida** nasce sem o número e a chave da antiga, e só emite depois de a nota antiga ser cancelada, seja
  ela NFS-e, NF-e ou NFC-e ([a regra](idempotencia-das-emissoes.md#o-documento-corrigido)).
- **O prazo** é de cada município, e só a Sefin o confere.

Provado em 2026-12-26 no bench, em PostgreSQL e em MariaDB, com a Sefin simulada e cada pedido conferido no esquema oficial
(`tests_bench/test_cancelamento_nfse.py`). **A Sefin não foi chamada.**

## A tela na fatura

`public/js/emissao_nfse.js` desenha, e o servidor escolhe o botão (`integracao/situacao_nfse.py`, com a regra em
`fiscal/documento/situacao_nfse.py`). Há uma ação por vez, no menu **Brasil**, e a situação fica na faixa do topo
(`public/js/faixa_fiscal.js`, a mesma da NF-e, da NFC-e, do CT-e e do MDF-e).

| Situação | Fatura enviada | Fatura cancelada |
|---|---|---|
| Não emitida, Rejeitada, Não Processada | Emitir NFS-e | nenhum botão |
| Pendente | Retomar NFS-e | Retomar NFS-e |
| Autorizada | Cancelar NFS-e | Cancelar NFS-e |
| Cancelada | nenhum botão: corrija a fatura | nenhum botão |

- **Fatura de serviços** é a que só tem itens fora do estoque e ao menos um com o código de tributação nacional. Nela, a tela da
  NF-e não oferece emitir.
- **O que impede a emissão** aparece na faixa, no lugar do botão: a nota da fatura original ou uma NF-e sem resposta.
- **O cancelamento sem resposta** reabre o diálogo com o motivo e a justificativa já enviados.
- A tela é recarregada também quando a operação falha, e mostra o que ficou gravado.

**Conferido à mão em 2026-12-26**, no navegador, com o Frappe 16 em PostgreSQL e a Sefin simulada no servidor:

| Passo | O que a tela mostrou |
|---|---|
| Fatura de serviços aberta | só "Emitir NFS-e"; nenhum botão de NF-e |
| Emitir, com recusa | a mensagem da Sefin, na faixa laranja; "Emitir NFS-e" de novo |
| Emitir, com queda da conexão | "Pendente" e "Retomar NFS-e" |
| Retomar | a pergunta avisa que consulta antes; "Autorizada" e "Cancelar NFS-e" |
| Cancelar, com queda da conexão | pedido sem resposta na faixa; o diálogo volta preenchido |
| Cancelar de novo | "Cancelada", só com "Ver a NFS-e" |
| Outra fatura: autorizar e cancelar a fatura | o aviso de que a nota continua valendo, e "Cancelar NFS-e" |
| Cancelar a nota pela fatura cancelada | "Cancelada" |

A conferência mudou a tela: a situação estava nos indicadores do painel, que o Frappe 16 deixa na aba de conexões. O texto
laranja da fatura cancelada entrou depois dela e só foi provado no Node (`tests/test_botoes_nfse.py`).

## A prova no bench (tarefa 9.3, 2026-12-26)

Rodada no código do commit `98fcfb5`, com `migrate` antes, em PostgreSQL (`v16pg`) e em MariaDB (`v16`): 19 módulos de NFS-e,
CT-e, MDF-e e permissões, nenhum teste pulado. Não é o bench inteiro. Número de testes por módulo:

```text
módulo                     v16pg    v16
test_configuracao_nfse      11 OK   11 OK
test_servico_do_item         6 OK    6 OK
test_transmissao_nfse       28 OK   28 OK
test_emissao_nfse           36 OK   36 OK
test_tomador_da_nfse         4 OK    4 OK
test_cancelamento_nfse      20 OK   20 OK
test_situacao_nfse           9 OK    9 OK
test_documento_corrigido    17 OK   17 OK
test_emissao_unica          41 OK   41 OK
test_modal_aquaviario       11 OK   11 OK
test_modal_aereo             5 OK    5 OK
test_modal_ferroviario       7 OK    7 OK
test_cte_documento          11 OK   11 OK
test_mdfe_documento         23 OK   23 OK
test_emissao_cte            31 OK   31 OK
test_emissao_mdfe           18 OK   18 OK
test_eventos_cte            21 OK   21 OK
test_eventos_mdfe           27 OK   27 OK
test_permissoes             10 OK   10 OK
total                      336 OK  336 OK
```

`python scripts/cobertura_de_bench.py` respondeu `Cobertura de bench: 25/25`: todo módulo de `integracao/` ligado em `hooks.py`
declara um teste de bench. Ela confere a declaração, e não o que o teste prova. `scripts/conferir_transporte_no_xsd.py` deu 28
casos válidos e nenhum inválido.

**Nenhuma autorização real foi feita**, de NFS-e, CT-e ou MDF-e. Os testes de emissão trocam o transporte por um falso, e o
certificado, quando há, é de teste e autoassinado. Autorizar exige o certificado A1 do cliente e o ambiente de homologação.

## Achados do XSD que valem registro

### O identificador **não** é a chave da NF-e

| | NF-e | NFS-e |
|---|---|---|
| prefixo | `NFe` | `NFS` |
| dígitos | 44 | **50** |
| DV | módulo 11, documentado | **algoritmo não declarado no XSD** |

Reaproveitar o cálculo de DV da NF-e seria a analogia entre documentos irmãos que este
projeto já pagou caro para não repetir. Enquanto não houver fonte primária do algoritmo, o
módulo **exige** o DV de quem chama — e isso não atrapalha, porque **quem gera NFS-e é a
Sefin, não o contribuinte**: o identificador se remonta para conferir, não para inventar.

### Um `pattern` do XSD que nenhum validador estrito aceitaria

`TSSerieDPS` traz `pattern value="^0{0,4}\d{1,5}$"`. Em XML Schema, **`^` e `$` não são
âncoras** — a expressão já é implicitamente ancorada, e os dois viram **caracteres
literais**. Ao pé da letra, o padrão exigiria uma série escrita `^00001$`.

Não é convenção do arquivo: em 1843 linhas, é o **único** pattern com `^` — inclusive o
`TSNumDPS`, logo ao lado, é escrito sem âncora. Quase certamente expressão copiada de uma
linguagem de regex que usa âncoras.

O módulo aplica a intenção e registra a divergência, em vez de silenciá-la.

### O CPF tem regra de preenchimento declarada

A inscrição federal ocupa 14 posições nos dois identificadores, e o XSD diz como preencher
quando é CPF: *"CPF completar com 000 à esquerda"*. Não é zero-fill genérico — é regra
declarada, e por isso a conferência é do **tamanho por tipo** (11 para CPF, 14 para CNPJ), e
não um `rjust(14)` que aceitaria qualquer coisa curta.

### Um bug achado por teste de ciclo, não por leitura

A primeira versão do módulo recusava número começado em zero, fiel ao `[1-9][0-9]{0,14}` de
`TSNumDPS`. Só que `ler_identificador_dps` devolve os campos **como estão no identificador**
— preenchidos até a largura —, e **montar → ler → montar não fechava**: o segundo `montar`
recusava o que o `ler` acabara de produzir.

A leitura certa é que os zeros à esquerda enchem a **posição**, não fazem parte do número.
Nenhum teste de "chama e confere o retorno" acharia isso; o que achou foi o que percorreu o
ciclo inteiro e comparou.

## O que se decidiu em setembro

Em 2026-09-06 a decisão foi **não implementar a emissão**: o caminho nacional serviria só ao MEI em Porto Velho, e o municipal
dependia de um manual não obtido. A Resolução CGSN nº 191/2026, de agosto e lida depois, levou toda ME e EPP do Simples ao
emissor nacional, e a emissão passou a ter usuário. A parte sobre o manual municipal continua verdadeira.

## Fontes

- **XSD oficiais** dos leiautes `1.01` e `1.02`; o do levantamento foi o `NFSe-ESQUEMAS_XSD-v1.01-20260209.zip`, `gov.br/nfse` → Documentação
  Técnica → Documentação Atual. Baixados e lidos localmente.
- **Manual dos Contribuintes — Emissor Público (API)**, v1.2, out/2025, `gov.br/nfse`.
- **Manual dos Municípios — APIs ADN**, v1.2, out/2025.
- **Semec/Prefeitura de Porto Velho** — nota sobre a integração ao Sistema Nacional e a
  manutenção do emissor próprio.
- Anexos oficiais **A** (municípios e países), **B** (serviço e NBS), **C** e **VII** (indicador da operação): no app, em
  `fiscal/codigos/tabelas_nfse.py`. O **I** (leiaute) foi lido para a montagem; o **II** (eventos) não teve as regras de rejeição
  conferidas.
- Hashes, datas e o que não pôde ser confirmado: [nfse-fontes.md](nfse-fontes.md).
