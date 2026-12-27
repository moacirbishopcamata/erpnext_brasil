# NFC-e da venda do caixa

Emissão on-line da NFC-e (modelo 65) a partir do `Sales Invoice` que o caixa do ERPNext 16 gera de fábrica
(`is_pos = 1`), ou do `POS Invoice`, se `POS Settings > Invoice Type` estiver nesse modo. Botão
**Brasil → Emitir NFC-e** na venda enviada. Nada foi transmitido a uma SEFAZ de verdade: os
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

### O modo `POS Invoice`

Cada venda tem a sua NFC-e, que pode sair antes ou depois do fechamento do caixa. O fechamento gera um `Sales Invoice`
consolidado, que repete as vendas do dia: ele não emite nota e fica fora da EFD, senão o imposto dobraria.

Venda a ente público não sai desse modo, porque o `POS Invoice` não tem empenho nem retenção: use `Sales Invoice`.

A EFD exige a chave de toda venda enviada. Se faltar emitir alguma, o arquivo não é gerado, e a mensagem diz qual.

## O cupom impresso

O modelo de impressão **Cupom NFC-e** (`Print Format` do `Sales Invoice`) sai por três caminhos: o botão
**Brasil > Imprimir cupom** da venda, a impressão do Frappe e o caixa. Para o caixa, escolha **Cupom NFC-e** em
`POS Profile > Print Format`; no modo `POS Invoice`, escolha **Cupom NFC-e do Caixa**.

- Tudo no papel vem do XML da nota emitida, e não do cadastro, que pode ter mudado. Só o protocolo e a data da
  autorização vêm do registro `Transmissao Fiscal`.
- O caixa pode imprimir ao concluir a venda, **antes** de a NFC-e ser emitida. Nesse caso, e também com nota recusada,
  cancelada ou denegada, sai um aviso "NÃO É DOCUMENTO FISCAL" no lugar do cupom.
- Em contingência pendente saem duas vias, a do consumidor e a do estabelecimento. A segunda fica à disposição do Fisco
  até a autorização. A UF pode dispensá-la. Trocá-la pela guarda do XML exige lavrar **antes** um termo no livro modelo 6 ou
  a declaração que a UF definir; só então deixe de imprimir a segunda página.
- Cabe em bobina de 58 mm e de 80 mm. O QR Code tem 40 mm, com margem de 10% e correção de erro M.
- Autorização anterior à versão 0.230.0 sai sem a data: ela não era gravada.

Leiaute: [Manual de Padrões Técnicos do DANFE NFC-e e QR Code, ENCAT, versão 4.2](https://migrate.info/desenvolvedores/web/BR/InvoiCy/Brasil/Documentos/Manual_DANFE_NFCe_Versao4.2.pdf)
(março/2017, cópia de terceiro), seções 2 a 4. Conferido em 2026-12-27 com a [versão 6.0](https://betosouzace.github.io/nfe-documentacao/20250324-Manual_de_Especifica%C3%A7%C3%B5es_T%C3%A9cnicas_do_DANFE_NFC-e_QR_Code.html) (março/2025, espelho):
textos, vias, papel e QR Code são os mesmos. O que mudou foi o emitente pessoa física e o QR Code versão 3, que o app não atende.

## O que falta

- **Contingência**: feita, desligada de fábrica; ver [nfce-contingencia.md](nfce-contingencia.md). Desligada, a falta
  de resposta é erro, e o registro da transmissão fica como pendente.
- **Conferir o QR Code** no portal de homologação da SEFAZ, com certificado e CSC: [roteiro](roteiro-de-homologacao.md).
- **Tributos da Lei 12.741/2012**: o cupom imprime `vTotTrib` se a nota o tiver, mas a emissão ainda não o calcula.
- Entrega em domicílio, venda a prazo ou com total arredondado, ente
  público e cliente com endereço em outro estado: nesses casos, emita NF-e.
- **Prazo de cancelamento**: 30 minutos (cláusula décima quinta), podendo a UF reduzir. O app não confere; a SEFAZ
  recusa.
