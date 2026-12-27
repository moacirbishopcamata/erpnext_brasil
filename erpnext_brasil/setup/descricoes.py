# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Descrição dos campos `br_*` que não a trazem na própria definição.

O mesmo campo aparece em até dez DocTypes (linha de venda, de compra, de pedido...). O texto fica aqui uma vez só, e
`campos.todos_os_campos` o aplica onde faltar. Descrição escrita junto do campo prevalece.

Vale para a tela (a ajuda sob o campo) e para o banco (`comentarios_do_banco.py`). Diz o que o dado é e de onde vem; regra
fiscal com fonte continua na docstring de quem a aplica.

Sem dependência do Frappe.
"""

__all__ = ["DESCRICOES", "comentario_da_coluna", "completar_descricoes"]

_CALCULADO = "Calculado pelo sistema ao salvar."

DESCRICOES = {
	# Cadastro
	"br_inscricao_estadual": "Registro no cadastro de contribuintes do ICMS do estado. O dígito é conferido pela UF.",
	"br_inscricao_municipal": "Registro no cadastro de contribuintes do município.",
	"br_suframa": "Inscrição na SUFRAMA, de quem opera na Zona Franca de Manaus.",
	"br_ente_publico": "Tipo de ente público, definido pela natureza jurídica. Vazio quando não é.",
	"br_empresa_ente_publico": "Tipo de ente público da própria empresa, trazido do cadastro dela.",
	"br_conta_icms": "Conta do razão que recebe o ICMS apurado.",
	"br_conta_ipi": "Conta do razão que recebe o IPI apurado.",
	"br_conta_pis": "Conta do razão que recebe o PIS apurado.",
	"br_conta_cofins": "Conta do razão que recebe a COFINS apurada.",
	"br_conta_difal": "Conta do razão que recebe o DIFAL devido ao estado do comprador.",
	"br_conta_fcp_destino": "Conta do razão que recebe o FCP devido ao estado do comprador.",
	"br_conta_ibs": "Conta do razão que recebe o IBS apurado.",
	"br_conta_cbs": "Conta do razão que recebe a CBS apurada.",
	"br_origem_mercadoria": "Origem nacional ou estrangeira do produto. O primeiro dígito vai à nota.",
	# Documento
	"br_regime_pis_cofins": "Cumulativo, sem crédito, ou não cumulativo, com crédito.",
	"br_protocolo_autorizacao": "Número do protocolo que a SEFAZ devolve ao autorizar o documento.",
	# Tributos da linha, informados
	"br_cst_icms": "Situação tributária do ICMS. Com 00, 10, 20 ou 70, a alíquota é obrigatória; com os demais, fica vazia.",
	"br_aliquota_icms": "Alíquota do ICMS da operação, em %. Só com CST 00, 10, 20 ou 70.",
	"br_reducao_icms": "Quanto da base do ICMS é reduzido, em %. Só com CST 20 ou 70.",
	"br_aliquota_ipi": "Alíquota do IPI, em %. Vazia quando a operação não tem IPI.",
	"br_cst_ibs_cbs": "Situação tributária do IBS e da CBS, com 3 dígitos. Exige o cClassTrib.",
	"br_cclasstrib": "Classificação tributária do IBS e da CBS, com 6 dígitos. Exige o CST.",
	"br_aliquota_ibs_uf": "Parcela estadual da alíquota do IBS, em %.",
	"br_aliquota_ibs_mun": "Parcela municipal da alíquota do IBS, em %.",
	"br_aliquota_cbs": "Alíquota da CBS, em %.",
	"br_aliquota_cbs_sn": "Parcela da CBS já recolhida dentro do DAS do Simples Nacional, em %.",
	"br_imposto_seletivo": "Valor do Imposto Seletivo da linha, informado por quem emite.",
	"br_frete": "Frete rateado nesta linha. Entra na base dos impostos e vai ao item da nota.",
	"br_seguro": "Seguro rateado nesta linha. Entra na base dos impostos e vai ao item da nota.",
	"br_outras_despesas": "Outras despesas cobradas nesta linha. Entram na base dos impostos e vão ao item da nota.",
	"br_desconto_incondicional": "Desconto dado na venda, sem condição futura. Reduz a base dos impostos.",
	# Tributos da linha, calculados
	"br_base_icms": f"Valor sobre o qual o ICMS foi calculado. {_CALCULADO}",
	"br_valor_icms": f"ICMS da linha ou do documento. {_CALCULADO}",
	"br_regra_difal": f"Cadastro de onde veio a alíquota do estado do comprador. Vazio sem DIFAL. {_CALCULADO}",
	"br_aliquota_interna_destino": f"Alíquota do ICMS no estado do comprador, sem o FCP. {_CALCULADO}",
	"br_aliquota_fcp_destino": f"Adicional do Fundo de Combate à Pobreza no estado do comprador. {_CALCULADO}",
	"br_valor_difal": f"ICMS devido ao estado do comprador, sem o FCP. {_CALCULADO}",
	"br_valor_fcp_destino": f"FCP devido ao estado do comprador. {_CALCULADO}",
	"br_regra_st": f"Cadastro de onde veio a margem. Vazio sem ICMS-ST. {_CALCULADO}",
	"br_mva_st": f"Margem usada, já ajustada na venda para outro estado. {_CALCULADO}",
	"br_aliquota_interna_st": f"Alíquota do ICMS no estado do comprador, sem o FCP. {_CALCULADO}",
	"br_aliquota_fcp_st": f"Fundo de Combate à Pobreza retido, em %. {_CALCULADO}",
	"br_aliquota_propria_st": f"Alíquota da operação própria, que se deduz do ICMS-ST. {_CALCULADO}",
	"br_base_st": f"Valor da venda com IPI e despesas, mais a margem. {_CALCULADO}",
	"br_valor_st": f"ICMS cobrado do comprador e recolhido por quem vende. {_CALCULADO}",
	"br_valor_fcp_st": f"FCP cobrado do comprador e recolhido por quem vende. {_CALCULADO}",
	"br_valor_ipi": f"IPI da linha ou do documento. {_CALCULADO}",
	"br_ipi_na_base_icms": f"Indica se o IPI entrou na base do ICMS. {_CALCULADO}",
	"br_base_pis_cofins": f"Valor sobre o qual PIS e COFINS foram calculados. {_CALCULADO}",
	"br_valor_pis": f"PIS da linha ou do documento. {_CALCULADO}",
	"br_valor_cofins": f"COFINS da linha ou do documento. {_CALCULADO}",
	"br_base_ibs_cbs": f"Valor sobre o qual IBS e CBS foram calculados. {_CALCULADO}",
	"br_valor_ibs": f"IBS da linha ou do documento. {_CALCULADO}",
	"br_valor_cbs": f"CBS da linha ou do documento. {_CALCULADO}",
	"br_valor_ibs_sn": f"Parcela do IBS recolhida dentro do DAS. {_CALCULADO}",
	"br_valor_cbs_sn": f"Parcela da CBS recolhida dentro do DAS. {_CALCULADO}",
	# Venda a ente público
	"br_contrato_publico": "Número do contrato com o ente público, levado à nota.",
	"br_base_retencao": f"Valor sobre o qual incidem as retenções do ente público. {_CALCULADO}",
	"br_ir_retido": f"Imposto de Renda que o ente público retém no pagamento. {_CALCULADO}",
	"br_csll_retida": f"CSLL que o ente público retém no pagamento. {_CALCULADO}",
	"br_liquido_apos_retencao": f"O que sobra do pagamento depois das retenções. {_CALCULADO}",
	"br_codigo_receita_retencao": f"Código de receita com que a retenção é recolhida. {_CALCULADO}",
	# CT-e
	"br_modal_cte": "Meio de transporte da carga.",
	"br_tipo_servico_cte": "Papel da transportadora: serviço normal, subcontratação ou redespacho.",
	"br_municipio_inicio_nome": "Nome do município onde o transporte começa, como no cadastro do IBGE.",
	"br_municipio_fim_nome": "Nome do município onde o transporte termina, como no cadastro do IBGE.",
	"br_remetente_cte": "Quem entrega a carga à transportadora.",
	"br_destinatario_cte": "Quem recebe a carga no destino.",
	"br_quantidade_carga": "Quantidade transportada, na unidade de medida da carga.",
	"br_unidade_carga": "Unidade de medida da quantidade da carga.",
	# MDF-e
	"br_tara_mdfe": "Peso do veículo vazio, em kg. Só dígitos.",
	"br_rodado_mdfe": "Tipo do veículo de tração. Obrigatório no MDF-e.",
	"br_condutor_nome_mdfe": "Nome completo de quem dirige.",
	"br_placa_reboque_mdfe": "Placa da carreta, sem hífen. Vazia quando não há reboque.",
	"br_tara_reboque_mdfe": "Peso do reboque vazio, em kg. Só dígitos.",
	"br_carroceria_reboque_mdfe": "Obrigatório no MDF-e quando há reboque.",
	# Funcionário
	"br_tempo_parcial": "Limite semanal do contrato em tempo parcial, informado no eSocial.",
	"br_horario_noturno": "Marque se parte da jornada é à noite. É informado no eSocial.",
	"br_grau_instrucao": "Escolaridade, na tabela do eSocial.",
	"br_pais_nacionalidade": "Código do país da nacionalidade, na tabela de países do eSocial.",
	"br_cnpj_sindicato": "CNPJ do sindicato da categoria do empregado.",
	"br_trabalho_rural": "Marque quando o empregado é trabalhador rural.",
	# Perda de estoque
	"br_credito_pis_tomado": "PIS creditado quando a mercadoria entrou. Vazio significa que não houve crédito.",
	"br_credito_cofins_tomado": "COFINS creditada quando a mercadoria entrou. Vazio significa que não houve crédito.",
	"br_credito_estornado": f"Total dos créditos da entrada que a perda obriga a devolver. {_CALCULADO}",
}


def completar_descricoes(campos: dict[str, list[dict]]) -> dict[str, list[dict]]:
	"""Os mesmos campos, com a descrição daqui em quem não tem a própria."""
	return {
		doctype: [
			{**campo, "description": DESCRICOES[campo["fieldname"]]}
			if not campo.get("description") and campo["fieldname"] in DESCRICOES
			else campo
			for campo in definicoes
		]
		for doctype, definicoes in campos.items()
	}


def comentario_da_coluna(rotulo: str | None, descricao: str | None) -> str:
	"""`Rótulo: descrição`, como fica no banco. Quem o abre por SQL não vê o rótulo da tela."""
	return ": ".join(" ".join(parte.split()) for parte in (rotulo, descricao) if parte and parte.strip())
