# Inventário de gaps — varredura de 2026-09-04

> **Atualização de 2026-12-22:** RT-01, RT-02, RT-03, RT-05, RT-06 e RT-07 estão provados; a síntese vigente é
> [`reanalise.md`](reanalise.md). O parágrafo abaixo é o retrato de outubro.
>
> **Reconciliação de 2026-10-26 (versão `0.228.0`):** o inventário abaixo é de 2026-09-04 e não foi reescrito.
> Desde então: RT-01, RT-02 e RT-03 foram corrigidos no código mas **seguem sem prova em bench**; os outros
> 13 achados seguem abertos e o RT-08 está parcial (RT-14 e RT-19 provados); a lista, com evidência, está
> em [`reanalise/situacao-rt.md`](reanalise/situacao-rt.md). O bench de teste migrou para `version-16`
> ([`atualizacao-do-bench-2026-10-26.md`](atualizacao-do-bench-2026-10-26.md)), mas o clone do app dentro
> dele continua atrasado, e a seção 2 abaixo (sem job de bench no CI) deixou de valer em 2026-12-24.

Levantamento sistemático de tudo que falta, feito a pedido ("é o momento de varrermos
todos os gaps"). Diferente dos "Ainda por implementar" espalhados por documento, este
arquivo cruza **o que está declarado como pendente** com **o que ninguém declarou porque
ninguém percebeu**.

A segunda categoria é a que importa: são gaps de **costura** — código escrito, testado e
documentado que, num site real, não é alcançado por nada.

## Resumo

| Categoria | Quantidade |
|---|---|
| Gaps de costura confirmados (código inalcançável ou inerte) | **5** |
| Campos que a integração usava e a instalação nunca criava | **31** — todos corrigidos |
| Módulos de integração sem teste de bench | ~~26 de 31~~ — **0 de 13** ligados no `hooks.py` (2026-10-09, `scripts/cobertura_de_bench.py`) |
| Itens pendentes declarados em `docs/` | 69 |
| Documentos desatualizados encontrados | 2 |
| Fontes a reconferir | 2 |

---

> **Revisão total de 2026-10-11 (versão `0.227.0`):** achados novos que ainda não estão nas seções abaixo — folha com tabela de 2026 fixa (RT-01), `gerar_efd` sem checagem de permissão (RT-02), leituras de estoque e EFD sem permissão (RT-03), módulos tributários sem fonte (RT-04), XML sem parser endurecido (RT-05), fuso do servidor nos eventos (RT-06), MariaDB lido errado pelo `auditar_pilha.py` (RT-07), nove módulos de integração sem teste (RT-08). Ver [`revisao-total.md`](revisao-total.md).

## 1. Gaps de costura — os que ninguém tinha declarado

Encontrados cruzando `hooks.py`, `setup/custom_fields.py` e o grafo de importação. Todos
verificados um a um, não inferidos.

### 1.1 `br_chave_acesso` nunca é criado — o hook roda e não faz nada

`integracao/chave_acesso_documento.validar_chave_acesso` está ligado no `validate` de
`Sales Invoice`, `Delivery Note`, `Purchase Invoice` e `Purchase Receipt`. Ele lê:

```python
valor = doc.get("br_chave_acesso")
```

**Esse campo não existe em nenhum desses DocTypes.** `setup/custom_fields.py` declara 56
campos, distribuídos por `Company`, `Customer`, `Supplier`, `Address` e `Item` — e
nenhum deles é `br_chave_acesso`.

Consequência: `doc.get(...)` devolve `None`, a função retorna cedo, e a validação **nunca
executa**. O hook existe, o teste passa (porque o teste monta o campo), e em produção é
inerte. É o pior formato de bug: silencioso e com aparência de cobertura.

**Correção**: declarar `br_chave_acesso` (Data, 44 posições) nos quatro DocTypes.

### 1.2 `br_cfop_sugerido` nunca é criado — a sugestão é calculada e jogada fora

`integracao/cfop_sugestao` escreve `linha.br_cfop_sugerido` em cada linha de item de
`Sales Invoice`, `Purchase Invoice`, `Sales Order`, `Purchase Order`,
`Subcontracting Order` e `Subcontracting Receipt`.

**O campo não existe em nenhum DocType filho.** Os campos que `docs/cfop-sugestao.md`
descreve como "dois campos novos no Item" foram de fato criados — `finalidade_compra` e
`producao_propria` —, mas são as **entradas** do cálculo. O campo de **saída** ficou de
fora.

Atribuir atributo não declarado num `Document` do Frappe não levanta erro: some no save.
Ou seja, a sugestão é recalculada a cada `validate` e descartada toda vez.

**Correção**: declarar `br_cfop_sugerido` (Data, read-only) nos DocTypes filhos de item.

### 1.2-bis O maior de todos: a apuração de impostos lia 29 campos inexistentes

O teste genérico escrito para travar os gaps 1.1 e 1.2 **falhou de imediato apontando
mais 19 campos** — e a inspeção manual encontrou outros 10 que o próprio teste não via.

`integracao/documento.apurar_impostos` está ligado no `validate` de `Sales Invoice`,
`Delivery Note`, `Purchase Invoice` e `Purchase Receipt`. Ele lê **6 campos de cabeçalho**
e **13 por linha de item**, e grava **10 de resultado** por linha:

```text
cabeçalho  br_apurar_impostos  br_indicador_ie  br_regime_pis_cofins
           br_destinado_a_revenda  br_excluir_icms_pis_cofins  br_ano_competencia

entrada    br_aliquota_icms  br_reducao_icms  br_aliquota_ipi
(linha)    br_aliquota_ibs_uf  br_aliquota_ibs_mun  br_aliquota_cbs
           br_imposto_seletivo  br_frete  br_seguro  br_outras_despesas
           br_desconto_incondicional  br_cst_ibs_cbs  br_cclasstrib

saída      br_base_icms  br_valor_icms  br_valor_ipi  br_ipi_na_base_icms
(linha)    br_base_pis_cofins  br_valor_pis  br_valor_cofins
           br_base_ibs_cbs  br_valor_ibs  br_valor_cbs
```

**Nenhum dos 29 era criado pela instalação.** Consequência: toda alíquota lida caía em
`fracao(None)` → zero, e a apuração produzia **imposto zero em silêncio**, gravando o
resultado em campos que também não existiam. O cálculo tributário — a razão de existir do
app — era inerte de ponta a ponta.

Os campos de saída escaparam até da varredura por regex, porque são chaves de dicionário
aplicadas por `linha.set(campo, valor)`, não atribuições de atributo. O teste passou a ler
a constante `CAMPOS_RESULTADO` do próprio módulo em vez de procurar padrão no texto.

**Corrigido**: 29 definições novas em `setup/custom_fields.py` (de 56 para 202 campos, de
5 para 17 DocTypes), com os de resultado em somente leitura. E `pis_cofins.py` passou a
exportar `REGIMES_VALIDOS`, para que o Select de `br_regime_pis_cofins` grave exatamente
a chave que `_REGIMES` conhece — um rótulo bonito ("Não cumulativo") gravaria chave
inexistente e quebraria na primeira apuração.

**Trava contra regressão**: `tests/test_costura_campos_e_hooks.py`, 12 testes que cruzam
`hooks.py` × `custom_fields.py` × o que a integração lê e escreve. Foi ele que achou os
19 — e ele roda sem bench, porque as duas fontes são estruturas de dados puras.

### 1.3 Não existe caminho para emitir uma NF-e

A cadeia inteira está pronta e testada:

```text
fiscal/documento/nfe.py      montagem do XML
integracao/certificado_a1    carga do certificado A1
integracao/assinador_local   assinatura XMLDSig
integracao/transporte_sefaz  envio SOAP
integracao/autorizacao_sefaz orquestração da autorização
registros_fiscais/…          persistência do resultado
```

**Nada liga um documento do ERPNext a essa cadeia.** Os únicos métodos expostos
(`@frappe.whitelist()`) em todo o app são quatro, e nenhum emite:

- `alerta_fiscal.verificar_prontidao_efd`
- `importar_codigos.importar_classificacao_ibs_cbs`
- `importar_codigos.importar_arquivo`
- `pix.gerar_payload_pix`

Não há botão, não há `doc_events`, não há endpoint. Do ponto de vista de quem usa o
sistema, **o app ainda não emite nota** — por falta de um adaptador, não por falta de
implementação.

**Correção**: um método whitelisted `emitir_nfe(doctype, name)` que leia o documento,
monte, assine, transmita e grave o resultado no DocType `Transmissao Fiscal` que já
existe. É o menor incremento que transforma tudo o que está pronto em algo utilizável.

**Estado em 2026-09-04**: **feito**. `integracao/emissao_nfe.py` expõe
`emitir_nfe(doctype, name, transp, pag, cobr)` como `@frappe.whitelist()`, e é o primeiro
caminho pelo qual a cadeia inteira pode ser acionada num site real. Grava `Transmissao
Fiscal` em **todos** os desfechos — inclusive rejeição e denegação — antes de o erro subir
para quem clicou, porque emissão que falha sem rastro obriga o usuário a adivinhar o que a
SEFAZ respondeu.

Duas decisões que mereciam registro: o `ContextoSefaz` **não** é montado aqui (a primeira
versão o fazia; a docstring de `contexto_sefaz.py` diz que só `TransporteSefaz` monta,
porque é ele que cria e limpa os PEM temporários do TLS mútuo), e a UF e o CNPJ do envio
saem da **própria árvore** assinada, não de uma segunda leitura da `Company` — reler
abriria a hipótese de a nota ir para a SEFAZ errada se o cadastro mudasse no meio.

O mapeamento (metade anterior). `integracao/nfe_documento.py` já mapeia um
documento do ERPNext para a árvore da NF-e — endereços, emitente, destinatário, `ide`,
itens com `prod` e `imposto`, totais —, reaproveitando a mesma apuração do `validate` em
vez de reler os campos gravados. Falta o **orquestrador**: carregar certificado, assinar,
transmitir via `enviar_autorizacao` e gravar em `Transmissao Fiscal`.

Dois gaps nasceram desse trabalho e ficam declarados:

- **Controle de numeração sequencial por série.** `br_numero_nfe` existe e é lido, mas
  nada o aloca. A SEFAZ exige numeração sequencial sem lacuna por série — é problema de
  concorrência (dois usuários emitindo ao mesmo tempo), não de formato, e merece
  tratamento próprio.
- ~~**`transp` e `pag` vêm de quem chama.**~~ **Feito**:
  `integracao/transporte_pagamento.py` os deriva do documento. A distinção que guia o
  módulo é entre **derivar** (ler um fato registrado) e **adivinhar**: `modFrete="9"` não
  é "nada informado", é a afirmação de que não houve ocorrência de transporte, e por isso
  `br_modalidade_frete` **não tem padrão** — sem escolha, falha alto. `pag` cai em `90`
  (sem pagamento) apenas quando o total é zero, o único caso em que a ausência é dedutível
  do próprio documento.

  `Mode of Payment` do ERPNext é cadastro livre e `tPag` é tabela fechada de 15 códigos.
  Nome desconhecido cai em `99` (Outros), que é código **válido** — diz "houve pagamento,
  de forma que a tabela não distingue". Chutar `01` (Dinheiro) é que seria desonesto. Quem
  quer precisão preenche `br_tpag` no `Mode of Payment`.

### 1.4 Seis módulos de integração inalcançáveis

Nem citados em `hooks.py`, nem importados por outro módulo, nem expostos por
`@frappe.whitelist()`:

| Módulo | O que faz | Por que ficou solto |
|---|---|---|
| `cobranca_documento` | lê `Payment Schedule` → duplicatas da NF-e | depende de 1.3 |
| `configuracao_fiscal` | lê CSC, RNTRC, série, ambiente do eSocial | consumidor seria 1.3 |
| `cte_extracao` | extrai dados de CT-e recebido | sem gatilho de entrada |
| `ecf_dados_empresa` | dados cadastrais para a ECF | sem gerador de arquivo ECF |
| `efd_dados_cadastrais` | Bloco 0 do EFD a partir do site | sem gerador de arquivo EFD |
| `rastreabilidade` | liga `Batch` ao grupo `rastro` | depende de 1.3 |

**Atualização de 2026-09-04**: com `emitir_nfe` pronto, quatro dos seis deixaram de ser
órfãos — `cobranca_documento` e `rastreabilidade` entraram na montagem (duplicatas e grupo
`rastro`), e `configuracao_fiscal` já era usado pela série. `transporte_pagamento`, escrito
depois, virou o padrão de `transp`/`pag`. **`emitir_nfe` passou a ser chamável só com
`(doctype, name)`** — os três grupos derivam do documento, e os parâmetros continuam para
quem precise sobrescrever.

Sobram **dois**: `ecf_dados_empresa` e `efd_dados_cadastrais`.

**Atualização de 2026-09-05**: sobram **dois** — `cte_extracao` (sem gatilho de entrada
de CT-e recebido) e `ecf_dados_empresa` (sem gerador de arquivo ECF).
`integracao/geracao_efd.py` fechou a cadeia do EFD e desorfanou `efd_dados_cadastrais` e
`efd_escrituracao` de uma vez.

`contabil/efd_arquivo.py` (2026-09-04) resolveu metade do que faltava — a montagem do
arquivo EFD inteiro, do `0000` ao `9999`, existia **só dentro de um teste**. Lógica que só
vive em teste é lógica que ninguém pode usar; foi promovida a módulo, e o teste passou a
exercitá-la em vez de reimplementá-la.

O que ainda falta para desorfanar os dois é a **camada que lê o site**: produzir os blocos
C, D, E, H e K a partir de `Sales Invoice`, `Stock Ledger Entry` e afins.
`efd_dados_cadastrais` já cobre o Bloco 0; os demais não têm equivalente.

Higiene aplicada no mesmo passo: a tabela sigla→código IBGE das UFs vivia em
`fiscal/documento/inutilizacao.py`, com um comentário afirmando que a conversão "só é
necessária aqui". Deixou de ser verdade quando o `ide` passou a precisar dela — foi
extraída para `fiscal/codigos/uf.py`, e o teste usa `assertIs` (não `assertEqual`) para
garantir que existe **um** objeto, não duas cópias que hoje coincidem.

`importar_codigos` e `pix` também não estão em `hooks.py`, mas **são** alcançáveis por
whitelist — não entram nesta lista.

O padrão é claro: quatro dos seis dependem de um orquestrador que não existe (1.3), e os

**Atualização de 2026-09-15**: sobram **quatro** módulos inalcançáveis:
- `cte_extracao`: será desorfanado pelo change `fechar-laco-cte-mdfe` (MDF-e o consome)
- `ecf_dados_empresa`: desorfanado em 2026-10-26 por `integracao/ecf_geracao.py` (exercitado em bench em 2026-12-22)
- `efd_dados_cadastrais`: parcialmente desorfanado (Bloco 0 pronto; blocos C/D/E/H/K dependem de leitura de site)
- `conta_bancaria`: depende de módulo de campo livre do boleto (tropicalização bancária)
outros dois esperam um **gerador de arquivo** que junte os blocos já implementados do EFD
e da ECF num arquivo entregável. São dois adaptadores, não seis problemas.

---

## 2. Teste de bench — 26 de 31 módulos sem cobertura real

**Resolvido em 2026-12-24:** o CI roda `tests_bench/` nos dois bancos ([`ci-de-bench.md`](ci-de-bench.md)). O texto abaixo
é o retrato de setembro.

Só `party`, `party_bench`, `consumo_indevido`, `perda_estoque` e inventário têm teste
rodando contra um site real. Os outros 26 são exercitados apenas por teste puro com
objeto simulado.

Isso é exatamente o que permitiu os gaps 1.1 e 1.2 passarem: o teste puro monta o campo
que o site real não tem. **Um teste de bench que salvasse um `Sales Invoice` e relesse o
documento teria pego os dois na hora** — é a diferença entre "chama e verifica o retorno"
e "grava, relê por outro caminho e compara".

Prioridade dentro desta lista: os módulos ligados em `hooks.py`
(`validacao_fiscal`, `documento`, `cfop_sugestao`, `chave_acesso_documento`,
`alerta_fiscal`, `alerta_certificado`, `folha`), porque são os que rodam sozinhos em
produção.

---

## 3. Documentos desatualizados

### `estado-da-tropicalizacao.md` — resolvido em 2026-12-27: virou histórico, e a matriz o substitui

Duas afirmações que deixaram de ser verdade:

- "O app hoje **não tem nenhum DocType próprio**" — tem três: `Transmissao Fiscal`,
  `Lote eSocial` (com filho `Evento do Lote eSocial`) e `Arquivo SPED`.
- "o app não tem `locale/` nenhum" — tem `locale/pt_BR.po`, com correções de tradução.

Também cita `br_chave_acesso` "numa Sales Invoice" como exemplo do que já funciona, o que
o gap 1.1 desmente.

### `sped-fiscal.md`

A lista "Ainda por implementar" citava "Blocos D, K, 1" — D e K foram implementados nos
commits `04a9fda` e `a62c956`. Atualizado nos próprios commits; registrado aqui porque a
lição vale: **lista de pendências envelhece e precisa de varredura periódica**, que é o
que este documento passa a ser.

---

## 4. Fontes a reconferir

### 4.1 A tabela de CFOP do CONFAZ chamada "vigente" não está vigente

`confaz.fazenda.gov.br/legislacao/ajustes/sinief/cfop_cvsn_70_vigente` foi baixada e lida
localmente. **Todas as redações nela terminam em `31.05.22`** ("efeitos de … a 31.05.22").
Existem o Ajuste SINIEF 03/22 (efeitos a partir de 01.06.22) e o Ajuste SINIEF 03/24, e a
própria busca devolveu páginas irmãs (`cfop_cvsn_70_vigente_nova`,
`cfop_cvsn70_vigente_01-06-22_31-03.24`) sugerindo que a numeração de versões está
espalhada por várias URLs.

Descrição oficial de CFOP era a fonte para o gap 5.1 abaixo. **Não usada** — a página com
"vigente" no nome não sustenta a afirmação.

### 4.2 QR Code da NFC-e versão 3 (NT 2025.001)

**Fonte lida em 2026-12-27** ([`nfce-contingencia.md`](nfce-contingencia.md)). Não implementada por escolha: é opcional para
CNPJ, e não se sabe se Rondônia a aceita. Emitente pessoa física continua sem NFC-e em contingência.

---

## 5. Gaps de domínio ainda abertos

### 5.1 Natureza da operação — existe no domínio, não existe na tela

- ✅ `natOp` é obrigatório e validado contra vazio em `fiscal/documento/nfe.py` e
  `fiscal/cte.py`; é corrigível por CC-e; e está **confirmado ausente** no MDF-e, com
  teste (`assertNotIn("natOp", grupo)`), porque manifesto não é operação tributável.
- ❌ **Não há campo de natureza da operação em nenhum DocType** — mesmo problema de
  família do gap 1.2: o valor tem de vir de algum lugar e não vem.
- ✅ `natOp` **valida o limite de 60 caracteres** do XSD oficial (`leiauteNFe_v4.00.xsd`: `TString`,
  `minLength 1`, `maxLength 60`) em `fiscal/documento/nfe.py` (`_natureza`) — conferido em 2026-10-09; a linha
  anterior dizia que faltava.
- ❌ Não há sugestão de natureza a partir do CFOP, apesar de `cfop_sugestao.py` já
  determinar o CFOP — e a descrição oficial de cada CFOP depende da fonte do gap 4.1.

### 5.2 Transferência entre estabelecimentos não emite NF-e

- CFOP 5152/6152 é fato gerador; `Stock Entry` com `purpose = "Material Transfer"` não
  dispara emissão.
- **Bloqueio**: decisão de modelagem — estabelecimento com CNPJ próprio é `Company`
  separada ou `Warehouse` com CNPJ? A resposta muda o que é "transferência".

### 5.3 Estorno apurado não vira lançamento na EFD

- Valor fica no documento; falta o ajuste no E111 do Bloco E.
- Listado em `sped-fiscal.md` como pendente.

### 5.4 Quebra tolerada por UF não implementada

- Percentual varia por estado e por produto; fonte única não encontrada.
- Inventar número seria criar regra fiscal sem base.

### 5.5 NFC-e do caixa: falta homologar

**Pago em 2026-12-23:** a NFC-e sai do `Sales Invoice` do caixa e do `POS Invoice`, com contingência off-line e
regeração da nota rejeitada (`docs/nfce-pos.md`, `docs/nfce-contingencia.md`). Nada foi transmitido a uma SEFAZ de
verdade: a homologação exige certificado e CSC.

- **Cupom impresso feito em 2026-12-22** (`docs/nfce-pos.md`), e conferido em 2026-12-27 com a versão 6.0 do
  manual do DANFE NFC-e. Falta conferir o QR Code no portal de homologação ([roteiro](roteiro-de-homologacao.md)).
- **Pago em 2026-12-23:** repetir emissão, evento ou inutilização sem resposta consulta a SEFAZ antes de enviar
  ([`idempotencia-das-emissoes.md`](idempotencia-das-emissoes.md)). Seguem abertos: a inutilização que já constava (563)
  fica sem protocolo; códigos de fonte secundária a conferir; e o lote do eSocial cuja resposta se perde antes do protocolo.

### 5.8 A NF-e interestadual a não contribuinte saía sem o DIFAL — resolvido na 0.242.0, em 2026-12-24

[`difal.md`](difal.md) tem a regra, as fontes e o uso. A EFD leva o C101, o E300 e o E310
desde a 0.244.0. **Continuam abertos:** o E316 e o saldo credor anterior do DIFAL (a geração avisa), a GNRE, o CST 60, as remessas e os CFOP que a NT dispensa, a entrega em UF diferente da do endereço e o
`ICMSUFFim` do CT-e.

### 5.9 A devolução não tinha NF-e — resolvido em 2026-12-24 (venda na 0.239.0, compra na 0.240.0)

`fiscal/documento/devolucao.py` tem as regras, com as fontes; `integracao/devolucao_nfe.py` lê a fatura original. A nota sai
com `tpNF` 0, `finNFe` 4, `NFref` com a chave da venda, CFOP de devolução, valores positivos e `tPag` 90. A linha que não
repete a tributação da venda é recusada (código 1208) antes de consumir número. Na EFD, o `C100` dela passou a ser entrada.

A de **compra** sai da `Purchase Invoice` de devolução: `tpNF` 1, destinatário fornecedor, `NFref` com a chave da nota dele,
CFOP 5201/5202/6201/6202 ou de transferência, e `C100` de emissão própria. A chave precisa ser do fornecedor (NT 2025.002,
rejeições 1194 e 1330).

O que falta:

- devolução de compra **do regime normal para fornecedor do Simples**: recusada, com mensagem. A SEFAZ-SP diz para não destacar
  ICMS (Resposta à Consulta 29976/2024), mas não se achou fonte para o CST. O inverso sai desde a 0.241.0, com CSOSN 900 e o
  ICMS do fornecedor nos campos próprios (Resolução CGSN 140/2018, art. 59, § 9º);
- **MEI e CST 60**: recusada, porque o MEI não emite CSOSN 500;
- o código 900 para a compra **isenta ou não tributada** (CST 40 e 41) é escolha deste projeto: nenhuma fonte lida o cita;
- **IPI na devolução de compra**: a finalidade da compra decide se ele é destacado ou vai em `impostoDevol`. Quem revende e
  é equiparado a industrial (importador, por exemplo) destacaria, e não há campo que o diga;
- **CST 49 no PIS e na COFINS** da devolução de compra: a pergunta 57 da EFD-Contribuições foi lida em fonte secundária.
  O estorno do crédito na EFD-Contribuições não é gerado por este app;
- devolução recebida do **contribuinte**, que emite a nota dele: não há onde guardar a chave dela, e o `C100` a exige;
- devolução de venda a ente público: recusada, com mensagem;
- venda e devolução em regimes diferentes (a empresa mudou de CST para CSOSN no meio): recusada pela conferência do ICMS;
- frete na devolução parcial: o ERPNext copia o da linha inteira, e cabe a quem devolve ajustar;
- `tPag` 90 e o Convênio de 1970, art. 54, vieram de fonte secundária;
- na devolução feita antes desta versão, o CFOP gravado é o de venda: é recusada, e precisa ser refeita.

### 5.10 O CT-e sai sem o grupo do IBS e da CBS — resolvido em 2026-12-24 (0.238.0)

`fiscal/cte_ibs_cbs.py` monta `imp/IBSCBS`, `imp/vTotDFe` e `emit/tpRegimeIBSCBS`. A tributação vem das linhas da fatura.

**Correção:** esta seção dizia que a recusa valia em produção desde 03/08/2026, a partir de resultado de busca. O texto da
NT 2026.002 v1.01, no portal nacional do CT-e, diz outra coisa: a rejeição 310 vale em **homologação** desde 01/07/2026, e
em produção é "implementação futura", sem data.

O que falta:

- frete a ente público a partir da cobrança (`ide/gCompraGov`): recusado, com mensagem;
- fatura com linhas de tributações diferentes: recusada, porque o CT-e leva um grupo só;
- a tabela oficial é lida sem a coluna que diz se o cClassTrib vale para CT-e (rejeição 388);
- a composição da base não está nas notas técnicas do CT-e; segue a LC 214/2025, art. 12, como na NF-e.

### 5.11 Só a tributação integral do IBS/CBS é montada — 2026-12-24

Os CST que vedam `gIBSCBS` (isenção, imunidade) ou exigem `gRed`, `gDif` ou o monofásico não têm montagem. A nota com eles é
recusada antes do envio (código 1202), desde que a tabela oficial esteja importada; sem a tabela, sairia e a SEFAZ recusaria.

### 5.12 O mesmo campo declarado duas vezes — 2026-12-24

`setup/custom_fields.py` e `setup/campos_documento.py` declaram os mesmos campos nas linhas e no cabeçalho dos documentos
(`br_cclasstrib`, `br_aliquota_icms`, `br_chave_acesso`...), com rótulo, posição e ajuda diferentes. Vale a última
definição, a de `campos_documento.py`, somada ao que só a primeira traz. Falta deixar uma só.

### 5.13 Campos da NF-e dentro de outras seções — resolvido na 0.266.1, em 2026-12-27

O número da NF-e, o da NFC-e, a **modalidade do frete** (sem ela a NF-e não sai) e a transportadora apareciam, na
`Sales Invoice`, na seção recolhida "ICMS do CT-e". Na `Purchase Invoice` caíam em "Ente público", que só aparece quando a
empresa é ente público: na devolução ao fornecedor, a modalidade não ficava visível. As seções e os quatro campos seguiam o
mesmo `insert_after`. Agora ficam em "Documento fiscal eletrônico" nos cinco documentos, e um teste de bench cobra a ordem.

O `migrate` corrige os sites instalados. **Exceção:** formulário com a ordem dos campos alterada em "Personalizar
formulário" mantém a ordem gravada ali, e o ajuste é manual.

### 5.14 A seção do campo dependia do banco — resolvido na 0.267.1, em 2026-12-27

Dois campos com o mesmo `insert_after` saem na ordem que o banco devolver, e o segundo ia parar depois de toda a cadeia do
primeiro. Atingia 11 DocTypes, com erros diferentes em cada banco:

- **MariaDB:** natureza da operação e indicador de IE, exigidos na NF-e, dentro do "ICMS do CT-e" na fatura.
- **PostgreSQL:** CST do ICMS, CSOSN e origem da mercadoria entre os valores apurados, na linha dos documentos.
- **Nos dois:** natureza jurídica da empresa no eSocial ou nas contas de tributos.

`tests/test_ordem_dos_campos.py` simula a ordenação do Frappe nas duas ordens e falha se algum campo mudar de seção. Vale a
exceção do 5.13: formulário com a ordem alterada em "Personalizar formulário" mantém a ordem gravada.

### 5.6 Achados do estudo do Frappe — 2026-12-23

Detalhe e provas em [`frappe-por-dentro.md`](frappe-por-dentro.md). **Os três foram pagos no mesmo dia:**

- a rodada da contingência respeita o limite de tempo e registra a interrupção;
- `lxml` está declarado no `pyproject.toml`, e `tests/test_dependencias.py` vigia as bibliotecas importadas;
- todo parâmetro exposto tem tipo, e `tests/test_whitelist_com_permissao.py` vigia.

### 5.7 O que a trilha de auditoria não cobre — 2026-12-23

Todo DocType do app guarda histórico de alterações, e nenhum papel tem permissão de escrever ou apagar `Transmissao Fiscal`. Faltam:

- ~~`Pendencia Nfce` rejeitada ou denegada pode ser apagada~~ — pago em 2026-12-24: só se apaga a autorizada cuja
  primeira nota não existiu ou está resolvida, nem pelo Administrator (`pode_ser_apagada`).
- ~~XML dos eventos: só a resposta da SEFAZ é guardada~~ — pago em 2026-12-24: o XML assinado é gravado antes do envio.
  Os eventos anteriores a essa data continuam sem ele.
- **Chave, protocolo e contador de numeração** são gravados com `db_set`, que não gera histórico. A emissão autorizada
  tem o seu `Transmissao Fiscal`; o contador não tem trilha própria.
- **Abertura e fechamento do disjuntor** só aparecem na mensagem das pendências.

### 5.2 Os 69 itens declarados em `docs/`

Contagem de setembro de 2026, não refeita.
Distribuição por documento (excluídos os já riscados como feitos):

| Documento | Itens | Documento | Itens |
|---|---|---|---|
| `sped-fiscal.md` | 7 | `rh-esocial-s1000.md` | 4 |
| `pcp-estado.md` | 6 | `rh-integracao-salary-slip.md` | 4 |
| `rh-irrf.md` | 6 | `pix.md` | 3 |
| `boleto.md` | 5 | `plano-de-contas.md` | 3 |
| `cte-icms-uf-fim.md` | 5 | `precificacao-custos-rastreabilidade.md` | 3 |
| `rh-esocial-s1200.md` | 5 | `sped-texto.md` | 3 |
| `rh-inss.md` | 5 | `apuracao-periodica.md` | 2 |
| `lancamentos-contabeis.md` | 4 | demais (5 docs) | 1 cada |

Alguns já estão obsoletos (`rh-inss.md` e `rh-irrf.md` listam itens marcados como
"feito, ver …" dentro da própria lista de pendências). Uma limpeza dessas listas é
trabalho de meia hora e devolve confiança ao levantamento.

### 5.3 Tropicalização de outros apps do ecossistema

Registrado em memória (`backlog-modulo-hospitalar`): Healthcare, CRM, HRMS, Payments e os
demais. Nenhum investigado. **Retomar só com sinal explícito** — não entra em nenhuma
priorização automática.

---

## Ordem sugerida

A ordem não é por tamanho, é por **quanto cada item destrava do que já está pronto**:

1. ~~**1.1, 1.2 e 1.2-bis**~~ — **feito**. 31 campos criados; três hooks já ligados
   deixaram de ser inertes, incluindo a apuração de impostos inteira.
2. ~~**1.3** — o método `emitir_nfe`~~ — **feito**. Chamável só com `(doctype, name)`;
   destravou quatro dos seis órfãos.
3. ~~**Gerador de arquivo EFD**~~ — **feito** (`contabil/efd_arquivo.py`). A montagem
   vivia só dentro de um teste.
4. ~~**5.1** — `natOp`~~ — **feito**: limite de 60 verificado nos XSD da NF-e **e** do
   CT-e, campo no DocType e sugestão por CFOP.
5. ~~Limpeza do `estado-da-tropicalizacao.md`~~ — **feito**: dizia que o app não tinha
   DocType próprio (tem cinco) nem `locale/` (tem). Documento de estado envelhece mais
   rápido que código, e mapa errado é pior que mapa nenhum.

### O que sobrou, em ordem

1. ~~**Interface do usuário — painel**~~ — **feito, e o inventário estava desatualizado.**
   Conferido em 2026-09-07: `fiscal/documento/situacao_fiscal.py` +
   `integracao/situacao_fiscal.py` existem e o painel está ligado em `emissao_nfe.js`,
   que o chama por `frappe.call`.

   ⚠️ Registro de método: este item ficou escrito como pendente **depois de pronto**. É o
   mesmo defeito que o item 5 da lista acima já apontava — "documento de estado envelhece
   mais rápido que código, e mapa errado é pior que mapa nenhum" —, agora acontecido
   dentro do próprio inventário de gaps. Conferir antes de trabalhar evitou construir de
   novo o que já existia.

   O que de fato sobra é **alcance**: o painel vive no `Sales Invoice`, a tela onde a NF-e
   é emitida. Levá-lo a `Delivery Note` e `Purchase Invoice` é decisão de produto, não
   lacuna de costura.

2. **Teste de bench dos módulos ligados em `hooks.py`** — em andamento. O bench já achou
   bugs reais que a suíte pura não via: controller ausente, nome de classe que fazia o
   Frappe apagar o DocType em silêncio, o patch de renome inerte, o retorno GS1 sem
   `has_batch_no` e o campo obrigatório que impedia gravar o bloqueio.

   **Coberto até aqui** (`tests_bench/`): `certificado_a1`, `party` e, desde 2026-09-07,
   `consumo_indevido` — sete testes que gravam por um caminho e releem por outro,
   confirmando o `autoname` de chave única, a derivação de `liberado_em` pelo controller,
   a independência entre ambientes e o vencimento automático da janela.

   **`perda_estoque` também entrou** (`tests_bench/test_perda_estoque.py`, cinco casos): a
   recusa de perda em transferência prova que o hook está ligado através do framework, e os
   demais cobrem gravação e releitura por caminho independente.

   **A recusa de sobra de inventário também entrou** — e com saldo real, não com
   `difference_amount` forçado: o teste dá entrada de 10 unidades por um `Stock Entry`
   submetido e conta 15 no `Stock Reconciliation`, deixando o **ERPNext** calcular a
   diferença positiva. Forçar o valor provaria a nossa função e não a integração, que é o
   que estes testes existem para provar.
3. **Camada que lê o site para o bloco D.** C, E, H e K ficaram prontos em 2026-09-05
   (`efd_escrituracao`, `efd_apuracao`, `efd_inventario`, `efd_producao`). O **D**
   continua aberto por motivo estrutural, não por falta de tempo: **nenhum DocType do
   ERPNext guarda documento de transporte**, então não há o que ler. Enquanto isso,
   `geracao_efd` declara o arquivo como parcial no retorno e na docstring.
4. ~~**Acionar cancelamento e CC-e**~~ — **feito** em 2026-09-05
   (`integracao/eventos_nfe.py` mais os dois botões em `emissao_nfe.js`). Era o mesmo
   gap da emissão do outro lado: cadeia completa, testada, e inalcançável de uma tela.
   Ver [cancelamento-e-carta-de-correcao.md](cancelamento-e-carta-de-correcao.md).
   **Um DocType próprio para eventos segue não sendo necessário**: `Transmissao Fiscal`
   já distingue por `tipo`, e criar outro duplicaria o mesmo registro.
5. **Transmissão exercitada contra a SEFAZ de verdade**, que depende de certificado A1
   real em homologação.

## Varredura de 2026-09-06 — o que a costura mostra hoje

Refeita pelo método da seção seguinte, depois de nove incrementos. O que mudou de figura:

### ✅ Os campos não têm mais buraco

**Zero** campos `br_` usados pela integração e não declarados em `setup/`. O gap 1.2-bis,
que foi o maior de todos, está travado por teste e permaneceu fechado ao longo de todos os
módulos novos.

### Primeira validação em bench real — 2026-09-06

O bench subiu (`~/frappe-bench`, v15, site `erpnext-brasil.localhost`) e o `bench migrate`
rodou com o código atual. Três resultados, e o terceiro é o que justifica tudo.

### ✅ O que passou

- **Os 15 módulos novos importam** num site real: nenhum `ImportError`, nenhum nome de
  classe errado, nenhuma dependência quebrada.
- **O índice composto foi criado**: `documento_tipo_documento_index` sobre
  `(documento_tipo, documento)` em `Transmissao Fiscal` — a otimização não era teórica.
- **`Finance Book` "Fiscal (Brasil)" e os três `Asset Shift Factor`** nasceram no
  `after_migrate`, como projetado.
- **`Salary Component` ficou com zero campos** — e isso é o comportamento correto: o `hrms`
  não estava instalado, e o filtro de DocType ausente funcionou.

### 🔴 O bug que só o bench mostrou

O patch de renome para o prefixo `br_` era **bem-formado, tinha seis testes verdes, e não
fazia nada**. O bench imprimiu 65 vezes:

```text
rename_field: br_inscricao_estadual not found in Company
```

A causa é de **ordem**, e vem de uma suposição sobre o que `rename_field` faz: ele **não
renomeia coluna** — faz `UPDATE tabX SET novo = antigo`, e pressupõe as duas existindo. Só
que os patches rodam **antes** do `after_migrate`, que é quem cria os campos. O patch
desistia com um aviso, e o `after_migrate` logo depois criava a coluna nova **vazia**.

Nada quebraria. O cadastro é que apareceria em branco.

Corrigido para **criar, copiar, remover**, e **provado no bench**: com `ncm='84713019'`
semeado na coluna antiga, depois do migrate o valor está em `br_ncm` e o `Custom Field`
antigo sumiu.

### O que isto diz sobre a suíte

2651 testes não pegaram um patch inerte, e não é falha deles: eles medem o que o código
**declara**, e o patch declarava certo. O que faltava era a **ordem em que o Frappe executa
as coisas** — que não está no nosso código, e por isso só aparece rodando.

É a mesma família dos 31 campos: declaração correta, efeito nenhum.

### ⚠️ O que ainda não foi exercitado

Nenhuma transmissão — SEFAZ e eSocial seguem sem nunca terem falado com o Fisco, o que
exige certificado A1 real. E o bench v16 (`~/frappe-bench-16`) tem o código, mas **o site
nunca foi criado**: o banco `_a78420228ee6f61e` não existe, e a criação falha por acesso
negado do root do MariaDB.

## ~~🔴 Eventos do CT-e com a forma do evento da NF-e~~ — pago em 2026-10-09

Achado na tarefa 3.4 de `fechar-laco-cte-mdfe`, ao escrever o envio. `eventoCTe_v4.00.xsd`
declara a raiz `eventoCTe` (`<xs:element name="eventoCTe" type="TEvento">`) e `detEvento` como
`xs:any` — o XML específico do evento (`evCancCTe`, `evCCeCTe`…) vai **dentro** dele. Os
montadores de `fiscal/documento/evento_cte.py` devolviam raiz `evento` (nome da NF-e) e os campos
soltos em `detEvento`; a SEFAZ recusaria o documento. `sped-cte` (`Tools::sefazEvento`) monta
a mesma forma que o XSD.

### ✅ Implementado

Os **11** montadores passam por `_evento_cte(inf_evento, elemento)`, que devolve a raiz `eventoCTe`
e acomoda os campos no elemento-raiz do XSD do evento (nomes lidos um a um nos XSDs do `sped-cte`):
`evCancCTe`, `evCCeCTe`, `evCECTe`, `evCancCECTe`, `evIECTe`, `evCancIECTe`, `evEPECCTe`, `evGTV`,
`evPrestDesacordo`, `evCancPrestDesacordo` e `evRegMultimodal`. `assinar_evento_cte` assina a nova
raiz. `tests/test_evento_cte.py::TestFormaDoEventoCte` trava a raiz e o elemento de cada um.

### O que ficou de fora

- **Só cancelamento e CC-e têm envio** (`eventos_cte.py`). Os outros nove existem como montagem
  pura e correta, sem adaptador Frappe nem botão.
- `montar_env_evento_cte` modela um lote `envEvento` que o CT-e não usa (o `eventoCTe` vai direto);
  ficou tolerante às duas raízes, sem uso real.
- O cabeçalho SOAP `cteCabecMsg` do evento foi copiado da autorização por analogia; confirmar em
  homologação junto com a 3.1.
- A ordem dos filhos dentro de cada `ev*` não foi reconferida montador a montador nesta passagem; os
  testes por evento seguem como estavam.

## 🟡 Fonte de tempo (NTP.br): o que a mudança `fonte-de-tempo-ntp-br` deixa de fora — 2026-10-09

Medição, alerta, guarda de emissão (NF-e e CT-e) e correção opcional do `dhEmi` estão implementados e
testados (`docs/fonte-de-tempo.md`). Ficam:

- 🔴 **Limites padrão sem fonte oficial.** Aviso a partir de 1 s e crítico a partir de 60 s são escolha
  de engenharia; a tolerância de `dhEmi` está no MOC e não foi verificada. A guarda nasce **ligada**, e
  só deve ficar assim depois da calibração (tarefa 6.2 da mudança). Resolve: ler o MOC e ajustar os
  padrões em `fiscal/relogio_politica.py`.
- 🟡 **Guarda no MDF-e e na NFC-e.** A função é a mesma; falta o ponto de emissão existir
  (`fechar-laco-cte-mdfe` 5.2 e `emitir-nfce-do-pos` 4.3a, já anotados lá).
- 🟡 **SNTP sem autenticação.** O app não faz NTS; a defesa é o consenso entre fontes. Se a ameaça de
  forjamento no caminho for relevante, é mudança à parte (cliente NTS-KE).
- 🟡 **Política de uso dos servidores `.st1`** para clientes de aplicação não é publicada; a medição é
  horária por cautela. Confirmar com o NIC.br.
- 🟡 **Servidor NTP próprio do Observatório Nacional** não confirmado (a página da Hora Legal
  consultada devolveu 404).
- 🟡 **Sem prova em PostgreSQL** do cache e do campo novo do `Transmissao Fiscal`.

## Método
s expostos e quem os chama

| Método | Botão |
|---|---|
| `emissao_nfe.emitir_nfe` | ✅ |
| `eventos_nfe.cancelar_nfe` | ✅ |
| `eventos_nfe.enviar_carta_correcao` | ✅ |
| `situacao_fiscal.situacao_fiscal` | ✅ |
| `geracao_efd.gerar_efd` | ✅ |
| `entrada_nfe.importar_nfe` | ✅ — **feito nesta varredura** |
| `alerta_fiscal.verificar_prontidao_efd` | — chamado pela tela de EFD |
| `pix.dados_do_pix` e `pix.gerar_pix` | ✅ — desde a 0.267.0, na fatura em aberto; substituem `gerar_payload_pix` |
| `importar_codigos.importar_arquivo` | — utilitário de carga |
| `importar_codigos.importar_classificacao_ibs_cbs` | — idem |

O `importar_nfe` estava exposto e **sem botão nenhum** — o mesmo formato de gap que a
emissão teve, e criado dois commits antes. Achado por varredura, não por alguém tentar usar.

### ⚠️ Cinco módulos de integração sem chamador em produção

Contados **fora** do próprio arquivo — a primeira tentativa desta varredura contava o
próprio módulo e produziu 20 falsos positivos, o que vale registrar: heurística mal calibrada
produz um inventário que ninguém confia.

| Módulo | Situação |
|---|---|
| `conta_bancaria` | **órfão declarado** — espera o montador de campo livre do boleto, específico por banco ([tropicalizacao-por-area.md](tropicalizacao-por-area.md)) |
| `cte_extracao` | o CT-e tem domínio e mapeamento, e nenhuma orquestração ligada |
| `ecf_dados_empresa` | a ECF monta blocos e não tem gerador de arquivo ligado |
| ~~`assinador_esocial`~~ | ✅ pago — `TransporteEsocial` o usa |
| ~~`transmissao_esocial`~~ | ✅ pago — ver abaixo |

Os dois últimos diziam, juntos, o que a NF-e dizia antes de `emissao_nfe.py`: **o eSocial
não era acionável de um site**. A causa era estrutural, não esquecimento — `ContextoEsocial`
exige os arquivos PEM do TLS mútuo, e o **único** `ContextoEsocial(...)` do repositório
estava num arquivo de teste.

Pago por `integracao/transporte_esocial.py` (monta o contexto, dono do certificado) e
`integracao/transmissao_lote_esocial.py` (dois métodos whitelisted: transmitir e
reconsultar). O ciclo de vida dos PEM, que vivia dentro do `TransporteSefaz`, foi extraído
para `tls_certificado.ArquivosTls` — a alternativa era **copiar a escrita de uma chave
privada em disco**, que é o que `contexto_sefaz.py` proíbe.

⚠️ **Falta o botão**, e faltava mais do que isso. Ao procurar quem montaria o lote,
apareceu um buraco maior: **o S-1200 não tinha montador de árvore**. O S-1000 tinha
`montar_evento_s1000` desde o início; o evento da folha — o mais transmitido de todos — só
tinha as dataclasses. Dava para validar cada grupo e não dava para produzir o evento.

`montar_evento_s1200` fechou isso, e `integracao/folha_esocial.py` fechou a ponte com o
`Salary Slip` — inclusive os campos que faltavam em `Employee` (CPF, NIS, categoria, CBO,
lotação) e em `Salary Component` (código da rubrica).

✅ **A cadeia fechou** em 2026-09-06. `integracao/montagem_lote_esocial.py` compõe as peças
— holerite → S-1200 → evento assinado → lote —, e três telas a acionam:

| Onde | O quê |
|---|---|
| lista de `Salary Slip` | **Montar Lote eSocial** a partir da seleção |
| formulário do `Lote eSocial` | **Transmitir ao eSocial** |
| idem, com protocolo | **Consultar processamento** |

Transmitir e consultar são botões separados, e um exclui o outro: com protocolo, o lote já
foi recebido, e **reenviar duplicaria os eventos**.

O que falta agora é de outra ordem: **exercitar contra o ambiente de produção restrita**, que
exige certificado A1 real. Nenhum dos módulos do eSocial foi executado fora de teste.

### O que não mudou

- **28 dos 31 módulos seguem sem teste de bench.** A execução real continua não exercitada:
  as suítes novas são de costura estática (campo gravado × campo declarado, ordem dos
  efeitos, superfície exposta). O bench existe e sobe (`scripts/subir.sh`), mas não foi
  alcançável na sessão desta varredura.

## Varredura da frente de Estoque — 2026-09-06

### 🔴 O gap que o inventário não tinha: `contabil/perdas.py` inalcançável

`contabil/perdas.py` existia com o cálculo completo do estorno de crédito, testado, e
**nenhum módulo de `integracao/` o importava**. A única citação em todo o app era uma
docstring do Bloco K — e citação em docstring não torna código alcançável.

⚠️ **Isto não estava nesta lista.** O gap foi encontrado pela varredura *por área de
produto* (cruzar a página oficial do ERPNext com o que o app tem), não pela varredura de
costura que produziu as seções 1.1 a 1.4. Os dois métodos encontram coisas diferentes e não
se substituem: a de costura pergunta "o campo que este código escreve existe?"; a de área
pergunta "o que o produto oferece aqui, e nós cobrimos?".

**Pago no mesmo dia:** `integracao/perda_estoque.py` + `setup/campos_estoque.py`, ligados a
`Stock Entry` e `Stock Reconciliation` em `hooks.py`. Detalhado em `estoque-estado.md`.

### Gaps novos, declarados

1. **Transferência entre estabelecimentos não emite NF-e.** Mover mercadoria entre CNPJ
   diferentes da mesma empresa é fato gerador (CFOP 5152/6152); no ERPNext é um
   `Stock Entry` com `purpose = "Material Transfer"`, e a emissão deste app está ligada a
   `Sales Invoice`, `Delivery Note`, `Purchase Invoice` e `Purchase Receipt` — **não a
   `Stock Entry`**. A transferência acontece e nenhum documento fiscal nasce.

   Bloqueado por decisão de modelagem, não por código: estabelecimento com CNPJ próprio é
   `Company` separada ou `Warehouse` com CNPJ? A resposta muda o que é "transferência" e o
   que é "venda entre empresas".

2. **O estorno apurado não vira lançamento na EFD.** O valor fica no documento; o registro
   é ajuste de apuração no `E111` do Bloco E, já listado em `sped-fiscal.md`.

3. **Percentual de quebra tolerada por UF.** Não implementado por falta de fonte única —
   varia por estado e por produto, e inventar o número seria criar regra fiscal sem base.

### O que a varredura confirmou como já pronto

`Item` com NCM/CEST/origem, rastreabilidade de lote traduzida para o grupo `rastro` da NF-e,
Bloco H (inventário, inclusive item em poder de terceiro) e Bloco K. Cinco dos oito recursos
anunciados pelo ERPNext são fiscalmente neutros.

## ~~🔴 Consumo indevido da SEFAZ~~ — pago em 2026-09-07

Encontrado em 2026-09-07, cruzando o app com uma lista de conceitos de arquitetura backend.
Busca por `consumo indevido`, `656`, `rate limit`, `throttle` e `backoff` em todo o código e
em `docs/`: **nenhuma ocorrência**. O app transmite para a SEFAZ sem controle de cadência.

### A regra, verificada em fonte oficial

`cStat 656 — Consumo indevido pelo aplicativo da empresa` **bloqueia o CNPJ por uma hora**,
com desbloqueio automático. O gatilho típico é reconsultar depois de um `cStat 137` sem
esperar o intervalo.

⚠️ **A armadilha que torna isto grave**, e é o que muda o desenho: *"se retomar a consulta
antes de completar 1 (uma) hora, o tempo é zerado e a contagem reiniciará"*.

Ou seja: **um laço de retentativa mantém a empresa bloqueada indefinidamente**, e cada
tentativa piora a situação. É o caso raro em que a reação instintiva a um erro de
transmissão — tentar de novo — é a pior ação possível. Nada no código diz isso hoje.

### Por que a fila não resolve sozinha

`integracao/fila_fiscal.py` protege contra **duplicidade** (`job_id` determinístico +
`deduplicate`), que é outro problema. Ela não impõe **cadência**. E há um risco embutido:
`frappe.enqueue` não repete sozinho hoje, mas quem acrescentar `retry` a um job de
transmissão — coisa razoável de se querer — cria o bloqueio permanente sem perceber.

### ✅ Implementado

`fiscal/consumo_indevido.py` (a regra de tempo, pura) + `integracao/consumo_indevido.py` (a
guarda e o registro) + DocType `Bloqueio Sefaz`, ligados no **ponto único** `_contexto` do
`TransporteSefaz` — por onde as cinco operações passam antes da rede.

A guarda levanta `BloqueadoPorConsumoIndevido` com o horário de liberação e a instrução
explícita de **não insistir**. Detalhado em
[consumo-indevido.md](consumo-indevido.md).

⚠️ **A primeira versão causou uma regressão que a suíte pegou**: importar o módulo no topo
de `transporte_sefaz.py` derrubou 25 testes, porque aquele adaptador é livre de `frappe` de
propósito. Corrigido por injeção — e o desenho ficou melhor, com a dependência explícita no
construtor em vez de escondida num import.

### O que ficou de fora

**Nada — e a primeira redação desta seção errava.** Dizia que faltava cobrir CT-e e MDF-e,
o que sugere transmissão desguarnecida. Conferido: eles **não transmitem** ainda (há URLs
de autorizador e leiaute puro, nenhum caminho de envio). O risco é o futuro, e está coberto
por teste: a suíte varre todo `integracao/` procurando construções de `TransporteSefaz` e
exige `guarda` em cada uma.

### Fontes

- Portal da NF-e — Notas Técnicas e MOC do documento correspondente.
- SEFAZ-ES, comunicado sobre controle automático de consumo indevido: bloqueio de 1 hora,
  desbloqueio automático, e a contagem que reinicia a cada tentativa antecipada.

## Contrato com o ERPNext — 2026-09-09

Achado ao **medir** a tropicalização, e não ao procurar bug: o contato do app com o ERPNext
tinha quatro formas, e só três se declaravam.

| Forma | Declarada em | DocTypes |
|---|---|---|
| campo acrescentado | `setup/campos*.py` | 24 |
| comportamento ligado | `hooks.py` | 17 |
| DocType próprio | `registros_fiscais/doctype/` | 6 |
| **leitura** | ~~lugar nenhum~~ → `setup/leituras_do_erpnext.py` | **13** |

### ✅ As 13 leituras, pagas no mesmo dia

Campo e hook são coisas **nossas**, que mudam quando nós mudamos. Leitura é dependência de
estrutura **alheia** — muda quando o ERPNext muda, e nada acusava.

O caso mais grave: o Bloco K da EFD é montado a partir de `Work Order`, e o módulo
`manufacturing` **existe no app só por essa leitura** — nenhum campo, nenhum hook. Renome de
`actual_start_date` = arquivo entregue ao Fisco errado, com a suíte pura verde. Mesma
exposição em `Stock Ledger Entry` (Bloco H), `Batch` (grupo `rastro`) e `Dynamic Link` (a
ligação que revela a UF, e a UF decide CFOP e alíquota).

Agora há duas conferências: uma pura, que reprova leitura nova sem declaração; e uma de
bench, que confere DocType e coluna num site real — a única coisa no projeto que pega um
renome do ERPNext, e pega na atualização em vez de na entrega.

⚠️ Nota de método: a varredura manual achou **onze**; o teste achou **treze**. `Dynamic Link`
e `Has Role` escaparam porque a varredura procurava numa lista que ela mesma montou.

### ✅ O mapa de indicador tinha uma entrada inalcançável

`INDICADOR_POR_DOCUMENTO` mapeava `POS Invoice` para `indNFCe`, e a função **nunca recebe um
`POS Invoice`** — ele não está no `hooks.py`. Entrada inalcançável dentro de estrutura viva é
pior que ausência: dá a impressão de que o caso está coberto.

Separada em `INDICADOR_QUANDO_LIGARMOS`, que é o que ela de fato é: decisão registrada para
quando o gap for pago.

O perigo maior era o inverso, e agora tem teste: a leitura usa `.get(doctype, "indNFe")`, e
um DocType **ligado e ausente do mapa** cairia em nota modelo 55 sem erro. Para um cupom,
isso faz a combinação CST/cClassTrib passar pela tabela errada — aprovada aqui, rejeitada
pela SEFAZ.

### ✅ NFC-e não saía do POS do ERPNext

**Pago em 2026-12-23**, ver 5.5. O texto abaixo é o registro de quando o gap foi medido.

`POS Invoice` é o documento de ponto de venda do ERPNext e **não recebe campo fiscal
nenhum**. A NFC-e do app é emitida a partir de `Sales Invoice` com modelo 65.

Consequência: quem usa o **POS do ERPNext** não emite NFC-e. Não é lacuna de cálculo — o
modelo 65 está pronto na camada pura (chave de acesso, autorizadores, QR Code) —, é lacuna
de **costura**: falta o conjunto de campos, o hook e o botão nessa tela.

Não foi feito agora porque é frente própria: o POS tem fluxo de caixa, contingência offline
(que a NFC-e admite e a NF-e não) e impressão de cupom. Tratá-lo de passagem produziria meia
emissão.

### O que a medição também mostrou, e não é gap

- **30 de 534 DocTypes tocados (5,6%)**, e **15 dos 21 módulos sem contato nenhum**. Não é
  lacuna: CRM, Projects, Support e afins não têm consequência fiscal. A tropicalização é
  estreita e profunda.
- **`stock` + `accounts` = 71% dos campos.**
- **Os mesmos 30 campos de linha em 4 tabelas-filhas e 16 de cabeçalho em 4 documentos** —
  mas o código **não duplica**: `campos_documento.py` gera os quatro num laço só. Quem
  replica é o modelo do ERPNext, que separa por papel comercial onde o fisco separa por
  modelo de documento.

## PostgreSQL — 2026-09-17

Segundo banco provado (`v16pg.localhost`): `new-site`, `install-app` de erpnext, erpnext_brasil
e hrms, `migrate`, índice e campos conferidos. Dois bugs **do Frappe** em Postgres foram
corrigidos em patches (`contrib/frappe/`) e um contorno ficou no `install.py` enquanto os PRs
não entram; a única consulta SQL crua do app foi reescrita e ganhou teste de bench
(`tests_bench/test_efd_inventario.py` — `efd_inventario` sai da lista de módulos sem
cobertura real). Gaps que ficam declarados: ~~CI continua sem bench~~ (resolvido em
2026-12-24); **`docker-compose.yml` continua só MariaDB**; **os PRs ao Frappe ainda não foram
abertos**. Detalhe em [postgresql.md](postgresql.md).

**Desde 2026-12-23 o PostgreSQL é o banco de trabalho.** 🟡 Faturar nele depende dos patches de `contrib/erpnext`,
e **cancelar** a fatura, do `contrib/frappe/0004`, reaplicados a cada atualização. Desde 2026-12-24 o CI os aplica, e falha se algum deixar de se aplicar.

🟡 **Cadastro repetido no PostgreSQL é barrado só em parte.** Os 27 casos provados coincidem com o MariaDB depois dos patches 0008 a
0010, mas a recusa é uma consulta antes de gravar, não um índice: gravações simultâneas ainda passam. Centro de custo, grupo de
item, unidade e outros cadastros aceitam nomes que só diferem na caixa. Detalhe em [auditoria-postgresql-v16.md](auditoria-postgresql-v16.md).

## Método


Para reproduzir esta varredura:

- **Costura**: cruzar `hooks.py` × `setup/custom_fields.py` × grafo de importação, e
  conferir se todo `doc.get("br_…")` e todo `linha.br_… =` tem campo declarado.
- **Alcançabilidade**: um módulo de `integracao/` é alcançável se aparece em `hooks.py`,
  é importado por outro módulo, ou tem `@frappe.whitelist()`. Nenhum dos três é órfão.
- **Pendências declaradas**: extrair bullets sob cabeçalhos "Ainda por implementar",
  "Fora de escopo", "Pendências", "O que falta", ignorando linhas com `~~`.

## ~~🟡 Inutilização não vira registro~~ — pago em 2026-10-09

`integracao/inutilizacao_fiscal.inutilizar_faixa(numeracao, inicial, final, justificativa)` envia a inutilização e grava
o resultado em `Transmissao Fiscal` (`tipo = "Inutilização"`, documento = a série `Numeracao Fiscal`, com
`numero_inicial`, `numero_final` e `justificativa`, campos novos do DocType). Recusa **antes de chamar** a SEFAZ faixa
acima do contador ou com número que já tem desfecho (`validar_faixa_a_inutilizar`); rejeição é gravada e commitada
antes do erro. O relatório `Lacunas de Numeracao` desconta as faixas aceitas.

### O que ficou de fora
- 🔒 O envio real depende de certificado A1 e homologação: o bench usa transporte falso.
- ~~Falta o botão "Inutilizar faixa"~~ — pago em 2026-12-24: está na tela da `Numeracao Fiscal` (modelos 55 e 65), e a
  faixa que ficou sem resposta aparece no relatório como "Inutilização pendente". Conferido no navegador em 2026-12-27, com
  SEFAZ falsa. A conferência achou e corrigiu o diálogo que fechava antes da resposta e apagava a faixa digitada.
- Os campos novos exigem `bench migrate` nos sites (o teste de bench faz `reload_doc` só no site em que roda).

## ~~🟡 MDF-e e CT-e sem laço fechado~~ — pago em 2026-10-10 (sem homologação)

`emitir_mdfe`, `encerrar_mdfe` e `cancelar_mdfe` ligam o `Shipment` à SEFAZ (lote e recibo; eventos sem lote), gravam o
`Transmissao Fiscal` em todo desfecho e põem chave e protocolo no `Shipment`; a tela (`emissao_mdfe.js`) oferece o botão
certo por estado. `cte_extracao` e `mapeamento_cte` deixaram de ser órfãos na tarefa 4.1. Ver
[mdfe-operacional.md](mdfe-operacional.md) e [cte-operacional.md](cte-operacional.md).

### O que ficou de fora
- 🔒 **Nada foi enviado a uma SEFAZ real** (CT-e 3.1, MDF-e 5.1): exige certificado A1 e homologação. O envelope vem do `sped-mdfe`
  e do XSD (fonte secundária); o `cUF` do cabeçalho SOAP do MDF-e é herdado do CT-e por analogia.
- **Códigos do MDF-e não lidos no MOC**: `103`, `105`, `100` e `135` vêm do `sped-mdfe` e da tabela comum. A leitura só aceita o
  `100` como autorizado e o `135` como evento registrado; não há tabela de denegação do MDF-e.
- 🟡 **Aquaviário: grupos opcionais sem campo** (2026-12-26). Contêineres do CT-e e, no MDF-e, terminais de carga e descarga e
  unidades vazias têm montagem testada, e a tela não os oferece. Quem precisar deles não emite por aqui.
- 🟡 **Aéreo: manuseio que pede observação não emite** (2026-12-26). Gelo seco (06), não restrito (07), carga consolidada (08),
  autorização anexa (09) e outro (99) exigem detalhe em `compl/xObs`, que o CT-e do app não leva. São recusados com o motivo.
- 🟡 **Aéreo: aeródromos não conferidos.** O app confere só o formato IATA ou OACI. Peso e cubagem não vão juntos, porque a fatura
  tem uma só quantidade de carga.
- 🟡 **Ferroviário: tráfego mútuo por fonte secundária** (2026-12-26). As regras G029 a G032 vêm de transcrição do MOC, não do manual
  oficial. A chave do CT-e de origem é conferida por formato, modelo e dígito, sem consulta à SEFAZ. As siglas das estações não
  são conferidas com tabela nenhuma.
- 🟡 **Despacho de armazém: provado só no `Shipment`** (2026-12-26). O teste envia um embarque fluvial e confere que nenhum MDF-e
  sai. O despacho por rota do `sus_brasil` ainda não foi escrito: quando existir, precisa de teste próprio, no app dele.
- 🟡 **Aquaviário: chave alfanumérica nos contêineres.** `cte_aquaviario.py` ainda recusa a chave de NF-e com CNPJ alfanumérico, que o
  pacote `PL_CTe_400_RTC` já aceita. Não há campo na tela para contêiner, então hoje ninguém chega a essa recusa.
- ✅ **CT-e e MDF-e saíam sem QR Code**, corrigido na 0.268.0. O esquema dá `infCTeSupl` e `infMDFeSupl` como opcionais, e a
  SEFAZ rejeita sem eles (850 e 480): nenhum dos dois seria autorizado. A regra vem de fonte secundária, e o formato, do XSD.
- 🟡 **Sem contingência com impresso no CT-e e no MDF-e** (2026-12-27). FS-DA, EPEC e a contingência do MDF-e pedem o parâmetro
  `sign` no QR Code. O app não emite nelas, e o montador recusa.
- 🔴 **Sem DACTE nem DAMDFE.** O QR Code vai no XML, e não há impressão que o mostre (tarefa 5.1 de `tropicalizar-demais-modulos`).
- ✅ **CT-e na EFD como se fosse NF-e**, corrigido na 0.269.0. A fatura de transporte e o frete comprado saíam no `C100`, modelo 55,
  com chave de modelo 57, e o ICMS do CT-e emitido não entrava no `E110`. Agora vão no Bloco D (`integracao/efd_transporte.py`).
  **Quem já entregou EFD com CT-e gerada pelo app deve conferir o período.**
- 🟡 **Bloco D: leituras não conferidas no PVA** (2026-12-27). `VL_NT` nos CST 40 e 41, `IND_FRT` pelo tomador e `1` no frete comprado.
  A compra não guarda os municípios nem o tipo do CT-e: a tela avisa para completar no PVA.
- 🔴 **Bloco D sem `D101`.** O DIFAL do transporte a não contribuinte de outro estado não é gerado: se a linha da fatura o tiver, ele
  soma no `E300` sem o registro do documento.
- ✅ **Estrutura do arquivo da EFD**, corrigida na 0.270.1 pelo manual do leiaute 021: faltavam a abertura e o encerramento dos blocos
  B e G, e as linhas terminavam só em LF, sem nada na última. O manual exige os dois.
- 🔴 **Blocos B e G sem leitura do site.** Saem declarados sem dados. Quem é do Distrito Federal (ISS) ou toma crédito de ICMS do
  ativo (CIAP) precisa completá-los no PVA; a tela avisa.
- 🟡 **A versão do leiaute não é conferida com o período.** De janeiro de 2027 em diante a empresa tem de trocar para `021`.
- 🔴 **ICMS-ST na própria operação não existe no app** (verificado em 2026-12-27). O CST 10 e o 70 e os CSOSN 201 a 203 não são
  oferecidos nem montados, e nenhum documento guarda base e valor do ST. O cálculo (`fiscal/impostos/icms.calcular_icms_st`) e a
  apuração (`contabil/efd_icms_st.py`) estão prontos e sem uso. O cadastro da margem existe desde a 0.271.0
  ([`icms-st.md`](icms-st.md)). Falta: a linha do imposto na fatura; os grupos do XML; e então o `C100`, o `C190` e o `E200`/`E210`. **A empresa que é substituta tributária não pode usar o app.**
- 🔴 **Compra com ICMS-ST** não tem onde informar o imposto retido pelo fornecedor. No `C100` e no `C190` ele sai zerado.
- 🟡 **`IND_BENEFICIO`**, campo novo do leiaute 021 no `E111` e no `E220`, entre outros. O app não gera esses registros.
- 🟡 **Bloco 1 só com as respostas** (2026-12-27). O `1010` sai do cadastro da empresa; os registros que um "Sim" obriga (`1100`,
  `1200`, `1250`, `1300`, `1390`, `1400`, `1500`, `1601`, `1700`, `1800` e as GIAF) são completados no PVA, com aviso na tela. O app
  não confronta a resposta com os documentos: vendeu com cartão e respondeu "Não", sai "N".
- 🟡 **Aquaviário: tabelas não conferidas.** Tipo de embarcação e portos são do Ministério dos Transportes; o app confere só o
  formato. Embarcação sem IRIN não emite, porque o leiaute o exige sempre.
- 🟡 **O MDF-e emitido não leva o produto predominante (`prodPred`) nem as UFs do percurso (`infPercurso`).** Os dois têm
  montador, e o `Shipment` não pede os dados. Falta conferir no MOC em que viagem a SEFAZ os exige.
- **Cancelar MDF-e encerrado**: a recusa local é conservadora (regra do MOC não lida no texto oficial).
- **Cinco montadores de evento do MDF-e ainda têm a forma da NF-e** (raiz `evento`, campos soltos em `detEvento`): condutor, inclusão de
  DF-e, pagamento da operação, confirmação de serviço e alteração de pagamento. A SEFAZ os recusaria. Cancelamento e encerramento foram
  corrigidos (`eventoMDFe` + `evCancMDFe`/`evEncMDFe`); os outros não têm gatilho de tela (tarefa 5.6).
- **`integracao/transporte_sefaz.py` está em 320 linhas**, o limite de `test_arquitetura`: o próximo método exige extrair módulo.
- **Telas não abertas em navegador** (`emissao_cte.js`, `emissao_mdfe.js`).
- Os campos `br_chave_acesso` e `br_protocolo_autorizacao` do `Shipment` exigem `bench migrate` nos sites.

## 🟡 Virada de 2027: o que fica de fora — 2026-12-22

Ver a change `virada-2027`.

- ✅ **Alíquota vazia vira zero no Frappe** — corrigido em 2026-12-27. De 01/03/2027 em diante, a venda com alíquota de IBS
  ou CBS vazia é recusada, salvo quando a tabela oficial diz que o zero é o certo (`fiscal/impostos/aliquota_ausente.py`).
  Sem a tabela importada, o zero também é recusado. **Fora da regra:** a compra, porque o regime do fornecedor não está no
  cadastro, e a devolução, que repete os tributos da nota original.
- 🟡 **Alíquotas de 2027** só para tributação integral do regime normal.
- 🟡 **Jornada** só avisa; ponto e hora extra da EC 141/2026 ficam fora (`docs/rh-jornada.md`).
- 🔴 **Tabelas de INSS e IRRF de 2027** não publicadas; holerite de 2027 é recusado (`corrigir-ano-da-folha` 2.1).
- ✅ **Campos de jornada e hook** testados em site real (`tests_bench/test_jornada.py`).
- ✅ **XML sem PIS/COFINS** validado contra o XSD `PL_010i` em 2026-12-26 (`scripts/conferir_virada_no_xsd.py`); falta a homologação.
- 🟡 **Split payment** é só simulação. Tem teste de bench e foi conferido na tela em 2026-12-23.
- 🟡 **Não implementados:** Imposto Seletivo no XML, eventos de NF-e da NT 2026.011, EFD-Reinf R-4010, lucro presumido (LC 239/2026), eSocial S-2206.

## Revisão da virada de 2027: defeitos corrigidos — 2026-12-22

Corrigidos no código e cobertos por `tests/test_revisao_virada_2027.py`. **Nada disto rodou em site**: o clone do app
no bench está atrasado.

| Defeito | Correção |
|---|---|
| Base de IBS/CBS incluía ICMS, PIS e COFINS | excluídos até 2032 (LC 214/2025, art. 12, § 2º, V) |
| Compra usava o CRT da empresa compradora | CRT fica vazio na compra; IBS/CBS zerado em item de tributação integral gera aviso |
| Alíquota de teste de 2026 aceita em 2027 | recusada |
| Devolução não salvava com a apuração ligada | estorna com sinal negativo, pelas regras da data da nota original |
| NF-e sem `IBSCBSTot` | total montado com `ICMSTot` |
| Item com IPI saía como não tributado e sem `cEnq` | CST 50 quando há valor; `cEnq` 999 |
| `<imposto>` aninhado em outro `<imposto>` na NF-e | corrigido (achado durante a correção) |
| Apuração e `dhEmi` em regimes diferentes | emissão recusada |
| MEI com CRT 1 | CRT 4 na NF-e e no CT-e (fonte secundária) |
| Split payment ignorava adiantamento | adiantamento entra como pagamento, com tributo proporcional |
| Jornada: texto dava `TypeError`; avisava desligado | converte os campos; desligado não recebe aviso |
| IRRF retinha R$ 23,77 de quem ganha R$ 5.000,00 | usa o desconto simplificado quando é melhor (Lei 9.250/1995, art. 4º, § 2º) |

**Continua aberto**

- 🔴 **Virada em 01/03/2027 depende do STF.** O acordo foi homologado pelo relator em 21/12/2026 e está em vigor, mas o
  Plenário não o referendou. Se cair, basta trocar `INICIO_DA_COBRANCA` em `transicao_reforma.py` para 01/01/2027.
- 🔴 **Nenhuma escrituração obrigatória sai pronta para entrega.** Situação por obrigação, prazos e ordem sugerida em
  [`relatorios-obrigatorios.md`](relatorios-obrigatorios.md).
- 🔴 **NF-e de devolução** não é emitida: falta `finNFe` 4 e a nota referenciada. O estorno só vale para o documento.
- 🟡 **Devolução na EFD** sai com valor positivo, mas `IND_OPER` ainda vem do DocType, não do sentido da devolução.
- 🟡 **`cEnq` de isenção e suspensão de IPI** não é modelado.
- 🟡 **Pagamento a autônomo** (inclusive nanoempreendedor): sem INSS de 11% nem IRRF pela tabela mensal.
- 🟡 **Nanoempreendedor** (LC 214/2025, art. 26, IV: pessoa física com receita abaixo de 50% do limite do MEI) não tem
  cadastro próprio. Não é contribuinte de IBS/CBS; na compra, deixe as alíquotas vazias. A dispensa de CNPJ e de nota
  até 31/12/2028 (Ato Conjunto RFB/CGIBS 6/2026) foi lida só em fonte secundária.
- 🟡 **IRRF:** faltam 13º, férias, pensão alimentícia e a retenção de 10% sobre dividendos acima de R$ 50 mil no mês.
- 🟡 **CSRF** (`calcular_csrf_do_pagamento`) não está ligada a nenhum documento.

## Entes públicos: o que fica de fora — 2026-12-22

Ver [`entes-publicos.md`](entes-publicos.md).

- 🔴 **Retenção de PIS, COFINS e CSLL entre empresas privadas em janeiro e fevereiro de 2027.** `calcular_csrf_do_pagamento` mantém
  4,65% por causa do acordo do STF (homologado em 21/12/2026), mas a IN RFB 2.356, publicada em 16/12, manda reter só
  1% de CSLL desde 01/01/2027. As duas fontes conflitam; confirme com o contador antes de pagar em janeiro.
- 🔴 **Redutor de 2028 em diante** e a redistribuição da CBS de 2029 a 2032: sem regra carregada, o cálculo é recusado.
- 🟡 **Nota de recebimento de pagamento** (`tpOperGov` 2 e 4) não é emitida.
- 🟡 **Compra pública** só com `cClassTrib` 000001.
- 🟡 **Compra feita por ente público que usa o app:** as alíquotas redistribuídas do fornecedor não são conferidas.
- 🟡 **Retenção federal antes de 2027** (IN RFB 1.234/2012) é recusada: a tabela não foi carregada.
- 🟡 **CSLL por convênio** com estados e municípios não é coberta.
- 🟡 **IBS e CBS na base da retenção:** interpretação de "valor a ser pago"; a IN não trata do ponto.
- 🟡 **A retenção não gera lançamento contábil** nem reduz o saldo da fatura.
- 🟡 **CGIBS** reconhecido pela natureza 135-0 por inferência.
- 🟡 **MCASP** não foi lido; as naturezas do PCASP vêm de fonte secundária.
- ⚪ **Servidores públicos** (S-1202, S-1207, RPPS), SICONFI e execução orçamentária ficam no sistema do ente.

## eSocial: o que fica de fora — 2026-12-22

Ver [`esocial-ciclo-da-folha.md`](esocial-ciclo-da-folha.md).

- 🔴 **Nunca transmitido**, nem em produção restrita.
- 🔴 **13º salário** (`indApuracao` 2) não é montado.
- 🔴 **Desligamento (S-2299), afastamento (S-2230), alteração contratual (S-2206) e sem vínculo (S-2300)** não têm tela.
- 🟡 **Uma empresa por raiz de CNPJ;** filiais em cadastros separados não são reunidas.
- 🟡 **`infoIRComplem`** (dependentes, plano de saúde, previdência complementar) não é enviado no S-1210.
- 🟡 **Uma data de pagamento por holerite.**
- 🟡 **Aprendiz, doméstico, temporário e intermitente** não são cobertos.
- 🟡 **Transmissão sem fila:** a tela espera até cinco consultas de 5 segundos.
- 🟡 **Certificado de procurador** não é suportado.

## Tributação do item e da venda — 2026-12-22

Ver [`tributacao-do-item.md`](tributacao-do-item.md).

- 🟡 **CSOSN 201 a 203 e 900** não são montados. O 900 é o que o MEI usa em remessas.
- 🟡 **ICMS-ST anterior (CST 60 e CSOSN 500)** vai sem os valores retidos. Na venda a contribuinte, a UF pode recusar
  (rejeição 938).
- 🟡 **CFOP permitido ao MEI** (rejeição 337) não é conferido.
- ✅ **`C100` de nota cancelada**, corrigido na 0.244.1: leva só a identificação do documento, como manda a Exceção 1 do guia
  (3.2.5). Antes saía com participante, data e valores.
- ✅ **Bloco 0 da EFD sem participantes, unidades e itens**, resolvido na 0.245.0: ver
  [`sped-fiscal.md`](sped-fiscal.md), "O que entra no arquivo".
- ✅ **Bloco 0 sem o `0100` e o `0002`**, resolvido na 0.247.0 com o DocType Contabilista e a Classificação do
  Estabelecimento na empresa.
- 🟡 **Tabela 4.5.5 (classificação do `0002`)** lida em fonte secundária: a página oficial do SPED não abriu. Conferir no PVA.
- 🟡 **Contador da ECF digitado à parte:** as Respostas ECF têm nome, CPF e CRC próprios e ainda não usam o DocType
  Contabilista.
- 🟡 **`0175` e `0205` (alteração de participante e de item)** não são gerados: o Bloco 0 leva o cadastro de hoje, e não o do
  último documento do período. Gerar um mês antigo depois de mudar o cadastro declara o dado novo.
- ✅ **Inventário (Bloco H) na data errada**, corrigido na 0.246.0: o de 31/12 vai na EFD de fevereiro, com a data de 31/12.
  Ver [`sped-fiscal.md`](sped-fiscal.md), "Qual inventário vai em qual mês".
- 🟡 **Inventário por outro motivo** (`MOT_INV` 02 a 06: mudança de tributação, baixa, regime, Fisco, ST) não é gerado.
- 🟡 **Fatura cancelada que nunca foi transmitida** (sem chave) interrompe a geração da EFD com mensagem. Ela não consumiu
  número na SEFAZ e não deveria ser escriturada; falta decidir como distinguir (visto em 2026-12-24).
- 🟡 **EFD de empresa do Simples:** a linha com CSOSN não gera `C190`. Falta confirmar no guia como informá-la.
- 🟡 **NT 2026.005 (IBS e CBS do Simples):** implementada na NF-e e na NFC-e por análises de terceiros e pelo XSD.
  Falta ler o PDF oficial e transmitir em homologação antes de 01/03/2027.
- 🟡 **Alíquota efetiva de IBS e CBS no Simples** não é calculada a partir da receita de 12 meses: é digitada todo mês
  na empresa. O app não avisa quando ela é do mês anterior.
- 🟡 **Simples com CST 620 (monofásico)** e **excesso de sublimite vendendo a ente público** são recusados com mensagem.
- 🟡 **Venda do Simples a ente público** leva `pRedutor` zero, leitura do art. 472 da LC 214/2025 não confirmada na NT.
- 🟡 **O CT-e emitido não leva as NF-e transportadas (`infDoc`) nem a partilha do ICMS (`ICMSUFFim`).** Os dois grupos
  têm montador (`cte.montar_infnfe`, `cte.montar_icms_uf_fim`), mas a tela não pede os dados. Visto em 2026-12-24.
- 🔴 **NT 2026.005 em CT-e, BP-e e NFCom:** os campos equivalentes não são montados.
- 🟡 **O DAS** não é calculado nem provisionado.
- 🟡 **Origem da nota de entrada importada** vem do cadastro do item, não do XML do fornecedor.
- 🟡 **ICMS, PIS e COFINS da compra** não são lançados no razão: falta decidir o direito ao crédito.
- ✅ **Alíquota interestadual** — paga na 0.265.0, em 2026-12-27: a venda para outro estado recebe a alíquota do Senado, com
  aviso, sem trocar a digitada ([`tributacao-do-item.md`](tributacao-do-item.md)).

## NFS-e nacional — 2026-12-23, revista em 2026-12-26

Ver [`nfse-estado.md`](nfse-estado.md) e [`nfse-fontes.md`](nfse-fontes.md).

- 🔴 **Nunca falou com a Sefin.** A emissão (0.252.0), o cancelamento (0.253.0) e a tela (0.254.0) existem e foram provados com
  a Sefin simulada; falta a homologação, com o certificado do cliente.
- 🟡 **A NFS-e cancelada por fora continua Autorizada aqui** até alguém pedir o cancelamento dela: só então os eventos são
  consultados. Não há verificação periódica.
- 🟡 **Só o cancelamento direto é montado:** não há substituição, nem pedido de análise fiscal, que é o caminho quando o
  prazo do município acabou.
- 🟡 **As regras de rejeição do evento (Anexo II) não foram conferidas:** a recusa do município aparece só na resposta.
- 🟡 **O relatório de notas por situação não lê `Transmissao Nfse`**: ele só mostra os documentos da SEFAZ.
- 🟡 **Os nomes dos campos do JSON da Sefin vêm de bibliotecas de terceiros**, que coincidem entre si: o Swagger oficial só
  abre com certificado digital. Errados, a nota não seria autorizada, e o desfecho apareceria como recusa ou incerto.
- 🟡 **O endereço da Produção Restrita** (`/API/SefinNacional`) foi deduzido da página oficial do Swagger. As bibliotecas
  usam `/SefinNacional`; sem certificado, os dois respondem 403.
- 🟡 **O algoritmo da assinatura da DPS (SHA-1) vem de um manual de 2022**, o único texto oficial encontrado que o nomeia.
  Há bibliotecas de terceiros que declaram assinar em SHA-256. Só a homologação confirma.
- 🟡 **O app não confere se o certificado é do emitente da DPS** nem de quem o representa: a falta só aparece na rejeição
  `E0718`.
- 🟡 **O CI da suíte pura não verifica a assinatura com certificado:** `cryptography` não é instalada lá, e esses testes são
  pulados. A canonicalização é verificada.
- 🔴 **Porto Velho, fora do Simples:** o caminho é o municipal, **bloqueado: manual não obtido**. A emissão é recusada
  com o motivo.
- 🟡 **Só Porto Velho está mapeado** como município de emissor próprio. Nos outros, quem não é do Simples recebe
  "desconhecido", até a empresa preencher o Emissor da NFS-e.
- 🟡 **O dígito verificador da chave da NFS-e não é conferido:** a documentação diz "módulo 11", sem os pesos.
- 🟡 **Tabela de INDOP em transição:** o código `030102`, usado em serviço de saúde, muda de "endereço do adquirente"
  (Anexo C) para "local da prestação" (Anexo VII), e o Anexo I v1.02 deixa a data da troca em branco. As duas edições
  estão embarcadas, e falta fonte para decidir qual vale em cada data. Os anexos I e VII também discordam em `050201` e
  `080101`.
- ✅ **A situação da NF-e, da NFC-e, do CT-e e do MDF-e ficava escondida no Frappe 16**, nos indicadores da aba de conexões.
  Desde a 0.254.1 fica na faixa do topo, como a da NFS-e (`public/js/faixa_fiscal.js`). Na recusa, a faixa aponta o registro, e
  não repete o motivo: a consulta de situação devolve só o nome dele.
- 🟡 **Conta dividida entre paciente e operadora não emite NFS-e.** É preciso faturar a parte de cada um em separado, e o app não
  faz essa divisão. A recusa é escolha do projeto: falta fonte que diga como documentar a coparticipação.
- 🟡 **O convênio do Marley Health foi lido no código dele (16.6.1), e não testado com ele instalado.** Os testes simulam os
  campos `insurance_payor` e `insurance_coverage_amount` da linha e o cliente vinculado à operadora. A glosa, quando a
  operadora recusa pagar depois da nota, não muda a nota. Se o Marley Health for desinstalado, a fatura que guarda a operadora
  mostra erro do banco na tela e não emite (conferido em 2026-12-26, nos dois bancos).
- 🟡 **A fatura gratuita é reconhecida só pelo total zero.** O app não sabe que um atendimento é do SUS: se alguém o faturar com
  valor, a nota sai.
- 🟡 **A discriminação da NFS-e confia no nome do cadastro do item.** Se o próprio item se chamar "Exame de fulano" ou trouxer um
  diagnóstico, isso vai para a nota: o app não procura dado clínico no nome. O nome do serviço também pode, por si só, sugerir
  uma condição de saúde ("Quimioterapia"), e a nota precisa dizer que serviço foi prestado.
- 🟡 **O nome oficial do serviço só aparece no item depois de salvo.** Item cadastrado antes da 0.255.0 fica sem ele até a
  próxima gravação, e um código antigo errado só é recusado na emissão. O app não confere se o código nacional combina com o
  Código do serviço (LC 116), que vai na EFD.
- 🟡 **O botão da NFS-e depende do código de tributação nacional no item.** Sem ele em item nenhum, a fatura é tratada como venda
  comum e oferece NF-e. Fatura com mercadoria e serviço também: a NFS-e a recusaria, e é preciso faturar em separado.
- 🟡 **A emissão em massa da lista de faturas ainda oferece NF-e para fatura de serviços.** Só o botão do formulário se cala.
- ✅ **O servidor aceitava emitir NF-e e NFC-e de fatura de transporte.** Só o botão do formulário se calava. Desde a 0.254.2 a
  emissão e a fila recusam, e a emissão em massa diz quais faturas ficaram de fora. A nota que já estava sem resposta ainda se
  resolve.
- 🟡 **Fatura corrigida antes da 0.253.1 pode ter o número e a chave da nota antiga.** A atualização não mexe nela. Cancelar e
  corrigir de novo limpa os campos ([idempotencia-das-emissoes.md](idempotencia-das-emissoes.md#o-documento-corrigido)).
- 🟡 **Cancelar a fatura só avisa da NFS-e que continua valendo.** Para NF-e, NFC-e, CT-e e MDF-e, a tela mostra a situação e o
  botão de cancelar, sem aviso na hora.
- 🟡 **A corrigida com o prazo de cancelamento vencido fica sem nota própria**, e a EFD do período é recusada até isso se
  resolver (`CHV_NFE` é obrigatória). O caminho fiscal, como a nota de devolução, não é sugerido pelo app.
- 🟡 **A emissão da NFS-e recusa** fatura com itens de serviços diferentes, com retenção de tributos federais, com cobrança
  na tabela de impostos fora do preço, de cliente sem CPF ou CNPJ ou com endereço no exterior.
- 🟡 **PIS e COFINS próprios não vão na NFS-e:** o grupo é montado pela DPS, mas a fatura não o preenche. Também não há aviso.
- 🟡 **A carga tributária aproximada é uma só por empresa**, e não por serviço. Empresa com carga zero de verdade é tratada
  como não preenchida.
- 🟡 **O indicador da operação é conferido no Anexo C**, e no Anexo VII só se o Anexo C não o tem. É escolha do projeto,
  enquanto não há fonte para a data da troca.
- 🟡 **A DPS não monta** exportação, obra, evento, imóvel, item 99, diferimento de IBS e CBS (recusados com mensagem), nem
  substituição, dedução da base, benefício municipal, exigibilidade suspensa e intermediário (sem campo nos dados).
- 🟡 **Tributação regular de IBS e CBS (`gTribRegular`)** não é montada **nem recusada**: as tabelas importadas não dizem
  quais classificações a exigem, e a falta só aparece na rejeição `E0965`.
- 🟡 **Serviço com ISS do município do tomador** exige o endereço dele (`E0241`, item 1), e a tabela que diz quais são não
  está no app. A falta só aparece na rejeição.
- 🟡 **Alíquota do ISS fora do Simples** é exigida ou proibida conforme o convênio do município (`E0617` e `E0619`), que o app
  não consulta. O mesmo vale para a inscrição municipal do prestador (`E0116` e `E0120`).
- 🟡 **Boa Esperança do Norte/MT (`5101837`) é recusado:** o Anexo A v1.00 não traz o município.
- 🟡 **A conversão dos anexos da NFS-e não roda no CI:** depende de `ANEXOS_NFSE_DIR`. O CI confere só o hash dos CSV.
- 🟡 **Não se sabe se Porto Velho está parametrizado na Produção Restrita** da NFS-e. Sem isso, o teste pode ser recusado por
  convênio ou cadastro, sem erro do app. A API que responde exige certificado digital.
- 🟡 **A conformidade ao XSD não roda no CI:** depende de `XSD_NFSE_DIR`.
