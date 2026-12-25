# Auditoria: onde o PostgreSQL responde diferente do MariaDB na v16

Feita em 2026-12-23, com ERPNext 16.64.0 (com os patches de [`contrib/erpnext`](../contrib/erpnext/README.md)), Frappe
16.68.0, MariaDB 10.11 (`v16`) e PostgreSQL 18 (`v16pg`). O MariaDB é a referência: é nele que o ERPNext da v16 é suportado.

**Situação:** todos os casos provados foram corrigidos no mesmo dia. O patch
[`0008`](../contrib/erpnext/0008-fix-postgres-silent-differences.patch) cuidou do risco alto e das divisões por zero; o
[`0009`](../contrib/erpnext/0009-fix-postgres-duplicates-and-typed-text.patch), do risco médio e baixo; o
[`0010`](../contrib/erpnext/0010-fix-postgres-duplicate-suppliers-accounts-warehouses.patch) estendeu a recusa de cadastro repetido a
fornecedor, conta e depósito. As tabelas mostram o comportamento **antes** das correções.

## Resultado antes da correção

Dos 17 casos executados nos dois bancos, **14 diferem**: 11 sem erro nenhum e 3 com erro que só aparece com certos dados.
Todos estão no ERPNext. No `erpnext_brasil` não foi encontrada divergência, por leitura.

### Risco alto: muda valor ou deixa passar repetição (corrigido)

| Caso | MariaDB | PostgreSQL | Onde |
|---|---|---|---|
| Item com preço base de 100, sem data inicial, e preço de 80 vigente desde ontem | 80 | **100** | `stock/get_item_details.py`, `_order_item_prices` |
| O mesmo, no PDV | 80 | **100** | `selling/page/point_of_sale/point_of_sale.py`, `get_items` |
| Nota de compra do mesmo fornecedor, `nf-1a` e `NF-1A`, com a unicidade ligada | recusa a segunda | **aceita as duas** | `purchase_invoice.py`, `validate_supplier_invoice` |
| Regra de imposto para `Cuiabá`, endereço com `CUIABÁ` ou `Cuiaba` | aplica | **não aplica** | `tax_rule.py`, `get_tax_template` |

- **Preço:** o PostgreSQL põe os nulos primeiro na ordem decrescente, e o preço sem data vence o preço vigente. Só ocorre
  se existir preço com `valid_from` vazio. O formulário sugere a data de hoje; o vazio vem de quem apaga o campo ou importa.
- **Nota repetida:** número só com algarismos não é afetado; número com letras, sim. A consequência é pagar duas vezes.

### Risco médio: cadastro repetido ou não encontrado (corrigido)

| Caso | MariaDB | PostgreSQL |
|---|---|---|
| Código de barras com letras em dois itens (`abc`, `ABC`) | recusa | **aceita** |
| Leitura do código de barras em outra caixa | encontra | **não encontra** |
| Itens `silpg-x` e `SILPG-X` | recusa o segundo | **aceita os dois** |
| Clientes `Padaria São João` e `PADARIA SAO JOAO` | o segundo ganha o sufixo ` - 1` | **grava os dois, sem sufixo nem aviso** |
| Lead com o mesmo e-mail em outra caixa | recusa | **aceita** |
| Cupom com o mesmo nome ou código em outra caixa | recusa | **aceita** |

GTIN tem só algarismos e não é afetado.

**Correção desta auditoria:** a primeira versão dizia que o cupom digitado em outra caixa não era encontrado. O teste usava uma
consulta genérica do Frappe; nenhum código do ERPNext procura cupom pelo código digitado. Quem procura é o app `webshop`, que
não está instalado aqui e continua exposto (lido em 2026-12-23, não provado). O defeito do ERPNext era aceitar o cupom repetido.

### Erro que depende do dado: divisão por zero (corrigido)

No MariaDB a divisão por zero dá nulo e o cálculo segue; no PostgreSQL a operação para.

| Caso | MariaDB | PostgreSQL | Onde |
|---|---|---|---|
| Custo da ficha técnica, matéria-prima com saldo zero | 7 (o custo do cadastro) | **erro** | `bom.py`, `get_valuation_rate` |
| Custo de serviço comprado e devolvido por inteiro | 0 | **erro** | `get_item_details.py`, `_get_valuation_rate` |
| Custo de lote antigo com saldo zero | 0 | **erro** | `stock_ledger.py`, `get_valuation_rate` |

O primeiro é o mais provável no dia a dia: basta a matéria-prima acabar.

### Busca de lote na tela (corrigido)

A primeira versão registrou só o rótulo: lote sem validade apareceria com `EXP-` no PostgreSQL. Ao chamar a função da tela
(`get_batch_no`, em `controllers/queries.py`), o achado foi pior: **a busca de lotes parava com erro de agrupamento**, com qualquer
lote. A prova anterior media a expressão isolada e por isso não viu.

## Resultado depois das correções

O roteiro passou a ter 19 casos, e os dois bancos coincidem em **todos**. O MariaDB devolve os mesmos valores de antes. Com o
roteiro novo e só o 0008 aplicado, 9 dos 19 diferiam.

**Patch 0008**

- **Preço, na venda e no PDV:** o preço sem data inicial passa a vir por último também no PostgreSQL. O mesmo cuidado vale para a
  unidade vazia, que ordenava pelo mesmo motivo.
- **Nota repetida e regra de imposto:** no PostgreSQL a comparação ignora caixa, acento e espaço no fim (`matches_text`, em
  `erpnext/utilities/query.py`). O `develop` ignora só a caixa na regra de imposto; aqui o acento importa (`Cuiabá`, `Cuiaba`).
- **Divisão por zero:** o divisor zero vira nulo, e o cálculo segue como no MariaDB.

**Patch 0009**

- **Item, cliente, cupom, código de barras e lead repetidos:** recusados no PostgreSQL como no MariaDB, também ao importar e ao
  renomear (item e cliente). O cliente digitado na tela ganha o sufixo numerado.
- **Leitura de código de barras:** encontra em outra caixa no formulário, no PDV, nos detalhes do item e no saldo rápido. Se
  houver correspondência exata, ela vence.
- **Lead e cliente pelo e-mail:** a oportunidade, o agendamento e o e-mail recebido procuram o lead e criam um se não acham. Eles
  agora acham em outra caixa; sem isso, a recusa do e-mail repetido faria essas rotinas falharem.
- **Busca de lote:** funciona, e o rótulo só aparece quando há data.

**Patch 0010**

- **Fornecedor, conta contábil e depósito repetidos:** recusados no PostgreSQL como no MariaDB, por caixa ou acento, também ao
  importar e ao renomear. O número da conta com letras segue a mesma regra.
- **Rotinas que procuram e criam:** acham o cadastro em outra caixa a conta copiada para a empresa filial, a conta de imposto e a do
  meio de pagamento. O fornecedor da nota importada (Itália) ganha o sufixo numerado.
- **Defeito do 0009, corrigido:** um valor enviado como número, e não texto (código de barras pela API, por exemplo), parava com erro
  no PostgreSQL. Quem aplicar o 0009 deve aplicar também o 0010.

O roteiro passou a 27 casos, todos iguais nos dois bancos; com a mesma prova e só até o 0009, 10 diferiam. Criar uma empresa com o
plano de contas brasileiro (657 contas) dá o mesmo resultado de antes e leva cerca de 5 s a mais: 47 s contra 42 s, uma medição.

Textos realmente diferentes continuam diferentes: a prova confere em cada caso.

Depois do 0010, nos dois bancos: ciclo com 73 passos de 73 e o mesmo resultado do código anterior; suíte de bench com 486 testes em
45 módulos, sem falha.

### O que as correções não cobrem

- **Gravação simultânea.** No MariaDB quem recusa é o índice único. No PostgreSQL é uma consulta antes de gravar: dois usuários
  que gravem o mesmo nome no mesmo instante, em caixas diferentes, ainda passam. O texto idêntico continua barrado pelo índice.
- **Outros cadastros.** Centro de custo, grupo de item, unidade, projeto e os demais ainda aceitam nomes que só diferem na caixa.
- **Conta criada sem validação.** O preparo inicial de impostos grava com as validações desligadas. Ele agora procura antes de
  criar, mas a recusa em si não roda ali.
- **Rotinas fora do ERPNext que procuram a conta pelo nome exato.** Lido, não provado: o HRMS cria "Expense Claims" ao salvar a
  empresa se não achar; havendo "expense claims", a criação passa a ser recusada, com mensagem. A integração Plaid registra o
  erro e segue.
- **Série, lote e depósito lidos pelo leitor** continuam exigindo a caixa exata.
- **Repetição que já exista** não é desfeita. Ao salvar um lead, um cupom ou o código de barras de um item já repetido, o sistema
  recusa; a saída é corrigir ou mesclar um dos dois.
- **Outras equivalências do MariaDB**, como `ß` e `ss`.
- **Custo.** A comparação percorre a tabela inteira. Medido em 100 mil linhas, com a suíte rodando ao lado: 0,14 s para códigos sem
  acento e 1,7 s para nomes com acento. Pesa na importação de cadastros grandes.

## Suspeitas que não se confirmaram

- **Lote por validade (FEFO):** a escolha é a mesma. O ERPNext reordena em Python, com o lote sem validade por último.
- **Regra de preço sem prioridade:** mesmo resultado. O ERPNext grava `''`, e não nulo. Linha nula, gravada por fora, não foi provada.
- **Ordem do Total Stock Summary:** igual no teste, com cinco itens. O relatório não pede ordenação, então isso **não garante**
  a ordem com mais dados.

## Lidos no código, sem prova

Correções do `develop` cujo código antigo continua na 16.64.0:

- **Ordem de linhas em relatórios e listas:** `controllers/trends.py`, `item_wise_sales_register.py`, `sales_payment_summary.py`,
  `total_stock_summary.py`, busca de pedido em `work_order.py` e de item em `quality_inspection.py`. Nas buscas paginadas, a
  ordem muda o conteúdo da página.
- **Maiúsculas:** `opportunity.py`, `frappe_crm_api.py`, `portal/utils.py`, busca de variante em `utilities/product.py`, série
  devolvida em `pos_invoice.py`.
- **Empate sem desempate:** contato no PDV, item embalado e pedido de pagamento. Aqui nem o MariaDB garante o resultado.
- **Transação abortada depois de erro engolido:** `plaid_settings.py`, `frappe_crm_api.py`.

## O nosso app

Lido, não executado, para as mesmas classes: igualdade de texto, `order_by`, agrupamento e divisão.

- As igualdades em campo livre são sobre algarismos (GTIN, modelo e série) ou código oficial em `Common Code`.
- A fila da NFC-e ordena por `emitida_em`, que é obrigatório: não há nulo para trocar a ordem.
- O Bloco H agrupa sem ordenar no SQL, mas ordena em Python antes de gerar o arquivo.

## As bases de hoje

Conferido nos dois sites: nenhum dos 10 preços está sem data inicial, e não há nome, código de barras ou e-mail repetido por
caixa em cliente, fornecedor, item, lote, série, conta, depósito, contato e lead. **As divergências não atingiram dado existente.**

## Como repetir

Dentro de `sites/`, uma vez por site; depois, a comparação:

```sh
../env/bin/python <repo>/contrib/erpnext/prova_silencio.py v16.localhost maria.json
../env/bin/python <repo>/contrib/erpnext/prova_silencio.py v16pg.localhost postgres.json
python <repo>/contrib/erpnext/prova_silencio.py --comparar maria.json postgres.json
```

O roteiro desfaz o que cria e confere a contagem dos registros ao fim. A comparação sai com 1 enquanto houver diferença.

## Limites

- A busca foi por leitura automática do código e pelas correções conhecidas do `develop`; consulta montada aos pedaços pode
  ter escapado. Vinte e sete casos não cobrem o ERPNext inteiro.
- Frappe e HRMS não foram varridos. No Frappe mediram-se só os efeitos básicos: ordem dos nulos, igualdade, divisão e concatenação.
- O grau de risco é julgamento desta auditoria, não classificação do ERPNext.

## Fontes

- Issue [frappe/erpnext 56241](https://github.com/frappe/erpnext/issues/56241) e os PRs 56105, 56239, 56361, 56368, 56372, 56378,
  56380, 56381, 56453, 56681 e 71007, lidos em 2026-12-23: confiança alta, comparados com o código da 16.64.0.
- PRs 56239 e 56393: o ERPNext aceitou e, horas depois, reverteu no `develop` uma comparação sem caixa para série, lote e
  variante, sem explicar o motivo. Os patches 0009 e 0010 não mexem nesses três.
- PR 48981 do Frappe (ordem dos nulos igual nos dois bancos): ausente na 16.68.0.
