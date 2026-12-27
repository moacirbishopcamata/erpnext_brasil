# Configurações da EFD-ICMS/IPI no ERPNext

Lembrete direto do usuário — "não esqueça das configurações de todos esses arquivos
eletrônicos". Os módulos do EFD (`contabil/efd_bloco_0.py`, `efd_bloco_c.py`,
`efd_bloco_9.py`, `efd_icms_ipi.py`, `efd_icms_st.py`, `efd_icms_difal.py`) são funções
puras: corretas para testar sem bench, mas exigiriam de quem chama datilografar CNPJ,
inscrição estadual, código IBGE, NCM de novo — dado que já está cadastrado. Este
documento registra os campos criados para fechar essa lacuna e a camada que os lê.

Mesma disciplina já aplicada ao certificado A1 (`docs/certificado-a1-configuracao.md`)
e à ECF (`integracao/ecf_dados_empresa.py`).

## Campos novos, e por que cada um precisou existir

Nenhum destes existia no ERPNext nem neste app; sem eles o registro correspondente não
tem de onde vir.

| Campo | DocType | Registro | Por quê |
|---|---|---|---|
| `br_efd_perfil` | Company | `0000` / `IND_PERFIL` | A, B ou C. **Não é escolha da empresa**: a SEFAZ do estado define, e o perfil decide quais registros o arquivo precisa conter — por isso é cadastro, não parâmetro de chamada |
| `br_efd_atividade` | Company | `0000` / `IND_ATIV` | Industrial/equiparado ou outros. Entidade identificada por CPF só pode ser "outros" (regra do layout, já checada em `Identificacao`) |
| `br_efd_versao_leiaute` | Company | `0000` / `COD_VER` | Vale a versão vigente na data final da escrituração e muda com o tempo (**`021` a partir de 1º/01/2027**, NT 2026.001); constante no código envelheceria em silêncio |
| `suframa` | Company | `0000` / `SUFRAMA` | **Achado real**: `Customer`/`Supplier` já tinham o campo, a `Company` não — a lacuna era só do lado da própria empresa |
| `br_efd_inventario` | Company | `H005` / `DT_INV` | Anual, trimestral ou mensal: decide em quais meses o inventário é apresentado. Quem define é a norma do estado |
| `br_efd_classificacao_ipi` | Company | `0002` / `CLAS_ESTAB_IND` | Tabela 4.5.5, só para o estabelecimento industrial ou equiparado |
| DocType `Contabilista` | próprio | `0100` | Um por empresa. Obrigatório nos perfis A e B |
| `br_efd_bloco_1` (tabela `Resposta do Bloco 1`) | Company | `1010` | 13 perguntas de Sim ou Não, sem valor padrão: sem resposta o arquivo é recusado. As três da GIAF só são cobradas em Pernambuco |
| `br_efd_tipo_item` | Item | `0200` / `TIPO_ITEM` | Obrigatório e **sem equivalente nativo** — ver a seção abaixo |
| `br_efd_codigo_genero` | Item | `0200` / `COD_GEN` | Capítulo da NCM (Tabela 4.2.1), obrigatório para quem apresenta o Bloco H |
| `br_ex_ipi` | Item | `0200` / `EX_IPI` | Exceção da TIPI aplicável ao NCM do item |

## As perguntas do Bloco 1

Todo contribuinte apresenta o registro `1010`. Elas ficam na empresa, na seção "EFD-ICMS/IPI: Bloco 1": acrescente uma linha,
abra-a e responda. É uma tabela porque treze campos a mais na `Company` a deixariam no limite de largura do MariaDB. Valem para o período do
arquivo: **confira a cada mês**, porque uma exportação averbada, por exemplo, muda a resposta daquele mês.

Cada "Sim" obriga a apresentar o registro da pergunta (`1100`, `1601` e outros), que o app não gera. A tela lista quais completar
no PVA. Se o estado dispensa o registro, a resposta é "Não".

## Por que `TIPO_ITEM` não podia reaproveitar campo existente

Este app já tinha `Item.producao_propria` e `Item.finalidade_compra`. Os dois respondem
a **outra pergunta** — qual CFOP usar —, não à classificação de estoque do Fisco:

- um item de produção própria pode ser `04 - Produto Acabado` **ou** `05 - Subproduto`;
- uma compra para industrialização pode virar `01 - Matéria-Prima`, `02 - Embalagem`
  **ou** `10 - Outros insumos`.

Não há função de um para o outro. Deduzir o `TIPO_ITEM` a partir deles acertaria no caso
comum e erraria em silêncio no resto — o oposto do que este projeto faz. É campo próprio.

## A tela e o arquivo saem da mesma tabela

As opções do Select de `br_efd_tipo_item` são **derivadas** de
`efd_bloco_0.TIPOS_ITEM`, a mesma tabela que valida o registro — mesma técnica de
`ORIGENS_MERCADORIA`, que sai da tabela normativa em vez de ser redigitada.

`tests/test_custom_fields_efd.py` fecha essa costura com teste: confere que o conjunto
de códigos do Select é exatamente o que o registro aceita, e — mais forte que comparar
listas — **constrói um `Item` real com cada opção da tela**. Se alguém acrescentar um
valor num lugar só, o teste quebra antes de o usuário descobrir com o arquivo recusado.

## A camada que lê os cadastros

`integracao/efd_dados_cadastrais.py`:

- `montar_identificacao_0000(company, address, data_inicial, data_final, finalidade)`
- `montar_complemento_0005(company, address)`
- `montar_contabilista_0100(company)`
- `itens_citados(codigos)`, que devolve itens, unidades e o que falta corrigir

`integracao/efd_participantes.py`:

- `codigo_da_parte(campo, nome)`, usado pelo `C100` e pelo `0150`
- `participantes_citados(company, data_inicial, data_final, codigos)`

Decisões registradas:

- **`address` é explícito, não deduzido.** A `Company` pode ter vários `Address`
  vinculados e o ERPNext não tem um "endereço fiscal" único sem ambiguidade — quem chama
  decide, mesma disciplina de `ecf_dados_empresa.montar_dados_cadastrais_0030` e de
  `cte_extracao` não adivinhar qual fatura é a de frete.
- **CPF × CNPJ sai de `tax_id` pelo comprimento** (14 = CNPJ, 11 = CPF), sem campo
  paralelo — `tax_id` é onde este projeto sempre guarda o documento.
- **O participante do exterior sai sem CNPJ e sem CPF**, e o do Brasil sem nenhum dos dois é
  recusado: é o que manda o guia 3.2.5.
- **O Select guarda `"código - descrição"`, o registro quer só o código.**
  `_codigo_do_select` faz a extração num lugar só, em vez de cada chamador fatiar a
  string do seu jeito.
- **`data_inicial`/`data_final`/`finalidade` continuam parâmetros explícitos** — são
  decisões de cada entrega, não dado cadastral estável.

## Auditoria das demais configurações (2026-09-03)

Pergunta do usuário: "existem mais configurações a serem criadas?". Auditados todos os
documentos eletrônicos implementados contra os campos existentes. As que faltavam, todas
com consumidor real no código puro, ficam em `integracao/configuracao_fiscal.py`:

| Campo | DocType | Consumidor | Observação |
|---|---|---|---|
| `br_csc_nfce` (Password) | Company | `qrcode_nfce.montar_qrcode_online` | **Segredo** — ver abaixo |
| `br_csc_id_nfce` | Company | idem | Público (aparece na URL do QR Code), por isso `Data` |
| `br_rntrc` | Company | `cte_rodoviario`, `mdfe_rodoviario` | `ISENTO` é valor válido |
| `br_serie_nfe` / `br_serie_nfce` / `br_serie_cte` / `br_serie_mdfe` | Company | `chave_acesso.montar_chave`, transporte | Estável por estabelecimento |
| `br_esocial_classificacao_tributaria` | Company | `esocial_s1000.InfoCadastro` | Tabela 08 do eSocial |
| `br_esocial_transmissor` | Company | `esocial_lote.IdeTransmissorLote` | Vazio = o próprio empregador |
| `br_esocial_ambiente` | Company | `esocial_lote`, `transmissao_esocial` | Domínio próprio — ver abaixo |

### O CSC é segredo, e por isso é `Password`

O Código de Segurança do Contribuinte é compartilhado com a SEFAZ, participa só do hash
do QR Code e **nunca** aparece na URL impressa no cupom. Em campo `Data` ficaria legível
em tela, em export e no log de alteração; `Password` faz o Frappe criptografar — mesmo
tratamento já dado à senha do certificado A1. Foi a lacuna mais grave da auditoria: sem
ele, emitir NFC-e exigiria datilografar o segredo a cada emissão.

`tests/test_custom_fields_efd.py` trava isso com teste: `br_csc_nfce` **tem** de ser
`Password`, e `br_csc_id_nfce` **não** (esconder um dado público seria ruído).

### O ambiente do eSocial é campo separado do da SEFAZ, de propósito

`br_ambiente_sefaz` é produção/homologação; o eSocial tem domínio próprio
(produção/produção **restrita**). Não são o mesmo conceito com nomes diferentes, e um
site pode estar homologando NF-e enquanto já opera em produção no eSocial — um campo só
obrigaria os dois a andarem juntos, o que a realidade não garante. Os dois nascem
apontando para o ambiente de teste, e há teste garantindo isso.

### A série tem uma fonte só, conferida pela suíte pura

`SERIE_POR_MODELO` (modelo → campo) mora em `setup/custom_fields.py`, junto das
definições de campo, e `integracao/configuracao_fiscal.py` lê por ele. Assim a suíte
pura consegue conferir que todo campo referenciado existe de verdade — se o mapa
vivesse no lado do Frappe, um nome errado devolveria vazio para sempre sem ninguém
perceber.

## O que ainda não é configurável

- **A tabela de países do SPED** (item 3.2.1, códigos do BACEN) não vem preenchida. Desde a
  0.245.0 o cadastro de países tem o campo **Código do País (BACEN)**, digitado só para os
  países de clientes e fornecedores do exterior; sem ele, a geração é recusada. O Brasil
  sai como `01058`.
- **Códigos de ajuste por UF** (`COD_AJ_APUR`, tabela 5.1.1 de cada SEFAZ) continuam
  vindo prontos de quem chama, como já registrado em `docs/sped-fiscal.md`.
- **Dados bancários do boleto** (carteira, convênio, código do cedente): `boleto.py`
  deliberadamente não modela o `campo_livre` — cada banco tem o seu layout, e o módulo
  recebe os 25 caracteres já prontos. Criar campos de cadastro sem nenhum código que os
  leia seria estrutura sem uso. Quando houver um gerador de `campo_livre` por banco, os campos vêm junto.
- **`verProc`** (versão do processo emissor, na NF-e e no eSocial): é a versão **deste
  app**, não do cliente — sai de `erpnext_brasil.__version__`. Virar campo editável
  permitiria declarar uma versão diferente da que realmente gerou o arquivo.
