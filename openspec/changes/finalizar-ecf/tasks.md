## 1. Fonte primária e matriz de obrigatoriedade

- [x] 1.1 (feito em 2026-10-26: `docs/ecf-fontes.md`) Baixar o Manual de Orientação do Leiaute 12 da ECF e as tabelas dinâmicas em `sped.rfb.gov.br` para um diretório novo e vazio fora do repositório, ler o texto do disco e registrar URL, data, versão e hash — verificar abrindo o documento e conferindo o hash.
- [x] 1.2 (feito: `docs/ecf-fontes.md`, seções 1.3, 1.12 e 4.2 do manual; a matriz mudou o escopo da change) Extrair a matriz de obrigatoriedade de entrada e de saída por forma de tributação — verificar com a tabela em `docs/ecf-fontes.md` citando a seção do manual; `proposal.md`, `design.md` e os specs foram revistos por causa dela.
- [x] 1.3 (feito: `docs/ecf-bloco-0.md`; 0000, 0010, 0020, 0021, 0030, 0930, 0990, Bloco 9, C/E e as 7 inconsistências internas do manual) Extrair o dicionário de campos (nome, ordem, tipo, tamanho, valores válidos, obrigatoriedade e regras `REGRA_*`) dos registros do arquivo mínimo: `0000`, `0001`, `0010`, `0020`, `0021`, `0030`, `0930`, `0990`, `C001`, `C990`, `E001`, `E990`, `9001`, `9900`, `9990`, `9999` — verificar com `docs/ecf-bloco-0.md` listando campo a campo com a página do manual. (`0000`, `0010` e `0020` já lidos; faltam `0021`, `0030`, `0930` e Bloco 9.)
- [x] 1.4 (feito: manual, seção 1.1, texto da IN RFB 2.004/2021 transcrito, fonte primária) Confirmar a lista de dispensa de ECF e a situação de imunes e isentas — verificar com a citação em `docs/ecf-fontes.md`.
- [x] 1.5 Ler as seções 1.31 (indicador de situação de início de período) e 1.32 (LC 224/2025 e IN RFB 2.305/2025) e conferir no portal se há manual ou tabela mais novos que os baixados — verificar com o resultado registrado em `docs/ecf-fontes.md`.

## 2. Inventário do que existe

- [x] 2.1 (feito: `docs/nfse-inventario.md` lista `br_regime_tributario`, `br_natureza_juridica`, `br_cnae_principal` e o regime Simples dentro do regime tributário; as respostas regulatórias da ECF não existem e entram no DocType da tarefa 6.1) Listar os campos de `Company` que respondem regime tributário, natureza jurídica, Simples e CNAE — verificar com a lista campo a campo e a decisão de reaproveitar ou declarar em `setup/`.
- [x] 2.2 (feito: `docs/nfse-inventario.md`, seção "Como o Marley Health fatura") Registrar como o Marley Health fatura — verificar com arquivo e linha.
- [ ] 2.3 Escrever o teste de bench de `integracao/ecf_dados_empresa.py` que grava, relê por outro caminho e compara, declarando `MODULOS_COBERTOS` — verificar vendo o teste falhar com um campo propositalmente quebrado e passar sem ele, em bench real.

## 3. Aplicabilidade

- [x] 3.1 (feito: `contabil/ecf_aplicabilidade.py`, 15 testes; as três condições são respostas explícitas, nunca inferidas) Implementar a função pura de aplicabilidade com a regra da seção 1.1 do manual (Simples, órgão público/autarquia/fundação pública, inativa o ano todo; imune e isenta passam) — verificar com um teste por hipótese de dispensa, um por entidade imune e um por dado não informado.
- [x] 3.2 (feito: provado falhando com um import frappe injetado em contabil/) Acrescentar a `tests/test_arquitetura.py` a checagem de que `contabil/` e `folha/` não importam `frappe` nem `integracao` — verificar vendo o teste falhar ao inserir temporariamente um `import frappe` em `contabil/` e passar sem ele.

## 4. Bloco 0

- [x] 4.1 (feito: a versão anterior emitia NOME_ESC=ECF, RETIFICADORA=0 e SIT_ESPECIAL vazio, conferido do origin/main; 42 testes) Corrigir `contabil/ecf_bloco_0.py` contra o manual: `NOME_ESC` = `LECF`, valores válidos e padrões corretos de `RETIFICADORA`, `SIT_ESPECIAL`, `IND_SIT_INI_PER`, `TIP_ECF`, `COD_VER` — verificar com testes que falham no código atual (vendo-os falhar antes) e com o exemplo literal do manual (`|0000|LECF|0011|11111111000191|EMPRESA TESTE|0|0|||01012025|31122025|N||0||`).
- [x] 4.2 (feito: `contabil/ecf_parametros.py`; exemplo literal do manual reproduzido byte a byte) Implementar `0010` (13 campos) com as regras de coerência do manual — verificar com o exemplo literal do manual (`|0010||N|1|T|01|RRRR||||||1|`), um teste por regra `REGRA_*` decidível e um por combinação recusada nomeando os dois campos em conflito.
- [x] 4.3 (feito: a ordem dos 27 indicadores confere com o exemplo literal do manual, p. 93) Implementar `0020` (32 campos, sem valor padrão) com as regras do manual — verificar com o exemplo literal do manual e um teste por regra decidível.
- [x] 4.4 (feito: 0021 e 0930; os exemplos literais do manual não puderam ser oráculo — o do 0021 tem 16 valores contra 17 da tabela e o do 0930 usa um CPF inválido —, ambos registrados em docs/ecf-bloco-0.md) Implementar `0021` (condicional a `IND_PJ_HAB` = `S`) e `0930` — verificar com o exemplo literal do manual de cada um.
- [x] 4.5 (feito: EMAIL obrigatório e validado e tamanhos do leiaute; o exemplo literal do manual é reproduzido) Verificar `0030` contra o manual e corrigir o que divergir — verificar com o exemplo literal (`|0030|2046|6204000|RUA TESTE|…|`).

## 5. O arquivo

- [x] 5.1 Implementar a montagem do arquivo de importação (Bloco 0, `C001`/`C990` e `E001`/`E990` vazios, Bloco 9 derivado) com a projeção mínima própria — verificar com teste que recalcula as contagens a partir do texto e compara às declaradas.
- [x] 5.2 Implementar a serialização em CR LF e a conversão para ISO‑8859‑1 que recusa caractere fora de Latin‑1 e `|` em campo — verificar com teste que confere os bytes (`\r\n`, acento) e as recusas.
- [x] 5.3 Implementar a validação estrutural contra o dicionário da tarefa 1.3 — verificar com testes que recusam campo a mais, a menos, fora de tamanho, valor fora da lista e obrigatório vazio.

## 6. Respostas regulatórias e geração integrada

> Estado em 2026-10-26: código, DocType (`Respostas ECF`), botão e testes puros prontos (suíte verde, `test_whitelist_com_permissao` incluso); `tests_bench/test_respostas_ecf.py` escrito e **não executado** — o app do bench é uma cópia independente da worktree e rodar exige copiá-lo e migrar o site. As tarefas ficam abertas até a verificação em bench. A ação mora na ficha (empresa + ano), não na tela da `Company`: o CTA pertence ao objeto que a gera.

- [ ] 6.1 Criar o DocType de respostas regulatórias por empresa e ano‑calendário (`0010`, `0020`, CEBAS), sem padrão, distinguindo sugestão de confirmado e declarando o que cada campo aceita — verificar com bench: salvar, reler por outro caminho e comparar; valor salvo não é sobrescrito por sugestão.
- [ ] 6.2 Implementar a geração integrada em `integracao/` (aplicabilidade, respostas, montagem, `Arquivo SPED` tipo ECF), com `has_permission` antes de qualquer leitura e sem `ignore_permissions` — verificar com `tests/test_whitelist_com_permissao.py` verde e teste de bench em que usuário sem papel recebe `PermissionError` sem registro criado.
- [ ] 6.3 Expor a ação na tela da empresa com o resultado listando as etapas fora do sistema (importar no PVA, ECD transmitida, ECF anterior no Lucro Real) — verificar manualmente no bench e registrar em `docs/ecf-estado.md`.

## 7. Fechamento

- [x] 7.1 Atualizar `docs/ecf-estado.md`, `docs/ecf-bloco-0.md`, `docs/gaps.md`, `docs/README.md` e `CLAUDE.md`, e registrar as changes seguintes propostas (lançamentos facultativos de entrada do Presumido e do Lucro Real) — verificar com `ruff` limpo, suíte pura verde e links conferidos por script.
- [x] 7.2 Registrar a validação no PVA: gerar o arquivo de uma empresa de teste, validar no programa da ECF e anexar o resultado em `docs/ecf-estado.md`, ou registrar "não executado" e por quê — verificar pelo resultado anexado ou pela declaração explícita.
- [ ] 7.3 Rodar `python scripts/cobertura_de_bench.py` e os testes de bench dos módulos novos — verificar pela saída anexada ao documento de estado.
