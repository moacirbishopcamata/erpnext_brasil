# Pix "Copia e Cola" na fatura em aberto

Na `Sales Invoice` enviada, em reais e com saldo, o menu **Brasil → Gerar Pix** mostra o código pronto para copiar.

## Na tela

- **Valor:** é sempre o saldo em aberto, lido do banco. Fatura paga em parte cobra só o que falta.
- **Cidade:** vem do endereço da empresa, marcada como sugestão, e pode ser corrigida. Sem cidade, nenhum código sai.
- **Chave:** é a do cadastro da empresa (`br_chave_pix`). Vazia ou mal escrita, a mensagem diz qual campo corrigir.
- **Identificador:** o nome da fatura, só com letras e números, até 25 caracteres. Nome maior perde o começo.
- **Recusados:** rascunho, cancelada, quitada, devolução e fatura (ou conta do cliente) em outra moeda.

**Gerar o código não registra pagamento.** Nada é gravado, e a tela avisa que o recebimento precisa ser conferido no banco
e lançado. Um código antigo continua pagável: se a fatura for paga em parte depois, ele ainda cobra o valor da época. É
assim em todo Pix estático.

## O código, conferido com o manual do Banco Central

O **Manual de Padrões para Iniciação do Pix, versão 2.11.0**, traz um exemplo completo na seção 2.6.3. O teste-âncora
(`TestExemploOficial`) o reproduz caractere a caractere, com o CRC. Confiança alta.

Antes de 2026-12-27 o projeto não tinha lido o manual. A leitura corrigiu três pontos:

| Ponto | Antes | Agora | Fonte |
|---|---|---|---|
| Campo `01` | saía com `11` | não sai: é opcional, e o exemplo oficial não o traz | 2.6.3 |
| Chave com pontuação | ia como digitada; o banco não a acharia | CPF e CNPJ só com letras e números, telefone com `+55`, e-mail e aleatória em minúsculas | 2.5.1 e API do DICT 2.13.0 |
| Identificador | cortado em 25, com qualquer caractere | só letras sem acento e números; fora disso, recusado | 2.6.2 |

Telefone sem `+55` é recusado, e não completado: onze dígitos também são um CPF. Os limites de nome (25) e cidade (15) não
estão nesse manual e seguem com fonte secundária.

## Fora de escopo, deliberadamente

- **Pix dinâmico com endpoint de cobrança** (subcampo `25` do `26`, que aponta
  para uma API de PSP) — exige backend de banco/PSP, não é cálculo puro.
- **Imagem do QR Code** — só a string do payload; desenhar o QR exigiria uma
  biblioteca nova, contra a disciplina deste projeto de não introduzir
  dependência sem necessidade real.
- **Validação de chave Pix contra o DICT** (Diretório de Identificadores de
  Contas Transacionais) — exigiria consulta ao Banco Central em tempo real.
- **Confirmação do recebimento** — depende do banco ou do PSP.

## Sanitização: só ASCII, sem acento

O padrão EMV MPM exige texto sem acentuação nos campos de nome/cidade —
`_sanitizar` remove diacríticos via normalização Unicode antes de truncar.

## Mudança para quem chamava por API

`integracao.pix.gerar_payload_pix`, que recebia empresa e **valor livre**, deixou de existir na 0.267.0. No lugar:
`dados_do_pix(fatura)` e `gerar_pix(fatura, cidade)`. Os dois exigem leitura da fatura e da empresa.

## PDV: peça pronta, fio ainda não puxado

O usuário pediu para conectar isto ao PDV (Point of Sale) do ERPNext. Investigado
`selling/page/point_of_sale/pos_payment.js`: é jQuery clássico (não Vue), sem um
ponto de extensão genérico para injetar conteúdo por modo de pagamento (ex.
mostrar um QR Code quando "Pix" é selecionado) — os botões de modo de pagamento
são renderizados a partir das linhas de `Sales Invoice Payment`, sem slot
documentado para plugin externo. `Mode of Payment` em si não precisa de código
nenhum para existir ("Pix" é só um registro, tipo `Bank` ou `Phone`) — o que falta
é o lado visual: mostrar o QR Code na tela do PDV quando esse modo é escolhido, o
que exigiria ou um patch client-side no próprio `pos_payment.js` (tocar arquivo do
`erpnext` core, fora da disciplina deste projeto de nunca editar o app original)
ou investigar mais a fundo se existe um hook client-side documentado que este
projeto ainda não achou. **Não implementado — gap registrado, não escondido.**

## Arquivos

- `contabil/pix.py` — a regra do código, sem Frappe.
- `integracao/pix.py` — lê a fatura, a empresa e o endereço.
- `public/js/pix_fatura.js` — o botão e a janela.
- `tests/test_pix.py` e `tests_bench/test_pix_da_fatura.py`.

## Fontes

- [Manual de Padrões para Iniciação do Pix](https://www.bcb.gov.br/content/estabilidadefinanceira/pix/Regulamento_Pix/II_ManualdePadroesparaIniciacaodoPix.pdf),
  Banco Central, versão 2.11.0, lido em 2026-12-27.
- [API do DICT](https://www.bcb.gov.br/content/estabilidadefinanceira/pix/API-DICT.html), Banco Central, versão 2.13.0,
  consultada em 2026-12-27.
- Vetor de teste do CRC-16/CCITT-FALSE (`123456789` → `29B1`).
- `erpnext/selling/page/point_of_sale/pos_payment.js`, para a parte do PDV. Consultado em 2026-08-31.
