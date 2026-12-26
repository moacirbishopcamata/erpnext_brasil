# CT-e e MDF-e: os modais aquaviário, aéreo e ferroviário no leiaute

Levantamento de **2026-10-26** para a change `nfse-e-modais-de-transporte` (tarefa 1.4). Cada arquivo XSD abaixo foi baixado para um diretório novo, fora do repositório, e **lido inteiro do disco**. Complementa `docs/cte-modal-rodoviario.md` e `docs/mdfe-estado.md`.

## Fonte e nível de confiança

**Secundária.** Os links de download do Portal Nacional do CT-e e do MDF-e (`dfe-portal.svrs.rs.gov.br`) são montados por JavaScript e não foi possível baixar o pacote oficial por aqui. Os arquivos vêm do espelho `nfephp-org/sped-cte` (`schemes/PL_CTe_400`) e `nfephp-org/sped-mdfe` (`schemes/PL_MDFe_300b`), que reproduzem os pacotes oficiais; os tamanhos de cada arquivo bateram com a listagem do espelho. **O espelho pode estar atrás do portal**: a página de documentos do CT-e lista pacotes mais novos (NT 2026.002 e NT 2026.004 RTC, esta de 2026-10-15) e a do MDF-e lista "Schemas NT 2025.001 v 1.04" (2026-04-25), e não confirmei que os grupos de modal ficaram intactos neles. Antes de a emissão sair do ambiente de teste, conferir os grupos de modal contra o pacote do portal (tarefa de fechamento).

| Arquivo | Bytes | SHA-256 (16 primeiros) |
|---|---:|---|
| `cte/cteModalAquaviario_v4.00.xsd` | 7.868 | `606686017e7b79d7` |
| `cte/cteModalAereo_v4.00.xsd` | 11.173 | `c383586a73ae8e8c` |
| `cte/cteModalFerroviario_v4.00.xsd` | 8.583 | `d9de99d222d6a7c8` |
| `cte/cteModalRodoviario_v4.00.xsd` (referência) | 4.259 | `f7f80a8cbbeb62ce` |
| `mdfe/mdfeModalAquaviario_v3.00.xsd` | 10.665 | `e4e9aed52a840b49` |
| `mdfe/mdfeModalAereo_v3.00.xsd` | 3.396 | `1970a5856433f991` |
| `mdfe/mdfeModalFerroviario_v3.00.xsd` | 5.378 | `60b5f42717c05331` |

Cada modal é um elemento raiz próprio (`aquav`, `aereo`, `ferrov`) que entra dentro de `infModal` (CT-e: `infCTeNorm/infModal`, com o atributo `versaoModal`; MDF-e: `infMDFe/infModal`, com `versaoModal`). Tipos comuns: `TDec_1302` (13 inteiros e 2 decimais), `TContainer` (`[A-Z0-9]+`, 1 a 20), `TString` (texto sem espaço nas pontas), `TData` (`AAAA-MM-DD`).

## CT-e 4.00

### Aquaviário (`aquav`)

| Campo | Obrigatório | Regra |
|---|---|---|
| `vPrest` | sim | `TDec_1302`, base de cálculo do AFRMM |
| `vAFRMM` | sim | `TDec_1302`, adicional de frete para renovação da marinha mercante |
| `xNavio` | sim | texto, 1 a 60 |
| `balsa/xBalsa` | até 3 | texto, 1 a 60 |
| `nViag` | não | `[1-9][0-9]{0,9}` |
| `direc` | sim | `N`, `S`, `L` ou `O` |
| `irin` | sim | texto, 1 a 10 ("Irin do navio sempre deverá ser informado") |
| `detCont` | 0..n | `nCont` (`TContainer`); `lacre/nLacre` até 3 (1 a 20); `infDoc` com **escolha** entre `infNF` (série 1 a 3, número 1 a 20, `unidRat` opcional) e `infNFe` (`chave` de 44 dígitos); só para redespacho intermediário e serviço vinculado a multimodal |
| `tpNav` | não | `0` interior, `1` cabotagem |

### Aéreo (`aereo`)

| Campo | Obrigatório | Regra |
|---|---|---|
| `nMinu` | não | `[0-9]{9}`, número da minuta |
| `nOCA` | não | `[0-9]{11}`, número operacional do conhecimento aéreo (3 do operador IATA + 7 de série + 1 dígito verificador módulo 7) |
| `dPrevAereo` | sim | `TData`, data prevista de entrega |
| `natCarga/xDime` | não | texto, 5 a 14, formato `1234X1234X1234` em cm; se impossível, a cubagem vai em `infQ` |
| `natCarga/cInfManu` | 0..n | `01` a `15` e `99` (animal vivo, artigo perigoso, gelo seco, baterias de lítio por seção de instrução de embalagem…) |
| `tarifa/CL` | sim | `M` mínima, `G` geral, `E` específica |
| `tarifa/cTar` | não | texto, 1 a 4 |
| `tarifa/vTar` | sim | `TDec_1302`, valor da tarifa por kg |
| `peri` | 0..n | produto perigoso: `nONU` (`[0-9]{4}` ou `ND`), `qTotEmb` (1 a 20, **volumes**, não ULD/pallet/contêiner), `infTotAP/qTotProd` (`TDec_1104`) e `infTotAP/uniAP` (`1` kg, `2` kg bruto, `3` litros, `4` TI radioativo, `5` unidades) |

### Ferroviário (`ferrov`)

| Campo | Obrigatório | Regra |
|---|---|---|
| `tpTraf` | sim | `0` próprio, `1` mútuo, `2` rodoferroviário, `3` rodoviário |
| `trafMut` | não (pelo leiaute) | `respFat` (`1` origem, `2` destino), `ferrEmi` (`1`/`2`), `vFrete` (`TDec_1302`), `chCTeFerroOrigem` (chave de 44, opcional), `ferroEnv` 0..n com `CNPJ` (zeros se a ferrovia não tem CNPJ), `cInt`, `IE`, `xNome` e `enderFerro` (`TEnderFer`: logradouro, número, complemento, bairro, `cMun`, `xMun`, `CEP`, `UF`) |
| `fluxo` | sim | texto, 1 a 10, número identificador do contrato com o cliente |

A obrigatoriedade condicional de `trafMut` quando `tpTraf = 1` (tráfego mútuo) **não está no XSD**: é regra de validação do MOC. As regras G029 a G032 (rejeições 582, 583, 584 e 842) foram lidas em 2026-12-26 na transcrição de `buscadorncm.com.br/cte/rejeicoes`, fonte **secundária**; o manual oficial não foi lido. Estão em `fiscal/cte_ferroviario.py`.

## MDF-e 3.00b

### Aquaviário (`aquav`)

| Campo | Obrigatório | Regra |
|---|---|---|
| `irin` | sim | texto, 1 a 10 |
| `tpEmb` | sim | `[0-9]{2}`, tabela de tipo de embarcação do Ministério dos Transportes |
| `cEmbar` | sim | texto, 1 a 10 |
| `xEmbar` | sim | texto, 1 a 60 |
| `nViag` | **sim** | `[1-9][0-9]{0,9}` (no CT-e é opcional) |
| `cPrtEmb`, `cPrtDest` | sim | texto, 1 a 5, tabela de portos do Ministério dos Transportes |
| `prtTrans` | não | texto, 1 a 60 |
| `tpNav` | não | `0` interior, `1` cabotagem |
| `infTermCarreg` | 0..5 | `cTermCarreg` (1 a 8), `xTermCarreg` (1 a 60) |
| `infTermDescarreg` | 0..5 | `cTermDescarreg` (1 a 8), `xTermDescarreg` (1 a 60) |
| `infEmbComb` | 0..30 | comboio: `cEmbComb` (1 a 10), `xBalsa` (1 a 60) |
| `infUnidCargaVazia` | 0..n | `idUnidCargaVazia` (`TContainer`), `tpUnidCargaVazia` (`1` contêiner, `2` ULD, `3` pallet, `4` outros) |
| `infUnidTranspVazia` | 0..n | `idUnidTranspVazia` (`TContainer`), `tpUnidTranspVazia` (`1` caminhão-trator, `2` reboque/carreta) |
| `MMSI` | não | `[0-9]{9}`, Maritime Mobile Service Identity (Anatel) |

### Aéreo (`aereo`)

`nac` (marca de nacionalidade, 1 a 4), `matr` (matrícula, 1 a 6), `nVoo` (5 a 9, formato `AB1234`), `cAerEmb` e `cAerDes` (3 a 4, IATA, ou OACI se faltar), `dVoo` (`TData`). Todos obrigatórios.

### Ferroviário (`ferrov`)

`trem` obrigatório: `xPref` (prefixo, 1 a 10), `dhTrem` (UTC, opcional), `xOri` e `xDest` (sigla da estação, 1 a 3), `qVag` (`[1-9][0-9]{0,2}`). `vag` 1..n: `pesoBC` e `pesoR` (`TDec_0303`, toneladas), `tpVag` (3, opcional), `serie` (3), `nVag` (`[1-9][0-9]{0,7}`), `nSeq` (`[1-9][0-9]{0,2}`, opcional), `TU` (`TDec_0302_0303`, tonelada útil).

## De onde vêm os dados do aquaviário (0.259.0)

A seção "Transporte aquaviário" aparece na fatura de transporte e no `Shipment` quando o modal é Aquaviário
(`setup/campos_aquaviario.py`, lidos por `integracao/modal_aquaviario.py`). No `Shipment`, o modal é um campo novo; vazio
continua rodoviário. O RNTRC, o veículo e o motorista não são pedidos no aquaviário.

- **AFRMM**: a base e o valor são informados, e não calculados. Zero só vai ao CT-e com "Sem AFRMM" marcado, para o campo
  esquecido não virar declaração de zero. É escolha do projeto: o leiaute aceita zero.
- **Balsas**: a tabela `Balsa do Comboio` serve aos dois documentos. O CT-e leva até 3, só com o nome; o MDF-e, até 30, com o
  código.
- **Troca de modal**: o que ficou preenchido do outro modal não é lido nem enviado.

## De onde vêm os dados do aéreo (0.261.0)

A seção "Transporte aéreo" segue o molde do aquaviário (`setup/campos_aereo.py`, `integracao/modal_aereo.py`). Aeronave, veículo
e RNTRC do rodoviário não se misturam.

- **Dimensões ou cubagem**: sem `xDime`, a carga tem de estar em m³. É regra da documentação do XSD, que o esquema não cobra. A
  fatura tem uma quantidade só, então quem informa a cubagem não informa o peso.
- **Conhecimento aéreo**: o verificador do `nOCA` é conferido (resto da série por 7).
- **Tarifa zero** só passa na tarifa mínima. É escolha do projeto.
- **Manuseio**: os códigos 06, 07, 08, 09 e 99 mandam detalhar em observações (`compl/xObs`), que o app não gera. São recusados
  com o motivo, e a tela não os oferece.
- **Artigos perigosos**: a tabela não substitui a declaração do expedidor nem os outros documentos exigidos.

## De onde vêm os dados do ferroviário (0.262.0)

A seção "Transporte ferroviário" segue o mesmo molde (`setup/campos_ferroviario.py`, `integracao/modal_ferroviario.py`).

- **Tráfego mútuo**: os campos só aparecem, e só são lidos, com esse tipo de tráfego. A ferrovia de origem que fatura também
  emite; quando a de destino fatura, a chave do CT-e da origem é obrigatória.
- **Ferrovias envolvidas**: nome, CNPJ, inscrição estadual e endereço vêm do `Supplier`. Ferrovia sem CNPJ vai com zeros, só
  quando marcada na linha.
- **Vagões**: a tabela traz só os carregados, e `qVag` é o tamanho dela. É leitura do projeto da documentação do XSD. Pesos em
  toneladas; abaixo de 1, o MDF-e aceita 2 casas.
- **Liberação do trem**: sai com o fuso do site, que tem de ser de hora cheia. O fuso padrão do Frappe (`Asia/Kolkata`) é
  recusado.

## Conformidade ao esquema

`python -X utf8 scripts/conferir_transporte_no_xsd.py` monta, assina com um certificado autoassinado e valida o **documento
inteiro** no esquema geral e o grupo do modal no esquema dele, sem ignorar erro nenhum. Os casos são os de
`tests/test_transporte_assinado.py`; a suíte e o bench conferem a assinatura, e o esquema depende de rede. O CT-e é conferido no
pacote `PL_CTe_400_RTC` e o MDF-e no `PL_MDFe_300b`, do mesmo espelho.

| Data | Modal | CT-e | MDF-e |
|---|---|---|---|
| 2026-12-26 | rodoviário | válido | válido |
| 2026-12-26 | aquaviário | válido, com e sem AFRMM | válido |
| 2026-12-26 | aéreo | válido, com dimensões e só com cubagem | válido |
| 2026-12-26 | ferroviário | válido, com tráfego próprio e mútuo | válido |

O certificado autoassinado prova o mecanismo da assinatura. A aceitação pela SEFAZ exige certificado A1 e homologação.

Os testes de bench do transporte e a contagem por banco estão em
[nfse-estado.md](nfse-estado.md#a-prova-no-bench-tarefa-93-2026-12-26).

## Diferenças que o código não pode ignorar

- **O mesmo nome de tipo tem regras diferentes entre CT-e e MDF-e.** `TDec_0303` aceita `0.NNN` (3 decimais) no CT-e e `0.NN` (2) no MDF-e; `TCnpj` é `[0-9]{14}` no CT-e (espelho `PL_CTe_400`) e `[A-Z0-9]{12}[0-9]{2}` no MDF-e (CNPJ alfanumérico já presente). Um módulo de tipos compartilhado entre os dois documentos reproduziria o erro que `docs/mdfe-estado.md` já apontou para as constantes de modal.
- **O IRIN é obrigatório nos dois documentos aquaviários**, inclusive para embarcação pequena de rio; o leiaute não oferece alternativa. Se o transporte fluvial local usa embarcação sem IRIN, a emissão ficará recusada por dado faltante e isso deve ser dito ao usuário, não contornado.
- **Tabelas externas** (tipo de embarcação, portos, terminais) são do Ministério dos Transportes e não estão nos XSD. Sem a tabela, o app valida só o formato (`[0-9]{2}`, comprimento) e declara que não conferiu o código.
- **Dutoviário e multimodal do CT-e** têm arquivos próprios (`cteModalDutoviario`, `cteMultiModal`) e ficam fora desta change; o MDF-e não os tem.
