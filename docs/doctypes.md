# DocTypes próprios: onde o resultado passa a existir

Pedido do usuário: "faltam também os DocType Frappe". Estava certo — e a razão de
faltarem até aqui vale registrar, porque não era esquecimento.

## Por que o app viveu 160 commits sem nenhum DocType

Até agora, todo dado brasileiro cabia como **atributo de um documento que já existe**:
`br_chave_acesso` numa Sales Invoice, `br_efd_perfil` numa Company, `ncm` num Item. Campo
customizado é a ferramenta certa para isso, e criar DocType para o que é atributo
inventaria estrutura sem uso — o mesmo critério que manteve `0005`/`0100` fora do Bloco 0
da EFD.

O que mudou: com a transmissão implementada (NF-e, CT-e, MDF-e, eSocial), passou a existir
dado que **não é atributo de nada** — tem vida própria.

## O que campo não guarda: histórico

Um documento fiscal tem **várias** interações com a SEFAZ ao longo do tempo:

1. autorização (protocolo A, data A, XML de ida e volta);
2. semanas depois, uma carta de correção (protocolo B, data B, outro par de XML);
3. talvez um cancelamento (protocolo C, data C).

`br_protocolo_autorizacao` guarda **um** protocolo. A segunda interação sobrescreveria a
primeira, e o histórico — que é justamente o que o Fisco pode pedir — desapareceria.

## `Transmissao Nfse`

Um registro por envio de DPS da NFS-e nacional. Situações, regras e o motivo de ser separado:
[nfse-estado.md](nfse-estado.md#o-registro-de-cada-envio). Quem o cria é a emissão da NFS-e pela fatura.

## `Evento Nfse`

Um registro por pedido de cancelamento da NFS-e, ligado à `Transmissao Nfse` da nota. É separado porque o pedido recusado e o
seguinte precisam ficar os dois: [nfse-estado.md](nfse-estado.md#o-cancelamento).

## `Transmissao Fiscal`

Primeiro DocType do app. Cada linha é **uma conversa com a SEFAZ**: o que se mandou, o
que voltou, quando, em que ambiente.

| Campo | Papel |
|---|---|
| `documento_tipo` + `documento` | Link dinâmico: serve a Sales Invoice, Delivery Note, Purchase Invoice, o que for |
| `chave_acesso` | 44 dígitos, validada de verdade |
| `tipo` | Autorização, Cancelamento, Carta de Correção, Inutilização, Consulta, Encerramento |
| `ambiente` | Homologação ou Produção — em homologação o documento não tem valor fiscal |
| `situacao`, `codigo_status`, `mensagem` | O que a SEFAZ respondeu |
| `protocolo`, `recebido_em` | A prova da autorização |
| `xml_enviado`, `xml_retorno` | O que foi assinado e o que voltou, sem interpretação |

### As invariantes, e por que cada uma existe

Estão em `fiscal/documento/transmissao_registro.py` — **puras**, testadas sem bench. Cada
uma impede um registro que mentiria sobre o que aconteceu:

- **Autorizado exige protocolo.** É a prova da autorização; sem ele, o registro afirma
  algo que não comprova. Mesma regra que `fiscal/documento/estado.Protocolo` já impunha.
- **Rejeitado e denegado exigem a mensagem.** Um registro que diz "rejeitado" sem dizer
  por quê não ajuda ninguém a corrigir — e o `xMotivo` sempre vem na resposta.
- **Inutilização não tem chave de acesso.** Inutilizar é declarar que uma faixa de
  numeração **não foi usada**: não existe documento, logo não existe chave. Exigir uma ali
  levaria alguém a inventar um valor.
- **Chave, quando houver, é chave de verdade** — layout e dígito verificador, reusando
  `chave_acesso.validar_chave`.

## A decisão de arquitetura: por que um módulo novo

O Frappe exige que todo DocType pertença a um módulo declarado em `modules.txt`, e o
controller de um DocType importa `frappe` **por definição do framework**.

O app já tinha o módulo `Fiscal`, mapeado para a pasta `fiscal/` — que é a **camada pura**,
onde `tests/test_arquitetura.py` verifica que ninguém importa `frappe`. Colocar o DocType
ali quebraria a regra que o projeto verifica por teste.

Mas o framework exige *um* módulo — não exige que seja aquele. Daí o módulo **`Registros
Fiscais`** (pasta `registros_fiscais/`), que existe para guardar o que precisa de banco,
deixando `fiscal/` intacta.

É o caso exato de "ser rígido com o padrão, cedendo só onde o framework impede": não dá
para ter DocType sem controller que importe `frappe`; dá para escolher onde ele mora.

O controller tem **uma linha de lógica** — chama a regra pura e traduz a exceção em
`frappe.throw`.

## A costura que o teste protege

`test_transmissao_registro.py::TestSchemaBateComARegra` confere que os `Select` do JSON
oferecem exatamente as opções que a regra aceita. Sem isso, o usuário escolheria na tela
uma situação que o código recusa — e pareceria bug do sistema, não configuração
inconsistente. Verifica também que o DocType **não** migrou para o módulo `Fiscal`.

## `Lote eSocial` (+ `Evento do Lote eSocial`)

Segundo DocType, e aqui a falta de persistência não era só perda de histórico — era
**perda funcional**.

O eSocial responde `cdResposta=203` ("lote já recebido, em fila") quando ainda não
terminou de processar; a resposta definitiva só se obtém consultando depois, com o
`protocoloEnvio`. `transmissao_esocial.enviar_lote` faz esse polling dentro da mesma
chamada — mas se esgotar as tentativas, ele levanta `TransporteIndisponivel` e **o
protocolo se perde**. Com ele, some a única forma de descobrir o que aconteceu com
aquela folha de pagamento. O lote vira um envio que ninguém sabe se foi aceito.

### A invariante que define o registro

`situacao = "Em processamento"` **exige** o protocolo. Sem ele, o lote fica
inconsultável para sempre — o pior estado possível deste registro, e exatamente o que
ele existe para impedir. `test_em_processamento_sem_protocolo_e_erro` trava isso.

O formato do protocolo (`A.B.` + 19 dígitos) é validado reaproveitando
`esocial_consulta.protocolo_e_valido`, que já o conhecia: protocolo mal gravado é lote
inconsultável, que é o mesmo problema por outro caminho.

### O ambiente aqui não é o da SEFAZ

`Produção restrita`, não `Homologação` — domínio próprio do eSocial, como já registrado
em `docs/efd-configuracoes.md`. O `Select` do DocType **não oferece** "Homologação", e há
teste garantindo: oferecer levaria alguém a gravar um valor que a regra recusa.

### `situacao_para_codigo`: a tradução mora num lugar só

Quem chama a transmissão não deveria precisar saber que `203` significa "Em
processamento". A função traduz o `cdResposta` na situação, e mantém a disciplina de
`esocial_retorno.StatusRetorno`: código **desconhecido** vira "Rejeitado", nunca sucesso
— "não é sucesso nem pendência confirmada" é, na prática, algo que precisa de atenção
humana.

### Tabela filha: um resultado por evento

`Evento do Lote eSocial` guarda o `Id` de 36 caracteres (que casa o resultado com o
evento enviado), se foi duplicado, e o `retornoEvento` **sem interpretação** — o schema
por dentro dele não foi localizado em fonte, e isso já estava registrado em
`esocial_retorno.RetornoEvento`. O teste confere que o campo comporta os 36 caracteres.

## `Arquivo SPED`

Terceiro DocType, e o que fecha o ciclo do bloco contábil. Os módulos de EFD, ECD e ECF
montam o arquivo e o devolvem — e **nada registrava que ele existiu**. Não havia como
responder o que uma fiscalização pergunta: qual período foi entregue, quando, e se o
arquivo que está no disco hoje é o mesmo que foi transmitido.

### O hash é o que dá sentido ao registro

Guardar "gerei a EFD de janeiro" sem guardar **o que** foi gerado registra pouco. O
SHA-256 do conteúdo responde à pergunta que importa: *o arquivo que tenho aqui é o que
foi entregue?* Regerar a mesma escrituração com dado corrigido produz hash diferente — e
é essa diferença que distingue reentrega legítima de confusão de versões.

Dois cuidados, ambos com teste:

- **O hash é `read_only`.** Hash digitado à mão não prova nada sobre o conteúdo.
- **É calculado sobre Latin-1, não UTF-8.** O SPED é entregue em ANSI; o hash de uma
  representação intermediária não corresponderia aos bytes que saem.

### A invariante que os módulos de montagem não tinham

`ecf_bloco_0.IdentificacaoEcf` já modelava `retificadora` e `numero_recibo_anterior` —
mas **sem exigir coerência entre os dois**, e deliberadamente (aquele módulo não cataloga
significado de código).

No registro do arquivo a coerência é o ponto: declarar-se **substituto sem informar o
recibo do original** é dizer que se corrige algo, sem dizer o quê — o Fisco não tem como
ligar a retificação ao arquivo substituído. O inverso é igualmente contraditório:
informar recibo anterior num arquivo **original** afirma que ele substitui outra entrega.

A tela também exige (`mandatory_depends_on`), e há teste conferindo que a tela e a regra
dizem a mesma coisa: a regra recusa depois, a tela avisa antes.

### Só os tipos que o projeto gera de verdade

`EFD-ICMS/IPI`, `EFD-Contribuições`, `ECD`, `ECF`. Listar EFD-Reinf ou eSocial ali criaria
a expectativa de que o app os gera como arquivo — e eles são transmitidos por evento, não
entregues como arquivo.

## `Contabilista`

Quem responde pela escrituração fiscal, registro `0100` da EFD (0.247.0). É DocType, e não campos da empresa, porque
seriam mais doze colunas na `Company`, que já esbarrou no limite de largura do MariaDB. Há um por empresa: o guia pede o CRC
da UF do estabelecimento, e o campo `company` é o que impede o CPF de aparecer para quem só vê outra empresa. A validação é
a do próprio registro do arquivo: CPF e CNPJ com dígito conferido, CEP com 8 dígitos e município com 7. Só Accounts Manager
e System Manager alteram.

## `Balsa do Comboio`

Tabela filha da fatura de transporte e do `Shipment` (0.259.0), com o nome e o código de cada balsa. É DocType porque o MDF-e
aceita até 30, e campo numerado não comporta isso. Sem regra própria: os limites e a exigência do código são da montagem.

## `Manuseio de Carga Aerea` e `Artigo Perigoso`

Tabelas filhas da fatura de transporte aéreo (0.261.0). O leiaute aceita várias instruções de manuseio e vários artigos
perigosos, sem limite. As opções repetem as de `fiscal/cte_aereo.py`, e `tests/test_campos_dos_modais.py` cobra que sejam iguais.

## `Resposta do Bloco 1`

Tabela filha da `Company` (0.270.0), com as treze respostas do registro `1010` da EFD-ICMS/IPI, em uma linha só. É DocType porque
a linha da `Company` está perto do limite do MariaDB. As perguntas são as de `contabil/efd_bloco_1.py`, e
`tests/test_efd_bloco_1.py` cobra que sejam iguais.

## `Ferrovia Envolvida` e `Vagao do Trem`

Tabelas filhas do transporte ferroviário (0.262.0): a primeira na fatura, para o tráfego mútuo; a segunda no `Shipment`, com um
vagão carregado por linha e os pesos em toneladas. Sem regra própria: os limites são de `fiscal/cte_ferroviario.py` e
`fiscal/mdfe_ferroviario.py`.

## Próximos DocTypes, quando houver consumidor

Mesma disciplina: só quando o dado tiver vida própria e alguém for lê-lo.

Os três que a auditoria identificou estão feitos. O próximo virá quando aparecer dado
com vida própria que ainda não tenha onde morar.
