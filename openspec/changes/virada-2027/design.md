## Context

Ver `proposal.md`. Estado relevante do código:

- `Operacao.ano` já vem do documento (`br_ano_competencia` ou data de lançamento).
- `apurar` sempre chama `calcular_pis_cofins`; o regime só aceita `cumulativo` e `nao_cumulativo`.
- `montar_grupo_imposto` sempre emite os grupos `PIS` e `COFINS` para mercadoria.
- `aliquotas_do_ano` só conhece 2026. A apuração não conhece o CRT da empresa.
- `gerar_lancamentos_venda` já passa a lançar IBS/CBS quando `informativo` é falso, e ignora dedução de valor zero.

Fontes usadas na proposta, em grande parte secundárias: Resolução do Senado nº 61/2026 (CBS de referência 10,5%), LC 214/2025, EC 141/2026, Decreto 13.173/2026 e Portaria MTE 2.041/2026. Os dois últimos **não foram lidos**.

## Goals / Non-Goals

**Goals:**

- Nenhum documento de 2027 destacar PIS/COFINS.
- Alíquota só embutida com fonte primária citada no docstring.

**Non-Goals:**

- Reduções por `cClassTrib`, regimes específicos e lista de NCM que mantém IPI.

## Decisions

1. **A regra por ano mora em `fiscal/`, dentro de `apurar`.** A partir de 2027 o resultado de PIS/COFINS é zerado (base, alíquotas e valores), qualquer que seja o regime informado. Alternativa descartada: um terceiro regime `extinto` no Select, que dependeria de o usuário trocar o cadastro na virada.

2. **Apuração de competência anterior continua igual.** A regra olha `operacao.ano`, não a data de hoje: documento de 2026 reprocessado em 2027 mantém PIS/COFINS.

3. **XML: a forma sem PIS/COFINS segue a nota técnica.** Omitir os grupos ou informá-los como não tributados depende do leiaute vigente; verificar no XSD e na NT antes de escrever o código. A especificação só exige que não haja valor destacado.

4. **Alíquota de 2027 embutida só para tributação integral no regime normal.** Valores: CBS 10,4% (10,5% de referência menos 0,1 ponto) e IBS 0,05% estadual + 0,05% municipal, **a confirmar na LC 214 antes de codificar**. Vale quando o CRT é 3 e o `cClassTrib` é `000001`. Nos demais casos a apuração continua exigindo a alíquota informada. Alternativa descartada: aplicar a alíquota cheia a tudo, o que cobraria a mais nos regimes reduzidos. O CRT passa a fazer parte de `Operacao`.

5. **IPI: aviso, não zeragem.** O app não tem a lista de produtos que mantêm IPI; zerar sozinho recolheria a menos nesses casos.

6. **Jornada: avisar, não bloquear.** Contratos anteriores à emenda precisam continuar salváveis. A regra é função pura em `folha/jornada.py`; a integração lê dois Custom Fields novos em `Employee` (horas semanais e dias de descanso). Alternativa descartada: derivar de `Shift Type`, que descreve turnos diários e não a jornada contratual.

7. **Escala 12x36 e exceção do diploma superior não são julgadas automaticamente.** O campo vazio ou a marcação de exceção faz a avaliação devolver "não avaliado".

## Risks / Trade-offs

- [Prazo de 01/01/2027] → as tarefas do grupo 1 (PIS/COFINS) vêm primeiro e podem ser entregues sozinhas.
- [Alíquota publicada em fonte secundária divergir da norma] → tarefa de conferência antecede o código; sem confirmação, fica a recusa atual.
- [PIS/COFINS zerado mudar o total ou a base de outro tributo] → são tributos por dentro e não entram em `total_item`; cobrir com teste comparando 2026 e 2027.
- [`br_ano_competencia` digitado errado mudar os tributos] → `avaliar_transicao` já alerta ano anterior a 2026.

## Migration Plan

Entrega com `bench migrate` (Custom Fields novos). Reverter é voltar a versão do app; os campos novos podem permanecer.

## Open Questions

- Divisor de horas e regra do 12x36 no Decreto 13.173/2026: só afetam uma mudança futura de ponto e hora extra.
