# ECF: o arquivo de importação e o Bloco 0 (dicionário do Manual do Leiaute 12)

Reescrito em **2026-10-26** a partir da leitura direta do Manual de Orientação do Leiaute 12 da ECF (ver [`ecf-fontes.md`](ecf-fontes.md)). A versão anterior deste documento, baseada em documentação de ERP, dizia que `0010`/`0020`/`0021` ficariam de fora "por não haver valor padrão seguro" e que os valores de `0000` "não estão catalogados". Os dois pontos se resolvem na fonte: o **conjunto de valores válidos está no manual**, e a ausência de padrão seguro é justamente o motivo de a empresa precisar **responder** cada pergunta (a change `finalizar-ecf` trata disso com uma configuração explícita).

Páginas citadas são as do manual (621 páginas). Nome do arquivo no manual: `Manual_ECF_Leiaute_12_20_05_2026_AC_2025_SIT_ESP_2026.pdf`.

## O arquivo mínimo de importação

Na tabela 4.2 (p. 42-57) a "obrigatoriedade de entrada" é a do arquivo importado para o PVA. Para os blocos que o app gera:

| Registro | Entrada | Ocorrência | Observação |
|---|---|---|---|
| `0000` | O | 1 | p. 60 |
| `0001` | O | 1 | p. 69 |
| `0010` | O | 1 | p. 70 |
| `0020` | O | 1 | p. 80 |
| `0021` | F | 0:1 | só com `0020.IND_PJ_HAB` = `S`, p. 95 |
| `0030` | O | 1 | p. 100 |
| `0035` | F | 0:N | SCP: **não gerado** |
| `0930` | F | 1:N (até 2) | signatários, p. 103 |
| `0990` | O | 1 | p. 107 |
| `C001`, `C990` | O | 1 | **bloco preenchido pelo PVA**; a empresa não preenche (p. 108) |
| `E001`, `E990` | O | 1 | idem (p. 121) |
| `9001`, `9900`, `9990`, `9999` | O | | Bloco 9, calculado |

`J` a `Y` são facultativos na entrada. `L100`, `L300`, `P100`, `P150`, `U100` e `U150` **não devem** constar no arquivo de quem recupera a ECD (seção 1.12, p. 16).

## Formato do arquivo (seção 2.2 e 2.3, p. 31-33)

Texto ASCII **ISO‑8859‑1 (Latin‑1)**; cada registro numa linha, começando e terminando em `|` (caractere 124), com **CR LF** ao fim de **todas** as linhas; campo vazio é `||`; alfanumérico sem `|` nem caracteres de controle 0-31, até 255 caracteres salvo indicação; numérico com vírgula decimal e sem separador de milhar; **data `ddmmaaaa`**.

## Registro `0000` (p. 60-68), 15 campos

| # | Campo | Tipo/tam. | Valores | Obrig. |
|--:|---|---|---|---|
| 1 | `REG` | C 4 | `0000` | sim |
| 2 | `NOME_ESC` | C 4 | texto fixo **`LECF`** | sim |
| 3 | `COD_VER` | C 4 | `0012` para o ano-calendário 2025 e situações especiais de 2026 | sim |
| 4 | `CNPJ` | C 14 | CNPJ do declarante (sócio ostensivo, no caso de SCP) | sim |
| 5 | `NOME` | C | nome empresarial | sim |
| 6 | `IND_SIT_INI_PER` | N 1 | `0` regular (início em 1º/jan); `1` abertura; `2` fusão ou cisão total; `3` mudança de qualificação; `4` início de obrigatoriedade no ano (exclusão do Simples); `5` desenquadramento de imune/isenta; `6` incorporação ou remanescente de cisão parcial; `7` retorno de empresa inativa | sim |
| 7 | `SIT_ESPECIAL` | C 1 | `0` normal; `1` extinção; `2` fusão; `3` incorporação/incorporada; `4` incorporação/incorporadora; `5` cisão total; `6` cisão parcial; `7` mudança de qualificação; `8` desenquadramento de imune/isenta; `9` inclusão no Simples | sim |
| 8 | `PAT_REMAN_CIS` | N 8,4 | 0 a 100; só com `SIT_ESPECIAL` = `6` | não |
| 9 | `DT_SIT_ESP` | N 8 | data; obrigatória se `SIT_ESPECIAL` ≠ `0`, proibida se `0` | não |
| 10 | `DT_INI` | N 8 | maior que 01/01/2014; igual a 01/01/AAAA se `IND_SIT_INI_PER` = `0` | sim |
| 11 | `DT_FIN` | N 8 | mesmo ano de `DT_INI`; 31/12 se normal; `DT_SIT_ESP` para `SIT_ESPECIAL` 1 a 6; `DT_SIT_ESP − 1` para 7 a 9 | sim |
| 12 | `RETIFICADORA` | C 1 | **`S`** retificadora; **`N`** original; **`F`** original com mudança de forma de tributação | sim |
| 13 | `NUM_REC` | C 40 | recibo (hashcode) da ECF anterior; obrigatório se `RETIFICADORA` ∈ {`S`,`F`}, proibido se `N` | não |
| 14 | `TIP_ECF` | N 1 | `0` não participante de SCP; `1` sócio ostensivo de SCP; `2` ECF da SCP | sim |
| 15 | `COD_SCP` | C 14 | CNPJ da SCP; obrigatório se `TIP_ECF` = `2`, proibido nos demais; diferente de `CNPJ` | não |

Exemplo do manual: `|0000|LECF|0011|11111111000191|EMPRESA TESTE|0|0|||01012025|31122025|N||0||`.

## Registro `0001` (p. 69)

`REG` = `0001`; `IND_DAD` (N 1): `0` bloco com dados, `1` sem dados. Mesma forma de `C001`, `E001`, `9001`.

## Registro `0010` (p. 70-79), 13 campos

| # | Campo | Valores | Obrig. |
|--:|---|---|---|
| 1 | `REG` | `0010` | sim |
| 2 | `HASH_ECF_ANTERIOR` | C 40; "preenchido automaticamente pelo sistema" | não |
| 3 | `OPT_REFIS` | `S`, `N` | sim |
| 4 | `FORMA_TRIB` | `1` Lucro Real; `2` Real/Arbitrado; `3` Presumido/Real; `4` Presumido/Real/Arbitrado; `5` Presumido; `6` Arbitrado; `7` Presumido/Arbitrado; `8` Imune; `9` Isenta; `10` TEF (futebol) | sim |
| 5 | `FORMA_APUR` | `T` trimestral, `A` anual; proibido para imune/isenta | condicional |
| 6 | `COD_QUALIF_PJ` | `01` em geral; `02` sistema financeiro; `03` seguradoras e afins; `04` SAF; não preencher para imune/isenta | condicional |
| 7 | `FORMA_TRIB_PER` | C 4, um caractere por trimestre: `0` fora do período; `R` real; `P` presumido; `A` arbitrado; `E` real por estimativa; `S` TEF/SAF; obrigatório salvo imune/isenta; "o `P` aparece primeiro" | condicional |
| 8 | `MES_BAL_RED` | C 12, um por mês: `0`, `E` receita bruta, `B` balanço/balancete de redução | condicional |
| 9 | `TIP_ESC_PRE` | `C` obrigada à ECD ou entrega facultativa **com recuperação**; `L` não obrigada | condicional (Presumido, imune, isenta) |
| 10 | `TIP_ENT` | N 2: `01` assistência social; `02` educacional; `03` sindicato de trabalhadores; `04` associação civil; `05` cultural; `06` EFPC; `07` filantrópica; `08` sindicato; `09` recreativa; `10` científica; `11` poupança e empréstimo; `12` EAPC sem fins lucrativos; `13` Fifa; `14` CIO; `15` partidos; `99` outras. Obrigatório para `FORMA_TRIB` 8 e 9 | condicional |
| 11 | `FORMA_APUR_I` | `A`, `T`, `D` (imune/isenta) | condicional |
| 12 | `APUR_CSLL` | `A`, `T`, `D` (imune/isenta) | condicional |
| 13 | `IND_REC_RECEITA` | N 1: `1` regime de caixa; `2` regime de competência (Presumido) | condicional |

Exemplo do manual: `|0010||N|1|T|01|RRRR||||||1|`. O manual cita explicitamente que, **com regime de competência**, o Presumido deve informar `TIP_ESC_PRE` = `C` (obrigada à ECD).

**Observação sobre `TIP_ENT` = `16` (saúde)**: o código `16` não está na lista de `0010.TIP_ENT` (que termina em `99`). A seção 1.4 e o `0020` falam em `TIP_ENT` = `16 – Saúde` ao tratar do CEBAS, mas a tabela do campo no `0010` **não lista o `16`**. É mais uma inconsistência interna do manual; ver a seção "Inconsistências" abaixo.

## Registro `0020` (p. 80-94), 32 campos

`REG`; `IND_ALIQ_CSLL` (`1` 9%; `3` 20%; `4` 15%; `7` 9%-12%; `8` 15%-17,5%); `IND_QTE_SCP` (N 3); e 27 indicadores `S`/`N`, nesta ordem: `IND_ADM_FUN_CLU`, `IND_PART_CONS`, `IND_OP_EXT`, `IND_OP_VINC`, `IND_PJ_ENQUAD`, `IND_PART_EXT`, `IND_ATIV_RURAL`, `IND_LUC_EXP`, `IND_RED_ISEN`, `IND_FIN`, `IND_PART_COLIG`, `IND_REC_EXT`, `IND_ATIV_EXT`, `IND_PGTO_EXT`, `IND_E-COM_TI`, `IND_ROY_REC`, `IND_ROY_PAG`, `IND_REND_SERV`, `IND_PGTO_REM`, `IND_INOV_TEC`, `IND_CAP_INF`, `IND_PJ_HAB`, `IND_POLO_AM`, `IND_ZON_EXP`, `IND_AREA_COM`, `IND_PAIS_A_PAIS`, `IND_DEREX`; e, por fim, `POSSUI_CEBAS` (`S`/`N`, só para entidade imune/isenta de assistência social, educação ou saúde) e `CEBAS` (número do certificado, obrigatório se `POSSUI_CEBAS` = `S`).

Exemplo do manual (32 campos): `|0020|1|0|N|N|S|N|N|S|N|N|N|N|S|N|S|N|N|N|N|N|N|N|N|N|N|N|N|N|N|S|123456789|`.

Regras de coerência relevantes (p. 91-93), todas `Erro` no PVA: `IND_OP_VINC` = `N` se `IND_OP_EXT` = `N`; imune/isenta exige `IND_OP_EXT`, `IND_PART_EXT`, `IND_INOV_TEC`, `IND_CAP_INF`, `IND_POLO_AM`, `IND_ZON_EXP`, `IND_AREA_COM` = `N`; Presumido sem Refis exige `IND_PART_EXT` = `N`; `IND_QTE_SCP` preenchido só se `TIP_ECF` = `1` e igual ao número de `0035`.

## Registro `0021` (p. 95-99), 17 indicadores `S`/`N`

Só existe se `0020.IND_PJ_HAB` = `S`, e então pelo menos um indicador deve ser `S`. Ordem: `IND_REPES`, `IND_RECAP`, `IND_PADIS`, `IND_REIDI`, `IND_RECINE`, `IND_RETID`, `IND_OLEO_BUNKER`, `IND_REPORTO`, `IND_RET_II`, `IND_RET_PMCMV`, `IND_RET_EEI`, `IND_EBAS`, `IND_REPETRO_INDUSTRIALIZACAO`, `IND_REPETRO_NACIONAL`, `IND_REPETRO_PERMANENTE`, `IND_REPETRO_TEMPORARIO`, `IND_REDATA`.

## Registro `0030` (p. 100-101), 12 campos

`REG`; `COD_NAT` (N 4, natureza jurídica, **obrigatório**); `CNAE_FISCAL` (N 7, a atividade de maior faturamento, **obrigatório**); `ENDERECO` (C 150, obrigatório); `NUM` (C 6, obrigatório); `COMPL` (C 50, não); `BAIRRO` (C 50, obrigatório); `UF` (C 2, obrigatório); `COD_MUN` (C 7, obrigatório); `CEP` (C 8, obrigatório); `NUM_TEL` (N 15, DDD + número, não); **`EMAIL` (C 115, obrigatório)**, validado: sem espaço, `@` com caractere antes e depois e, depois do `@`, um ponto seguido de 2 a 4 letras.

Exemplo: `|0030|2046|6204000|RUA TESTE|1234|BLOCO Z SALA 301|BAIRRO ECF|DF|5300108|71000000|6133333333|testeecf@ecf.gov.br|`.

## Registro `0930` (p. 103-106), 7 campos, facultativo na entrada

`REG`; `IDENT_NOM` (obrigatório); `IDENT_CPF_CNPJ` (C 11 ou 14; 11 para contador); `IDENT_QUALIF` (C 3, obrigatório); `IND_CRC` (obrigatório para contador `900`); `EMAIL` (obrigatório); `FONE` (C 14, obrigatório). Até 2 ocorrências; no mínimo uma `900` (contador) e uma diferente de `900`, **salvo** imune/isenta que não entrega ECD (basta o representante legal). Códigos de qualificação listados: `203`, `204`, `205`, `206`, `207`, `220`, `222`, `223`, `226`, `309`, `312`, `313`, `315`, `401`, `801`, `900`, `999` (a tabela de descrições está desalinhada no PDF; o projeto só nomeia `900` como contador, pela regra do manual).

## Bloco 9 (p. 614-617)

`9001` (`IND_DAD`); `9900` (`REG_BLC`, `QTD_REG_BLC`, `VERSAO`, `ID_TAB_DIN`; um por tipo de registro, **inclusive do próprio `9900`**; `VERSAO` e `ID_TAB_DIN` só para registros dinâmicos e hoje não obrigatórios); `9990` (`QTD_LIN` do Bloco 9 — **conta o `9999`**, como fecha o exemplo do manual, `|9990|46|` = 1 + 43 + 1 + 1; a EFD deste projeto usa a convenção oposta e nenhuma foi confrontada com o PVA); `9999` (`QTD_LIN` do arquivo todo). Exemplo: `|9900|0000|1|||`, `|9900|9900|43|||`, `|9999|8007|`.

## Inconsistências internas do manual (não são bugs do projeto)

1. `0000.IND_SIT_INI_PER`: a coluna "valores válidos" diz `[0;1;2;3;4]`, a descrição lista `0` a `7`. O projeto aceita `0`-`7` e deixa o PVA decidir.
2. `0000.COD_VER`: o exemplo usa `0011`, o comentário do exemplo diz `0009`, e a observação do campo diz `0012` para o ano-calendário 2025.
3. `0021`: a tabela traz 17 indicadores; o exemplo, 16 valores (falta `IND_REDATA`, o mais novo).
4. `0020`: a tabela de regras numera `CEBAS` como campo 30; na tabela de campos ele é o 32.
5. `0010.TIP_ENT`: a lista não tem o `16 – Saúde` que a seção 1.4 e o `0020` citam.
6. `0930`: a tabela de códigos de qualificação perdeu o alinhamento entre código e descrição no PDF.
7. `0930`: o exemplo tem telefone com 11 dígitos na linha e 10 no comentário.

## Arquivos

- `erpnext_brasil/contabil/ecf_bloco_0.py` — `0000`, `0001`, `0030`, `0990`.
- `erpnext_brasil/integracao/ecf_dados_empresa.py` — lê `Company`/`Address` para `0000` e `0030` (campos `Company.br_natureza_juridica`, `Address.bairro` e `Address.numero_endereco`; ver a história no histórico do arquivo).
