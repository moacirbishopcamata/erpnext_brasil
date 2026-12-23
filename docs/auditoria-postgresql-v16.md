# Auditoria: onde o PostgreSQL responde diferente do MariaDB na v16

Feita em 2026-12-23, com ERPNext 16.64.0 (com os patches de [`contrib/erpnext`](../contrib/erpnext/README.md)), Frappe
16.68.0, MariaDB 10.11 (`v16`) e PostgreSQL 18 (`v16pg`). O MariaDB é a referência: é nele que o ERPNext da v16 é suportado.

**Situação:** os casos de risco alto e as três divisões por zero foram corrigidos no mesmo dia, pelo patch
[`0008`](../contrib/erpnext/0008-fix-postgres-silent-differences.patch). **Os de risco médio e baixo continuam abertos.** As tabelas mostram o
comportamento **antes** da correção.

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

### Risco médio: cadastro repetido ou não encontrado (aberto)

| Caso | MariaDB | PostgreSQL |
|---|---|---|
| Código de barras com letras em dois itens (`abc`, `ABC`) | recusa | **aceita** |
| Leitura do código de barras em outra caixa | encontra | **não encontra** |
| Itens `silpg-x` e `SILPG-X` | recusa o segundo | **aceita os dois** |
| Clientes `Padaria São João` e `PADARIA SAO JOAO` | o segundo ganha o sufixo ` - 1` | **grava os dois, sem sufixo nem aviso** |
| Lead com o mesmo e-mail em outra caixa | recusa | **aceita** |
| Cupom digitado em outra caixa | encontra | **não encontra** |

GTIN tem só algarismos e não é afetado.

### Erro que depende do dado: divisão por zero (corrigido)

No MariaDB a divisão por zero dá nulo e o cálculo segue; no PostgreSQL a operação para.

| Caso | MariaDB | PostgreSQL | Onde |
|---|---|---|---|
| Custo da ficha técnica, matéria-prima com saldo zero | 7 (o custo do cadastro) | **erro** | `bom.py`, `get_valuation_rate` |
| Custo de serviço comprado e devolvido por inteiro | 0 | **erro** | `get_item_details.py`, `_get_valuation_rate` |
| Custo de lote antigo com saldo zero | 0 | **erro** | `stock_ledger.py`, `get_valuation_rate` |

O primeiro é o mais provável no dia a dia: basta a matéria-prima acabar.

### Risco baixo (aberto)

Lote sem validade aparece com o rótulo `EXP-` no PostgreSQL e sem rótulo no MariaDB. O teste mediu a mesma expressão que
`controllers/queries.py` usa na busca de lotes, não a tela.

## Resultado depois da correção

Dos 17 casos, 10 coincidem e **7 diferem**: os seis de risco médio e o rótulo do lote. O MariaDB devolve os mesmos valores de antes.

- **Preço, na venda e no PDV:** o preço sem data inicial passa a vir por último também no PostgreSQL. O mesmo cuidado vale para a
  unidade vazia, que ordenava pelo mesmo motivo.
- **Nota repetida e regra de imposto:** no PostgreSQL a comparação ignora caixa, acento e espaço no fim (`matches_text`, em
  `erpnext/utilities/query.py`). O `develop` ignora só a caixa na regra de imposto; aqui o acento importa (`Cuiabá`, `Cuiaba`).
  Números e cidades realmente diferentes continuam diferentes: a prova confere. Não cobre outras equivalências do MariaDB, como `ß` e `ss`.
- **Divisão por zero:** o divisor zero vira nulo, e o cálculo segue como no MariaDB.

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
  ter escapado. Dezessete casos não cobrem o ERPNext inteiro.
- Frappe e HRMS não foram varridos. No Frappe mediram-se só os efeitos básicos: ordem dos nulos, igualdade, divisão e concatenação.
- O grau de risco é julgamento desta auditoria, não classificação do ERPNext.

## Fontes

- Issue [frappe/erpnext 56241](https://github.com/frappe/erpnext/issues/56241) e os PRs 56105, 56239, 56361, 56368, 56372, 56378,
  56380, 56381, 56453, 56681 e 71007, lidos em 2026-12-23: confiança alta, comparados com o código da 16.64.0.
- PR 48981 do Frappe (ordem dos nulos igual nos dois bancos): ausente na 16.68.0.
