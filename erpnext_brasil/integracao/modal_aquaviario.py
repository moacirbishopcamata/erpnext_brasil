# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os dados do transporte aquaviário: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e.

Só traduz. O que falta ou é inválido segue como está, e a montagem o recusa nomeando o dado (`fiscal/cte_aquaviario.py` e
`fiscal/mdfe_aquaviario.py`). Chamar só quando o modal é o aquaviário: trocado o modal, os campos continuam preenchidos.

Contêineres do CT-e, terminais e unidades vazias do MDF-e, opcionais no leiaute, não têm campo (`docs/gaps.md`).
"""

from decimal import Decimal

from erpnext_brasil.fiscal.cte_aquaviario import AquaviarioCte
from erpnext_brasil.fiscal.mdfe_aquaviario import AquaviarioMdfe, EmbarcacaoDoComboio
from erpnext_brasil.setup.campos_aquaviario import DIRECAO_POR_ROTULO, NAVEGACAO_POR_ROTULO

__all__ = ["aquaviario_do_cte", "aquaviario_do_mdfe"]


def aquaviario_do_cte(doc) -> AquaviarioCte:
	return AquaviarioCte(
		valor_base_afrmm=_decimal(doc.get("br_base_afrmm")),
		afrmm=_decimal(doc.get("br_valor_afrmm")),
		sem_afrmm=bool(doc.get("br_sem_afrmm")),
		direcao=_codigo(doc.get("br_direcao_navegacao"), DIRECAO_POR_ROTULO),
		navio=_texto(doc.get("br_embarcacao")),
		balsas=tuple(_texto(linha.balsa) for linha in doc.get("br_balsas") or ()),
		**_da_viagem(doc),
	)


def aquaviario_do_mdfe(shipment) -> AquaviarioMdfe:
	return AquaviarioMdfe(
		nome_embarcacao=_texto(shipment.get("br_embarcacao")),
		tipo_embarcacao=_texto(shipment.get("br_tipo_embarcacao")),
		codigo_embarcacao=_texto(shipment.get("br_codigo_embarcacao")),
		porto_embarque=_texto(shipment.get("br_porto_embarque")),
		porto_destino=_texto(shipment.get("br_porto_destino")),
		porto_transbordo=_texto(shipment.get("br_porto_transbordo")),
		mmsi=_texto(shipment.get("br_mmsi")),
		comboio=tuple(
			EmbarcacaoDoComboio(codigo=_texto(linha.codigo), balsa=_texto(linha.balsa))
			for linha in shipment.get("br_balsas") or ()
		),
		**_da_viagem(shipment),
	)


def _da_viagem(doc) -> dict:
	return {
		"irin": _texto(doc.get("br_irin")),
		"numero_viagem": _texto(doc.get("br_numero_viagem")),
		"tipo_navegacao": _codigo(doc.get("br_tipo_navegacao"), NAVEGACAO_POR_ROTULO),
	}


def _codigo(rotulo, tabela: dict[str, str]) -> str:
	"""O código do leiaute. Rótulo desconhecido segue como está, para a recusa mostrá-lo."""
	texto = _texto(rotulo)

	return tabela.get(texto, texto)


def _texto(valor) -> str:
	return str(valor or "").strip()


def _decimal(valor) -> Decimal:
	return Decimal(str(valor or 0))
