# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Repetir a emissão que ficou sem resposta não cria outra nota: NF-e, NFC-e, CT-e e MDF-e, em site real.

Teste-âncora: `test_repetir_adota_a_nota_que_a_sefaz_ja_autorizou`, rodado nos quatro documentos. Sem a consulta, a
repetição montava uma nota com outra chave e a primeira, autorizada, ficava sem registro.
"""

from datetime import datetime
from typing import ClassVar
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.porta import (
	Autorizacao,
	NadaEnviado,
	RespostaTransmissao,
	ResultadoConsulta,
	SefazSemResposta,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.integracao.emissao_cte import emitir_cte
from erpnext_brasil.integracao.emissao_mdfe import emitir_mdfe
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.tests_bench import test_emissao_cte as cte
from erpnext_brasil.tests_bench import test_emissao_mdfe as mdfe
from erpnext_brasil.tests_bench import test_emissao_nfce as nfce
from erpnext_brasil.tests_bench import test_emissao_nfe as nfe
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ
from erpnext_brasil.tests_bench.test_registro_de_transmissao import conexao_consegue_travar, outra_conexao

MODULOS_COBERTOS = ("emissao_unica", "tentativa_fiscal")

PROTOCOLO = "111260000000555"
QUEDA = SefazSemResposta("A SEFAZ não respondeu (ReadTimeout)")
RECUSA = RespostaTransmissao(codigo="778", mensagem="NCM inexistente")
DUPLICADA = RespostaTransmissao(codigo="204", mensagem="Duplicidade")
AUTORIZA = "autoriza"
CONSTA = ResultadoConsulta("100", "Autorizado o uso", "100", PROTOCOLO)
NAO_CONSTA = ResultadoConsulta("217", "Não consta")
CAMPOS = ["name", "situacao", "chave_acesso", "protocolo", "codigo_status", "arvore_enviada", "xml_enviado"]


class Sefaz:
	"""Responde a cada envio o próximo item do roteiro, e guarda o que recebeu."""

	roteiro: ClassVar[list] = []
	consultas: ClassVar[list] = []
	enviadas: ClassVar[list] = []
	perguntadas: ClassVar[list] = []
	observar = None

	def __init__(self, *args, **kwargs):
		pass

	def transmitir(self, nota, *_args):
		if type(self).observar:
			type(self).observar()

		self.enviadas.append(para_xml(nota))
		resposta = self.roteiro.pop(0)

		if isinstance(resposta, Exception):
			raise resposta

		if resposta != AUTORIZA:
			return resposta

		return RespostaTransmissao(
			"100", "Autorizado", Autorizacao(PROTOCOLO, datetime.now().astimezone()), bruto={"cStat": "100"}
		)

	transmitir_cte = transmitir_mdfe = transmitir

	def consultar(self, chave):
		self.perguntadas.append(chave)
		resposta = self.consultas.pop(0)

		if isinstance(resposta, Exception):
			raise resposta

		return resposta


class Repeticao:
	"""As mesmas provas para os quatro documentos. Cada classe diz o módulo, o documento e como emitir."""

	modulo = ""
	doctype = "Sales Invoice"

	def setUp(self):
		super().setUp()
		Sefaz.roteiro, Sefaz.consultas, Sefaz.enviadas, Sefaz.perguntadas = [], [], [], []
		Sefaz.observar = None
		trecho = mock.patch(f"erpnext_brasil.integracao.{self.modulo}.TransporteSefaz", Sefaz)
		trecho.start()
		self.addCleanup(trecho.stop)
		self.nome = self._documento()
		frappe.db.commit()

	def _emitir(self, *roteiro, consultas=()):
		Sefaz.roteiro, Sefaz.consultas = list(roteiro), list(consultas)

		return self.emitir(self.nome)

	def _falhar(self, *roteiro, consultas=()):
		self.assertRaises(frappe.ValidationError, self._emitir, *roteiro, consultas=consultas)
		# O que a requisição desfaz ao terminar em erro.
		frappe.db.rollback()

	def _tentativas(self) -> list:
		return frappe.get_all(
			"Transmissao Fiscal",
			{"documento": self.nome, "tipo": "Autorização"},
			CAMPOS,
			order_by="creation asc, name asc",
		)

	def _chave(self) -> str:
		return frappe.db.get_value(self.doctype, self.nome, "br_chave_acesso")

	def test_repetir_adota_a_nota_que_a_sefaz_ja_autorizou(self):
		self._falhar(QUEDA)
		(pendente,) = self._tentativas()
		self._emitir(consultas=[CONSTA])

		(tentativa,) = self._tentativas()
		self.assertEqual(len(Sefaz.enviadas), 1, "enviou uma segunda nota")
		self.assertEqual((tentativa.situacao, tentativa.protocolo), ("Autorizado", PROTOCOLO))
		self.assertEqual({self._chave(), tentativa.chave_acesso}, {pendente.chave_acesso})
		self.assertFalse(tentativa.arvore_enviada, "a cópia para reenvio ficou guardada sem necessidade")

	def test_o_que_nao_consta_e_reenviado_identico(self):
		self._falhar(QUEDA)
		self._emitir(AUTORIZA, consultas=[NAO_CONSTA])

		primeira, segunda = Sefaz.enviadas
		self.assertEqual(primeira, segunda, "a nota reenviada tem outra chave ou outra assinatura")
		(tentativa,) = self._tentativas()
		self.assertEqual((tentativa.situacao, tentativa.chave_acesso), ("Autorizado", self._chave()))

	def test_a_duplicidade_vira_consulta_e_nao_recusa(self):
		"""A primeira ainda estava na fila da SEFAZ quando a consulta disse que não constava."""
		self._falhar(QUEDA)
		self._emitir(DUPLICADA, consultas=[NAO_CONSTA, CONSTA])

		self.assertEqual([t.situacao for t in self._tentativas()], ["Autorizado"])

	def test_sem_saber_da_anterior_nada_e_enviado(self):
		self._falhar(QUEDA)

		for consulta in (
			QUEDA,
			ResultadoConsulta("656", "Consumo indevido"),
			ResultadoConsulta("100", "Sem protocolo"),
		):
			with self.subTest(consulta=str(consulta)):
				self._falhar(consultas=[consulta])
				self.assertEqual([t.situacao for t in self._tentativas()], ["Pendente"])

		self.assertEqual(len(Sefaz.enviadas), 1)
		self.assertFalse(self._chave())

	def test_a_recusada_no_reenvio_da_lugar_a_uma_nota_nova_com_o_mesmo_numero(self):
		self._falhar(QUEDA)
		self._emitir(RECUSA, AUTORIZA, consultas=[NAO_CONSTA])

		antiga, nova = self._tentativas()
		self.assertEqual((antiga.situacao, nova.situacao), ("Rejeitado", "Autorizado"))
		self.assertEqual(antiga.chave_acesso[25:34], nova.chave_acesso[25:34], "consumiu outro número")
		self.assertEqual(self._chave(), nova.chave_acesso)

	def test_o_servidor_que_cai_durante_o_envio_deixa_a_tentativa(self):
		"""A queda é uma exceção que ninguém trata, seguida do que o banco faz sozinho: desfazer."""
		with self.assertRaises(MemoryError):
			self._emitir(MemoryError())

		frappe.db.rollback()
		(tentativa,) = self._tentativas()
		self.assertEqual(tentativa.situacao, "Pendente")
		self.assertIn(tentativa.chave_acesso, tentativa.xml_enviado)

		self._emitir(consultas=[CONSTA])
		self.assertEqual(self._chave(), tentativa.chave_acesso)

	def test_durante_o_envio_a_tentativa_ja_esta_no_banco_e_o_documento_travado(self):
		visto = {}

		def observar():
			with outra_conexao():
				visto["situacoes"] = [t.situacao for t in self._tentativas()]
				visto["livre"] = conexao_consegue_travar(self.doctype, self.nome)

		Sefaz.observar = staticmethod(observar)
		self._emitir(AUTORIZA)

		self.assertEqual(visto, {"situacoes": ["Pendente"], "livre": False})

	def test_o_que_nem_saiu_nao_deixa_tentativa(self):
		with self.assertRaises((NadaEnviado, frappe.ValidationError)):
			self._emitir(NadaEnviado("sem endereço"))

		frappe.db.rollback()
		self.assertEqual(self._tentativas(), [])

	def test_a_tentativa_antiga_sem_a_nota_guardada_e_encerrada(self):
		"""As pendentes gravadas antes desta versão."""
		self._falhar(QUEDA)
		frappe.db.set_value("Transmissao Fiscal", self._tentativas()[0].name, "arvore_enviada", "")
		frappe.db.commit()
		self._emitir(AUTORIZA, consultas=[NAO_CONSTA])

		self.assertEqual([t.situacao for t in self._tentativas()], ["Rejeitado", "Autorizado"])

	def test_autorizada_e_cancelada_por_fora_registra_os_dois_fatos(self):
		self._falhar(QUEDA)
		self._falhar(consultas=[ResultadoConsulta("101", "Cancelada", "101", PROTOCOLO)])

		registros = frappe.get_all("Transmissao Fiscal", {"documento": self.nome}, ["tipo", "situacao"])
		self.assertEqual(
			{(r.tipo, r.situacao) for r in registros},
			{("Autorização", "Autorizado"), ("Cancelamento", "Cancelado")},
		)
		self.assertEqual(len(Sefaz.enviadas), 1)


def sem_os_testes_da_mae(classe) -> dict:
	return {nome: None for nome in dir(classe) if nome.startswith("test_")}


class TestNfe(Repeticao, nfe.TestEmissaoNfe):
	modulo = "emissao_nfe"
	locals().update(
		{n: v for n, v in sem_os_testes_da_mae(nfe.TestEmissaoNfe).items() if not hasattr(Repeticao, n)}
	)

	def _documento(self):
		return self.fatura

	def emitir(self, nome):
		return emitir_nfe("Sales Invoice", nome)


class TestNfce(Repeticao, nfce.TestEmissaoNfce):
	modulo = "emissao_nfe"
	locals().update(
		{n: v for n, v in sem_os_testes_da_mae(nfce.TestEmissaoNfce).items() if not hasattr(Repeticao, n)}
	)

	def _documento(self):
		# Com ela ligada, a falta de resposta emite outra nota: é o caso de `test_contingencia_nfce`.
		self._cadastro("Company", MATRIZ, br_contingencia_nfce=0)

		return self._venda()

	def emitir(self, nome):
		return emitir_nfce(nome)

	def test_a_nfce_sem_resposta_nao_vira_nfe(self):
		self._falhar(QUEDA)

		with self.assertRaisesRegex(frappe.ValidationError, "duas vezes"):
			emitir_nfe("Sales Invoice", self.nome)

		self.assertEqual(len(Sefaz.enviadas), 1)


class TestCte(Repeticao, cte.TestEmissaoCte):
	modulo = "emissao_cte"
	locals().update(
		{n: v for n, v in sem_os_testes_da_mae(cte.TestEmissaoCte).items() if not hasattr(Repeticao, n)}
	)

	def _documento(self):
		return self._fatura().name

	def emitir(self, nome):
		return emitir_cte("Sales Invoice", nome)


class TestMdfe(Repeticao, mdfe.TestEmissaoMdfe):
	modulo = "emissao_mdfe"
	doctype = "Shipment"
	locals().update(
		{n: v for n, v in sem_os_testes_da_mae(mdfe.TestEmissaoMdfe).items() if not hasattr(Repeticao, n)}
	)

	def _documento(self):
		return self._shipment().name

	def emitir(self, nome):
		return emitir_mdfe("Shipment", nome)
