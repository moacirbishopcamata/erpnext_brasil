"""O que o app liga no Frappe. Só declaração: a regra e o porquê de cada item estão no módulo citado."""

app_name = "erpnext_brasil"
app_title = "ERPNext Brasil"
app_publisher = "ERPNext Brasil contributors"
app_description = "Localização fiscal brasileira para o ERPNext"
app_email = "-"
app_license = "MIT"

required_apps = ["frappe/erpnext"]

# Transições/animações discretas do Desk (identidade visual) — só opacity/transform
# (aceleradas por GPU, sem reflow de layout) e um único listener de evento, para não
# pesar no desempenho do sistema. Ver `docs/desk-transicoes.md`.
# Lista, e não string: o Frappe aceita as duas formas, e a segunda folha nasceu com o
# Navegador de Estoque. Deixar como string obrigaria a concatenar CSS de assuntos
# diferentes num arquivo só.
app_include_css = [
	"/assets/erpnext_brasil/css/desk_transitions.css",
	"/assets/erpnext_brasil/css/navegador_de_estoque.css",
]
app_include_js = "/assets/erpnext_brasil/js/desk_transitions.js"

# O que os modelos de impressão do cupom da NFC-e chamam para ler a nota da venda.
jinja = {"methods": ["erpnext_brasil.integracao.cupom_nfce.cupom_da_venda"]}

# `doctype_js` em vez de `app_include_js` para o botão de emissão: ele só faz sentido num
# DocType, e carregar em toda página do Desk seria peso morto em 99% das telas.
doctype_js = {
	# Três arquivos na mesma tela: a fatura comum emite NF-e, a de transporte (com
	# `br_natureza_transporte`) emite CT-e, e a de serviços, NFS-e. Cada um se cala na fatura do outro.
	# `faixa_fiscal.js` é a função comum que mostra a situação no topo; vai em todo formulário que emite.
	"Sales Invoice": [
		"public/js/faixa_fiscal.js",
		"public/js/emissao_nfe.js",
		"public/js/emissao_cte.js",
		"public/js/emissao_nfse.js",
		# Simulação do split payment: só consulta, em qualquer fatura salva.
		"public/js/split_payment.js",
		# Pix do saldo em aberto: também só consulta.
		"public/js/pix_fatura.js",
	],
	# O caixa no modo opcional, que grava `POS Invoice` em vez de `Sales Invoice`.
	"POS Invoice": ["public/js/faixa_fiscal.js", "public/js/emissao_nfe.js"],
	# O manifesto é do `Shipment` (a viagem), não da fatura: emitir, encerrar e cancelar, conforme o estado.
	"Shipment": ["public/js/faixa_fiscal.js", "public/js/emissao_mdfe.js"],
	# A entrada fica no `Purchase Invoice` porque é ali que a nota do fornecedor vira
	# escrituração. O botão só aparece em rascunho: depois do submit o documento já foi
	# escriturado com o que tem.
	# A devolução ao fornecedor é nota nossa, e usa os mesmos botões da venda.
	"Purchase Invoice": [
		"public/js/entrada_nfe.js",
		"public/js/faixa_fiscal.js",
		"public/js/emissao_nfe.js",
	],
	# Transmitir e reconsultar ficam no **próprio lote**: é ele que tem o protocolo, e é o
	# protocolo que decide qual das duas ações faz sentido.
	"Lote eSocial": "public/js/lote_esocial.js",
	# A inutilização é da série, não de uma nota: o número que se inutiliza nunca virou documento.
	"Numeracao Fiscal": "public/js/numeracao_fiscal.js",
	# O endereço é exigido por inteiro (logradouro, número, bairro, IBGE, município, UF e CEP) pela
	# NF-e, pelo CT-e, pelo MDF-e e pelo SPED. A consulta preenche **só a lacuna** a partir do CEP e
	# só em endereço do Brasil; ver `docs/consulta-cep.md`.
	"Address": "public/js/endereco_cep.js",
	# O CNPJ (`tax_id`) preenche **só a lacuna** do nome e avisa a situação cadastral na Receita;
	# ver `docs/consulta-cnpj.md`. O mesmo arquivo serve às três telas, que têm o mesmo campo.
	"Customer": "public/js/consulta_cnpj.js",
	"Supplier": "public/js/consulta_cnpj.js",
	"Company": ["public/js/consulta_cnpj.js", "public/js/esocial_empresa.js"],
	"Employee": "public/js/esocial_admissao.js",
	# A ficha de respostas da ECF (empresa + ano-calendário) é o objeto que gera o arquivo; ver `docs/ecf-estado.md`.
	"Respostas ECF": "public/js/geracao_ecf.js",
	"Pendencia Nfce": "public/js/pendencia_nfce.js",
}

# O leitor GS1 vale para toda tela de estoque que tem `scan_barcode`, e por isso o mesmo
# arquivo é declarado seis vezes: `doctype_js` carrega por DocType, e não há forma de dizer
# "estas seis" numa linha só.
#
# São as seis que têm o campo `scan_barcode` no JSON do erpnext v16 — conferido, não
# suposto. O `Pick List` entra porque o patch é no **protótipo** do leitor: ele guarda a
# instância numa `const` local, e nenhuma abordagem por instância o alcançaria.
for _tela_de_leitura in (
	"Stock Entry",
	"Stock Reconciliation",
	"Delivery Note",
	"Purchase Receipt",
	"Material Request",
	"Pick List",
):
	doctype_js[_tela_de_leitura] = "public/js/leitura_gs1.js"

# O destaque de ente público soma-se ao que cada tela já carrega.
for _tela_com_parte in (
	"Customer",
	"Supplier",
	"Company",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"POS Invoice",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
):
	_atuais = doctype_js.get(_tela_com_parte, [])
	doctype_js[_tela_com_parte] = [
		*([_atuais] if isinstance(_atuais, str) else _atuais),
		"public/js/ente_publico.js",
	]

# `doctype_list_js` e não `doctype_js`: o `Arquivo SPED` é o **resultado** da geração, não
# a entrada dela. Um botão no formulário só existiria depois de o registro existir, o que
# é tarde demais — a lista é onde se está quando se quer um arquivo novo.
doctype_list_js = {
	"Arquivo SPED": "public/js/geracao_efd_list.js",
	# A emissão em massa vive na **lista**, não no formulário: é ali que se seleciona um
	# conjunto. Um botão no formulário só emitiria o documento aberto, que é o que o botão
	# do formulário já faz.
	"Sales Invoice": "public/js/emissao_lote_list.js",
	# O lote do eSocial **nasce** da seleção de holerites: é ela que o define. A lista de
	# `Lote eSocial` mostra o que já existe, e ali o que faz sentido é transmitir.
	"Salary Slip": "public/js/lote_esocial_list.js",
	"Pendencia Nfce": "public/js/pendencia_nfce_list.js",
}

# O bloco fiscal roda sem RH nenhum instalado — `hrms` não é obrigatório. Este hook só
# tem efeito quando `hrms` também está instalado: é ele quem lê `regional_overrides`
# (via `hrms.allow_regional`), erpnext_brasil não precisa verificar a presença dele
# aqui. Ver `docs/rh-estado-hrms.md` e `integracao/folha.py`.
regional_overrides = {
	"Brazil": {
		"hrms.payroll.doctype.salary_slip.salary_slip.apply_regional_deductions": (
			"erpnext_brasil.integracao.folha.apply_regional_deductions"
		),
	}
}

after_install = "erpnext_brasil.setup.install.after_install"
after_migrate = "erpnext_brasil.setup.install.after_migrate"

# A validação é ligada em `validate` (não em `on_submit`) para que o erro apareça
# enquanto o usuário ainda está no formulário, não depois de submeter.
doc_events = {
	"Company": {
		"validate": [
			"erpnext_brasil.integracao.party.validar_tax_id",
			"erpnext_brasil.integracao.party.validar_ie",
			"erpnext_brasil.integracao.ente_publico.classificar_parte",
			"erpnext_brasil.integracao.certificado_a1.exigir_certificado_privado",
			"erpnext_brasil.integracao.configuracao_nfse.conferir_nfse_da_empresa",
			"erpnext_brasil.integracao.documento.conferir_contas_dos_retidos",
		]
	},
	"Customer": {
		"validate": [
			"erpnext_brasil.integracao.party.validar_tax_id",
			"erpnext_brasil.integracao.party.validar_ie",
			"erpnext_brasil.integracao.ente_publico.classificar_parte",
		]
	},
	"Supplier": {
		"validate": [
			"erpnext_brasil.integracao.party.validar_tax_id",
			"erpnext_brasil.integracao.party.validar_ie",
			"erpnext_brasil.integracao.ente_publico.classificar_parte",
		]
	},
	"Address": {"validate": "erpnext_brasil.integracao.party.validar_codigo_municipio"},
	# Só avisa (EC 141/2026): contrato anterior à emenda precisa continuar salvável.
	"Employee": {"validate": "erpnext_brasil.integracao.jornada.avisar_jornada"},
	"Item": {
		"validate": [
			"erpnext_brasil.integracao.party.validar_ncm",
			"erpnext_brasil.integracao.valoracao_estoque.avisar_valoracao_lifo",
			"erpnext_brasil.integracao.tributacao_sugestao.conferir_tributacao_do_item",
			"erpnext_brasil.integracao.servico_do_item.conferir_servico_do_item",
		]
	},
	# O método de valoração padrão também mora aqui, não só no item.
	"Stock Settings": {"validate": "erpnext_brasil.integracao.valoracao_estoque.avisar_valoracao_lifo"},
	# O livro fiscal do ativo é conferido em `validate` porque as duas configurações que
	# ele recusa — método sobre saldo residual e rateio diário — são **válidas** no
	# ERPNext e produzem números plausíveis. O erro não aparece no primeiro período; sem
	# esta guarda, apareceria só na fiscalização. Ver `integracao/depreciacao_ativo.py`.
	"Asset": {"validate": "erpnext_brasil.integracao.depreciacao_ativo.validar_livro_fiscal"},
	# A perda de estoque é conferida em `validate` porque as duas recusas — perda numa
	# finalidade que não é baixa, e perda declarada sobre uma **sobra** de inventário — são
	# preenchimentos que o ERPNext aceita sem reclamar. Ver `integracao/perda_estoque.py`.
	"Stock Entry": {"validate": "erpnext_brasil.integracao.perda_estoque.apurar_perda_do_documento"},
	"Stock Reconciliation": {"validate": "erpnext_brasil.integracao.perda_estoque.apurar_perda_do_documento"},
}

# A apuração roda em `validate` para que o usuário veja os impostos enquanto ainda pode
# corrigir o documento — em `on_submit` seria tarde. A sugestão de CFOP roda junto
# nesses documentos (os que têm apuração fiscal completa) e também em Pedidos/
# Subcontratação, que não têm apuração (documento interno, sem chave de acesso) mas
# ainda se beneficiam de saber qual CFOP usar quando virarem NF-e depois.
for _doctype in (
	"Sales Invoice",
	"Delivery Note",
	"Purchase Invoice",
	"Purchase Receipt",
	# Cupom do ponto de venda. Ligado aqui **no mesmo commit** em que o indicador
	# `indNFCe` migrou para o mapa vivo de `validacao_fiscal.py` — ligar sem migrar faria
	# o cupom ser conferido pela tabela da nota modelo 55, em silêncio.
	"POS Invoice",
):
	doc_events[_doctype] = {
		"validate": [
			# A classificação é conferida antes: não faz sentido apurar impostos de um
			# item cuja combinação de CST e cClassTrib a SEFAZ recusaria.
			"erpnext_brasil.integracao.validacao_fiscal.validar_classificacao_dos_itens",
			"erpnext_brasil.integracao.documento.apurar_impostos",
			"erpnext_brasil.integracao.cfop_sugestao.sugerir_cfop_compra_venda",
			# Depois do CFOP, nunca antes: a natureza é sugerida a partir do código que a
			# linha acima acabou de determinar.
			"erpnext_brasil.integracao.natureza_sugestao.sugerir_natureza_operacao",
			"erpnext_brasil.integracao.chave_acesso_documento.validar_chave_acesso",
		],
		# Em `on_submit`, não em `validate`: o aviso de ambiente de teste só faz sentido
		# quando o documento é efetivado. Em `validate` ele apareceria a cada gravação
		# de rascunho, e alerta repetido é alerta ignorado.
		"on_submit": ["erpnext_brasil.integracao.alerta_fiscal.avisar_ambiente_de_homologacao"],
	}

# Antes da classificação e da apuração, que leem o que esta sugestão preenche.
for _doctype in ("Sales Invoice", "POS Invoice", "Delivery Note"):
	doc_events[_doctype]["validate"].insert(
		0, "erpnext_brasil.integracao.tributacao_sugestao.sugerir_tributacao"
	)

# O cupom fica fora: a NFC-e só existe em operação interna.
for _doctype in ("Sales Invoice", "Delivery Note"):
	_validacoes = doc_events[_doctype]["validate"]
	_validacoes.insert(
		_validacoes.index("erpnext_brasil.integracao.documento.apurar_impostos"),
		"erpnext_brasil.integracao.difal.preencher_aliquota_interna",
	)
	_validacoes.insert(
		_validacoes.index("erpnext_brasil.integracao.documento.apurar_impostos"),
		"erpnext_brasil.integracao.icms_st.preencher_icms_st",
	)

# Depois da apuração: a retenção do ente público incide sobre o valor a ser pago, com os tributos.
for _doctype in ("Sales Invoice", "Purchase Invoice"):
	doc_events[_doctype]["validate"].append("erpnext_brasil.integracao.ente_publico.apurar_retencao")

doc_events["Purchase Invoice"]["on_submit"].append(
	"erpnext_brasil.integracao.ente_publico.avisar_sem_empenho"
)
doc_events["Journal Entry"] = {
	"validate": "erpnext_brasil.integracao.ente_publico.conferir_naturezas_do_lancamento"
}

for _doctype in ("Sales Invoice", "POS Invoice"):
	doc_events[_doctype]["validate"].append(
		"erpnext_brasil.integracao.informacoes_complementares.conferir_informacoes_complementares"
	)

# Todo documento que emite nota: o "Corrigir" copia até os campos `no_copy`.
for _doctype in ("Sales Invoice", "POS Invoice", "Delivery Note", "Purchase Invoice", "Shipment"):
	doc_events.setdefault(_doctype, {})["before_insert"] = (
		"erpnext_brasil.integracao.documento_corrigido.limpar_nota_da_original"
	)

doc_events["Sales Invoice"]["on_cancel"] = "erpnext_brasil.integracao.nfse_da_fatura.avisar_nota_autorizada"

for _doctype in ("Sales Order", "Purchase Order"):
	doc_events[_doctype] = {"validate": ["erpnext_brasil.integracao.cfop_sugestao.sugerir_cfop_compra_venda"]}

for _doctype in ("Subcontracting Order", "Subcontracting Receipt"):
	doc_events[_doctype] = {
		"validate": ["erpnext_brasil.integracao.cfop_sugestao.sugerir_cfop_subcontratacao"]
	}

# Diário, não horário: o certificado A1 vale um ano, e a regra de aviso
# (`fiscal/documento/validade_certificado.py`) raciocina em dias — verificar de hora em
# hora repetiria o mesmo alerta 24 vezes no dia do marco.
scheduler_events = {
	# A cada dez minutos: o prazo da NFC-e em contingência é de 24 horas, e a fila vazia custa uma consulta ao banco.
	"cron": {
		"*/10 * * * *": ["erpnext_brasil.integracao.fila_nfce.processar_pendencias"],
	},
	# De hora em hora, e não a cada emissão: o NTP.br não publica limite de uso, e a guarda de
	# emissão lê a última medição do cache em vez de abrir socket (design de `fonte-de-tempo-ntp-br`).
	"hourly": [
		"erpnext_brasil.integracao.medicao_do_relogio.medir_e_guardar",
		# Não faz nada até o site ter as chaves do Google Analytics.
		"erpnext_brasil.integracao.analise_de_acessos.enviar_acessos",
	],
	"daily": [
		"erpnext_brasil.integracao.alerta_certificado.verificar_validade_dos_certificados",
		# Módulo diferente do de cima de propósito: é alerta de risco fiscal, não de
		# certificado. Mesma frequência porque as duas respondem à mesma pergunta —
		# "o que vai parar de funcionar em breve?".
		"erpnext_brasil.integracao.alerta_fiscal.verificar_transicao_da_reforma",
	],
}
