# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Lê os dados do transporte aéreo: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e.

Só traduz. O que falta ou é inválido segue como está, e a montagem o recusa nomeando o dado (`fiscal/cte_aereo.py` e
`fiscal/mdfe_aereo.py`). Chamar só quando o modal é o aéreo: trocado o modal, os campos continuam preenchidos.
"""

from erpnext_brasil.fiscal.cte_aereo import AereoCte, ArtigoPerigoso
from erpnext_brasil.fiscal.mdfe_aereo import AereoMdfe
from erpnext_brasil.integracao.leitura_do_modal import codigo, decimal, texto
from erpnext_brasil.setup.campos_aereo import (
	CLASSE_POR_ROTULO,
	MANUSEIO_POR_ROTULO,
	UNIDADE_PERIGOSA_POR_ROTULO,
)

__all__ = ["aereo_do_cte", "aereo_do_mdfe"]


def aereo_do_cte(doc) -> AereoCte:
	return AereoCte(
		previsao_entrega=doc.get("br_previsao_entrega"),
		classe_tarifa=codigo(doc.get("br_classe_tarifa"), CLASSE_POR_ROTULO),
		valor_tarifa=decimal(doc.get("br_valor_tarifa")),
		codigo_tarifa=texto(doc.get("br_codigo_tarifa")),
		minuta=texto(doc.get("br_minuta")),
		conhecimento=texto(doc.get("br_conhecimento_aereo")),
		dimensoes=texto(doc.get("br_dimensoes_carga")),
		manuseios=tuple(
			codigo(linha.manuseio, MANUSEIO_POR_ROTULO) for linha in doc.get("br_manuseios") or ()
		),
		artigos_perigosos=tuple(
			ArtigoPerigoso(
				numero_onu=texto(linha.numero_onu),
				volumes=linha.volumes or "",
				quantidade=decimal(linha.quantidade),
				unidade=codigo(linha.unidade, UNIDADE_PERIGOSA_POR_ROTULO),
			)
			for linha in doc.get("br_artigos_perigosos") or ()
		),
	)


def aereo_do_mdfe(shipment) -> AereoMdfe:
	return AereoMdfe(
		nacionalidade=texto(shipment.get("br_nacionalidade_aeronave")),
		matricula=texto(shipment.get("br_matricula_aeronave")),
		voo=texto(shipment.get("br_numero_voo")),
		aerodromo_embarque=texto(shipment.get("br_aerodromo_embarque")),
		aerodromo_destino=texto(shipment.get("br_aerodromo_destino")),
		data_voo=shipment.get("br_data_voo"),
	)
