## Why

Em 01/01/2027 a CBS passa a ser devida e PIS/COFINS deixam de existir (LC 214/2025), mas a apuração continua calculando PIS/COFINS em qualquer ano: `fiscal/impostos/apuracao.py` chama o cálculo sem olhar a competência. Além disso, desde 16/12/2026 vale a jornada de 42 horas com dois descansos semanais (EC 141/2026), que o app não conhece.

## What Changes

- **BREAKING**: documento com competência de 2027 em diante deixa de ter PIS e COFINS calculados, gravados, informados no XML e lançados.
- Empresa do regime normal passa a ter a alíquota-padrão de CBS e IBS de 2027 embutida para operação de tributação integral; hoje toda apuração de 2027 sem alíquota informada é recusada.
- IPI informado em 2027 passa a gerar aviso: a alíquota foi zerada para a maior parte dos produtos, com exceções ligadas à Zona Franca de Manaus. O valor informado não é alterado.
- Limite legal de jornada e de descansos semanais por data (44 h até 15/12/2026, 42 h de 16/12/2026, 40 h de 16/12/2027), com aviso no cadastro do empregado quando a jornada contratual excede o limite.
- Simulação de split payment (LC 214/2025, arts. 31 a 35) na nota de venda, sem gravar nem lançar.
- Atualização de `docs/reforma-tributaria.md`, que ainda diz que as alíquotas de 2027 dependem de lei por fixar.

Fora desta mudança:

- Tabelas de INSS e IRRF de 2027: já cobertas pela tarefa 2.1 de `corrigir-ano-da-folha`, que espera a portaria de janeiro.
- Campos de Imposto Seletivo no XML, novos eventos de NF-e (NT 2026.011), EFD-Reinf R-4010, lucro presumido (LC 239/2026), Simples Nacional com IBS/CBS na nota, alíquotas de 2028 em diante.
- eSocial S-2206 (alteração contratual) e apuração de ponto ou hora extra.

## Capabilities

### New Capabilities

- `fiscal/virada-tributaria-2027`: quais tributos sobre o consumo valem por ano de competência a partir de 2027.
- `fiscal/split-payment-simulacao`: quanto de um pagamento iria ao fisco e quanto ao fornecedor.
- `folha/jornada-legal`: limite legal de jornada e descanso semanal por data.

### Modified Capabilities

Nenhuma.

## Impact

- `erpnext_brasil/fiscal/impostos/` (`apuracao.py`, `pis_cofins.py`, `ibs_cbs.py`, `transicao_reforma.py`), `fiscal/documento/imposto_item.py`, `integracao/mapeamento.py`, `integracao/documento.py`.
- Novo módulo puro em `erpnext_brasil/folha/` e Custom Fields em `Employee` declarados em `setup/`.
- EFD-Contribuições e lançamentos contábeis recebem PIS/COFINS zerados em 2027.
- Testes em `tests/` e `tests_bench/`.
- **Prazo:** a parte tributária precisa estar em produção antes de 01/03/2027 (era 01/01; ver `docs/datas-de-vigencia.md`).
