# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O conteúdo do cupom da NFC-e. Fonte: Manual do DANFE NFC-e e QR Code (ENCAT, versão 4.2), seção 3.1.

Teste-âncora: `test_nota_normal_sem_protocolo_nao_vira_cupom`. Um cupom de nota não autorizada entregaria ao consumidor
um documento que não existe.
"""

import unittest
from datetime import datetime
from decimal import Decimal

from erpnext_brasil.fiscal.documento.danfe_nfce import (
	CONSUMIDOR_NAO_IDENTIFICADO,
	VIA_DO_CONSUMIDOR,
	VIA_DO_ESTABELECIMENTO,
	CupomInvalido,
	_numero,
	ler_cupom,
)
from erpnext_brasil.fiscal.documento.nfe import MODELO_NFCE, montar_infnfe, montar_nfe
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.documento.qrcode_nfce import anexar_infnfesupl, montar_infnfesupl
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_json, para_xml
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.tests import test_nfe as base

QRCODE = "https://www.exemplo.fazenda.gov.br/nfce/qrcode?p=" + "1" * 44 + "|2|2|1|" + "A" * 40
URL_CHAVE = "https://www.exemplo.fazenda.gov.br/nfce/consulta"
PROTOCOLO = "135260000000001"
AUTORIZADA_EM = datetime(2026, 8, 24, 14, 30, 5)
CONTINGENCIA = {
	"tipo_emissao": "9",
	"contingencia_desde": base.EMISSAO,
	"justificativa_contingencia": "SEFAZ sem resposta na transmissão",
}
ENDERECO = {
	"xLgr": "Rua Um",
	"nro": "100",
	"xBairro": "Centro",
	"cMun": "3550308",
	"xMun": "São Paulo",
	"UF": "SP",
	"CEP": "01001000",
	"xPais": "Brasil",
}


def _item(codigo: str, descricao: str, quantidade: str, unitario: str, total: str) -> dict:
	return {
		"prod": {
			"cProd": codigo,
			"xProd": descricao,
			"uCom": "UN",
			"qCom": quantidade,
			"vUnCom": unitario,
			"vProd": total,
		}
	}


def nota(
	consumidor=None, totais=None, pagamentos=None, troco=None, infadic=None, suplemento=True, **ide
) -> dict:
	arvore = montar_nfe(
		montar_infnfe(
			# Produção: em homologação a montagem troca o nome do consumidor e a descrição do primeiro item.
			identificacao=base.identificacao(
				**{"modelo": MODELO_NFCE, "consumidor_final": "1", "ambiente": "1", **ide}
			),
			emitente=base.emitente(endereco=ENDERECO),
			destinatario=base.destinatario(**{"indicador_ie": "9", **consumidor}) if consumidor else None,
			itens=[
				_item("A", "Café & Cia", "2.0000", "617.2500000000", "1234.50"),
				_item("B", "Pão", "0.3500", "10.1250000000", "3.54"),
			],
			totais={"ICMSTot": {"vProd": "1238.04", "vNF": "1238.04", **(totais or {})}},
			transp=montar_transp("9"),
			pag=montar_pag(pagamentos or [{"forma": "01", "valor": Decimal("1238.04")}], troco=troco),
			infadic=infadic,
		)
	)

	return anexar_infnfesupl(arvore, montar_infnfesupl(QRCODE, URL_CHAVE)) if suplemento else arvore


def cupom(protocolo=PROTOCOLO, autorizada_em=AUTORIZADA_EM, **dados):
	return ler_cupom(para_xml(nota(**dados)), protocolo, autorizada_em)


class TestCupomNfce(unittest.TestCase):
	def test_cabecalho_tem_cnpj_com_mascara_e_endereco_completo_sem_pais(self):
		lido = cupom()

		self.assertEqual((lido.cnpj, lido.razao_social), ("11.222.333/0001-81", "Empresa Exemplo Ltda"))
		self.assertEqual(lido.endereco, "Rua Um, 100, Centro, São Paulo, SP, CEP 01001-000")

	def test_itens_saem_com_virgula_e_ponto_de_milhar(self):
		cafe, pao = cupom().itens

		self.assertEqual((cafe.codigo, cafe.descricao, cafe.unidade), ("A", "Café & Cia", "UN"))
		self.assertEqual((cafe.quantidade, cafe.valor_unitario), ("2", "617,25"))
		self.assertEqual(cafe.valor_total, "1.234,50")
		self.assertEqual((pao.quantidade, pao.valor_unitario, pao.valor_total), ("0,35", "10,125", "3,54"))

	def test_numero_nao_perde_casas_nem_zeros_inteiros(self):
		casos = (("1000000", 2, "1.000.000,00"), ("100", 0, "100"), ("0.0001", 2, "0,0001"), ("0", 2, "0,00"))

		for valor, casas, esperado in casos:
			with self.subTest(valor=valor):
				self.assertEqual(_numero(Decimal(valor), casas), esperado)

	def test_quantidade_total_conta_itens_distintos_e_omite_ajuste_inexistente(self):
		self.assertEqual(cupom().totais, (("Qtde. total de itens", "2"), ("Valor total R$", "1.238,04")))

	def test_ajustes_aparecem_e_as_linhas_fecham_com_o_valor_a_pagar(self):
		ajustes = {"vFrete": "10.00", "vIPI": "5.00", "vST": "2.00", "vDesc": "8.00", "vNF": "1247.04"}
		totais = cupom(totais=ajustes).totais

		self.assertEqual(
			totais[2:],
			(
				("Frete R$", "10,00"),
				("IPI R$", "5,00"),
				("ICMS-ST R$", "2,00"),
				("Desconto R$", "8,00"),
				("Valor a Pagar R$", "1.247,04"),
			),
		)

	def test_cada_forma_de_pagamento_tem_sua_linha_e_o_troco_aparece(self):
		pagamentos = [
			{"forma": "01", "valor": Decimal("1300")},
			{"forma": "99", "valor": Decimal("8.04"), "descricao": "Vale da loja"},
		]
		lido = cupom(pagamentos=pagamentos, troco=Decimal("70"))

		self.assertEqual(lido.pagamentos, (("Dinheiro", "1.300,00"), ("Vale da loja", "8,04")))
		self.assertEqual((lido.troco, cupom().troco), ("70,00", ""))

	def test_consulta_traz_chave_em_onze_blocos_e_o_qrcode_do_xml(self):
		lido = cupom()

		self.assertEqual([len(bloco) for bloco in lido.chave.split(" ")], [4] * 11)
		self.assertEqual((lido.url_consulta, lido.qrcode), (URL_CHAVE, QRCODE))

	def test_consumidor_so_aparece_se_estiver_na_nota(self):
		self.assertEqual(cupom().consumidor, CONSUMIDOR_NAO_IDENTIFICADO)

		com_cpf = cupom(consumidor={"nome": "Maria", "cnpj_cpf": "529.982.247-25"})
		self.assertEqual(com_cpf.consumidor, "CONSUMIDOR CPF: 529.982.247-25 - Maria")

		com_cnpj = cupom(consumidor={"nome": "Loja"})
		self.assertEqual(com_cnpj.consumidor, "CONSUMIDOR CNPJ: 11.444.777/0001-61 - Loja")

		estrangeiro = {"nome": "John", "cnpj_cpf": "", "identificacao_estrangeiro": "AB123"}
		self.assertEqual(cupom(consumidor=estrangeiro).consumidor, "CONSUMIDOR Id. Estrangeiro: AB123 - John")

	def test_emissao_e_autorizacao_saem_em_hora_local(self):
		lido = cupom()

		self.assertEqual((lido.numero, lido.serie), ("42", "1"))
		self.assertEqual(lido.emissao, "24/08/2026 14:30:00")
		self.assertEqual((lido.protocolo, lido.autorizacao), (PROTOCOLO, "24/08/2026 14:30:05"))

	def test_nota_normal_sem_protocolo_nao_vira_cupom(self):
		with self.assertRaises(CupomInvalido):
			cupom(protocolo="")

	def test_nota_sem_qrcode_ou_de_outro_modelo_nao_vira_cupom(self):
		with self.assertRaises(CupomInvalido):
			cupom(suplemento=False)

		with self.assertRaises(CupomInvalido):
			cupom(consumidor={"nome": "Loja"}, modelo="55")

	def test_contingencia_pendente_sai_em_duas_vias_sem_protocolo(self):
		lido = cupom(protocolo="", autorizada_em=None, **CONTINGENCIA)

		self.assertTrue(lido.contingencia and lido.pendente)
		self.assertEqual(lido.vias, (VIA_DO_CONSUMIDOR, VIA_DO_ESTABELECIMENTO))
		self.assertEqual((lido.protocolo, lido.autorizacao), ("", ""))

	def test_contingencia_ja_autorizada_nao_se_diz_pendente(self):
		lido = cupom(autorizada_em=None, **CONTINGENCIA)

		self.assertTrue(lido.contingencia)
		self.assertFalse(lido.pendente)
		self.assertEqual((lido.vias, lido.protocolo), (("",), PROTOCOLO))

	def test_nota_guardada_na_pendencia_da_o_mesmo_cupom(self):
		"""A fila retransmite a nota relida do JSON: o cupom tem de ser o dela, inclusive o QR Code em CDATA."""
		original = nota(**CONTINGENCIA)

		self.assertEqual(ler_cupom(para_xml(de_json(para_json(original)))), ler_cupom(para_xml(original)))

	def test_homologacao_mensagens_e_tributos_vem_do_xml(self):
		producao = cupom()
		self.assertFalse(producao.homologacao)
		self.assertEqual((producao.mensagem_fiscal, producao.tributos), ("", ""))

		lido = cupom(
			ambiente="2",
			totais={"vTotTrib": "123.40"},
			infadic={"infAdFisco": "Ao fisco", "infCpl": "Volte sempre"},
		)
		self.assertTrue(lido.homologacao)
		self.assertEqual((lido.mensagem_fiscal, lido.mensagem_do_contribuinte), ("Ao fisco", "Volte sempre"))
		self.assertEqual(lido.tributos, "123,40")


if __name__ == "__main__":
	unittest.main()
