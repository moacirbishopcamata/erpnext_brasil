## 1. Verificador de alcance

- [x] 1.1 Criar `scripts/alcance_dos_modulos.py` (biblioteca padrão, `ast`): grafo de importações, raízes do Frappe (hooks, DocTypes, relatórios, páginas, textos em JS e JSON) e a lista de módulos sem entrada — verificar com testes sobre um pacote de exemplo criado em pasta temporária: módulo solto, par que só se usa entre si, cadeia a partir de tela, método exposto sem tela e uso só por teste
- [x] 1.2 Declarar os pendentes de hoje com motivo e destino, seguindo a decisão 10 do `design.md`, e criar `tests/test_alcance_dos_modulos.py` — verificar que a suíte passa, e que falha ao retirar uma declaração, ao declarar módulo já ligado e ao citar destino inexistente
- [x] 1.3 Gerar `docs/matriz-dos-modulos.md` pelo script e cobrar na suíte que esteja em dia — verificar que alterar uma linha do documento faz o teste falhar com o comando de atualização na mensagem

## 2. Remoção do que foi superado

- [x] 2.1 Remover `folha/esocial_serializacao.py`, levando os testes para `esocial_s1200` — verificar que os casos do teste antigo continuam existindo e passam pelo caminho que a tela usa
- [x] 2.2 Remover `fiscal/documento/traducao_json.py` e o seu teste — verificar por busca que nenhum código, change aberta ou documento depende dele
- [x] 2.3 Comparar `fiscal/cte_prestacao.py` com `fiscal/cte_montagem.py`, grupo a grupo, e registrar a tabela em `docs/cte-operacional.md` — verificar que cada validação que só existe no primeiro está listada, com a decisão de migrar ou descartar
- [x] 2.4 Migrar para `cte_montagem.py` o que a 2.3 mandou migrar e remover `cte_prestacao.py` — verificar com os testes migrados, que têm de falhar sem a migração, e com o CT-e rodoviário e o aquaviário iguais aos de antes

## 3. Registros que não podem sumir

- [x] 3.1 Criar no domínio a regra "pendência só se apaga depois de autorizada" e usá-la no `on_trash` de `Pendencia Nfce` — verificar com teste puro das quatro situações e teste de bench em que o Administrator não apaga a rejeitada nem a denegada e apaga a autorizada
- [x] 3.2 Entregar o XML assinado pelos três `enviar_evento*` antes do envio e gravá-lo em `xml_enviado` da tentativa — verificar com bench, por documento (NF-e, CT-e, MDF-e): evento aceito, recusado e sem resposta, relendo o registro do banco
- [x] 3.3 Garantir que o XML guardado não traz chave privada nem senha — verificar com teste que procura os dois no registro gravado

## 4. Inutilização de numeração

- [x] 4.1 (já entregue na `main` pelo PR 56, 2026-12-23) Gravar registro `Pendente`, com `commit`, quando a SEFAZ não responde, e manter só o erro quando nada foi enviado — verificar com bench: falta de resposta deixa um registro com faixa e justificativa; certificado ausente não deixa nenhum
- [x] 4.2 Ler as faixas pendentes em `serie_fiscal.py`, e mostrá-las como pendentes no relatório `Lacunas de Numeracao` — verificar com bench: a faixa sem resposta aparece como pendente, e some quando a repetição é aceita (a repetição igual e a recusa da faixa que cruza já vieram no PR 56)
- [x] 4.3 (botão na 0.235.0; conferido no navegador, no `v16pg`, em 2026-12-27: aceite, recusa na tela, recusa do servidor, falta de resposta e usuário sem permissão) Criar o botão na tela de `Numeracao Fiscal`, com faixa, justificativa e limites antes do envio, só para modelos 55 e 65 e para quem pode alterar — verificar no navegador do bench, com transporte falso, e retirar a inutilização da lista de métodos sem tela

## 5. Alíquota interestadual

- [x] 5.1 Ler o texto das Resoluções do Senado nº 22/1989 e nº 13/2012, registrar URL, data e trechos em `docs/tributacao-do-item.md` e fixar quais origens levam 4% — verificar com a citação do artigo; sem o texto oficial, aplicar o recorte da decisão 3 do `design.md` e declarar em `docs/gaps.md`
- [x] 5.2 Implementar em `fiscal/impostos/aliquota_interestadual.py` a decisão por origem da mercadoria — verificar com teste das nove origens (0 a 8), da origem vazia e dos pares RO→SP, SP→RO, SP→ES e ES→RO
- [x] 5.3 Ligar em `sugerir_tributacao` para venda comprovadamente interestadual do regime normal, com aviso das linhas — verificar com bench: preenche a lacuna, mantém a digitada, e não age em devolução, transferência, exportação, UF desconhecida, Simples e venda interna

## 6. Informações complementares

- [x] 6.1 Extrair de `integracao/nfe_documento.py` um bloco coeso para módulo próprio, sem mudar comportamento, em commit separado — verificar que o XML de uma NF-e de cada teste de bench é idêntico antes e depois e que o arquivo fica com folga no teto
- [x] 6.2 Acrescentar a `informacoes_adicionais.py` a conferência de tamanho e conteúdo conforme o XSD, citando a linha — verificar com teste no limite, um acima e só com espaços
- [x] 6.3 Declarar o Custom Field em `setup/` para `Sales Invoice` e `POS Invoice`, com `no_copy` e o limite na descrição, e passá-lo à NF-e e à NFC-e, conferindo antes de reservar o número — verificar com bench: o texto aparece no `xml_enviado`; o longo demais é recusado sem consumir número; a fatura duplicada vem vazia

## 7. Pix na fatura

- [x] 7.1 Trocar o método exposto por um que recebe a fatura e lê dela empresa, saldo e moeda, com permissão conferida antes da leitura — verificar com bench: saldo parcial, quitada, rascunho, cancelada, devolução, outra moeda, empresa sem chave e usuário sem acesso
- [x] 7.2 Sugerir a cidade pelo endereço da empresa e derivar o identificador do nome da fatura — verificar com teste puro de nome longo e com caracteres não aceitos, e com bench sem endereço
- [x] 7.3 Criar o botão na fatura, com o código para copiar e o aviso de que o recebimento não é confirmado — verificar no navegador do bench e conferir que o saldo não mudou relendo a fatura

## 8. Documentação e fechamento

- [x] 8.1 Corrigir no `README.md` as linhas "pronto" cujos módulos estão pendentes e apontar para a matriz — verificar linha a linha contra a matriz
- [x] 8.2 Reduzir `docs/avaliacao-tropicalizacao.md` e `docs/estado-da-tropicalizacao.md` a histórico com ponteiro para a matriz, e marcar a tarefa 6.1 de `tropicalizar-demais-modulos` como feita aqui — verificar com os links conferidos
- [x] 8.3 Atualizar `docs/gaps.md` (5.5 e 5.7), `docs/pix.md`, `docs/README.md` e o `CLAUDE.md` (o verificador novo) — verificar que nenhum item pago continua aberto
- [x] 8.4 Rodar `bench migrate` e os testes de bench dos módulos alterados no `v16pg` e, para comparação, no `v16` — verificar com a saída registrada
- [x] 8.5 Rodar a suíte pura e o `ruff`, subir a versão e registrar o que não foi executado (autorização real, por falta de certificado A1) — verificar tudo verde antes do commit final

Registro de 2026-12-27 (0.267.2):

- **8.1:** `test_o_readme_nao_chama_de_pronto_o_que_ninguem_alcanca` falhava em nove áreas com o README anterior e passa a vigiá-lo.
- **8.4:** `bench migrate` nos sites `v16pg` e `v16`; nos dois passaram emissão de NF-e e NFC-e, inutilização, sugestão de
  tributação e de CFOP, documento, parte, CT-e, NFS-e (configuração), jornada, informações complementares, Pix e instalação.
  `test_ente_publico` rodou só no `v16pg` e `test_pos_invoice` só no `v16`. A suíte de bench inteira passou no CI, nos dois bancos, no commit `37e6146`.
- **Não executado:** autorização real em SEFAZ, Sefin e eSocial, por falta de certificado A1; Pix lido por aplicativo de banco.
