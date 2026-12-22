# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que a NFC-e exige além da NF-e. Fontes em `fiscal/documento/nfce.py`.

Teste-âncora: `test_identificacao_e_obrigatoria_a_partir_de_dez_mil`, na fronteira exata do Ajuste SINIEF 19/16.
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.documento.nfce import conferir_nfce
from erpnext_brasil.fiscal.documento.nfe import (
	DESTINATARIO_EM_HOMOLOGACAO,
	MODELO_NFCE,
	PRODUTO_EM_HOMOLOGACAO,
	NFeInvalida,
	montar_infnfe,
	montar_nfe,
)
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.tests import test_nfe as base

CONSUMIDOR = {"nome": "Maria", "indicador_ie": "9", "cnpj_cpf": "529.982.247-25"}


def nfce(total="100.00", consumidor=None, pago=None, troco=None, frete="9", cfop="5102", **ide) -> dict:
	return montar_nfe(
		montar_infnfe(
			identificacao=base.identificacao(**{"modelo": MODELO_NFCE, "consumidor_final": "1", **ide}),
			emitente=base.emitente(),
			destinatario=base.destinatario(**consumidor) if consumidor else None,
			itens=[
				{"prod": {"cProd": "A", "xProd": "Café", "CFOP": "5102"}},
				{"prod": {"cProd": "B", "xProd": "Pão", "CFOP": cfop}},
			],
			totais={"ICMSTot": {"vNF": total}},
			transp=montar_transp(frete),
			pag=montar_pag([{"forma": "01", "valor": Decimal(pago or total)}], troco=troco),
		)
	)


class TestRegrasDaNfce(unittest.TestCase):
	def _recusa(self, campo: str, **dados) -> None:
		with self.assertRaises(NFeInvalida) as contexto:
			conferir_nfce(nfce(**dados))

		self.assertEqual(contexto.exception.campo, campo)

	def test_venda_de_balcao_sem_consumidor_identificado_passa(self):
		arvore = nfce()
		conferir_nfce(arvore)
		inf = arvore["NFe"]["infNFe"]

		self.assertNotIn("dest", inf)
		self.assertEqual((inf["ide"]["mod"], inf["ide"]["tpImp"], inf["@Id"][23:25]), ("65", "4", "65"))

	def test_identificacao_e_obrigatoria_a_partir_de_dez_mil(self):
		conferir_nfce(nfce("9999.99"))
		self._recusa("dest", total="10000.00")
		conferir_nfce(nfce("10000.00", CONSUMIDOR))

	def test_a_partir_de_duzentos_mil_so_nfe(self):
		conferir_nfce(nfce("199999.99", CONSUMIDOR))
		self._recusa("vNF", total="200000.00", consumidor=CONSUMIDOR)

	def test_cnpj_nao_contribuinte_e_aceito_e_contribuinte_e_recusado(self):
		"""O Ajuste 11/25, que tirava o CNPJ da NFC-e, ficou sem efeitos."""
		empresa = {"cnpj_cpf": "11.444.777/0001-61"}

		conferir_nfce(nfce(consumidor={**empresa, "indicador_ie": "9"}))
		self._recusa("indIEDest", consumidor={**empresa, "indicador_ie": "1"})

	def test_operacao_que_nao_e_venda_presencial_interna_e_recusada(self):
		for campo, dados in (
			("idDest", {"destino": "2"}),
			("tpNF", {"tipo_operacao": "0"}),
			("finNFe", {"finalidade": "4"}),
			("indFinal", {"consumidor_final": "0"}),
			("indPres", {"presenca": "2"}),
			("modFrete", {"frete": "0"}),
			("CFOP", {"cfop": "6102"}),
		):
			with self.subTest(campo=campo):
				self._recusa(campo, **dados)

	def test_pagamento_menos_troco_fecha_com_o_total(self):
		conferir_nfce(nfce(pago="120.00", troco=Decimal("20.00")))
		self._recusa("pag", pago="120.00")
		self._recusa("pag", pago="90.00")


class TestTextosDeHomologacao(unittest.TestCase):
	def test_homologacao_troca_o_destinatario_e_so_o_primeiro_item(self):
		inf = nfce(consumidor=CONSUMIDOR)["NFe"]["infNFe"]

		self.assertEqual(inf["dest"]["xNome"], DESTINATARIO_EM_HOMOLOGACAO)
		self.assertEqual([d["prod"]["xProd"] for d in inf["det"]], [PRODUTO_EM_HOMOLOGACAO, "Pão"])

	def test_producao_leva_os_nomes_reais(self):
		inf = nfce(consumidor=CONSUMIDOR, ambiente="1")["NFe"]["infNFe"]

		self.assertEqual((inf["dest"]["xNome"], inf["det"][0]["prod"]["xProd"]), ("Maria", "Café"))

	def test_nfe_sem_destinatario_continua_recusada(self):
		with self.assertRaises(NFeInvalida):
			nfce(modelo="55")


if __name__ == "__main__":
	unittest.main()
