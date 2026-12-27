# Contingência off-line da NFC-e

## Como funciona no app (2026-12-22)

Desligada de fábrica. Liga-se na empresa, em **Emitir NFC-e em contingência se a SEFAZ não responder**. Só vale para
emitente com CNPJ (com CPF, erro 1205). Nada foi transmitido a uma SEFAZ de verdade: os testes usam site real e
transporte falso, e o XML foi conferido no XSD oficial (`scripts/conferir_contingencia_no_xsd.py`).

1. A emissão normal fica sem resposta (tempo esgotado, conexão recusada, erro 5xx, ou 108/109). Recusa, bloqueio por
   consumo indevido e falha de certificado **não** abrem contingência.
2. A nota sai de novo com **número novo** e `tpEmis = 9`, e fica guardada, assinada, em `Pendencia Nfce`. Se essa
   gravação falhar, a nota não sai; a venda continua gravada.
3. A cada dez minutos o agendador transmite as pendentes. Depois da primeira tentativa, ele **consulta antes** de
   transmitir. O botão **Transmitir agora** faz o mesmo na hora.
4. Autorizada, encerra. Rejeitada ou denegada, sai da fila e avisa os responsáveis: o cupom já foi entregue.
5. Passadas 24 horas, avisa uma vez, e continua tentando.

A rodada do agendador para de começar notas depois de 180 segundos, e o resto fica para a seguinte. Se ainda assim o
limite da tarefa estourar, a interrupção fica no `Error Log`.

### O disjuntor: não esperar por quem não responde

Cada emissão sem resposta pode custar 30 segundos, com o consumidor no caixa. Depois de **duas falhas seguidas**, a venda
vai direto para a contingência. A cada **dois minutos**, uma venda procura a SEFAZ; se houver resposta, mesmo que de
recusa, tudo volta ao normal. Falha de mais de dez minutos é esquecida. Os três números são escolha deste app
(`fiscal/disjuntor.py`).

- Vale por empresa e ambiente, e só com a contingência ligada.
- Não há primeira nota: nenhum número é gasto, e a pendência diz **Não houve**, com o motivo na mensagem.
- A venda que já tem número vai à SEFAZ mesmo assim; senão, o número anterior ficaria sem desfecho.
- NF-e, CT-e e MDF-e não usam o disjuntor: não têm contingência no app.
- Abrir e fechar não ficam registrados à parte. O rastro é a mensagem de cada pendência.

### A primeira nota

A nota normal que ficou sem resposta pode ter sido autorizada. Encerrada a contingência, o app consulta a chave dela:

| A SEFAZ diz | O que fazer, pelo botão da pendência |
|---|---|
| autorizada (100, 150) | cancelar por substituição, evento **110112** |
| não consta (217) | inutilizar o número |
| já cancelada ou denegada | nada |
| outra coisa | conferir na SEFAZ |

O cancelamento por substituição vale por até 168 horas (NT 2018.004), a UF pode reduzir, e **São Paulo não o
habilitou**: lá, trate com o contador. O cancelamento comum da NFC-e é de 30 minutos.

### A nota rejeitada depois da contingência

Corrija o cadastro que a SEFAZ recusou e use **Gerar a nota de novo** na pendência. A nota é montada outra vez com o
mesmo número, a mesma chave e a mesma data, e volta para a fila.

O Ajuste SINIEF 19/16 (cláusula décima primeira, § 1º, III, "a") veda mudar as variáveis do imposto, o remetente, o
destinatário e a data. O app compara as duas notas e recusa a nova se algo disso mudou, dizendo o quê. NCM, descrição e
inscrição estadual podem mudar; quantidade, valor e tributação da linha vêm da venda enviada e não mudam. Se o erro
estiver neles, leve o caso ao contador. A nota **denegada** não se corrige.

### O cupom

Sai em duas vias enquanto a nota está pendente, com "EMITIDA EM CONTINGÊNCIA / Pendente de autorização" em dois lugares
de cada uma. Autorizada a nota, a reimpressão traz o protocolo e deixa de se dizer pendente. Ver
[nfce-pos.md](nfce-pos.md#o-cupom-impresso).

### O que falta

- Homologação, que exige certificado e CSC.

## Registro das fontes

Registro da fonte primária para a frente `emitir-nfce-do-pos` (tarefa 1.1). Nada aqui foi
escrito de memória: cada afirmação abaixo tem a origem nomeada no fim do arquivo.

## Por que a NFC-e tem contingência e a NF-e não tem essa

A venda no balcão não pode parar porque a SEFAZ não respondeu — o cliente está na frente do
caixa e a mercadoria sai. Por isso a NFC-e admite **emissão off-line**: o cupom é impresso na
hora, sem autorização, e o XML é transmitido depois.

É o inverso da NF-e modelo 55, cuja contingência é sempre *outro autorizador* (SVC-AN/SVC-RS)
e não "emitir sem autorização". **NFC-e nunca usa SVC** — já registrado em
`docs/nfce-qrcode.md`.

## Os parâmetros confirmados

| O quê | Valor | Origem |
|---|---|---|
| Tipo de emissão | `tpEmis = 9` | SEFAZ-PE e XSD oficial `PL_010i` |
| Prazo de transmissão posterior | **24 horas** da data/hora da emissão | SEFAZ-PE |
| Chave de acesso | a **mesma** da emissão, inclusive o código numérico original | SEFAZ-PE |
| Série | **não** há série distinta para contingência | SEFAZ-PE |
| Impresso no DANFE NFC-e | **"EMITIDA EM CONTINGÊNCIA"** e, na linha de baixo, **"Pendente de autorização"** | Manual do DANFE NFC-e 4.2, seção 3.1.8 |

⚠️ **Estes cinco vieram de fonte estadual oficial (SEFAZ-PE), não do MOC federal.** Desde então o XSD confirmou
`tpEmis`, o Ajuste confirmou prazo e série, e o manual do ENCAT (versão 4.2) deu a expressão do cupom; a SEFAZ-PE a
cita como "NFC-e EMITIDA EM CONTINGÊNCIA". O portal
`nfe.fazenda.gov.br` responde com redirecionamento em loop às ferramentas — o mesmo bloqueio
que já impediu a leitura do Manual de Padrões Técnicos. Antes de a contingência ir para
produção, conferir os cinco contra o MOC ou contra a SEFAZ-RO, que é a jurisdição do usuário.

### Conferido no Ajuste SINIEF 19/16 (CONFAZ, 2026-12-22)

- **Prazo:** até o **primeiro dia útil subsequente** à emissão (cláusula décima primeira, § 1º, II). As 24 horas acima
  são mais curtas, então continuam seguras.
- **Série:** não há série própria; as redações que a criavam ficaram sem efeitos.
- **É vedado reusar, em contingência, o número de NFC-e transmitida como "Normal"** (§ 2º, I). Se a transmissão normal
  ficou sem resposta, a contingência precisa de **número novo**, e a primeira nota, se tiver sido autorizada, é
  cancelada depois (cláusula décima segunda). A chave que se mantém é a da nota **já emitida em contingência**.
- **EPEC** deixa de existir em 05/04/2027 (Ajuste 43/26).

A **chave igual** é o detalhe que decide o desenho: a retransmissão não é uma emissão nova.
Se o processamento da fila gerar uma chave nova, vira documento diferente do cupom que o
consumidor já levou.

## O QR Code em contingência é o ponto travado

Este é o único cenário em que o leiaute "versão 3" da NT 2025.001 muda alguma coisa de fato:

```
v3 on-line:      ?p=<chave_acesso>|<versao_qrcode>|<tpAmb>
v3 contingência: ?p=<chave_acesso>|<versao_qrcode>|<tpAmb>|<dia_data_emissao>|<vNF>|<tp_idDest>|<idDest>|<assinatura>
```

Na emissão on-line a v3 encolhe para três parâmetros e não tem assinatura. **A assinatura
existe unicamente para a NFC-e emitida em contingência** — é ela que substitui o CSC como
controle de autenticidade.

### A v3 não é obrigatória — e supor que fosse custa caro

Corrigido em 2026-09-09 lendo a NT inteira. As regras de validação do grupo ZX:

| Rejeição | Quando |
|---|---|
| **407** | QR Code **v3** e a **UF não aceita** essa versão |
| **444** | QR Code **v2** e emitente **Pessoa Física** (Produtor Rural, CPF) |
| 445 / 474 | `assinatura` informada quando não devia, e o inverso |
| 583 | valor da assinatura difere do calculado pela SEFAZ |

A NT diz textualmente que o parâmetro é *"por UF, enquanto todas as UF não migrarem"*, e que
a eliminação do CSC é *"futuramente (sem data definida)"*. Portanto: para emitente Pessoa
Jurídica em RO, a **v2 implementada continua correta**, e migrar antes de a SEFAZ-RO aceitar
a v3 troca um QR Code que funciona por uma nota rejeitada.

### A assinatura da v3, lida no manual 6.0 em 2026-12-27

| O quê | Como |
|---|---|
| Quem assina | o mesmo certificado que assina a NFC-e |
| O que é assinado | os parâmetros 1 a 7, com os separadores, sem a URL |
| Algoritmo | RSA com SHA-1, em Base64, acrescentado depois de um `\|` |
| Sem destinatário | os campos 6 e 7 ficam vazios, e o separador permanece |
| Destinatário estrangeiro | tipo `3`, com o número vazio |

Fonte: manual 6.0, seção 4.4, tabelas 6 e 7, lido num espelho (o portal nacional não abre às ferramentas). A biblioteca
`nfephp-org/sped-nfe` (`QRCode.php`, `get300`) faz o mesmo. Confiança média: falta a cópia oficial.

**Não implementada, por escolha.** Para empresa com CNPJ a v3 é opcional, e não se sabe se Rondônia a aceita. Ela só passa
a ser necessária para emitente pessoa física ou se o estado a exigir.

## O que isto impõe ao desenho

1. A fila de pendências guarda a **chave original**; retransmitir não regera chave.
2. O prazo de 24 horas é o limiar do alerta previsto na spec `fiscal/contingencia-offline`
   ("prazo de transmissão previsto no Manual") — sujeito à conferência acima.
3. Enquanto a v3 não for implementada, a contingência **só serve a emitente Pessoa
   Jurídica**, e apenas em UF que ainda aceite v2. Isso não bloqueia a frente do POS: é o
   caso do usuário. Mas precisa ser recusa explícita, não silêncio, se o emitente for CPF.

## Fontes

Consultado em 2026-12-27: **[Manual do DANFE NFC-e e QR Code, versão 6.0](https://betosouzace.github.io/nfe-documentacao/20250324-Manual_de_Especifica%C3%A7%C3%B5es_T%C3%A9cnicas_do_DANFE_NFC-e_QR_Code.html)** (março/2025, espelho).

Consultadas em 2026-12-22, além das de baixo:

- **XSD oficial** `PL_010i` (`tpEmis = 9`) e `e110112_v1.00.xsd` (cancelamento por substituição).
- **Ajuste SINIEF 19/16**, no portal do CONFAZ.
- **NT 2018.004**, por bases de emissores: [Oobj](https://oobj.com.br/legislacao/cancelamento-por-substituicao/),
  [TecnoSpeed](https://blog.tecnospeed.com.br/nota-tecnica-2018-004-nfce), [Inventti](https://inventti.com.br/?p=21127).
- **Nota rejeitada e numeração**: [NFE.io](https://nfe.io/docs/documentacao/nota-fiscal-consumidor/integracao-api/contingencia-offline-nfce/).


- **NT 2025.001 — "Simplificação Operacional: Leiaute QR-Code, Resposta Assíncrona Lote 1
  NF-e", versão 1.03 (setembro/2025)**, lida por inteiro em 2026-09-09: leiaute v3 on-line e
  contingência, regras do grupo ZX, rejeições 407/444/445/474/583, dispensa de `CDATA` na tag
  `qrCode`, e a remissão ao Manual de Padrões Técnicos. Obtida por espelho, porque o portal
  oficial não responde às ferramentas.
- **SEFAZ-PE, página de contingência da NFC-e**, consultada em 2026-09-09: `tpEmis = 9`,
  prazo de 24 horas, manutenção da chave e do código numérico, ausência de série distinta,
  expressão obrigatória no DANFE.
- **Portal Nacional da NF-e (`nfe.fazenda.gov.br`)**: inacessível às ferramentas em
  2026-09-09 — redirecionamento em loop em todas as URLs `exibirArquivo.aspx` tentadas.
  Registrado como bloqueio, não como ausência de busca.
