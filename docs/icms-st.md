# ICMS-ST na própria operação

Em construção, em quatro partes (proposta `icms-st-na-propria-operacao`). Prontas: o cadastro da margem (0.271.0) e o cálculo na
fatura (0.272.0). Faltam a nota e a EFD. **Enquanto a nota não leva o ICMS-ST, a fatura com ele fica em rascunho**: o envio é
recusado, para não cobrar do cliente um imposto que a nota não mostra.

## O que o usuário cadastra

**Margem ICMS ST**: empresa, UF, CEST, início do NCM (opcional), margem original, vigência e fundamento legal. O app **não** traz
números prontos: a margem é da lei de cada estado.

- O NCM mais específico vence; entre iguais, a vigência mais recente que já começou.
- Mudou a lei: crie outro registro. O anterior continua valendo para as vendas de antes.
- O produto saiu do regime: preencha **Vigente até**. Uma margem mais geral não o traz de volta.
- **Na venda para outro estado**: responda se a margem é ajustada, conforme o convênio ou protocolo do produto.

- **FCP no ajuste da margem**: responda se o estado cobra FCP do produto. Os estados divergem, e sem a resposta a venda é recusada.

Também são necessários a **Aliquota Interna ICMS** do estado do comprador (a mesma do DIFAL), o **CEST** do item e, na empresa, as
**Contas dos tributos retidos**.

## Como a fatura calcula

1. Quem pede o ICMS-ST é a situação tributária da linha: **CST 10 ou 70, CSOSN 201 ou 202**. O app não a escolhe, porque há exceções
   que só quem vende conhece (Convênio ICMS 142/2018, cláusula nona). Produto com margem e outra situação gera aviso.
2. Base: produtos, IPI, frete, seguro e despesas, menos descontos, mais a margem.
3. Imposto: base vezes a alíquota interna, menos o ICMS da operação própria. O Simples deduz a alíquota que um não optante usaria,
   embora não a destaque.
4. FCP retido: base vezes o percentual do FCP.
5. Os dois entram na tabela de impostos e somam ao total cobrado.

A linha guarda o cadastro usado e os números. Mudar o cadastro depois não altera a venda enviada.

É recusado, com o motivo: venda a não contribuinte ou para uso e consumo (a conta é outra, cláusula décima segunda), falta de margem,
de alíquota interna, de origem ou de conta, e venda **interna** com FCP, porque o app não destaca o FCP próprio, que se deduz.

⚠️ **Em aberto:** IBS e CBS, cobrados do comprador a partir de 2027, não entram na base do ICMS-ST. O convênio fala em "impostos,
contribuições e outros encargos", e não achei norma que decida. Confirme com o contador.

## Margem ajustada

`[(1 + margem original) × (1 − alíquota interestadual) ÷ (1 − alíquota interna)] − 1`

Vale a original na operação interna, na venda por optante do Simples Nacional e quando a alíquota interna não supera a
interestadual.

| Regra | Fonte |
|---|---|
| O CEST e o NCM identificam o produto | Convênio ICMS 142/2018, cláusula sétima |
| Base pela margem, na falta de preço fixado, PMPF ou sugerido | Convênio ICMS 142/2018, cláusulas décima e décima primeira |
| O Simples usa a margem da operação interna | Convênio ICMS 142/2018, cláusula décima primeira, § 1º |
| Fórmula da margem ajustada | Protocolo ICMS 97/2010, cláusula segunda, § 1º |
| Uso e consumo tem outra conta; dedução do ICMS próprio, também no Simples | Convênio ICMS 142/2018, cláusulas décima segunda e décima terceira |
| Dedução do Simples, pela alíquota interna ou interestadual | Resolução CGSN 140/2018, art. 28, lida na Consulta 115/2018 da SEF/SC |
| FCP somado ou não na alíquota interna do ajuste | Sem regra nacional: a IN SEFAZ-CE 43/2017 soma (fonte secundária) |
| FCP retido: base do ICMS-ST vezes o percentual, menos o FCP próprio | NT 2016.002, regra N23d-10 (fonte secundária) |
| Alíquota interna menor que a interestadual: margem original | Protocolos do CONFAZ, lido só em resultado de busca |
| Exemplo: 40%, 7% e 17% dão 56,9% | SEFAZ-PE, "Fórmula da MVA Ajustada" |

Fontes lidas em 2026-12-27. O arredondamento a 4 casas do percentual, para cima no meio, é escolha do projeto.

Testes: `tests/test_margem_st.py` e `tests/test_st_devido.py` (regra e costura com a linha), `tests_bench/test_margem_st.py` (cadastro) e
`tests_bench/test_icms_st.py` (do cadastro ao total e ao razão).
