## 1. Cadastro da margem

- [x] 1.1 Regra pura: escolha da margem por estado, CEST, NCM e data, e margem ajustada na operação interestadual
- [x] 1.2 DocType `Margem ICMS ST`, com vigência, fundamento e recusa do cadastro impossível
- [x] 1.3 Testes puros, com o exemplo publicado pela SEFAZ-PE, e de bench nos dois bancos

## 2. Cálculo na fatura

- [x] 2.1 FCP na alíquota interna da fórmula: sem regra nacional, virou resposta do cadastro da margem
- [x] 2.2 Quando o ST é devido: destinatário, destinação e exceções da cláusula nona do Convênio ICMS 142/2018
- [x] 2.3 Campos da linha (margem usada, base e valor) e a linha do imposto na fatura, com a conta na empresa
- [x] 2.4 Aviso no rascunho e recusa no envio quando faltar cadastro, e enquanto a nota não levar o ICMS-ST

## 3. Nota

- [ ] 3.0 Ligar `NOTA_LEVA_O_ST` só no mesmo commit em que o XML levar o imposto
- [ ] 3.1 CST 10 e 70, CSOSN 201 e 202, com os totais, validados no XSD oficial
- [ ] 3.2 Devolução da venda com ST

## 4. EFD

- [ ] 4.1 ST no `C100` e no `C190` da venda
- [ ] 4.2 ST retido pelo fornecedor na compra
- [ ] 4.3 `E200` e `E210` por estado, com aviso do `E250` a completar no PVA
