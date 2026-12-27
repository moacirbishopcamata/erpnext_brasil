## Context

Motivação e escopo em `proposal.md`. O que molda a solução:

- **Camadas.** `fiscal/`, `contabil/` e `folha/` não importam `frappe`; módulo de `integracao/` tem teto de 320 linhas (`tests/test_arquitetura.py`). `nfe_documento.py`, `transporte_sefaz.py` e `folha_esocial.py` estão **exatamente** no teto.
- **Medição de 2026-12-24.** O grafo de importações, com raízes em `hooks.py`, DocTypes, relatórios, páginas e nomes citados em JavaScript e JSON, deixa 41 módulos de fora, sem contar `__init__` vazios. Uma busca por "quem importa" acha só 32: ela não vê cadeias mortas, como `plano_de_contas` → `ecd_i050` → `ecf_bloco_j`.
- **`cobertura_de_bench.py` lê declaração, não inferência**, porque inferir por nome ou import errou. Aqui a inferência serve, porque a pergunta é outra: não "o teste cobre?", e sim "existe caminho até aqui?".
- **A alíquota vazia chega como zero** ao servidor. `fiscal/tributacao_padrao.py` já trata CST tributado com alíquota zero como erro (`CST_COM_ALIQUOTA`).
- **`registrar_evento` deixa `xml_enviado` vazio de propósito**: o XML nasce dentro do transporte, que não o devolve.
- **A `main` já grava a tentativa antes do envio** (`integracao/tentativa_fiscal.py`, PR 56), para emissão, evento e inutilização. Esta mudança usa esse caminho.
- Há trabalho não commitado da `nfse-e-modais-de-transporte` (tarefa 3.1) na branch atual, inclusive `fiscal/codigos/tabelas_nfse.py`, que entra na lista de pendentes quando for commitado.

## Goals / Non-Goals

**Goals:**

- Transformar "regra pronta sem tela" de descoberta manual em falha de teste.
- Reaproveitar os caminhos únicos que já existem (registro de transmissão, sugestão de tributação) em vez de abrir outros.
- Deixar cada grupo de tarefas entregável e commitável sozinho.

**Non-Goals:**

- Zerar a lista de pendentes. O que depende de manual de banco, leiaute do SPED ou norma continua pendente, agora declarado.
- Dar trilha própria ao contador de numeração e ao disjuntor (`docs/gaps.md`, 5.7). A emissão já registra o número usado; as duas lacunas continuam declaradas lá.
- Dividir `transporte_sefaz.py` e `folha_esocial.py`: esta mudança não precisa aumentá-los.

## Decisions

### 1. Alcance por grafo de importações, com lista de exceções em dado

`scripts/alcance_dos_modulos.py` lê o código com `ast`, sem importar nada, monta o grafo e devolve os módulos sem entrada. `tests/test_alcance_dos_modulos.py` compara o resultado com uma lista declarada: módulo, motivo e destino (caminho de change ou de documento). O teste falha nos dois sentidos: pendente não declarado e declaração velha.

- A lista fica junto do script, porque descreve o desenvolvimento e não o comportamento do app. Nada em produção a lê.
- As raízes incluem nomes escritos em texto (`hooks.py`, `frappe.call` no JavaScript, JSON de página), porque é assim que o Frappe liga. Método `@frappe.whitelist()` que nenhuma tela cita **não** é raiz: foi assim que o Pix e a inutilização ficaram meses sem botão. Quando a API for o uso pretendido, isso se declara.
- **Alternativa recusada:** cada módulo declarar no próprio docstring se está ligado. É dado digitado longe da verificação e envelheceria como o `README.md` envelheceu.
- **Alternativa recusada:** ferramenta de código morto (`vulture`). Não conhece as ligações do Frappe e olha nomes, não cadeias.

### 2. A matriz é gerada, e o teste cobra que esteja em dia

O script escreve `docs/matriz-dos-modulos.md`: pacote, módulo, primeira linha do docstring, situação e destino. A suíte gera de novo em memória e compara. `docs/avaliacao-tropicalizacao.md` e `docs/estado-da-tropicalizacao.md`, parados na 0.133.0, passam a apontar para ela e guardam só o histórico.

**Alternativa recusada:** atualizar os números à mão mais uma vez. Já envelheceram duas vezes.

### 3. Alíquota interestadual entra em `sugerir_tributacao`

O hook já roda antes da apuração e já sai cedo para devolução. O ramo novo atende a venda **comprovadamente** para outro estado: UF desconhecida ou transferência continuam sem sugestão. O CST continua do usuário, porque a substituição tributária entre estados depende de protocolo.

A decisão "esta origem de mercadoria leva 4%?" é regra e fica em `fiscal/impostos/aliquota_interestadual.py`. A leitura inicial é que as origens 1, 2, 3 e 8 levam 4%, e que 6 e 7 (sem similar nacional) não levam. **Precisa ser conferida no texto da Resolução do Senado nº 13/2012 antes de codificar**; se o texto não puder ser lido, a sugestão se limita às origens 0, 4 e 5 e as demais ficam em branco com aviso.

**Alternativa recusada:** campo de alíquota interestadual no `Item`. Ela depende do par de estados, não do item.

### 4. Informações complementares: um Custom Field, e a extração que ele obriga

Um campo de texto longo com prefixo `br_` em `Sales Invoice` e `POS Invoice`, com `no_copy`. O domínio (`informacoes_adicionais.py`) ganha a conferência de tamanho e conteúdo conforme o XSD, chamada **antes** de reservar o número.

`nfe_documento.py` está no teto. A leitura de totais, transporte e pagamento, ou outro bloco coeso, sai para um módulo próprio **num commit anterior e sem mudança de comportamento**, com o XML comparado antes e depois.

### 5. Pix a partir da fatura, não da empresa

O método exposto passa a receber a fatura e lê dela a empresa, o saldo e a moeda; o valor nunca vem do navegador. A cidade vem do endereço da empresa como sugestão, e o usuário pode corrigi-la. O método atual, que recebe valor livre, deixa de ser exposto: nenhuma tela o chama. **BREAKING** só para quem o chamasse por API; registrar no `docs/pix.md`.

O identificador da transação deriva do nome da fatura, reduzido ao que o padrão aceita. Ele ajuda a localizar o recebimento, mas não faz conciliação.

**Alternativa recusada:** criar `Payment Request`. Traz conta de gateway e estado próprio, para um código estático que não confirma pagamento.

### 6. Inutilização: só o botão e o relatório

O registro da tentativa e a repetição da mesma faixa já existem em `inutilizacao_fiscal.py`. A confirmação extra que esta proposta previa saiu: a SEFAZ identifica o pedido pela faixa, e repeti-lo igual não duplica nada. `serie_fiscal.py` ganha a leitura das faixas pendentes, usada pelo relatório de lacunas.

### 7. O XML do evento volta na resposta

O XML assinado precisa chegar ao registro da tentativa **antes** de a requisição sair, senão a falta de resposta o perderia. Os três `enviar_evento*` o entregam a quem abriu a tentativa logo depois de assinar, e ela o grava em `xml_enviado`. `transporte_sefaz.py` só repassa.

**Alternativa recusada:** gravar dentro do transporte. Ele não conhece o documento, e haveria de novo dois caminhos de registro.

### 8. Pendência só se apaga depois de autorizada

A pergunta vira função do domínio em `fiscal/contingencia_nfce.py` e o `on_trash` a chama. Hoje ele barra só a pendente. Vale para o administrador, como já vale para a pendente.

### 9. O que sai do código

| Módulo | Motivo | Condição para remover |
|---|---|---|
| `folha/esocial_serializacao.py` | nome antigo, 18 linhas, só testes usam | os testes passam a usar `esocial_s1200` |
| `fiscal/documento/traducao_json.py` | traduz para uma API JSON que o app não usa | nenhuma change aberta o cita |
| `fiscal/cte_prestacao.py` | segunda montagem do CT-e; a emissão usa `cte_montagem.py` | comparação grupo a grupo: o que só ele cobre migra antes |

O caso do S-1200 mostra o risco de duas montagens: a suíte testava a boa e a tela usava a errada. Os blocos J a P da ECF **ficam**, declarados: o PVA os calcula hoje, mas a decisão de descartá-los é da frente da ECF.

### 10. Destino de cada pendente

| Família | Módulos | Destino |
|---|---|---|
| NFS-e | `caminho_nfse`, `identificador_nfse`, `leiaute_nfse`, `tabelas_nfse` | `nfse-e-modais-de-transporte` |
| EFD | `efd_bloco_d`, `efd_icms_st`, `efd_icms_difal`, `efd_contribuicoes`, `destda` | `docs/relatorios-obrigatorios.md` |
| ECD e ECF | `plano_de_contas`, `ecd_*`, `ecf_bloco_*` | `docs/relatorios-obrigatorios.md`, `docs/ecf-estado.md` |
| Reinf e retenção | `reinf_*`, `retencoes` | `docs/relatorios-obrigatorios.md` |
| Cobrança | `boleto`, `cnab*`, `conta_bancaria` (os dois) | `docs/boleto.md` |
| Folha | `esocial_s2299`, `fgts` | `docs/rh-estado-esocial.md` |
| Margem e custo | `precificacao`, `custo_aquisicao`, `lucratividade` | `docs/precificacao-custos-rastreabilidade.md` |
| CT-e | `cfop_transporte` | `docs/cfop-transporte.md`: falta o perfil do tomador no cadastro |
| Só para teste | `setup/leituras_do_erpnext` | declaração do contrato lido pelo teste de bench |

A ordem sugerida das próximas changes segue `docs/relatorios-obrigatorios.md`: EFD-ICMS/IPI, eSocial, Reinf, ECD, EFD-Contribuições. Boleto entra quando houver manual de um banco.

## Risks / Trade-offs

- [O grafo não vê ligação dinâmica e acusa um módulo vivo] → as raízes incluem texto de `hooks.py`, JavaScript e JSON; o que escapar entra na lista com o motivo "ligação dinâmica" e a prova.
- [A lista vira depósito e ninguém a esvazia] → o destino tem de existir, a declaração velha falha, e a matriz mostra a contagem por pacote.
- [Alíquota sugerida errada] → preenche só lacuna, avisa as linhas e pede conferência; a origem ausente não vira 12% em silêncio.
- [Extração em `nfe_documento.py` altera o XML] → commit separado, com comparação do XML antes e depois.
- [Pix gerado e pago duas vezes] → usa sempre o saldo atual e diz que não confirma recebimento. O risco de o cliente pagar um código antigo existe em todo Pix estático e fica documentado.
- [XML de evento aumenta o banco] → poucos KB por evento, e é o que prova o que foi enviado.
- [Nada disto é provado na SEFAZ] → sem certificado A1, o bench usa transporte falso; o registro final diz "não executado".

## Migration Plan

1. Entram primeiro o verificador e a lista: não mudam comportamento.
2. Cada grupo seguinte retira da lista o que ligou, no mesmo commit.
3. O Custom Field entra por `bench migrate`, sem migração de dados. Provar no site `v16pg` (PostgreSQL) e comparar no `v16`.
4. Voltar atrás é reverter o commit do grupo. O Custom Field pode ficar no site sem efeito.
