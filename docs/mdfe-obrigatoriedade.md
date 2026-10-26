# MDF-e: quem é obrigado a emitir, segundo a Sefin de Rondônia

Levantamento de **2026-10-26** para a change `nfse-e-modais-de-transporte` (tarefa 1.5). **Nenhuma regra deste documento é codificada**: o app não decide a obrigatoriedade do MDF-e, só emite quando o usuário pede (ver o requisito "A emissão do MDF-e é uma ação do usuário" na change).

## Fonte

Manual de orientações sobre a obrigatoriedade do MDF-e, da Secretaria de Finanças do Estado de Rondônia (Sefin-RO), `https://www.sefin.ro.gov.br/portalsefin/manuais/ORIENTACOES-SOBRE-A-OBRIGATORIEDADE-DO-MDF-(1).pdf`, 17 páginas, SHA-256 `c045391de4294746aa946d3ea64e573ba4730bf56d7c4241c953577e4e9f57d2`, baixado em 2026-10-26 e lido do disco (texto extraído com `pdftotext`). **Fonte primária do estado**, mas é um manual de orientação, não a norma: o texto cita o Ajuste SINIEF 21/2010 e a Resolução Conjunta nº 002/2021/GAB/CRE/SEFIN, que **não foram lidos** nesta rodada. O manual não traz data de publicação legível no texto extraído.

## O que o manual diz

- **Operações internas**: a emissão do MDF-e é obrigatória a partir de **1º de julho de 2021** (página 3, "Considerações iniciais" e "Hipóteses de emissão", alínea b: "transporte interno de mercadoria").
- **Quem é obrigado** (cláusula terceira do Ajuste SINIEF 21/2010, segundo o manual): os contribuintes obrigados a emitir **NF-e** ou obrigados a emitir **CT-e**.
- **Credenciamento**: emitente de CT-e ou NF-e pode emitir MDF-e sem credenciamento específico.
- **Dispensa** (Convênio 25/90 e Ajuste SINIEF 21/2010, segundo o manual): contribuintes não emitentes de NF-e e CT-e; produtor rural em operações com NFA-e (séries 890 a 899); MEI; transportador autônomo de cargas (TAC); transporte de veículo novo não emplacado quando é o próprio meio de transporte. Operações acobertadas por NFC-e (modelo 65) e por documento em papel também estão dispensadas.
- **Documentos vinculados**: NF-e (modelo 55) quando o emitente é transportador de carga própria; CT-e (modelo 57) quando é prestador de serviço de transporte; MDF-e (modelo 58) quando há troca de modal. Como regra, NF-e e CT-e não entram juntos no mesmo manifesto.
- **Carregamento posterior**: em operações intermunicipais de carga própria cujos documentos não estão disponíveis, o MDF-e pode sair com o indicador de carregamento posterior e receber os documentos depois, por evento de inclusão.

## O que o manual **não** diz

- Nada sobre **modal**: o texto não distingue rodoviário de aquaviário, aéreo ou ferroviário. A obrigatoriedade lá descrita vale pelo contribuinte e pela operação, não pelo modal.
- Nada sobre **órgão público**: a lista de dispensas não o menciona. Se uma secretaria municipal que transporta medicamentos ou amostras é "contribuinte obrigado a emitir NF-e" naquela operação é uma pergunta de **legislação e contabilidade**, que este documento não responde.
- Nada sobre transporte **dentro do mesmo município** como categoria própria: "operações internas" cobre todo transporte dentro do estado.

## Consequência para o módulo de saúde

O transporte fluvial de amostras e insumos de Porto Velho para os distritos e o Baixo Madeira é uma operação **interna** de Rondônia. Se o remetente emite NF-e para essa remessa, o manual a coloca na regra geral de obrigatoriedade do MDF-e desde 2021-07-01; se não emite (por exemplo, transferência entre unidades do mesmo órgão sem documento fiscal), a obrigatoriedade pelo critério do manual **não se aplica**. A resposta depende do documento fiscal efetivamente usado em cada remessa, e deve ser dada pela contabilidade do município. O app apenas **permite** emitir o MDF-e aquaviário e nunca o emite sozinho.
