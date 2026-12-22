# Reanálise do sistema — síntese

Partida: revisão total (`c1ef23d`, `0.227.0`, 2026-10-11). Feita em duas etapas: 2026-10-26 (linha de base, situação dos achados, arquitetura) e **2026-12-22** (persistência, Docker, Cherry e Soda, e provas em site).

## Achados da revisão total (RT)

O quadro completo de 2026-10-26 está em [situacao-rt](reanalise/situacao-rt.md). Mudou desde então:

| ID | Agora | Prova |
|---|---|---|
| RT-01 | **provado** | `tests_bench/test_folha.py` no site `v16`: 2027 é recusado, 2026 mantém os valores |
| RT-02, RT-03 | **provados**, com um furo a mais corrigido | `tests_bench/test_permissoes.py`. Sem informar a empresa, o navegador de estoque mostrava o saldo de todas |
| RT-05 | **provado** | `fiscal/documento/xml_seguro.py`; `tests/test_xml_seguro.py` recusa DTD e leitura por fora |
| RT-07 | **provado** | `tests/test_auditar_pilha.py` |
| RT-06 | **provado** | Eventos de NF-e, CT-e e MDF-e e o ano da inutilização usam o fuso do site; `tests/test_transporte_sefaz.py` e `tests_bench/test_eventos_mdfe.py` |
| RT-04, RT-08 a RT-13, RT-15 a RT-18 | não reconferidos em 2026-12-22 | ver o quadro de outubro |

## Achados novos (RA)

| ID | Severidade | Situação | Anexo |
|---|---|---|---|
| RA-02 | Alto | tratado em 2026-10-26 e na atualização do bench | [arquitetura](reanalise/arquitetura-ci-docs.md) |
| RA-09 | Alto | corrigido | [docker](reanalise/docker-e-instalador.md) |
| RA-10 | Alto | corrigido | [docker](reanalise/docker-e-instalador.md) |
| RA-19 | Alto | corrigido | [persistência](reanalise/persistencia.md) |
| RA-20 | Alto | corrigido: a NF-e não era emitida quando a venda não tinha forma de pagamento reconhecida (`99` sem `xPag`) | `tests_bench/test_emissao_nfe.py` |
| RA-21 | Alto | corrigido: a fatura consolidada do caixa podia ser emitida, tributando de novo as vendas | `tests_bench/test_emissao_nfe.py` |
| RA-22 | Médio | corrigido: a inscrição estadual nunca aparecia no cadastro do cliente e do fornecedor | `tests/test_prefixo_dos_campos.py` |
| RA-23 | Crítico | corrigido: toda NF-e saía com `<transp><transp>` e `<pag><pag>`, que o XSD recusa | `tests_bench/test_emissao_nfe.py` (`grupos_aninhados`) |
| RA-24 | Alto | corrigido: a NF-e a não contribuinte saía com `indFinal=0` (rejeição 696), e em homologação sem o texto exigido (598) | `tests_bench/test_emissao_nfe.py`, `tests/test_nfce.py` |
| RA-25 | Alto | corrigido: duplicar ou emendar uma fatura copiava o número da NF-e ou do CT-e | `no_copy` em `setup/` |
| RA-26 | Crítico | corrigido: com conta de ICMS, PIS ou COFINS configurada, a fatura não passava da segunda gravação | `tests_bench/test_tributacao_sugestao.py` |
| RA-27 | Crítico | corrigido: os tributos apareciam na fatura e não chegavam ao razão | idem |
| RA-28 | Alto | corrigido: IBS e CBS informativos de 2026 somavam 1% ao total quando tinham conta | `tests/test_mapeamento.py` |
| RA-29 | Crítico | corrigido: Simples Nacional e MEI não emitiam nota nenhuma, porque a integração só mandava CST | `tests_bench/test_emissao_nfce.py` |
| RA-30 | Alto | corrigido: a venda do Simples apurava e lançava IPI, PIS e COFINS que já estão no DAS | `tests/test_simples_e_origem.py` |
| RA-31 | Alto | corrigido: a mercadoria importada saía como nacional na nota e na EFD | `tests_bench/test_emissao_nfe.py` |
| RA-32 | Alto | corrigido: com CST 40, 41 ou 60, o total da nota somava base de ICMS que o item não tem (rejeição 531) | `tests/test_simples_e_origem.py` |
| RA-11 | Médio | corrigido | [docker](reanalise/docker-e-instalador.md) |
| RA-14 | Médio | corrigido, resta janela curta | [persistência](reanalise/persistencia.md) |
| RA-16 | Médio | corrigido | [cherry e soda](reanalise/cherry-e-soda.md) |
| RA-01, RA-03 a RA-08 | Baixo a Médio | ver anexo | [arquitetura](reanalise/arquitetura-ci-docs.md) |
| RA-12, RA-13, RA-15, RA-17, RA-18 | Baixo | ver anexos | — |

As correções foram feitas direto, sem proposta própria: são pequenas e cada uma tem teste. Por isso esta segunda etapa, ao contrário da primeira, **alterou código**.

## Pontos de entrada

Os 25 caminhos citados em `hooks.py` existem e apontam para função ou classe real. Os scripts de `docker/` e `scripts/` são chamados só à mão ou pelo CI. Nenhum caminho novo alcança código antigo de um jeito diferente, até onde a leitura mostra.

## O que não foi executado

Imagem Docker, homologação na SEFAZ e no eSocial, PVA da EFD e da ECF, e clique nos botões num navegador.
