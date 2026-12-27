# Tributação padrão do item e lançamento dos tributos da venda

## O que o cadastro do item sugere

No `Item`, seção **Tributação padrão na venda dentro do estado (Brasil)**: CST do ICMS, alíquota, redução da base, CST
do IBS/CBS e cClassTrib. Ao gravar a fatura ou a nota de entrega, a linha que não tem tributação recebe a do item. É o
que permite emitir a NFC-e da venda do caixa, cuja tela não pergunta nada disso.

- **O que foi digitado prevalece**, por bloco: quem informou o CST do ICMS não recebe a alíquota do cadastro.
- **O ICMS vale em conjunto.** CST 00 ou 20 sem alíquota não grava no item: a nota sairia aceita, com ICMS de 0%.
- **Só venda comum dentro do estado.** Na interestadual, só a alíquota é preenchida
  ([abaixo](#alíquota-interestadual)); transferência e devolução têm regras próprias.
- **Simples Nacional e MEI recebem o CSOSN** cadastrado, no lugar do CST. O mesmo item pode ter os dois.
- Fora do caixa, um aviso diz quais linhas foram preenchidas.

Nos casos excluídos a linha fica vazia e a emissão recusa, pedindo o dado. O app não deduz tributação do NCM: quem
escolhe é quem cadastra, com o contador.

## Simples Nacional e MEI

O regime tributário da empresa decide o código do ICMS da nota:

| Regime | CRT | Código | ICMS | IPI, PIS e COFINS |
|---|---|---|---|---|
| Simples Nacional | 1 | CSOSN | no DAS | no DAS |
| Excesso de sublimite | 2 | CST | na nota | no DAS |
| Regime Normal | 3 | CST | na nota | na nota |
| MEI | 4 | CSOSN | no DAS | no DAS |

O que está no DAS (LC 123/2006, arts. 13 e 13-A) sai zerado na nota e não vai ao razão, mesmo que a linha tenha
alíquota. PIS e COFINS vão como CST 99 sem valor, conforme a
[orientação da SEFAZ-PB](https://www.sefaz.pb.gov.br/ser/images/e-docs/ORIENTACOES_SIMPLES_NACIONAL_NFE.pdf) aos
optantes, conhecida pelo resumo da busca. Há quem use 49: confirme com o contador.

**IBS e CBS** não vão na nota do MEI, nem na do optante em 2026: as alíquotas de teste não se aplicam a ele
([LC 214/2025](https://www.planalto.gov.br/ccivil_03/LEIS/LCP/Lcp214compilado.htm), art. 348, III, "c"). Por isso o
CST e o cClassTrib não são exigidos dele.

### IBS e CBS do optante a partir de 01/03/2027

A nota passa a informar a parcela de IBS e CBS que está dentro do DAS (NT 2026.005). Ela não soma ao total nem vai
ao razão. O que preencher:

1. No `Item`, a **Atividade no Simples Nacional**: 01 e 02 são do Anexo I; 90 é operação não tributável e sai zerada.
2. Na `Company`, **IBS dentro do DAS (%)** e **CBS dentro do DAS (%)**: as alíquotas efetivas do mês no Anexo I. São
   copiadas para a linha da venda. **Atualize todo mês.** Atividade de outro anexo tem a alíquota digitada na linha.
3. Na `Company`, **Regime de IBS e CBS**, só nos casos da tabela. Em todos os outros, deixe vazio.

| CRT | Regime de IBS e CBS | IBS e CBS por fora (`gIBSCBS`) | Dentro do DAS (`gTribSN`) |
|---|---|---|---|
| 1 | vazio | não vai | IBS e CBS |
| 1 ou 2 | 1, optante no regime regular | IBS e CBS | não vai |
| 2 | vazio | IBS, com CBS zerada | CBS |
| 3 | vazio | IBS e CBS | não vai |
| 3 | 2, opção em discussão | IBS e CBS | IBS e CBS |
| 3 | 3, em discussão com excesso de sublimite | IBS e CBS | CBS |
| 3 | 4, em discussão no regime regular | IBS e CBS | não vai |
| 4 (MEI) | não se aplica | não vai | não vai |

A alíquota efetiva é a do Simples no mês vezes a parcela do tributo no Anexo XVIII da LC 214/2025. Exemplo da primeira
faixa, de 4%: IBS 4% × 0,17% = 0,0068% e CBS 4% × 15,33% = 0,6132%. O app não faz essa conta.

Sem as alíquotas, a venda é gravada e a **nota é recusada antes de transmitir**. Sem a atividade, também.

A tabela vem das análises da [Migrate](https://migrate.info/blog/brasil/nt-2026-005-nfe-simples-nacional-ibs-cbs) e da
[Inventti](https://inventti.com.br/reforma-tributaria-nt-2026-005-v1-00-novos-campos-do-simples-nacional-na-nf-e-e-nfc-e/),
que coincidem. **O PDF oficial da NT não foi lido**: os portais recusaram o acesso. Nome, ordem e formato das tags
foram conferidos no XSD `PL_010i`, com `scripts/conferir_simples_no_xsd.py`.

CSOSN emitidos: 101, 102, 103, 300, 400 e 500. O app recusa antes de transmitir:

- CST de empresa do Simples ou MEI, e CSOSN das demais (rejeições 590 e 591);
- 101 a não contribuinte (600) ou em NFC-e (383). Na sugestão pelo cadastro, o 101 vira 102 nesses casos;
- no MEI, código diferente de 102, 300 e 400 na NF-e, e de 102 e 300 na NFC-e
  ([782](https://focusnfe.com.br/notas-tecnicas/nfe/2024-001/)).

**Crédito do CSOSN 101.** A alíquota fica na empresa, em **Crédito de ICMS transferido (%)**, e é copiada para a linha.
Ela é a parcela do ICMS na faixa do **mês anterior** ao da venda, então precisa ser atualizada todo mês
([SEFAZ-RJ](https://portal.fazenda.rj.gov.br/icms/simples-nacional/credito-de-icms/), sobre os arts. 58 a 62 da
Resolução CGSN 140/2018). Sem ela, a nota com 101 não é emitida.

## Origem da mercadoria

Vem do campo **Origem da Mercadoria** do `Item` e é copiada para a linha enquanto a venda é rascunho. A nota e a EFD leem
essa cópia, e por isso dizem o mesmo ainda que o cadastro mude. **Item sem origem não emite nota**: antes, saía sempre
como nacional.

## Alíquota interestadual

Quem a fixa é o Senado, por resolução, e a tabela é nacional. A origem da mercadoria decide se vale a dos importados.

| Origem | 4% | Por quê |
|---|---|---|
| 1, 2 | sim | importada, sem industrialização depois do desembaraço (Res. 13/2012, art. 1º, § 1º, I) |
| 3, 8 | sim | industrializada com Conteúdo de Importação acima de 40% (§ 1º, II) |
| 6, 7 | não | sem similar nacional (§ 4º, I) ou gás natural (art. 2º) |
| 4 | não | processos produtivos básicos (§ 4º, II) |
| 0, 5 | não | nacional, ou com até 40% de Conteúdo de Importação |

Quem não leva 4% segue o par de estados: 7% do Sul e do Sudeste, menos o ES, para o Norte, o Nordeste, o Centro-Oeste e
o ES; 12% nos demais.

### O que o app preenche

Ao gravar a venda de empresa do regime normal para outro estado, a linha com **CST 00 ou 20 e alíquota vazia ou zero**
recebe a alíquota da tabela, e um aviso diz quais linhas conferir. No caixa o preenchimento é o mesmo, sem o aviso.

- O CST **não** é sugerido: na interestadual ele continua sendo escolha de quem vende.
- Alíquota já informada nunca muda, mesmo que o cliente mude depois. Trocou o cliente, confira a linha.
- Item sem origem da mercadoria fica em branco, e o aviso diz por quê. Supor "nacional" daria 12% a um importado.
- Nada é preenchido em devolução, transferência, exportação, Simples Nacional, MEI ou cliente sem UF conhecida.

Endereço fora do Brasil não tem UF, ainda que o nome coincida: até 2026-12-27, um cliente do departamento colombiano
"Amazonas" era tratado como do AM, também no CFOP sugerido.

### Fontes, lidas em 2026-12-27

- [Resolução do Senado 22/1989](https://www2.camara.leg.br/legin/fed/ressen/1989/resolucao-22-19-maio-1989-481183-publicacaooriginal-1-pl.html),
  art. 1º e parágrafo único: 12%, e 7% nas operações "realizadas nas Regiões Sul e Sudeste" com os destinos acima.
- [Resolução do Senado 13/2012](https://www2.camara.leg.br/legin/fed/ressen/2012/resolucao-13-25-abril-2012-612768-publicacaooriginal-135841-pl.html),
  arts. 1º e 2º, em vigor desde 01/01/2013.
- Tabela A do [Convênio s/nº de 1970](https://www.confaz.fazenda.gov.br/legislacao/ajustes/sinief/cvsn_70), no CONFAZ:
  o que cada origem significa.

**O ES como origem é interpretação.** A Resolução 22/1989 o nomeia só entre os destinos de 7%; pela letra, uma venda do
ES para o Norte também seria de 7%, porque ele é do Sudeste. O app usa 12%, como a
[Lei ES 7.000/2001](https://sefaz.es.gov.br/Media/Legisla%C3%A7%C3%A3o/Legislacao-em-Destaque/LEI%20N.%C2%B0%207.000%20-%20Atualizada%20(1).pdf),
art. 20, II, "a", na versão consolidada pela SEFAZ-ES.

## Como a venda lança os tributos

Vale para as contas configuradas na empresa (**Contas de tributos**).

| Tributo | Linhas na fatura | Efeito no total |
|---|---|---|
| ICMS, PIS, COFINS | crédito no tributo a recolher e débito em **Conta de deduções da receita** | nenhum, já estão no preço |
| IPI | crédito no IPI a recolher | soma |
| IBS, CBS em 2026 | nenhuma: são informativos ([lancamentos-contabeis.md](lancamentos-contabeis.md)) | nenhum |
| IBS, CBS a partir de 2027 | crédito no tributo a recolher | soma |

Sem a conta de deduções, usa-se a conta de receita padrão da empresa; sem nenhuma das duas, ICMS, PIS e COFINS não são
lançados. Na **compra** eles também não são: o direito ao crédito depende da operação e não é decidido aqui.

### Defeitos corrigidos em 2026-12-22

- Com conta de ICMS, PIS ou COFINS configurada, a fatura não passava da segunda gravação: o ERPNext recusa valor fixo
  marcado como incluído no preço.
- A linha de imposto aparecia na fatura e não chegava ao razão, porque era escrita depois do cálculo dos totais.
- Em 2026, IBS e CBS com conta configurada somavam 1% ao total cobrado.

Um rascunho gravado antes da correção pode ainda ter as linhas antigas e recusar a gravação: apague as linhas marcadas
como "Gerado pela apuração fiscal" e grave de novo.
