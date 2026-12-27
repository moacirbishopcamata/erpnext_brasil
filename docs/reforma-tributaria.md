# Reforma tributária: IBS, CBS e Imposto Seletivo

Referência do que já é obrigação vigente, do cronograma de transição e das decisões de
implementação. Código em `erpnext_brasil/fiscal/impostos/ibs_cbs.py` e
`erpnext_brasil/fiscal/documento/ibs_cbs_xml.py`.

## Não é frente futura: já bloqueia emissão

**Desde 3 de agosto de 2026**, encerrado o período de tolerância do Ato Conjunto
RFB/CGIBS nº 1/2025, documento fiscal eletrônico **sem os campos de IBS e CBS é rejeitado
pelo autorizador** para empresas do regime regular. A Nota Técnica 2025.002 rege NF-e e
NFC-e.

Para quem integra, isso não é "mais um imposto para calcular": é a diferença entre emitir
e não emitir. Uma localização que ignore IBS/CBS produz notas que não existem.

A obrigatoriedade entrou de forma **escalonada por ondas** — vale confirmar em qual onda
a operação se enquadra.

## Alíquota-teste de 2026

| Tributo | Alíquota | Competência |
|---|---|---|
| CBS | 0,9% | Federal |
| IBS | 0,1% | Estadual e municipal |
| **Total** | **1,0%** | |

Em 2026 a apuração é **meramente informativa**: não há recolhimento, desde que cumpridas
as obrigações acessórias. Os campos, porém, são obrigatórios no documento. O resultado do
cálculo carrega essa distinção no campo `informativo` — "calculado" e "devido" deixaram de
ser a mesma coisa.

O objetivo da alíquota-teste não é arrecadar: é gerar dados de faturamento simulado para
o Comitê Gestor calibrar parâmetros antes da implantação plena.

## IBS é dual

O IBS tem parcela **estadual** e **municipal**, destacadas separadamente no XML
(`pIBSUF`/`vIBSUF` e `pIBSMun`/`vIBSMun`). Tratá-lo como alíquota única é o erro que a
**rejeição 1026** acusa.

Para 2026, a regra **UB18-10** da NT 2025.002 exige `pIBSUF` igual a `0.1000` — toda a
alíquota-teste está na parcela estadual.

> A parcela municipal em zero é **inferência**, não leitura direta da norma: se fosse
> positiva, o IBS total superaria os 0,1% que compõem o teste de 1%. Confirmar contra a NT
> antes de emitir em produção.

## Por fora, não por dentro

Diferença estrutural em relação ao ICMS, e a razão de os dois cálculos **não** poderem ser
unificados:

| | ICMS | IBS e CBS |
|---|---|---|
| Integra a própria base | Sim (`base / (1 - alíquota)`) | Não |
| Integra a base do outro | — | Não |
| Efeito no preço | Embutido | Somado |

É escolha deliberada da reforma, em nome da transparência: o valor destacado é o que se
paga. Há teste comparando os dois sobre a mesma alíquota justamente para que uma
refatoração futura não "unifique" o cálculo e erre os dois de uma vez.

O **Imposto Seletivo**, quando incidir, **integra** a base de IBS e CBS — por isso entra
como parcela somada, e não como tributo calculado à parte.

## Alíquotas de 2027 em diante

Embutidas em 2027 **só** para a tributação integral (`cClassTrib` 000001) do regime normal (CRT 3):
CBS 10,4% e IBS 0,05% estadual + 0,05% municipal. Fontes: Resolução do Senado nº 61/2026 (referência
de 10,5%) e LC 214/2025, arts. 344 e 347, conferidos no texto compilado em 2026-12-22 (a LC 227/2026
não mudou as alíquotas). Premissa: a União não fixou alíquota própria diferente da de referência
(art. 14, § 2º). Nos demais casos e de 2028 em diante, informe as alíquotas.

## O que já mudou para 2027

- **PIS e COFINS:** com data de 01/03/2027 em diante (a do acordo no STF, ver `docs/datas-de-vigencia.md`), `apurar` devolve a contribuição zerada
  e marcada como extinta; o XML omite os grupos `PIS` e `COFINS`, e não há lançamento. Vale o
  ano do documento: 2026 reprocessado mantém as contribuições. No leiaute, `PIS` e `COFINS` são opcionais no
  item (`minOccurs="0"`), e `vPIS` e `vCOFINS` são obrigatórios no total, onde vão `0.00`. A NT 2025.002-RTC,
  regras Q01-20 e S01-20 (rejeições 745 e 748), dispensa os grupos na NF-e emitida **em 2027 ou depois**. Como a
  dispensa começa em janeiro e a extinção só em março, a SEFAZ não acusaria a falta deles em janeiro e fevereiro:
  quem garante é `test_revisao_virada_2027.py`. `scripts/conferir_virada_no_xsd.py` validou 16 notas em 2026-12-26
  (31/12/2026, 01/01, 28/02 e 01/03/2027; CRT 1 e 3; modelos 55 e 65).
- **IPI:** há aviso para item com alíquota maior que zero; o valor não muda.
- **Alíquota vazia:** o Frappe a entrega como zero. Na venda de 01/03/2027 em diante, o sistema só aceita esse zero quando a
  Tabela de Classificação Tributária importada diz que ele é o certo: isenção, imunidade, suspensão, diferimento ou redução
  de 100%. Nos demais casos recusa ao salvar e ao emitir, dizendo o que informar. **Importe a tabela antes de março**
  (`importar_codigos.importar_classificacao_ibs_cbs`): sem ela, até a venda isenta é recusada. Compra e devolução ficam fora da regra.
- **Split payment:** há só uma simulação, em [split-payment.md](split-payment.md).

## Grupos do XML

Estrutura do item (grupo UB), validada contra o XSD oficial:

```
IBSCBS
  CST              3 dígitos
  cClassTrib       6 dígitos
  gIBSCBS
    vBC
    gIBSUF   → pIBSUF, vIBSUF
    gIBSMun  → pIBSMun, vIBSMun
    vIBS
    gCBS     → pCBS, vCBS
```

Nos **totais** (`IBSCBSTot`) há uma assimetria que derruba documento: os subgrupos
repetem os nomes `gIBSUF` e `gIBSMun` — **não existe sufixo `Tot`** —, e todos os filhos
são obrigatórios quando o grupo é informado, incluindo `vDif`, `vDevTrib`, `vCredPres` e
`vCredPresCondSus`. Campos ainda não calculados saem **zerados, não omitidos**.

> Duas fontes secundárias independentes descreviam esses subgrupos como `gIBSUFTot` e
> `gIBSMunTot`. As duas estavam erradas. Concordância entre secundárias não substitui a
> fonte normativa.

**No XML a alíquota é percentual com quatro casas** (`0.1000`), não fração. A conversão
acontece num lugar só — a única fronteira onde a regra "alíquota é fração" pode ser
desfeita.

Os totais somam os **valores já arredondados de cada item**, nunca recalculam sobre a base
agregada: o validador confere o total contra a soma dos itens.

## Ainda não implementados

Grupos de casos especiais que a NT define e que dependem do `cClassTrib` da operação:
`gIBSCBSMono` (monofásico), `gTransfCred`, `gEstornoCred`, `gCredPresOper`,
`gCredPresIBSZFM`, `gAjusteCompet`, e os campos do Imposto Seletivo.

## Fontes

- Ato Conjunto RFB/CGIBS nº 1/2025 e Ato Técnico Conjunto RFB/CGIBS nº 1/2026.
- Nota Técnica 2025.002 (NF-e e NFC-e) — regra UB18-10, rejeição 1026.
- Nota Técnica 2025.002-RTC v1.60 (portal da NF-e) e v1.61 (cgibs.gov.br), p. 48: Q01-20 e S01-20, lidas em
  2026-12-26 com o mesmo texto. A v1.62 não foi relida neste ponto.
- Esquema `PL_010i` lido em `github.com/nfephp-org/sped-nfe`, que republica o pacote oficial.
- Informe Técnico 2025.002 — Tabelas de Classificação do IBS e da CBS.
- `leiauteNFe_v4.00.xsd` e `DFeTiposBasicos_v1.00.xsd`, Pacote de Liberação 010e_v1.02.
- EC 132/2023 e LC 214/2025.

## Base e data da cobrança (2026-12-22)

ICMS, PIS e COFINS saem da base de IBS e CBS até 2032 (LC 214/2025, art. 12, § 2º, V). Exemplo de março de 2027:
R$ 1.000,00 com ICMS de 18% dá base de R$ 820,00 e CBS de R$ 85,28. O ISS também sai, mas não é apurado aqui.

A cobrança começa em 01/03/2027, não em 01/01. Situação e fontes em [datas-de-vigencia.md](datas-de-vigencia.md).
