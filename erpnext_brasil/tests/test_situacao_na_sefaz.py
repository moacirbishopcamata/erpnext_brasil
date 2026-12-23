# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A consulta pela chave em NF-e, CT-e e MDF-e: o serviço certo, o `cStat` de fora e os eventos registrados.

Teste-âncora: `test_o_protocolo_do_evento_sai_da_consulta`. É o que permite saber que um cancelamento sem resposta foi
aceito, sem inventar o protocolo.
"""

import unittest
from unittest.mock import Mock

from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.resposta_sefaz import RespostaSefazInvalida
from erpnext_brasil.fiscal.documento.situacao_na_sefaz import interpretar_situacao
from erpnext_brasil.tests.test_transporte_sefaz import TEM_DEPENDENCIAS, SessaoFalsa, _gerar_pfx

CNPJ = "11222333000181"
PORTAL = {"55": ("NFe", "nfe"), "57": ("CTe", "cte"), "58": ("MDFe", "mdfe")}


def chave_do(modelo: str) -> str:
	return montar_chave(
		uf="11",
		ano_mes="2612",
		cnpj=CNPJ,
		modelo=modelo,
		serie="1",
		numero="7",
		tipo_emissao="1",
		codigo_numerico="12345678",
	)


def evento(sufixo: str, tipo: str, sequencia: int, protocolo: str) -> str:
	inf = (
		f"<infEvento><cStat>135</cStat><xMotivo>Registrado</xMotivo><tpEvento>{tipo}</tpEvento>"
		f"<nSeqEvento>{sequencia}</nSeqEvento><dhRegEvento>2026-12-23T10:05:00-04:00</dhRegEvento>"
		f"<nProt>{protocolo}</nProt></infEvento>"
	)

	# O pedido também tem `infEvento`, com o mesmo tipo e sem protocolo: não pode ser confundido com o retorno.
	return (
		f"<procEvento{sufixo}><evento{sufixo}><infEvento><tpEvento>{tipo}</tpEvento></infEvento></evento{sufixo}>"
		f"<retEvento{sufixo}>{inf}</retEvento{sufixo}></procEvento{sufixo}>"
	)


def retorno(modelo: str, codigo: str, eventos: str = "", chave: str = "") -> str:
	sufixo, portal = PORTAL[modelo]
	prot = (
		f"<prot{sufixo}><infProt><ch{sufixo}>{chave or chave_do(modelo)}</ch{sufixo}>"
		"<dhRecbto>2026-12-23T10:00:00-04:00</dhRecbto><nProt>111260000000007</nProt><cStat>100</cStat>"
		f"</infProt></prot{sufixo}>"
	)

	return (
		f'<retConsSit{sufixo} xmlns="http://www.portalfiscal.inf.br/{portal}"><cStat>{codigo}</cStat>'
		f"<xMotivo>Motivo</xMotivo>{'' if codigo == '217' else prot}{eventos}</retConsSit{sufixo}>"
	)


def no_envelope(xml: str) -> bytes:
	return (
		'<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope"><soap:Body><resultado>'
		f"{xml}</resultado></soap:Body></soap:Envelope>"
	).encode()


class TestInterpretar(unittest.TestCase):
	def test_o_protocolo_do_evento_sai_da_consulta(self):
		for modelo, (sufixo, _portal) in PORTAL.items():
			with self.subTest(modelo=modelo):
				eventos = evento(sufixo, "110110", 2, "111260000000008") + evento(
					sufixo, "110111", 1, "111260000000009"
				)
				lida = interpretar_situacao(no_envelope(retorno(modelo, "101", eventos)), chave_do(modelo))

				self.assertEqual((lida.codigo, lida.protocolo), ("101", "111260000000007"))
				self.assertEqual(
					[(e.tipo, e.sequencia, e.protocolo) for e in lida.eventos],
					[("110110", 2, "111260000000008"), ("110111", 1, "111260000000009")],
				)
				self.assertIsNotNone(lida.eventos[0].registrado_em.tzinfo)

	def test_nao_consta_nao_tem_protocolo_nem_evento(self):
		lida = interpretar_situacao(retorno("57", "217"), chave_do("57"))

		self.assertEqual((lida.codigo, lida.protocolo, lida.eventos), ("217", "", ()))

	def test_protocolo_de_outra_chave_e_resposta_sem_codigo_sao_recusados(self):
		for xml in (retorno("58", "100", chave=chave_do("57")), "<html/>", "isto não é xml"):
			with self.subTest(xml=xml[:20]), self.assertRaises(RespostaSefazInvalida):
				interpretar_situacao(xml, chave_do("58"))


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer cryptography")
class TestServicoDoModelo(unittest.TestCase):
	def test_cada_modelo_consulta_no_seu_servico(self):
		from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz

		pfx = _gerar_pfx()

		for modelo, servico in (("57", "CTeConsultaV4"), ("58", "MDFeConsulta"), ("55", "nfeconsulta")):
			with self.subTest(modelo=modelo):
				sessao = SessaoFalsa([Mock(content=no_envelope(retorno(modelo, "100")))])

				with TransporteSefaz(pfx, "teste123", "RO", CNPJ, "homologacao", sessao=sessao) as transporte:
					lida = transporte.consultar(chave_do(modelo))

				(chamada,) = sessao.chamadas
				self.assertEqual(lida.protocolo, "111260000000007")
				self.assertIn(servico.lower(), chamada["url"].lower())
				self.assertIn(f">{chave_do(modelo)}</ch{PORTAL[modelo][0]}>", str(chamada))
				self.assertIn("<tpAmb>2</tpAmb>", str(chamada))


if __name__ == "__main__":
	unittest.main()
