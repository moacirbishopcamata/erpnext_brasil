## Why

O app tem regra fiscal pronta e testada que nenhum usuário alcança. Medido em 2026-12-24, com um grafo de importações a partir dos pontos de entrada (`hooks.py`, telas, relatórios, DocTypes): **41 dos cerca de 280 módulos** de `fiscal/`, `contabil/`, `folha/`, `integracao/` e `setup/` não são chamados por nada em produção. Mesmo assim, o `README.md` marca vários como "pronto" (boleto, ECD, Reinf, EFD-Contribuições, DeSTDA), enquanto `docs/relatorios-obrigatorios.md` diz que eles não geram nada.

Os padrões do projeto já são cobrados por teste em estilo, camadas, permissão e documentação. Falta cobrar este: **regra pronta ou está ligada, ou declara por que não está**. Sem isso, a tropicalização avança na suíte e não na tela.

## What Changes

- **O alcance passa a ser verificado.** Um teste da suíte pura reprova módulo de regra que nenhum ponto de entrada alcança e que não está declarado, com motivo e com a change ou o documento que o resolve. Também reprova declaração que ficou velha.
- **Ligar o que não depende de certificado, manual nem norma pendente:**
  - alíquota interestadual de ICMS sugerida na venda para outro estado (hoje é digitada linha a linha);
  - informações complementares da NF-e e da NFC-e, com campo na venda;
  - Pix "Copia e Cola" na fatura em aberto;
  - inutilização de numeração por botão na série (hoje só por chamada de API).
- **Fechar dois furos de registro**, contra o padrão "nada age sem deixar registro":
  - pendência de NFC-e rejeitada ou denegada deixa de poder ser apagada;
  - o XML enviado nos eventos (cancelamento, correção, encerramento) passa a ser guardado.
- **Remover o que foi superado**, depois de provar que nada o usa: o nome antigo da montagem do S-1200, a tradução para uma API JSON que o app não usa e a segunda montagem do CT-e.
- **Documentação honesta por módulo:** uma matriz gerada pelo mesmo verificador, com alcance e pendência de cada módulo, e a correção dos "pronto" que não são.

### Fora desta mudança

Cada item abaixo tem ou terá a própria change. Aqui ele só ganha declaração e lugar na ordem:

- NFS-e e modais (`nfse-e-modais-de-transporte`); homologação (`resolver-3-criticos`, `emitir-nfce-do-pos`); virada de 2027 (`virada-2027`).
- Escriturações: Bloco D, ST e DIFAL da EFD, EFD-Contribuições, Reinf, ECD, DeSTDA.
- Boleto e CNAB (campo livre por banco), retenções entre empresas, desligamento e FGTS rescisório, relatórios de margem e custo.
- DANFE, distribuição de NF-e e demais itens do roteiro de `tropicalizar-demais-modulos`.
- Ferramentas de operação (Cherry, Soda, Chantilly) e o app de saúde.

### Já entregue na `main` (PR 56, 2026-12-23)

A inutilização grava a tentativa antes do envio, e repetir a mesma faixa continua o mesmo registro (`docs/idempotencia-das-emissoes.md`). Aqui ficam só o botão e o relatório de lacunas.

## Capabilities

### New Capabilities

- `qualidade/alcance-dos-modulos`: todo módulo de regra é alcançável por um ponto de entrada ou tem a pendência declarada e verificada.
- `fiscal/aliquota-interestadual`: a venda para outro estado recebe a alíquota de ICMS fixada pelo Senado, sem sobrescrever o que foi digitado.
- `fiscal/informacoes-complementares`: o texto complementar da venda sai na nota e é conferido antes da emissão.
- `fiscal/inutilizacao-de-numeracao`: a faixa não usada é inutilizada pela tela, com registro em todos os desfechos.
- `fiscal/trilha-de-registros`: registro que sustenta obrigação em aberto não se apaga, e o evento guarda o que foi enviado.
- `financeiro/cobranca-pix`: a fatura em aberto oferece o código Pix da empresa.

### Modified Capabilities

Nenhuma. As specs existentes (`fiscal/cte-operacional`, `fiscal/mdfe-operacional`, `fiscal/ecf-arquivo`) não mudam de requisito: o XML dos eventos é requisito novo e comum aos três documentos.

## Impact

- **Código:** verificador em `scripts/` e teste em `tests/`; `integracao/tributacao_sugestao.py`, `nfe_documento.py` (já no teto de 320 linhas, exige extração), `nfce_documento.py`, `inutilizacao_fiscal.py`, `registro_de_transmissao.py`, os três `eventos_sefaz*.py` e `pix.py`; DocType `Pendencia Nfce`; um Custom Field em `setup/`; JavaScript da fatura e da série.
- **Comportamento que muda para quem já usa:** a venda interestadual sem alíquota passa a recebê-la, com aviso na tela. O System Manager deixa de poder apagar pendência rejeitada.
- **Banco:** um Custom Field novo, sem migração de dados. Registros antigos de evento continuam sem o XML.
- **Dependências:** nenhuma nova.
- **Sobreposição:** a tarefa 6.1 de `tropicalizar-demais-modulos` (atualizar os documentos de avaliação) passa a ser feita aqui.
- **O que não fica provado:** autorização real. Não há certificado A1; os testes de bench usam transporte falso.
