# NFS-e: levantamento de estado

O maior gap identificado em [tropicalizacao-por-area.md](tropicalizacao-por-area.md).
Dimensionamento antes de implementar, com as fontes verificadas e a decisão de escopo.

Levantado em 2026-09-06.

> **Atualização de 2026-12-23.** A premissa de que o caminho nacional serviria só ao MEI caiu: desde a
> competência de 01/11/2026, toda ME e EPP do Simples emite por ele (Resolução CGSN nº 191/2026), também em
> Porto Velho. Estão prontos o leiaute como parâmetro (`fiscal/leiaute_nfse.py`, alvo `1.02`), a decisão de
> caminho (`fiscal/documento/caminho_nfse.py`) e os identificadores dos dois leiautes. **Nada emite ainda**:
> faltam a DPS, a assinatura, o transporte e a tela. Fontes em [nfse-fontes.md](nfse-fontes.md).
>
> **2026-12-24.** As tabelas oficiais (anexos A, B, C e VII) também estão no app, em
> `fiscal/codigos/tabelas_nfse.py`. O item 7 de "O que falta" e o fim de "Fontes", abaixo, são anteriores a isso.
> A empresa ganhou a seção **NFS-e**, com dois campos, lidos por `integracao/configuracao_nfse.py`:
>
> - **Emissor da NFS-e** (`br_caminho_nfse`): fica em branco quando a regra decide. Preenchido, só responde o que a
>   regra não sabe; se a contradiz, é recusado ao salvar (código 1106) e de novo na leitura, pela competência.
> - **Série da DPS** (`br_serie_nfse`): de 1 a 49999 (regra `E0010`), guardada sem zeros à esquerda, porque `1` e
>   `00001` são a mesma série. Fora da faixa, é recusada (código 1105).
>
> **2026-12-26.** A DPS já é montada: `fiscal/documento/dps.py` (documento), `dps_tributos.py` (ISS, federais, carga
> aproximada, IBS e CBS) e `dps_dados.py` (o que a integração vai preencher). Ver "A montagem da DPS", abaixo. A
> assinatura chegou na 0.249.0 o transporte, na 0.250.0, e o registro dos desfechos, na 0.251.0 (seções abaixo).
> A 0.252.0 trouxe a emissão pela fatura, a 0.253.0, o cancelamento, e a 0.254.0, a tela.
>
> **O serviço do item (0.255.0).** O código da lista nacional é escolhido no `Item`, e o app não sugere nem completa
> nenhum. Ao salvar, `integracao/servico_do_item.py` recusa código nacional, NBS ou indicador fora da tabela oficial
> (código 1107) e mostra o nome oficial do serviço, para conferência: na saúde, 4.02 e 4.03 se sobrepõem, e só o nome
> mostra qual foi escolhido. Do código municipal só se confere o formato. Item sem código é salvo, e a emissão o recusa.

## ⚠️ O achado que muda o desenho

**Não existe "emitir NFS-e" no singular.** Existem dois caminhos incompatíveis, e qual deles
vale depende do **município do prestador**:

| Caminho | Quem usa | Protocolo | Documento |
|---|---|---|---|
| **Sefin Nacional** | MEI, e municípios que aderiram ao emissor nacional | REST/JSON + XML assinado | DPS → NFS-e |
| **Emissor municipal** | a maioria dos municípios, incluindo **Porto Velho** | SOAP, padrão ABRASF | RPS → NFS-e |

Escolher um e chamá-lo de "a NFS-e" seria o erro estrutural deste bloco.

### Porto Velho mantém emissor próprio — verificado

A prefeitura anunciou a integração ao Sistema Nacional, e a leitura apressada dessa notícia
levaria a implementar o caminho errado. O texto oficial da Semec diz o contrário:

> "empresas e prestadores de serviços, **exceto o Microempreendedor Individual (MEI)**,
> estabelecidos em Porto Velho **continuarão a emitir a NFS-e pelo Emissor Próprio do
> Município**"

O MEI usa o Emissor Nacional; todo o resto continua em `nfse.portovelho.ro.gov.br`, por
webservice próprio. O que muda a partir de **1º/01/2026** são **campos novos obrigatórios**
de IBS e CBS no leiaute municipal — a reforma tributária chegando à nota de serviço.

Para a jurisdição deste projeto (Rondônia, Porto Velho), portanto, o caminho que
importa primeiro é o **municipal**, não o nacional. E o municipal é o que tem **menos**
documentação pública padronizada.

## O que está verificado, e como

### Padrão nacional — XSD oficiais, lidos localmente

Baixados de `gov.br/nfse` (`NFSe-ESQUEMAS_XSD-v1.01-20260209.zip`) e lidos no disco, não em
resumo de busca:

- `DPS_v1.01.xsd`, `NFSe_v1.01.xsd`, `evento_v1.01.xsd`, `pedRegEvento_v1.01.xsd`
- `tiposComplexos_v1.01.xsd` (2708 linhas), `tiposSimples_v1.01.xsd` (1843 linhas)
- Namespace: `http://www.sped.fazenda.gov.br/nfse`

Da API (manual oficial `v1.2`, out/2025, também lido localmente):

- `POST /nfse` — recepção **síncrona** da DPS; devolve a NFS-e ou a rejeição
- `GET /nfse/{chaveAcesso}` — consulta por chave
- `GET|HEAD /dps/{id}` — recupera a chave a partir do identificador da DPS
- `POST /nfse/{chaveAcesso}/eventos` — API **genérica** de eventos
- `GET /parametros_municipais/{codigoMunicipio}/...` — alíquotas, regimes, retenções,
  benefícios

Duas diferenças de arquitetura em relação à NF-e, que valem registro:

1. **A emissão é síncrona.** Não há lote nem recibo a consultar depois — o `POST` devolve a
   nota. Toda a máquina de recibo assíncrono da NF-e não se aplica.
2. **A API de eventos é única e genérica.** Um `POST` para qualquer tipo de evento, com
   parte comum e parte específica em XML — diferente da NF-e, onde cada evento tem o seu
   serviço.

### O que já foi implementado

`fiscal/documento/identificador_nfse.py` — os identificadores da DPS (45 posições) e da
NFS-e (53), montagem e leitura, conferidos contra `TSIdDPS` e `TSIdNFSe` dos leiautes `1.01` e `1.02`. Para
rodar a conformidade ao XSD oficial, aponte `XSD_NFSE_DIR` para a pasta dos dois pacotes extraídos; sem ela, os
testes de conformidade são pulados, e o CI não os roda.

Foi a fatia escolhida para começar porque é **verificável em fonte primária, pura e base de
todo o resto**: sem identificador não há consulta, não há evento, não há referência.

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

`emitir_nfse(name)` (`integracao/emissao_nfse.py`) emite a NFS-e de uma `Sales Invoice` enviada. É um método do servidor:
**ainda não há botão** (tarefa 4.9). A permissão de enviar a fatura é conferida antes de qualquer leitura.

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
Também é só um método do servidor, **sem botão** (tarefa 4.9). Exige a permissão de cancelar a fatura.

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

## O que falta, dimensionado

Em ordem de dependência, não de tamanho:

1. **Decidir o caminho por município.** Um `Select` na `Company` — nacional ou municipal —
   ou uma tabela por município. Sem isso, o resto não tem para onde ir.
2. **Leiaute da DPS** (`TCInfDPS`, em `tiposComplexos_v1.01.xsd`): prestador, tomador,
   serviço, valores, tributação municipal e os campos novos de IBS/CBS. É o grosso do
   trabalho no caminho nacional, e o XSD está em mãos.
3. **Assinatura digital** — reaproveitável: `fiscal/documento/assinatura.py` e
   `integracao/assinador_local.py` já assinam NF-e e eSocial.
4. **Transporte REST** — **novo**. Todo o transporte deste app é SOAP com TLS mútuo
   (`TransporteSefaz`); a Sefin Nacional é REST/JSON. O certificado e o TLS mútuo se
   reaproveitam; o envelope, não.
5. **Caminho ABRASF** (o que Porto Velho usa) — SOAP, mas **outro** leiaute, e com variação
   entre municípios mesmo dentro do "padrão". Exige o manual de integração específico da
   prefeitura, que a Semec anunciou e que precisa ser obtido.
6. **Eventos** (`AnexoII`): cancelamento, substituição, manifestação do tomador.
7. **Tabelas oficiais**: `ANEXO_A` (municípios IBGE), `ANEXO_B` (NBS e lista de serviço
   nacional), `ANEXO_C` (INDOP IBS/CBS). São planilhas oficiais, ainda não incorporadas.

## Decisão de escopo

**Não implementar a emissão agora.** Os motivos:

- O caminho que a jurisdição deste projeto usa (Porto Velho, municipal/ABRASF) **depende de
  um manual que ainda não foi obtido** — e o próprio município anunciou que publicaria uma
  Nota Técnica com as orientações do novo leiaute.
- O caminho nacional está documentado e verificável, mas serviria hoje **só ao MEI** em
  Porto Velho — público que não usa ERP.
- Implementar o nacional "porque tem XSD" produziria código completo e sem usuário: o
  formato de gap que este projeto trata como pior que bug.

O que **sim** se faz enquanto isso, e já se fez: as peças **puras e comuns aos dois
caminhos** — identificadores, e depois as tabelas oficiais e os tipos do leiaute. Elas
valem qualquer que seja o caminho escolhido, e são verificáveis contra fonte primária hoje.

## Fontes

- **XSD oficiais**: `NFSe-ESQUEMAS_XSD-v1.01-20260209.zip`, `gov.br/nfse` → Documentação
  Técnica → Documentação Atual. Baixados e lidos localmente.
- **Manual dos Contribuintes — Emissor Público (API)**, v1.2, out/2025, `gov.br/nfse`.
- **Manual dos Municípios — APIs ADN**, v1.2, out/2025.
- **Semec/Prefeitura de Porto Velho** — nota sobre a integração ao Sistema Nacional e a
  manutenção do emissor próprio.
- Anexos oficiais **A** (municípios/países), **B** (NBS/lista de serviço), **C**
  (INDOP IBS/CBS), **I** (leiaute DPS/NFS-e), **II** (eventos) — identificados, ainda não
  incorporados.
