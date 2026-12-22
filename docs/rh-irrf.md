# IRRF na folha: Imposto de Renda Retido na Fonte

Segundo cálculo do bloco RH, depois de `docs/rh-inss.md`. Mesmo destino final:
`SalarySlip.apply_regional_deductions` (`docs/rh-estado-hrms.md`) — ainda não plugado
lá, só a conta em si implementada e testada.

## 2026 não é "mais um ano" para o IRRF

A tabela progressiva tradicional do IRRF é conhecida há anos (a última mudança de
valores foi em 2023). O que torna 2026 diferente é a **Lei nº 15.270, de 26 de
novembro de 2025**, que cria um mecanismo novo por cima da tabela — um "redutor" que
isenta de fato quem ganha até R$ 5.000,00 mensais e reduz progressivamente o imposto
até R$ 7.350,00, sem reescrever a tabela em si. `calcular_irrf` reflete essa estrutura
em duas camadas: `calcular_irrf_tradicional` (a tabela de sempre) menos
`calcular_redutor` (o mecanismo novo), nunca menos que zero.

## Tabela tradicional vigente em 2026

| Faixa | Base de cálculo (R$) | Alíquota | Parcela a deduzir (R$) |
|---|---|---|---|
| 1 | até 2.428,80 | isento | 0,00 |
| 2 | de 2.428,81 até 2.826,65 | 7,5% | 182,16 |
| 3 | de 2.826,66 até 3.751,05 | 15% | 394,16 |
| 4 | de 3.751,06 até 4.664,68 | 22,5% | 675,49 |
| 5 | acima de 4.664,68 | 27,5% | 908,73 |

## Uma contradição de fontes, resolvida pelo próprio exemplo oficial

Uma primeira busca agregada encontrou uma fonte citando o limite de isenção como
**R$ 2.259,20** (valor de uma tabela vigente antes da atualização). Uma segunda fonte
independente (cidesp.com.br) deu **R$ 2.428,80**. Em vez de escolher por autoridade
presumida da fonte, a página oficial de exemplos da Receita Federal
(`gov.br/receitafederal/.../exemplos-de-aplicacao-da-lei-15-270-2025`) foi buscada
diretamente — os 5 exemplos publicados só fazem sentido com a tabela de
R$ 2.428,80 (o exemplo de João usa exatamente esse valor como base isenta). A
contradição foi resolvida a favor de R$ 2.428,80, com a fonte oficial como
desempate, não a maioria das fontes secundárias.

## O redutor: fórmula e por que incide sobre o bruto, não sobre a base

```
redutor = máx(0, 978,62 − 0,133145 × rendimento_bruto_mensal)
```

Aplicado sobre o **rendimento bruto mensal**, antes de qualquer dedução — não sobre a
base de cálculo (já líquida de INSS ou desconto simplificado). Isso é
propositalmente diferente de `calcular_irrf_tradicional`, que sim usa a base. A
fórmula por si só já cai a zero a partir de ~R$ 7.350,00 de bruto — não precisa de um
corte separado no código, `calcular_redutor` só formaliza esse comportamento natural
com `max(0, ...)` para o caso em que a subtração já dá negativo.

## Verificação: os 5 exemplos oficiais, reproduzidos exatamente

A fonte oficial (`gov.br/receitafederal`) publica 5 exemplos numéricos completos, cada
um citando rendimento bruto, INSS ou desconto simplificado usado, base de cálculo,
faixa/alíquota da tabela tradicional, imposto tradicional, redutor aplicado e IRRF
final. `tests/test_irrf.py::TestExemplosOficiaisRFB` reproduz os 5 como casos de teste
nomeados — não uma bateria genérica de valores, os mesmos números publicados:

| Exemplo | Bruto (R$) | Base de cálculo (R$) | Tradicional (R$) | Redutor (R$) | IRRF final (R$) |
|---|---|---|---|---|---|
| João | 3.036,00 | 2.428,80 | 0,00 | não aplicável | 0,00 |
| José | 4.000,00 | 3.392,80 | 114,76 | 446,04 | 0,00 |
| Maria | 5.000,00 | 4.392,80 | 312,89 | ≈312,89-312,90 | 0,00 |
| Rita | 6.000,00 | 5.350,40 | 562,63 | 179,75 | 382,88 |
| Vera | 7.607,20 | 7.000,00 | 1.016,27 | 0,00 (fórmula já negativa) | 1.016,27 |

Todos os 5 batem exatamente com `calcular_irrf`. No caso de Maria, o redutor calculado
por `calcular_redutor` (`978,62 − 0,133145 × 5.000,00 = 312,895`) arredonda para
**R$ 312,90** por `ROUND_HALF_UP` (convenção deste projeto, ver `docs/README.md`),
um centavo acima do R$ 312,89 citado na fonte — divergência de arredondamento
intermediário sem efeito no resultado final (ambos zeram o imposto tradicional de
R$ 312,89). Documentado aqui como divergência conhecida, não escondida; o teste dos 5
exemplos verifica só o IRRF final, não o valor intermediário do redutor nesse caso
específico.

## Base: a alternativa melhor para o trabalhador

`calcular_base_mensal` compara INSS mais R$ 189,59 por dependente com o desconto simplificado e usa o maior. A Lei
9.250/1995, art. 4º, § 2º, prevê o simplificado "caso seja mais benéfico ao contribuinte". Ele é fixo: 25% do limite da
faixa isenta (R$ 607,20), não 25% do salário.

Até 2026-12-22 a folha deduzia só o INSS. Com R$ 5.000,00, o INSS (R$ 501,51) é menor que o simplificado, e a folha retinha
R$ 23,77 de quem a lei isenta; com R$ 5.500,00, retinha R$ 9,81 a mais. **Holerites de 2026 já processados nessas faixas
precisam ser conferidos.** Os dependentes vêm de `Employee.br_dependentes_irrf`.

## Ainda por implementar

- **13º salário:** tributação separada, **com** o redutor (Lei 15.270/2025, § 3º do art. 3º-A). Este documento dizia o
  contrário.
- **Férias**, **pensão alimentícia** e **previdência complementar**.
- **Rubricas isentas:** a base parte do `gross_pay` inteiro.
- **Tabela de 2027:** nenhuma nova foi localizada; o ano continua recusado, junto com o INSS.

## Fontes

- Lei 15.270/2025 e Lei 9.250/1995, art. 4º: lidas no Planalto em 2026-12-22.
- Receita Federal, "exemplos de aplicação da Lei 15.270/2025": os 5 exemplos de `tests/test_irrf.py`, em 2026-08-30.

## O ano da tabela vem do período do holerite (0.228.0)

`integracao/folha.py` usa o ano do **fim** do período do `Salary Slip` (o do início só se o fim faltar), via
`folha/periodo.py`. Antes, qualquer período saía com a tabela de 2026.
