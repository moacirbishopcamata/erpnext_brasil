## 1. Fontes e confirmações

- [x] 1.1 (feito em 2026-10-26: **dois pacotes de esquemas distintos** — documentação atual de fev/2026 e Produção Restrita de 20/10/2026 —, qual vale em produção não resolvido; ver `docs/nfse-fontes.md`) Baixar o pacote vigente dos XSD da NFS-e nacional e o manual da API em `gov.br/nfse`, para um diretório novo e vazio fora do repositório; conferir a versão contra as Notas Técnicas do CGNFS-e e registrar URL, data, versão e hash em `docs/nfse-fontes.md` — verificar abrindo o documento e recalculando um hash.
- [ ] 1.2 (parcial em 2026-12-23: texto integral da 191 lido em cópia não oficial do sistema Normas e confirmado por notícia da Receita Federal; falta abrir o DOU e ler a Resolução nº 190 — `docs/nfse-fontes.md`) Ler no texto oficial a Resolução CGSN nº 191/2026 (e a 190) e registrar a quem obriga, desde quando, o que exclui (operações só de ICMS) e a data de efeito dos campos IBS/CBS para o Simples — verificar com a citação dos artigos em `docs/nfse-fontes.md`; divergência da fonte secundária vira aviso.
- [x] 1.3 (feito como declaração: o layout municipal está atrás de login de contribuinte no portal da prefeitura e **não foi obtido**; ver `docs/nfse-fontes.md`) Confirmar na página oficial da Prefeitura de Porto Velho e da Semec o estado do convênio com o emissor nacional e a existência do manual/Nota Técnica do leiaute municipal, e pedir o documento se não estiver público — verificar com a URL e a data de cada afirmação, ou com a declaração "manual não obtido".
- [x] 1.4 (feito com fonte secundária: espelho `nfephp-org`, pois os links do portal são dinâmicos; ver `docs/cte-modais.md`) Baixar os XSD do CT-e 4.00 e do MDF-e 3.00 (modais aéreo, aquaviário e ferroviário) do Portal Nacional, para diretório fora do repositório, e ler cada arquivo inteiro do disco — verificar com `docs/cte-modais.md` listando, por modal, os grupos e os campos obrigatórios com a linha do XSD.
- [x] 1.5 (feito: manual da Sefin-RO lido; Ajuste SINIEF 21/2010 e a Resolução Conjunta 002/2021 citados, não lidos; ver `docs/mdfe-obrigatoriedade.md`) Ler o manual de orientação da Sefin-RO sobre a obrigatoriedade do MDF-e e o texto do Ajuste SINIEF 21/2010, e registrar o que vale para transporte intramunicipal e para órgão público em Rondônia — verificar com `docs/mdfe-obrigatoriedade.md` citando cláusula e página; nenhuma regra é codificada a partir disso.
- [x] 1.6 (feito pelo Anexo B do portal, primário; o texto da LC 116 no Planalto não pôde ser baixado; ver `docs/nfse-fontes.md`) Conferir no texto oficial da LC 116/2003 os itens 4.01 a 4.23 e, na tabela do Anexo B, o desdobro nacional dos serviços de saúde, incluindo a sobreposição entre 4.02 e 4.03 — verificar com a tabela em `docs/nfse-fontes.md` citando a fonte primária.
- [ ] 1.7 (parcial: emissor web de Produção Restrita identificado; API, e-CNPJ e credenciamento municipal sem fonte oficial — `docs/nfse-fontes.md`) Confirmar o ambiente de teste do emissor nacional (Produção Restrita) e os requisitos de certificado e de credenciamento — verificar com a URL e a data em `docs/nfse-fontes.md`.

## 2. Inventário do que existe

- [x] 2.1 (feito: `docs/nfse-inventario.md`) Listar os campos de `Company` e de `Sales Invoice` que já respondem município, regime do Simples, CNAE e item de serviço, e o que falta — verificar com a lista campo a campo e a decisão de reaproveitar ou declarar em `setup/`.
- [x] 2.2 (feito: `docs/nfse-inventario.md`; o faturamento ao convênio ficou **não verificado**) Ler o app `healthcare` 16.6.1 instalado e registrar como o faturamento acontece (documento, `Item`, pagador) — verificar com arquivo e linha em `docs/nfse-saude.md` (mesma leitura da tarefa 2.2 de `finalizar-ecf`; fazer uma vez só).
- [x] 2.3 (feito: `docs/nfse-inventario.md`) Listar os Custom Fields de CT-e e MDF-e que existem por modal e o que `cte_documento.py`/`mdfe_documento.py` leem — verificar com a lista e a confirmação de que cada campo lido está declarado em `setup/`.

## 3. NFS-e: dados de apoio e caminho

- [x] 3.1 (feito em 2026-12-24: `fiscal/codigos/tabelas_nfse.py`, com o Anexo VII além de A, B e C, porque o indicador de operação tem duas edições; fontes e divergências em `docs/nfse-fontes.md`) Incorporar os anexos A, B e C como dado versionado com fonte e hash, e o leitor que recusa código fora da tabela — verificar com testes de código inexistente, de município inexistente e de recálculo do hash dos arquivos de dados.
- [x] 3.2 (feito em 2026-12-23: `fiscal/documento/caminho_nfse.py`; o corte é pela data de **competência**; município sem fonte dá desconhecido) Implementar a função pura que decide o caminho (nacional, municipal ou desconhecido) a partir de município, regime e data, com a fonte da regra na docstring — verificar com teste por regime, um para data anterior e outra posterior a 1º/11/2026, e um para caminho desconhecido.
- [x] 3.3 (feito em 2026-12-24: `br_caminho_nfse` e `br_serie_nfse`, lidos por `integracao/configuracao_nfse.py`; bench em `v16pg` e `v16`) Declarar em `setup/` o campo de caminho de emissão e o de série da DPS na empresa (a faixa do aplicativo próprio é de 1 a 49999, regra `E0010`) — verificar com bench: o campo existe após `migrate` e é lido pela integração.

## 4. NFS-e: DPS, assinatura e transporte

- [x] 4.1 (feito em 2026-12-23: **alvo `1.02`**, em produção desde 08/12/2026 num endpoint próprio; o `1.01` segue em paralelo e continua alvo de conformidade; `fiscal/leiaute_nfse.py` e `docs/nfse-fontes.md`) Ler a Nota Técnica nº 009 do CGNFS-e e decidir, em `docs/nfse-fontes.md`, qual pacote de esquemas é o alvo (fev/2026 ou Produção Restrita 20/10/2026), tornando a versão do leiaute um parâmetro explícito — verificar com a decisão registrada e a citação da seção da NT; se o portal não resolver, registrar a incerteza e manter os dois como alvo de conformidade.
- [x] 4.2 (feito em 2026-12-23: leiaute obrigatório em toda função, CNPJ com letras e chave com a série da DPS no `1.02`, leitura da chave da NFS-e; conformidade rodada contra os XSD oficiais dos dois leiautes com `XSD_NFSE_DIR`) Atualizar `fiscal/documento/identificador_nfse.py` para o CNPJ alfanumérico (tipo de inscrição `2` com letras, chave e identificadores com letras) e para o padrão da série do pacote novo, sem quebrar o pacote de fevereiro — verificar com testes de ida e volta (montar → ler → montar) com CNPJ numérico e alfanumérico, e com os padrões `TSIdDPS`/`TSIdNFSe` dos dois pacotes.
- [x] 4.3 (feito em 2026-12-26: `fiscal/documento/dps.py`, `dps_tributos.py` e `dps_dados.py`, só no `1.02`; oito notas conferidas contra o XSD oficial; o que é recusado está em `docs/gaps.md`) Modelar os tipos do leiaute nacional que a DPS usa (prestador, tomador, serviço, valores, tributação, IBS/CBS) e a montagem do XML da DPS — verificar com teste que monta a DPS de um exemplo e a compara à estrutura do XSD (teste de conformidade pula sem o diretório dos XSD e roda com ele).
- [x] 4.4 (feito em 2026-12-26: `assinar_dps`; conferida com o XSD oficial e com o `SignedXml` do .NET; exigiu corrigir a canonicalização de todos os documentos, 0.248.1; a aceitação pela Sefin depende do A1) Reaproveitar a assinatura A1 para a DPS e conferir o resultado — verificar com teste de ida e volta (assinar, verificar a assinatura) e com o XSD, se disponível.
- [x] 4.5 (feito em 2026-12-26: porta em `fiscal/documento/porta_nfse.py`, contrato em `sefin_nacional.py`; provado contra um servidor HTTPS local com TLS mútuo; os nomes dos campos do JSON e a aceitação pela Sefin dependem da homologação, com o A1) Implementar o `Protocol` de transporte de NFS-e e a implementação REST com TLS mútuo em `integracao/transporte_nfse.py` — verificar com teste usando transporte falso (autorizada, rejeitada, indisponível) e com teste de que o erro não contém o conteúdo do certificado.
- [ ] 4.6 Implementar o estado persistido da NFS-e (DocType ou campos), gravado em todos os desfechos, e a regra de não reenviar nota autorizada — verificar com bench: gravar, reler por outro caminho e comparar; segundo pedido de emissão não transmite.
- [ ] 4.7 Implementar `emitir_nfse` a partir da `Sales Invoice` de serviços (numeração, montagem, assinatura, transmissão, estado), com `has_permission` antes de qualquer leitura — verificar com `tests/test_whitelist_com_permissao.py` verde e teste de bench em que usuário sem papel recebe `PermissionError`.
- [ ] 4.8 Implementar o cancelamento como evento (`pedRegEvento`), só de nota autorizada — verificar com testes de cancelamento autorizado, de nota rejeitada e de nota já cancelada.
- [ ] 4.9 Expor emissão e cancelamento na fatura de serviços, com o estado decidindo os botões — verificar manualmente no bench e registrar o resultado em `docs/nfse-estado.md`.

## 5. NFS-e: saúde

- [ ] 5.1 Implementar o mapeamento configurável de item de serviço para o código da lista nacional, sem heurística, com recusa de item sem código — verificar com teste de item mapeado e de item sem mapeamento.
- [ ] 5.2 Implementar a discriminação por modelo fixo (item + competência) e o teste que passa um atendimento com diagnóstico e resultado e confere a ausência deles na NFS-e — verificar com o teste verde.
- [ ] 5.3 Implementar a distinção paciente × operadora a partir do pagador da fatura e a recusa de tomador não identificável — verificar com os dois cenários e o de tomador ausente.
- [ ] 5.4 Implementar a recusa de emissão para atendimento sem cobrança (SUS, dispensação gratuita) — verificar com teste em que nenhum registro de NFS-e é criado.

## 6. NFS-e: caminho municipal de Porto Velho (condicionado à tarefa 1.3)

- [ ] 6.1 Se o manual do município foi obtido: ler o leiaute municipal e registrar divergências em relação ao ABRASF padrão, e implementar montagem e transporte SOAP municipal sobre as mesmas portas — verificar com testes de montagem contra o exemplo do manual e transporte falso. Se não foi obtido: registrar "bloqueado: manual não obtido" em `docs/nfse-estado.md` e `docs/gaps.md` e manter a recusa do município — verificar pelo registro nos dois documentos.

## 7. CT-e e MDF-e: aquaviário

- [x] 7.1 (feito: fiscal/cte_aquaviario.py + modal_comum.py; 22 testes, 3 de conformidade ao XSD real rodados e verdes) Implementar o módulo puro do modal aquaviário do CT-e conforme o XSD lido na tarefa 1.4 — verificar com testes de campo obrigatório ausente, de formato inválido e de montagem do grupo.
- [x] 7.2 (feito: fiscal/mdfe_aquaviario.py; 15 testes, 3 de conformidade ao XSD real rodados e verdes) Implementar o módulo puro do modal aquaviário do MDF-e (embarcação e viagem) — verificar com os mesmos três tipos de teste.
- [ ] 7.3 Declarar em `setup/` os Custom Fields do modal aquaviário (com `depends_on` pelo modal) em `Sales Invoice`/documento de transporte e em `Shipment` — verificar com bench: os campos existem após `migrate` e as integrações os leem.
- [x] 7.4 (feito na montagem pura: cte_montagem.py e mdfe_montagem.py; a leitura dos dados pelas integrações depende da 7.3) Ligar o modal à montagem do CT-e e do MDF-e, substituindo a recusa de "só rodoviário" por recusa do modal não implementado — verificar com teste que o rodoviário não mudou e outro que dutoviário e multimodal ainda recusam com mensagem.
- [ ] 7.5 Teste de ponta a ponta do aquaviário (CT-e e MDF-e) assinado e, com XSD disponível, validado contra o leiaute — verificar com o teste verde e com a execução da conformidade registrada, ou "pulado, sem XSD" declarado.

## 8. CT-e e MDF-e: aéreo e ferroviário

- [ ] 8.1 Repetir 7.1 a 7.5 para o modal aéreo (CT-e e MDF-e) — verificar com a mesma bateria de testes e o registro de conformidade.
- [ ] 8.2 Repetir 7.1 a 7.5 para o modal ferroviário (CT-e e MDF-e) — verificar com a mesma bateria de testes e o registro de conformidade.

## 9. Fechamento

- [ ] 9.1 Garantir por teste que despacho de armazém não emite MDF-e (a emissão só por ação do usuário) — verificar com teste que despacha uma carga por rota fluvial e confere que nenhum MDF-e foi criado.
- [ ] 9.2 Atualizar `docs/nfse-estado.md` (premissa de 2026-09 superada pela Resolução CGSN nº 191), `docs/mdfe-estado.md`, `docs/cte-estado.md`, `docs/gaps.md`, `docs/README.md` e `CLAUDE.md` — verificar com `ruff` limpo, suíte pura verde e links conferidos por script.
- [ ] 9.3 Rodar `python scripts/cobertura_de_bench.py` e os testes de bench dos módulos novos, e registrar que nenhuma autorização real foi feita sem certificado A1 e ambiente de teste — verificar pela saída anexada ao documento de estado.
