# eSocial: das tabelas ao fechamento da folha (2026-12-22)

O ciclo mensal inteiro é montado e transmitido pelas telas. **Nada foi enviado ao governo ainda:** isso exige
certificado A1 real e a sua decisão, porque evento aceito não se desfaz, só se retifica ou exclui com outro evento.

## Ordem de uso

| Passo | Evento | Onde |
|---|---|---|
| 1. Tabelas | S-1000, S-1005, S-1010, S-1020 | empresa → eSocial → **Montar tabelas** |
| 2. Admissão | S-2200 | empregado → eSocial → **Montar admissão (S-2200)** |
| 3. Remuneração | S-1200 | lista de holerites → **eSocial: remuneração (S-1200)** |
| 4. Pagamento | S-1210 | lista de holerites → **eSocial: pagamento (S-1210)** |
| 5. Fechamento | S-1299 | empresa → eSocial → **Fechar folha do mês** |
| Correção | S-1298 | empresa → eSocial → **Reabrir folha do mês** |

Cada passo cria um `Lote eSocial` em rascunho. Confira e use **Transmitir ao eSocial** e **Consultar processamento** no
próprio lote. Comece no ambiente de produção restrita.

## O que o sistema garante

- Evento já aceito é retificado com o número do recibo, em vez de enviado em dobro.
- O fechamento confere se há holerite sem remuneração ou pagamento aceito.
- Mês fechado recusa remuneração e pagamento novos até a reabertura.
- Dado obrigatório ausente impede a montagem e a mensagem diz qual falta.

## Verificação

- 13 exemplos de 9 eventos válidos contra o XSD S-1.3 (`scripts/conferir_esocial_no_xsd.py`).
- 13 testes em site real (`tests_bench/test_esocial.py`), com o governo simulado.
- Montar e assinar um S-1200 leva 1,3 ms; abrir o certificado, 78 ms, uma vez por lote.

## O que fica de fora

A lista está em [`gaps.md`](gaps.md#esocial-o-que-fica-de-fora--2026-12-22).

## Fontes

- [Leiautes S-1.3, NT 06/2026](https://www.gov.br/esocial/pt-br/documentacao-tecnica/leiautes-esocial-versao-s-1-3-nt-06-2026-rev-09-04-2026/regras.html)
- [Manual do desenvolvedor 1.15](https://www.gov.br/esocial/pt-br/documentacao-tecnica/manuais/manualorientacaodesenvolvedoresocialv1-15.pdf)
- [XSD em nfephp-org/sped-esocial](https://github.com/nfephp-org/sped-esocial)
