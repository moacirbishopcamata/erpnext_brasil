# ICMS-ST na própria operação

Em construção, em quatro partes (proposta `icms-st-na-propria-operacao`). **Só a primeira está pronta**: o cadastro da margem.
A fatura ainda não calcula o ICMS-ST, e a nota com CST 10 ou 70 e CSOSN 201 a 203 continua recusada.

## O que o usuário cadastra

**Margem ICMS ST**: empresa, UF, CEST, início do NCM (opcional), margem original, vigência e fundamento legal. O app **não** traz
números prontos: a margem é da lei de cada estado.

- O NCM mais específico vence; entre iguais, a vigência mais recente que já começou.
- Mudou a lei: crie outro registro. O anterior continua valendo para as vendas de antes.
- O produto saiu do regime: preencha **Vigente até**. Uma margem mais geral não o traz de volta.
- **Na venda para outro estado**: responda se a margem é ajustada, conforme o convênio ou protocolo do produto.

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
| Alíquota interna menor que a interestadual: margem original | Protocolos do CONFAZ, lido só em resultado de busca |
| Exemplo: 40%, 7% e 17% dão 56,9% | SEFAZ-PE, "Fórmula da MVA Ajustada" |

Fontes lidas em 2026-12-27. O arredondamento a 4 casas do percentual, para cima no meio, é escolha do projeto.

Testes: `tests/test_margem_st.py` (regra) e `tests_bench/test_margem_st.py` (cadastro, nos dois bancos).
