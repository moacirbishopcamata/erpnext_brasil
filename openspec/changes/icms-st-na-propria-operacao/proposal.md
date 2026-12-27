## Why

A empresa que é substituta tributária (indústria ou importador de produto com ICMS-ST, por exemplo) não consegue emitir a nota
pelo app: os CST 10 e 70 e os CSOSN 201 a 203 são recusados. Na compra, o imposto retido pelo fornecedor não tem onde ser
informado e sai zerado na EFD. O cálculo do imposto e a apuração (`E200`/`E210`) já existem, sem uso.

## What Changes

1. **Cadastro da margem** (MVA) por empresa, estado, CEST e, se preciso, NCM, com vigência e fundamento legal.
2. **Cálculo na fatura**: base e valor do ST em cada linha, e a linha do imposto somada ao total cobrado do cliente.
3. **Nota**: grupos `ICMS10`, `ICMS70`, `ICMSSN201` e `ICMSSN202`, com os totais `vBCST` e `vST`.
4. **EFD**: ST no `C100` e no `C190`, venda e compra, e a apuração por estado no `E200`/`E210`.

**BREAKING** na parte 2: a fatura com CST 10 ou 70, ou CSOSN 201 ou 202, passa a cobrar o ST do cliente.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `fiscal`: margem do ICMS-ST, cálculo, documento e escrituração.

## Impact

- DocType novo `Margem ICMS ST`; campos novos na linha das vendas e das compras; tabela de contas dos tributos retidos
  na empresa.
- **Fora do escopo:** base por preço tabelado, sugerido ou PMPF (cláusulas décima e décima primeira, I e II, do Convênio ICMS
  142/2018); ST do uso e consumo (cláusula décima segunda); ressarcimento; GNRE; ST do frete; `E250`.
