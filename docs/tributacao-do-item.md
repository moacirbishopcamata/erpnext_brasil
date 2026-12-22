# Tributação padrão do item e lançamento dos tributos da venda

## O que o cadastro do item sugere

No `Item`, seção **Tributação padrão na venda dentro do estado (Brasil)**: CST do ICMS, alíquota, redução da base, CST
do IBS/CBS e cClassTrib. Ao gravar a fatura ou a nota de entrega, a linha que não tem tributação recebe a do item. É o
que permite emitir a NFC-e da venda do caixa, cuja tela não pergunta nada disso.

- **O que foi digitado prevalece**, por bloco: quem informou o CST do ICMS não recebe a alíquota do cadastro.
- **O ICMS vale em conjunto.** CST 00 ou 20 sem alíquota não grava no item: a nota sairia aceita, com ICMS de 0%.
- **Só venda comum dentro do estado.** Interestadual tem outra alíquota; transferência e devolução têm regras próprias.
- **Simples Nacional e MEI não recebem CST**, porque informam CSOSN.
- Fora do caixa, um aviso diz quais linhas foram preenchidas.

Nos casos excluídos a linha fica vazia e a emissão recusa, pedindo o dado. O app não deduz tributação do NCM: quem
escolhe é quem cadastra, com o contador.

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
