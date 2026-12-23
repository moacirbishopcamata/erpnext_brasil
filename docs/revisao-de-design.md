# Revisão de design: 2026-12-22

O código inteiro lido pelos princípios que o projeto adota: costura entre camadas, Design by Contract, estado que decide
a tela, um caminho por objeto e os Elegant Objects como pergunta, não como regra.

## Medido

| O quê | Resultado |
|---|---|
| Classes | 425, das quais 240 `dataclass` imutáveis e uma mutável (`DocumentoFiscal`, agregado com ciclo de vida) |
| Regra pura que importa `frappe` | Nenhuma (`tests/test_arquitetura.py`) |
| Módulos com docstring | Todos |
| `except` largo | Os seis lidos registram ou relançam |

## Corrigido na versão 0.232.0

Quase tudo tinha a mesma causa: o registro do desfecho da SEFAZ existia em três cópias, uma por documento, e cada
correção entrou em uma só. Agora há um caminho, `integracao/registro_de_transmissao.py`.

| Defeito | Consequência | Correção |
|---|---|---|
| CT-e sem resposta da SEFAZ desfazia tudo | O CT-e podia estar autorizado, e o sistema perdia o número e a chave | Registro `Pendente`, com a chave a consultar |
| MDF-e sem resposta guardava só o número | Ninguém sabia qual chave consultar | O mesmo registro |
| CT-e e MDF-e enviavam por fora de `ContextoSefaz.postar` | Queda da SEFAZ e defeito daqui eram o mesmo erro | Um ponto de envio |
| NF-e, CT-e e MDF-e não travavam o documento | Dois cliques podiam emitir dois documentos | `for_update` na leitura, provado com duas conexões |
| Cancelamento ou correção **recusados** da NF-e se perdiam | O `throw` desfazia o registro da recusa | `commit` antes do erro, como já era no CT-e |
| Evento sem resposta não deixava rastro | Repetir seria recusado como duplicado, sem explicação | Registro `Pendente` |
| Documento pendente aparecia como "Não emitido" | A tela convidava a emitir por cima | Estado `Pendente` na tela, com a chave |
| CT-e e MDF-e não gravavam `recebido_em` | Faltava a hora do recebimento | Gravado |
| Pós-condições escritas com `assert` | O Python as remove com `-O`: a conferência sumiria sem aviso | `fiscal/contrato.py` e um teste que recusa `assert` em produção |

## Design by Contract

| Parte | Como o projeto cumpre |
|---|---|
| Pré-condição | Exceção do domínio que diz o campo (`CteInvalido`, `NumeracaoInvalida`), lançada na regra pura; a integração só traduz |
| Pós-condição | `garantir`: o débito em Clientes fecha com a nota, o INSS não passa do teto, o QR Code sai antes da assinatura |
| Invariante | 92 das 241 `dataclass` se validam; os controllers de registro fiscal, numeração, SPED, ECF e lote do eSocial, no `validate` |

Limites: a identificação de NF-e, CT-e e MDF-e é conferida ao montar o documento, não ao ser criada. E
`frappe.db.set_value` grava sem passar pelo `validate`: por isso só é usado com a linha travada ou recém-lida.

## Documentação do código

- 53 docstrings novas, só onde o nome não basta: o que a função altera, o que levanta e o que acontece na falha.
- Oito citações de arquivo que não existe foram corrigidas, e sete módulos diziam "não exercitado em bench" tendo teste.
- `tests/test_documentacao_do_codigo.py` reprova módulo sem docstring, método exposto sem contrato e citação quebrada.
- Função de nome claro continua sem comentário, de propósito.

## Deixado como está, de propósito

- **Nomes em "-er"** (Assinador, Redator, Condutor): são termos do leiaute ou do domínio.
- **Serviços e fábricas estáticas**: a arquitetura em camadas pede; trocar traria risco sem ganho.
- **`lote.situacao = …` no lote do eSocial**: cada transição está num lugar só, travada e testada.
- **Assinadores da SEFAZ e do eSocial parecidos**: um é SHA-1 e o outro SHA-256, e cada norma muda por conta própria.
- **Funções longas**: são declaração de campos, não lógica.

## O que falta

- Consultar pela tela a chave de um documento pendente. Hoje a consulta é no portal da SEFAZ (`docs/gaps.md`).
- Provar tudo isto contra a SEFAZ: os testes de bench usam um duplo no lugar do transporte.
