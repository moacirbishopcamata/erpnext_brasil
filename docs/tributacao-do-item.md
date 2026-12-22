# Tributação padrão do item e lançamento dos tributos da venda

## O que o cadastro do item sugere

No `Item`, seção **Tributação padrão na venda dentro do estado (Brasil)**: CST do ICMS, alíquota, redução da base, CST
do IBS/CBS e cClassTrib. Ao gravar a fatura ou a nota de entrega, a linha que não tem tributação recebe a do item. É o
que permite emitir a NFC-e da venda do caixa, cuja tela não pergunta nada disso.

- **O que foi digitado prevalece**, por bloco: quem informou o CST do ICMS não recebe a alíquota do cadastro.
- **O ICMS vale em conjunto.** CST 00 ou 20 sem alíquota não grava no item: a nota sairia aceita, com ICMS de 0%.
- **Só venda comum dentro do estado.** Interestadual tem outra alíquota; transferência e devolução têm regras próprias.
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
CST e o cClassTrib não são exigidos dele. A regra do optante para 2027 ainda falta: ver [gaps.md](gaps.md).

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
