# NFS-e e modais: o que o código e o Marley Health já têm

Inventário de **2026-10-26** para a change `nfse-e-modais-de-transporte` (tarefas 2.1 a 2.3). Cada afirmação cita onde foi lida. Complementa `docs/nfse-fontes.md` (o que o leiaute exige) e `docs/cte-modais.md`.

## Campos de `Company` (tarefa 2.1)

Declarados em `erpnext_brasil/setup/custom_fields.py`, DocType `Company`, seção "Dados Fiscais (Brasil)":

| Precisa para a NFS-e | Já existe | Situação |
|---|---|---|
| Regime do prestador (Simples ME/EPP, MEI, Normal) | `br_regime_tributario` (Select: Simples Nacional; Simples Nacional - excesso de sublimite; Regime Normal; Simples Nacional - MEI) | **reaproveitar**; mapeia para `opSimpNac` (1 não optante, 2 MEI, 3 ME/EPP). A opção "excesso de sublimite" pede `regApTribSN`, que não tem campo |
| Inscrição municipal | `br_inscricao_municipal` | reaproveitar |
| Natureza jurídica, CNAE | `br_natureza_juridica`, `br_cnae_principal` | reaproveitar |
| Certificado A1, senha, ambiente | `br_certificado_a1`, `br_senha_certificado_a1`, `br_ambiente_sefaz` | reaproveitar; o ambiente `1`/`2` da SEFAZ vira o `tpAmb` da DPS (a mesma convenção do XSD) |
| Município do prestador (código IBGE) | `br_codigo_municipio_ibge` está em `Address`, não em `Company` | reaproveitar via endereço da empresa |
| **Série da DPS** | não existe (há `br_serie_nfe`, `br_serie_nfce`, `br_serie_cte`, `br_serie_mdfe`) | declarado em 2026-12-24: `br_serie_nfse` |
| **Caminho de emissão** (nacional ou municipal) | não existia | declarado em 2026-12-24: `br_caminho_nfse` |

`Item` já tem `br_codigo_servico_lc116` (Data, "Usado na NFS-e. Só se aplica a itens de serviço"), mas hoje só o lê `integracao/efd_dados_cadastrais.py` para a EFD. O código que a DPS pede é outro: o **código de tributação nacional de 6 dígitos** (item, subitem, desdobro; ver `docs/nfse-fontes.md`). **Decisão**: não sobrecarregar o campo da EFD (formato e finalidade diferentes); declarar um campo novo no `Item` para o código nacional.

## Como o Marley Health fatura (tarefa 2.2)

Leitura do app `healthcare` **16.6.1** instalado em `~/frappe-bench-16/apps/healthcare` (somente leitura). Esta leitura também responde a tarefa 2.2 de `finalizar-ecf`.

- **Cria `Sales Invoice` padrão** em vários fluxos: consulta (`patient_appointment.py`, `create_sales_invoice`), procedimento clínico, sessão e plano de terapia, internação (`inpatient_record.py`), registro de emergência (`emergency_record.py`), `patient.py` (`make_invoice`) e `healthcare_payment_record.py`. Ou seja, **a NFS-e da saúde se ancora na `Sales Invoice` do ERPNext**, sem DocType próprio de faturamento a tratar à parte.
- **Cliente da fatura**: na consulta, `customer` é o cliente vinculado ao paciente (`Patient.customer`), e a fatura recebe os campos `patient` e `appointment`. Não verifiquei os demais fluxos um a um.
- **Item por serviço** e **conta de receita** por profissional ou da configuração (`healthcare_settings.py`, `get_income_account`).
- **Convênio**: existem `Patient Insurance Coverage`, `Insurance Claim` e cartões de painel de glosa. O trecho de `patient_insurance_coverage.py` que cita `"doctype": "Sales Invoice"` é só o **contexto de preço** (`get_item_price_list_rate`), **não** cria fatura. **Não está verificado** se o faturamento ao convênio gera uma `Sales Invoice` em nome da operadora. **Lido em 2026-12-26**: a fatura continua no nome do paciente, e cada linha guarda a operadora (`insurance_payor`) e o valor coberto (`insurance_coverage_amount`); o acerto com a operadora é um lançamento contábil à parte (`Insurance Claim`). O tomador passou a ser quem paga (`fiscal/documento/tomador_do_servico.py`), e o resto deste item é anterior a isso. Enquanto isso não for lido, o tomador da NFS-e é definido **sempre pelo cliente da fatura**, e a distinção paciente × operadora decorre de quem é esse cliente (CPF ou CNPJ).
- **SUS**: nada no Marley modela atendimento SUS sem cobrança; o app não tem integração com SUS.

## CT-e e MDF-e por modal (tarefa 2.3)

- **CT-e**: os campos de transporte são adicionados à `Sales Invoice` (`campos_documento.py:668`, `_campos_de_transporte`), e `br_modal_cte` (Select) já oferece os seis modais (`MODAL_CTE_POR_ROTULO`: Rodoviário `01`, Aéreo `02`, Aquaviário `03`, Ferroviário `04`, Dutoviário `05`, Multimodal `06`). `integracao/cte_documento.py:223` traduz o rótulo para o código. **Não existe nenhum campo específico de modal**: nem de aeronave, nem de embarcação, nem de ferrovia. `fiscal/cte_montagem.py:464` recusa tudo que não seja rodoviário com "só o modal rodoviário (01) está implementado".
- **MDF-e**: os campos ficam no `Shipment` (`campos_documento.py:669`, `_campos_de_mdfe`), e são **todos do modal rodoviário**: `br_placa_mdfe`, `br_tara_mdfe`, `br_rodado_mdfe`, `br_condutor_nome_mdfe`, `br_condutor_cpf_mdfe`, `br_placa_reboque_mdfe`, `br_tara_reboque_mdfe`. **Não existe `br_modal_mdfe`**: `DadosMdfe.modal` tem como padrão `MODAL_RODOVIARIO` (`fiscal/mdfe_montagem.py:109`) e `integracao/mdfe_documento.py` não o preenche. Hoje é impossível pedir outro modal pela tela do MDF-e, e a recusa em `mdfe_montagem.py:207` só se alcançaria por código.
- Os códigos de modal do CT-e (`"01"`…`"06"`) e do MDF-e (`"1"`…`"4"`) são **diferentes**; o projeto já separa as constantes e isso precisa continuar.

## Consequências

1. A NFS-e é emitida a partir da `Sales Invoice`, e a mesma `Sales Invoice` já carrega os campos de CT-e. **Como distinguir** uma fatura de serviço (NFS-e) de uma de transporte (CT-e) e de uma de mercadoria (NF-e): a decisão é do usuário no momento de emitir (um botão por documento), com a verificação de coerência — NFS-e só se todos os itens são de serviço (`is_stock_item = 0`) e nenhum modal de CT-e está preenchido —, e a emissão recusa a combinação ambígua em vez de escolher.
2. O tomador é o **cliente da fatura**; PF ou PJ vem do documento fiscal do cliente.
3. O MDF-e precisa de um campo novo de modal no `Shipment` (com `depends_on` dos grupos de cada modal) e de campos por modal; o CT-e precisa dos campos de cada modal na `Sales Invoice`.
4. Antes do código, `setup/` deve declarar o que a integração vai ler; os testes de bench de campos têm de rodar com `MODULOS_COBERTOS` declarado.
