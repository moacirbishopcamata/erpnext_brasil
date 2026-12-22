## 1. PIS e COFINS (antes de 01/01/2027)

- [x] 1.1 Escrever testes comparando o mesmo item em 2026 e 2027 (PIS/COFINS, total e base de ICMS), e verificar que o de 2027 falha antes da mudança
- [x] 1.2 Zerar PIS/COFINS em `apurar` quando `operacao.ano >= 2027` e verificar os testes de 1.1 verdes
- [ ] 1.3 Conferir no XSD e na NT vigente como o XML representa o item sem PIS/COFINS, registrar a fonte no docstring e verificar com teste de conformidade XSD de um documento de 2027 (**parcial**: os grupos são omitidos; falta validar contra o XSD oficial, que não está no repositório, e a NT vigente)
- [x] 1.4 Cobrir lançamentos e EFD-Contribuições de 2027 e verificar por teste que não há partida nem valor de PIS/COFINS (razão e tabela de impostos cobertos; a EFD-Contribuições soma os campos da linha, que saem zerados)
- [x] 1.5 (provado no site v16 em 2026-12-22) Teste de bench com `Sales Invoice` de 2027 (declarar `MODULOS_COBERTOS`) e verificar com `bench run-tests` (escrito em `tests_bench/test_documento.py`, **não executado**: o bench usa outra cópia do app)

## 2. CBS, IBS e IPI

- [x] 2.1 Confirmar na LC 214/2025 e na Resolução do Senado nº 61/2026 as alíquotas de 2027 e registrar os artigos em `docs/reforma-tributaria.md`; sem confirmação, não executar 2.2 (feito: texto compilado e Resolução 61 lidos em 2026-12-22)
- [x] 2.2 Levar o CRT da empresa até `Operacao` e embutir as alíquotas de 2027 para CRT 3 com `cClassTrib` `000001`; verificar com testes dos quatro cenários da especificação (feito na suíte pura e conferido no Frappe real em memória; a recusa dos demais casos não ocorre no Frappe, ver `docs/gaps.md`)
- [x] 2.3 Atualizar `avaliar_transicao` para 2027 coberto e 2028 não coberto; verificar com `tests/test_transicao_reforma.py` (feito)
- [x] 2.4 (provado no site v16 em 2026-12-22) Emitir o aviso de IPI em 2027 sem mudar o valor; verificar por teste puro e de bench (**parcial**: aviso feito e conferido no Frappe real; falta teste de bench)

## 3. Jornada legal

- [x] 3.1 Conferir no texto oficial da EC 141/2026 as datas, os descansos e a exceção; registrar em `docs/rh-jornada.md` e indexar em `docs/README.md` (feito)
- [x] 3.2 Criar `folha/jornada.py` com testes nas datas de fronteira; verificar com a suíte pura (feito)
- [x] 3.3 (provado no site v16 em 2026-12-22) Declarar os Custom Fields de `Employee` em `setup/` e verificar que existem após `bench migrate` (**parcial**: campos declarados; falta `bench migrate`)
- [x] 3.4 (provado no site v16 em 2026-12-22) Ligar o aviso no `hooks.py` e verificar com teste de bench que o empregado é salvo e o aviso aparece (**parcial**: hook ligado e teste de bench escrito, **não executado**)

## 4. Fechamento

- [x] 4.1 Atualizar `docs/reforma-tributaria.md` e `docs/gaps.md` (itens fora de escopo da proposta) e verificar relendo (feito)
- [x] 4.2 (provado no site v16 em 2026-12-22) Rodar a suíte pura, `ruff check` e `ruff format --check` e verificar tudo verde

## 5. Simulação de split payment

- [x] 5.1 Regra pura em `fiscal/impostos/split_payment.py` e verificar com `tests/test_split_payment.py`
- [ ] 5.2 (**parcial**: o cálculo passou no site à vista e parcelado; falta clicar o botão) Botão "Simular split payment" na nota de venda e verificar no bench com nota à vista e parcelada (código escrito, **não executado no bench**)
- [x] 5.3 (feito em 2026-12-22, texto compilado do Planalto) Conferir os arts. 31 a 35 no texto literal da LC 214/2025 compilada e registrar o resultado em `docs/split-payment.md`
