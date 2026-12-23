# NFC-e da venda do caixa

Emissão on-line da NFC-e (modelo 65) a partir do `Sales Invoice` que o caixa do ERPNext 16 gera de fábrica
(`is_pos = 1`). Botão **Brasil → Emitir NFC-e** na fatura enviada. Nada foi transmitido a uma SEFAZ de verdade: os
testes usam site real e transporte falso.

## O que cadastrar

Na empresa: certificado A1, ambiente, **série da NFC-e**, **CSC e CSCId**, inscrição estadual, regime e endereço. No
item: NCM, produção própria e a **tributação padrão na venda** ([tributacao-do-item.md](tributacao-do-item.md)), que o
caixa não pergunta.

## Regras aplicadas antes de transmitir

| Regra | Origem |
|---|---|
| CPF ou CNPJ obrigatório a partir de R$ 10.000,00 | Ajuste SINIEF 19/16, cláusula quarta, VII |
| Vedada a partir de R$ 200.000,00 | idem, § 4º |
| A UF pode reduzir os dois limites (não conhecido pelo app) | idem, § 5º |
| Sem carta de correção | idem, cláusula décima terceira |
| Só saída, interna, normal, presencial, a consumidor final, sem frete | rejeições 706, 707, 715, 716, 717, 753 |
| Contribuinte do ICMS leva NF-e | rejeição 789 |
| Pagamentos menos troco = total | rejeições 865 e 866 |
| Textos fixos em homologação | rejeições 373 e 598 |

O Ajuste foi lido no portal do CONFAZ em 2026-12-22. As rejeições vêm de bases de conhecimento de emissores (Oobj,
Linx, NCM Buscador), não do MOC, que o portal nacional não entrega às ferramentas.

O CNPJ **continua aceito** na NFC-e: o Ajuste 11/25, que o retirava, foi revogado pelo 12/26 e ficou sem efeitos.

## Uma venda, um documento

A SEFAZ aceitaria a NF-e e a NFC-e da mesma venda, e o imposto dobraria. A emissão recusa a segunda, recusa a fatura
consolidada do caixa e trava a linha para que dois cliques não emitam duas vezes. O número da NFC-e fica em
`br_numero_nfce`, separado do da NF-e, porque as séries são contadores diferentes.

## O que falta

- **Contingência**: feita, desligada de fábrica; ver [nfce-contingencia.md](nfce-contingencia.md). Desligada, a falta
  de resposta é erro, e o registro da transmissão fica como pendente.
- **Cupom impresso** (DANFE NFC-e), na emissão normal e na contingência. O QR Code está no XML do registro `Transmissao Fiscal`.
- **`POS Invoice`** (modo opcional do caixa), entrega em domicílio, venda a prazo ou com total arredondado, ente
  público e cliente com endereço em outro estado: nesses casos, emita NF-e.
- **Prazo de cancelamento**: 30 minutos (cláusula décima quinta), podendo a UF reduzir. O app não confere; a SEFAZ
  recusa.
