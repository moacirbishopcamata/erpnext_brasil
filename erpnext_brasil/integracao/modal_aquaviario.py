# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os dados do transporte aquaviário: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e.

Só traduz. O que falta ou é inválido segue como está, e a montagem o recusa nomeando o dado (`fiscal/cte_aquaviario.py` e
`fiscal/mdfe_aquaviario.py`). Chamar só quando o modal é o aquaviário: trocado o modal, os campos continuam preenchidos.

Contêineres do CT-e, terminais e unidades vazias do MDF-e, opcionais no leiaute, não têm campo (`docs/gaps.md`).
"""

from erpnext_brasil.fiscal.cte_aquaviario import AquaviarioCte
from erpnext_brasil.fiscal.mdfe_aquaviario import AquaviarioMdfe, EmbarcacaoDoComboio
from erpnext_brasil.integracao.leitura_do_modal import codigo, decimal, texto
from erpnext_brasil.setup.campos_aquaviario import DIRECAO_POR_ROTULO, NAVEGACAO_POR_ROTULO

__all__ = ["aquaviario_do_cte", "aquaviario_do_mdfe"]


def aquaviario_do_cte(doc) -> AquaviarioCte:
	return AquaviarioCte(
		valor_base_afrmm=decimal(doc.get("br_base_afrmm")),
		afrmm=decimal(doc.get("br_valor_afrmm")),
		sem_afrmm=bool(doc.get("br_sem_afrmm")),
		direcao=codigo(doc.get("br_direcao_navegacao"), DIRECAO_POR_ROTULO),
		navio=texto(doc.get("br_embarcacao")),
		balsas=tuple(texto(linha.balsa) for linha in doc.get("br_balsas") or ()),
		**_da_viagem(doc),
	)


def aquaviario_do_mdfe(shipment) -> AquaviarioMdfe:
	return AquaviarioMdfe(
		nome_embarcacao=texto(shipment.get("br_embarcacao")),
		tipo_embarcacao=texto(shipment.get("br_tipo_embarcacao")),
		codigo_embarcacao=texto(shipment.get("br_codigo_embarcacao")),
		porto_embarque=texto(shipment.get("br_porto_embarque")),
		porto_destino=texto(shipment.get("br_porto_destino")),
		porto_transbordo=texto(shipment.get("br_porto_transbordo")),
		mmsi=texto(shipment.get("br_mmsi")),
		comboio=tuple(
			EmbarcacaoDoComboio(codigo=texto(linha.codigo), balsa=texto(linha.balsa))
			for linha in shipment.get("br_balsas") or ()
		),
		**_da_viagem(shipment),
	)


def _da_viagem(doc) -> dict:
	return {
		"irin": texto(doc.get("br_irin")),
		"numero_viagem": texto(doc.get("br_numero_viagem")),
		"tipo_navegacao": codigo(doc.get("br_tipo_navegacao"), NAVEGACAO_POR_ROTULO),
	}
