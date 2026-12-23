# ECF — fontes primárias lidas e o que elas mudam

Levantamento de **2026-10-26** para a change `finalizar-ecf` (tarefas 1.1, 1.2 e 1.4). Os arquivos vêm do portal oficial `sped.rfb.gov.br` (por HTTP; o HTTPS do portal não responde), foram baixados para um diretório novo, fora do repositório, e o texto lido é o do disco. É a primeira vez que este projeto lê o Manual da ECF na fonte: até aqui os documentos de ECF se apoiavam em busca agregada e em documentação de ERP (Senior).

## Arquivos

| Arquivo | Origem | Tamanho | SHA-256 |
|---|---|---:|---|
| `Manual_ECF_Leiaute_12_20_05_2026_AC_2025_SIT_ESP_2026.pdf` | `http://sped.rfb.gov.br/arquivo/download/8003` (item 8003, "Manual da ECF - Versão em .pdf - Leiaute 12", atualização 20/05/2026) | 6.410.931 B, 621 páginas | `7216ec2bd62de7d45e5b019298be2420d08c2a3c6ade3646a053412937e95265` |
| `Tabelas_Dinamicas_ECF_Leiaute_12_28_05_2026_AC_2025_SIT_ESP_2026.xlsx` | `http://sped.rfb.gov.br/arquivo/download/8002` (item 8002, "Tabelas Dinâmicas e Planos de Contas Referenciais - Leiaute 12", atualização 28/05/2026) | 1.724.077 B | `366b8d9030a04e9f6203b6ae29ace49d3ffa3fa0c1f5a7a18b0c967b9a5a3cac` |

O manual é o "Anexo ao Ato Declaratório Executivo Cofis nº 02/2026". Vale para o **ano-calendário 2025** e para **situações especiais de 2026**; o `COD_VER` do `0000` é `0012` para esses casos. A pasta de manuais do portal (`pasta/show/1644`) lista também os leiautes 1 a 11 e o arquivo em Word.

Fontes secundárias que apontam para o mesmo material: notícias sobre o programa da ECF `12.1.6` e sobre uma atualização de julho de 2026 que, segundo veículos de terceiros, acrescentaria registros do Bloco `S` (referências à LC 224/2025 e à IN RFB 2.305/2025). **A seção 1.32 do manual (LC 224 e IN 2.305) não foi lida nesta rodada** e o manual baixado é de maio/2026, anterior a essa suposta atualização: conferir no portal se saiu versão mais nova antes de gerar arquivo real.

## O que o manual estabelece (e o projeto não sabia)

### 1. Quem entrega (seção 1.1, primária)

"São obrigadas ao preenchimento da ECF **todas as pessoas jurídicas, inclusive imunes e isentas**, sejam elas tributadas pelo lucro real, lucro arbitrado ou lucro presumido, **exceto**: (I) optantes do Simples Nacional; (II) **os órgãos públicos, as autarquias e as fundações públicas**; (III) as que não tenham efetuado **qualquer** atividade operacional, não operacional, patrimonial ou financeira durante **todo** o ano-calendário." A inatividade é **anual**: "não existe inatividade mensal" (seção 1.30). A entrega é no último dia útil de julho do ano seguinte. Isso confirma, em fonte primária, a regra de aplicabilidade proposta pela change.

### 2. Imunes e isentas continuam obrigadas (seção 1.4)

A partir do ano-calendário 2015, todas. As desobrigadas do IRPJ e da CSLL e que **não** entregam ECD preenchem só `0000`, `0010`, `0020`, `0030`, `0930`, `X390` (origem e aplicação de recursos) e `Y612` (rendimentos de dirigentes). As que entregam ECD preenchem também os Blocos `C`, `E`, `J`, `K` e `U`, recuperados da ECD. No leiaute 12, entidades de **saúde** (`TIP_ENT` = `16`), assistência social (`01`) e educacional (`02`) informam `POSSUI_CEBAS` e, se tiverem, o `CEBAS`. **Isso contradiz o requisito da change** de "tratar entidade imune como no Lucro Real": o tratamento é o do Bloco `U` (e `X390`/`Y612`), não o dos Blocos `L`, `M` e `N`.

### 3. O PVA recupera e calcula; o arquivo importado é mínimo (seções 1.3, 1.12 e 4.1/4.2)

- **A ECD não é importada, é recuperada.** O programa da ECF (PVA) recupera da ECD transmitida (ativa na base do SPED) o plano de contas, o mapeamento referencial, os saldos e os centros de custo (Bloco `C`), e calcula o Bloco `E`. A recuperação é **obrigatória** para Lucro Real e para Presumido/imunes obrigados à ECD (nesses casos `0010.TIP_ESC_PRE` = `C`); para Presumido/imune sem ECD, `TIP_ESC_PRE` = `L` e os Blocos `C`, `E`, `J` e `K` não são preenchidos.
- **A ECF anterior também é recuperada** para o Lucro Real (`0010.FORMA_TRIB` = `1`, quando `DT_INI` ≠ 01/01/2014 e `IND_SIT_INI_PER` = `0`, `3` ou `6`), pelo `0010.HASH_ECF_ANTERIOR`. Os **saldos finais da Parte B do e-Lalur/e-Lacs vêm de lá**: "haverá o batimento de saldos de um ano para outro" (seção 1.1).
- **Para quem recupera a ECD, o arquivo de importação NÃO deve conter** `L100`/`L300` (Lucro Real), `P100`/`P150` (Presumido) nem `U100`/`U150` (imunes e isentas): "caso sejam importados, os valores não serão calculados pelo programa da ECF" (seção 1.12).
- **Obrigatoriedade de entrada × saída (seção 4.2).** "Entrada" é o que o arquivo importado precisa ter; "Saída" é o que o PVA exige no arquivo a transmitir. Para os Blocos `J` a `P`, quase todo registro é **facultativo na entrada** (`F`) e obrigatório condicional na saída (`OC`): o PVA calcula e o usuário completa. Obrigatórios na entrada: `0000`, `0001`, `0010`, `0020`, `0030`, `0990` e as aberturas e encerramentos dos blocos.

**Consequência direta para o projeto**: o arquivo que o app deve gerar é de **importação para o PVA**, não o arquivo final de transmissão. O que valia a pena automatizar e agora está claro: o Bloco `0` correto, e, como facultativos úteis, `J`/`K` (para quem não recupera a ECD) e os **lançamentos de entrada** do Lucro Real e do Presumido (adições, exclusões, compensações, receita por atividade). Calcular `L100`, `L300`, `P100`, `P150` ou o IRPJ/CSLL no app seria **divergir do PVA**, que é a autoridade desses cálculos. O plano original da change previa calcular tudo isso; ver `openspec/changes/archive/2026-12-23-finalizar-ecf` (revisado).

## Defeitos do código atual que a leitura da fonte revelou

`erpnext_brasil/contabil/ecf_bloco_0.py` foi escrito a partir de fonte secundária e diverge do manual:

| Onde | Código atual | Manual (registro `0000`) |
|---|---|---|
| `NOME_ESC` | `"ECF"` | texto fixo **`LECF`**, 4 caracteres |
| `RETIFICADORA` (padrão da dataclass) | `"0"` | valores válidos **`S`**, **`N`** ou **`F`**; o padrão correto é `N` |
| `SIT_ESPECIAL` (padrão) | `""` | **obrigatório**; `0` é "normal" |
| `COD_VER` | texto livre | `0012` para o ano-calendário 2025 e situações especiais de 2026 |
| `IND_SIT_INI_PER`, `SIT_ESPECIAL`, `TIP_ECF` | texto livre, "não catalogados" | `0`–`7` (o campo "valores válidos" do próprio manual lista só `0`–`4`, mas a descrição traz até `7`: divergência **interna do manual**), `0`–`9` e `0`–`2` |

Um arquivo gerado hoje com os padrões do código seria recusado pelo PVA. Correção prevista nas tarefas do grupo 4 da change.

## O que ainda não foi lido

Registros `0010`, `0020`, `0030`, `0930` (campos e regras), as seções 1.31 (indicador de situação de início de período) e 1.32 (LC 224/2025 e IN RFB 2.305/2025), o dicionário dos Blocos `J` e `K`, as tabelas dinâmicas (XLSX) e os percentuais de presunção do Bloco `P`. Cada um entra no seu documento quando a tarefa correspondente for executada.

## Conferência de versão e seções 1.31/1.32 (2026-10-26)

- **Portal** (`http://sped.rfb.gov.br/pasta/show/1644`, baixado em 2026-10-26): a pasta lista, para o Leiaute 12, o
  manual de **20/05/2026** e as tabelas dinâmicas de **28/05/2026** — as mesmas versões usadas aqui (os nomes dos
  arquivos baixados trazem essas datas). Não há manual nem tabela mais nova, e não há Leiaute 13.
- **Fonte secundária divergente**: um tópico do fórum do projeto ACBr fala em atualização do manual de julho/2026 com
  novos registros do Bloco S. Não aparece no portal; como o Bloco S (TEF/SAF) já está fora do escopo, não muda nada
  do que este projeto gera. Reconferir o portal antes de uso real.
- **Seção 1.31** (`IND_SIT_INI_PER`, p. 28-29): lista `0` a `7` com a descrição de cada situação, o que confirma a
  decisão de `ecf_bloco_0.INDICADORES_DE_INICIO` aceitar `0`-`7` (a coluna "valores válidos" do leiaute lista só
  `0`-`4`). O `1` (abertura) é conferido pelo PVA contra a data de abertura do CNPJ; o `7` exige que a inatividade
  anterior tenha sido declarada (DCTF Inativa ou equivalente) — responsabilidade do contribuinte, não verificável aqui.
- **Seção 1.32** (LC 224/2025 e IN RFB 2.305/2025, p. 29): lucro real como regime padrão; no Lucro Presumido, a partir
  de 2026, acréscimo de 10% nos percentuais de presunção para receita bruta acima de R$ 5 milhões (item XII do
  Bloco P); alíquotas transitórias da CSLL de 12% e 17,5% — já refletidas nas opções `7` e `8` de `IND_ALIQ_CSLL`
  do `0020`. Nenhuma regra nova afeta o arquivo de importação gerado; o cálculo é do PVA.
