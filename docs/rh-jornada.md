# Jornada legal (EC 141/2026)

Texto lido no [Planalto](https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc141.htm) em
2026-12-22. Datas em [datas-de-vigencia.md](datas-de-vigencia.md).

## O que o app faz

Ao salvar um `Employee` de empresa brasileira, avisa quando as horas semanais excedem o limite do dia ou
os dias de repouso são menos que o exigido. **Nunca bloqueia.** Campos: `br_horas_semanais`,
`br_dias_de_descanso` e `br_fora_da_regra_de_jornada` (zero significa não informado). Exigem
`bench migrate`. A regra pura está em `folha/jornada.py`.

## O que o app não julga

- Regime compensatório por norma coletiva, que admite média mensal de 2 repousos (art. 7º, § 2º).
- Regimes diferenciados em lei, como a escala 12x36 (art. 7º, § 3º).
- A exceção do art. 8º: o usuário marca; o app não compara salário com o teto do RGPS.
- Ponto, hora extra e divisor de horas (Decreto 13.173/2026 e Portaria MTE 2.041/2026, não lidos).
- A irredutibilidade salarial (art. 2º): nada no holerite é alterado.
