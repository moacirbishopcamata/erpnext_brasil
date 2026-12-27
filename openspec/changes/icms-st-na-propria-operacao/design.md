## Context

O app já resolve imposto por estado no DIFAL: cadastro com fundamento legal, escolha pela regra pura e cópia dos números na linha
da venda. O ICMS-ST segue o mesmo desenho.

## Decisions

- **Sem números prontos.** A margem é da lei de cada estado, muda durante o ano e pode depender de contrato da empresa: o
  Protocolo ICMS 97/2010 tem duas para o mesmo produto. Quem emite a cadastra, com o fundamento.
- **A chave é o CEST.** É ele que identifica o produto sujeito ao regime (Convênio ICMS 142/2018, cláusula sétima). O NCM
  é opcional, para o CEST que reúne produtos com margens diferentes.
- **O fim da vigência vence.** Se a margem mais específica terminou, o produto saiu do regime: a mais geral não a substitui.
- **O ajuste interestadual é resposta de quem cadastra**, sem padrão. A fórmula vem de protocolo entre estados, e nem todo
  produto tem protocolo.
- **A alíquota interna vem do cadastro que já existe** (`Aliquota Interna ICMS`), na parte 2. Um segundo cadastro para o mesmo
  número acabaria divergindo.

## Risks / Trade-offs

- **O cadastro da parte 1 ainda não muda nenhuma nota.** A descrição dele diz isso até a parte 2.
- **FCP na "ALQ intra".** O protocolo não diz se ele entra, e os estados divergem. A decidir na parte 2, com fonte.
- **Parte 2 muda o total cobrado.** Só para produto com margem cadastrada, e com aviso no rascunho.
