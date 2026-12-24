# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NFC-e quando a SEFAZ cai, num site real e com transporte falso: nada é enviado à SEFAZ.

Teste-âncora: `test_a_fila_transmite_a_mesma_nota_do_cupom_uma_vez_so`. O cupom já está com o consumidor: outra chave,
outro XML ou uma segunda emissão seriam outro documento.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from rq.timeouts import JobTimeoutException

from erpnext_brasil.fiscal.codigos_de_erro import DOCUMENTO_CONTINGENCIA_INDISPONIVEL_PARA_PESSOA_FISICA
from erpnext_brasil.fiscal.disjuntor import PAUSA, Disjuntor
from erpnext_brasil.fiscal.documento.porta import (
	Autorizacao,
	RespostaTransmissao,
	ResultadoConsulta,
	ResultadoInutilizacao,
	SefazSemResposta,
)
from erpnext_brasil.fiscal.documento.serializacao import de_json, para_xml
from erpnext_brasil.integracao import (
	contingencia_nfce,
	disjuntor_sefaz,
	fila_nfce,
	inutilizacao_fiscal,
	primeira_nota_nfce,
)
from erpnext_brasil.integracao.certificado_a1 import ambiente_sefaz_da_empresa
from erpnext_brasil.integracao.consumo_indevido import BloqueadoPorConsumoIndevido
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.regeracao_nfce import gerar_de_novo
from erpnext_brasil.integracao.serie_fiscal import numeros_fechados
from erpnext_brasil.integracao.situacao_fiscal import situacao_fiscal
from erpnext_brasil.tests_bench import test_emissao_nfce as caixa
from erpnext_brasil.tests_bench import test_emissao_nfe as base
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ

MODULOS_COBERTOS = (
	"contingencia_nfce",
	"disjuntor_sefaz",
	"fila_nfce",
	"primeira_nota_nfce",
	"regeracao_nfce",
	"situacao_fiscal",
)

PENDENCIA = contingencia_nfce.DOCTYPE
SERIE = f"{MATRIZ}-65-2"
JUSTIFICATIVA = "Substituída pela nota emitida em contingência"
CAMPOS = [
	"name",
	"situacao",
	"primeira_nota",
	"chave_primeira",
	"protocolo",
	"tentativas",
	"exige_tratamento",
	"nota",
]
NAO_CONSTA = ResultadoConsulta("217", "Não consta")
FORA_DO_AR = SefazSemResposta("tempo esgotado")


def _autorizada(codigo: str = "100", protocolo: str = "111260000000009") -> RespostaTransmissao:
	autorizacao = Autorizacao(protocolo, datetime.now().astimezone(), "")

	return RespostaTransmissao(codigo=codigo, mensagem="Autorizado", autorizacao=autorizacao)


EVENTO_ASSINADO = "<evento>assinado</evento>"


class Sefaz:
	"""O que a SEFAZ responde a cada operação. Exceção é levantada; o resto, devolvido."""

	ao_assinar = None

	def __init__(self, **respostas):
		self.respostas = respostas
		self.chamadas: list[tuple] = []

	def _responder(self, operacao, *dados):
		self.chamadas.append((operacao, *dados))
		resposta = self.respostas[operacao]

		if isinstance(resposta, Exception):
			raise resposta

		return resposta

	def transmitir(self, nota):
		return self._responder("transmitir", para_xml(nota))

	def consultar(self, chave):
		return self._responder("consultar", chave)

	def cancelar(self, chave, protocolo, justificativa, substituta=""):
		self.ao_assinar(EVENTO_ASSINADO)

		return self._responder("cancelar", chave, protocolo, substituta)

	def inutilizar(self, **faixa):
		return self._responder("inutilizar", faixa["numero_inicial"], faixa["numero_final"])

	@property
	def operacoes(self) -> list[str]:
		return [chamada[0] for chamada in self.chamadas]


class TestContingenciaNfce(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		caixa.TestEmissaoNfce.setUpClass()
		cls.caixa = caixa.TestEmissaoNfce.caixa

	def setUp(self):
		caixa.TestEmissaoNfce.setUp(self)
		assinatura = {"SignedInfo": {"Reference": {"DigestValue": "MDEyMzQ1Njc4OTAxMjM0NTY3ODk="}}}
		self._trocar(
			"erpnext_brasil.integracao.emissao_nfe.assinar_nfe",
			lambda arvore, assinador: {"NFe": {**arvore["NFe"], "Signature": assinatura}},
		)
		# A regeração lê o CSC por conta própria; o do caixa só vale para `emissao_nfce`.
		self._trocar(
			"erpnext_brasil.integracao.regeracao_nfce.csc_da_empresa", lambda company: ("000001", "SEGREDO")
		)
		self.avisos = mock.Mock()
		self._trocar("erpnext_brasil.integracao.fila_nfce.notificar_responsaveis", self.avisos)
		caixa.TestEmissaoNfce._cadastro(self, "Company", MATRIZ, br_contingencia_nfce=1)
		frappe.db.commit()
		# Uma queda simulada por um teste não pode mandar a venda do seguinte direto para a contingência.
		self.disjuntor = (MATRIZ, ambiente_sefaz_da_empresa(MATRIZ))
		disjuntor_sefaz.esquecer(*self.disjuntor)
		self.addCleanup(disjuntor_sefaz.esquecer, *self.disjuntor)

	def tearDown(self):
		# Antes: ela começa por um `rollback`, que desfaria as exclusões daqui.
		caixa.TestEmissaoNfce.tearDown(self)

		for venda in self.vendas:
			frappe.db.delete(PENDENCIA, {"documento": venda})

		frappe.db.delete("Transmissao Fiscal", {"documento": SERIE, "justificativa": JUSTIFICATIVA})
		frappe.db.commit()

	def _trocar(self, alvo: str, substituto) -> None:
		trecho = mock.patch(alvo, substituto)
		trecho.start()
		self.addCleanup(trecho.stop)

	def _venda(self) -> str:
		return caixa.TestEmissaoNfce._venda(self)

	def _emitir_com(self, resultado, venda: str = "") -> tuple[str, dict]:
		"""Emite com a SEFAZ devolvendo (ou levantando) `resultado` na transmissão normal."""
		venda = venda or self._venda()
		falso = mock.Mock(side_effect=resultado if isinstance(resultado, Exception) else [resultado])

		with mock.patch.object(base.TransporteFalso, "transmitir", falso):
			return venda, emitir_nfce(venda)

	def _em_contingencia(self) -> tuple[str, dict]:
		return self._emitir_com(FORA_DO_AR)

	def _pendencia(self, venda: str):
		"""Relida do banco, e não do objeto que a gravou."""
		(pendencia,) = frappe.get_all(PENDENCIA, {"documento": venda}, CAMPOS)

		return pendencia

	def _transmissoes(self, venda: str) -> list[str]:
		return frappe.get_all("Transmissao Fiscal", {"documento": venda}, pluck="situacao")

	@contextmanager
	def _sefaz(self, **respostas):
		sefaz = Sefaz(**respostas)

		@contextmanager
		def abrir(*_args):
			yield sefaz

		with (
			mock.patch.object(fila_nfce, "abrir_transporte", abrir),
			mock.patch.object(primeira_nota_nfce, "abrir_transporte", abrir),
			mock.patch.object(inutilizacao_fiscal, "_transporte", abrir),
		):
			yield sefaz

	def _rodar(self, agora=None, **respostas) -> Sefaz:
		with self._sefaz(**respostas) as sefaz:
			fila_nfce.processar_pendencias(agora)

		frappe.db.rollback()  # O que não foi gravado com `commit` some aqui, e o teste percebe.

		return sefaz

	def test_queda_da_sefaz_emite_com_numero_novo_e_guarda_a_pendencia(self):
		venda, resultado = self._em_contingencia()
		frappe.db.rollback()
		campos = ["br_chave_acesso", "br_numero_nfce"]
		gravada = frappe.db.get_value("Sales Invoice", venda, campos, as_dict=True)
		chave = gravada.br_chave_acesso
		pendencia = self._pendencia(venda)
		nota = de_json(pendencia.nota)["NFe"]
		ide = nota["infNFe"]["ide"]

		self.assertEqual(resultado["situacao"], contingencia_nfce.SITUACAO_CONTINGENCIA)
		self.assertEqual((resultado["chave_acesso"], pendencia.name), (chave, chave))
		self.assertEqual((ide["tpEmis"], chave[34]), ("9", "9"))
		self.assertEqual(ide["dhCont"], ide["dhEmi"])
		self.assertEqual(ide["xJust"], contingencia_nfce.JUSTIFICATIVA)
		self.assertEqual(int(chave[25:34]), int(pendencia.chave_primeira[25:34]) + 1, "reusou o número")
		self.assertEqual(int(gravada.br_numero_nfce), int(chave[25:34]))
		self.assertEqual(nota["infNFeSupl"]["qrCode"].texto.split("?p=")[1].count("|"), 7)
		self.assertEqual(
			frappe.get_all("Transmissao Fiscal", {"documento": venda}, ["chave_acesso", "situacao"]),
			[{"chave_acesso": pendencia.chave_primeira, "situacao": "Pendente"}],
		)

	def test_servico_paralisado_tambem_abre_a_contingencia(self):
		venda, _ = self._emitir_com(RespostaTransmissao(codigo="108", mensagem="Serviço Paralisado"))

		self.assertEqual(self._pendencia(venda).situacao, "Pendente")

	def test_recusa_bloqueio_e_defeito_nosso_nao_abrem_contingencia(self):
		for resultado in (
			RespostaTransmissao(codigo="225", mensagem="Falha de schema"),
			RespostaTransmissao(codigo="656", mensagem="Consumo indevido"),
			BloqueadoPorConsumoIndevido("bloqueado"),
			OSError("certificado recusado"),
		):
			with self.subTest(resultado=resultado):
				venda = self._venda()

				with self.assertRaises((frappe.ValidationError, OSError)):
					self._emitir_com(resultado, venda)

				frappe.db.rollback()
				self.assertFalse(frappe.db.exists(PENDENCIA, {"documento": venda}))
				self.assertFalse(frappe.db.get_value("Sales Invoice", venda, "br_chave_acesso"))

	def test_desligada_na_empresa_a_falta_de_resposta_e_erro(self):
		caixa.TestEmissaoNfce._cadastro(self, "Company", MATRIZ, br_contingencia_nfce=0)
		venda = self._venda()

		with self.assertRaisesRegex(frappe.ValidationError, "sem resposta"):
			self._emitir_com(FORA_DO_AR, venda)

		frappe.db.rollback()
		self.assertFalse(frappe.db.exists(PENDENCIA, {"documento": venda}))
		self.assertEqual(self._transmissoes(venda), ["Pendente"])

	def test_emitente_com_cpf_e_recusado(self):
		venda = self._venda()
		self._trocar("erpnext_brasil.integracao.contingencia_nfce.limpar", lambda valor: "0" * 11)

		with self.assertRaises(frappe.ValidationError) as contexto:
			self._emitir_com(FORA_DO_AR, venda)

		codigo = str(DOCUMENTO_CONTINGENCIA_INDISPONIVEL_PARA_PESSOA_FISICA)
		self.assertIn(codigo, str(contexto.exception))

	def test_se_a_pendencia_nao_grava_a_nota_nao_sai_e_a_venda_fica(self):
		venda = self._venda()
		antes = int(frappe.db.get_value("Numeracao Fiscal", SERIE, "ultimo_numero") or 0)

		with (
			mock.patch.object(contingencia_nfce, "para_json", side_effect=RuntimeError("disco cheio")),
			self.assertRaises(RuntimeError),
		):
			self._emitir_com(FORA_DO_AR, venda)

		frappe.db.rollback()
		gravada = frappe.db.get_value("Sales Invoice", venda, ["docstatus", "br_chave_acesso"], as_dict=True)
		self.assertEqual((gravada.docstatus, gravada.br_chave_acesso or ""), (1, ""))
		self.assertEqual(self._transmissoes(venda), ["Pendente"])
		# Só o número da primeira nota foi consumido: o da contingência voltou.
		self.assertEqual(frappe.db.get_value("Numeracao Fiscal", SERIE, "ultimo_numero"), antes + 1)

	def _sem_resposta_e_sem_contingencia(self) -> tuple[str, str]:
		"""A primeira nota ficou sem resposta, e a contingência não chegou a ser gravada."""
		venda = self._venda()

		with (
			mock.patch.object(contingencia_nfce, "para_json", side_effect=RuntimeError("disco cheio")),
			self.assertRaises(RuntimeError),
		):
			self._emitir_com(FORA_DO_AR, venda)

		frappe.db.rollback()

		return venda, frappe.db.get_value("Transmissao Fiscal", {"documento": venda}, "chave_acesso")

	def _consultando(self, resposta):
		falso = mock.Mock(side_effect=[resposta])

		return mock.patch.object(base.TransporteFalso, "consultar", falso, create=True)

	def test_repetir_a_venda_adota_a_primeira_nota_se_ela_foi_autorizada(self):
		venda, primeira = self._sem_resposta_e_sem_contingencia()

		with self._consultando(ResultadoConsulta("100", "Autorizado", "100", "111260000000077")):
			resultado = emitir_nfce(venda)

		self.assertEqual((resultado["chave_acesso"], resultado["protocolo"]), (primeira, "111260000000077"))
		self.assertFalse(frappe.db.exists(PENDENCIA, {"documento": venda}))
		self.assertEqual(self._transmissoes(venda), ["Autorizado"])

	def test_repetir_a_venda_com_a_sefaz_ainda_fora_vai_para_a_contingencia_com_a_primeira_chave(self):
		venda, primeira = self._sem_resposta_e_sem_contingencia()

		with self._consultando(FORA_DO_AR):
			emitir_nfce(venda)

		self.assertEqual(self._pendencia(venda).chave_primeira, primeira)
		self.assertEqual(self._transmissoes(venda), ["Pendente"])

	def test_venda_em_contingencia_nao_emite_de_novo(self):
		venda, _ = self._em_contingencia()

		for emitir in (lambda: emitir_nfce(venda), lambda: emitir_nfe("Sales Invoice", venda)):
			with self.assertRaises(frappe.ValidationError):
				emitir()

		self.assertEqual(situacao_fiscal("Sales Invoice", venda)["contingencia"].situacao, "Pendente")

	def test_a_fila_transmite_a_mesma_nota_do_cupom_uma_vez_so(self):
		venda, resultado = self._em_contingencia()
		guardada = para_xml(de_json(self._pendencia(venda).nota))
		respostas = {"transmitir": _autorizada(), "consultar": NAO_CONSTA}
		primeira, segunda = self._rodar(**respostas), self._rodar(**respostas)
		pendencia = self._pendencia(venda)
		tela = situacao_fiscal("Sales Invoice", venda)

		self.assertEqual(
			primeira.chamadas, [("transmitir", guardada), ("consultar", pendencia.chave_primeira)]
		)
		self.assertEqual(segunda.chamadas, [])
		self.assertEqual((pendencia.situacao, pendencia.protocolo), ("Autorizada", "111260000000009"))
		self.assertEqual((tela["situacao"], tela["chave_acesso"]), ("Autorizado", resultado["chave_acesso"]))
		self.assertEqual(tela["protocolo"], "111260000000009")

	def test_resposta_perdida_e_descoberta_pela_consulta(self):
		venda, _ = self._em_contingencia()
		self._rodar(transmitir=FORA_DO_AR)
		pendencia = self._pendencia(venda)
		self.assertEqual((pendencia.situacao, pendencia.tentativas), ("Pendente", 1))

		sefaz = self._rodar(consultar=ResultadoConsulta("100", "Autorizado", "100", "111260000000077"))

		self.assertNotIn("transmitir", sefaz.operacoes)
		self.assertEqual(self._pendencia(venda).protocolo, "111260000000077")

	def test_recusada_e_denegada_pedem_uma_pessoa_e_saem_da_fila(self):
		for resposta, situacao in (
			(RespostaTransmissao(codigo="225", mensagem="Falha de schema"), "Rejeitada"),
			(RespostaTransmissao(codigo="302", mensagem="Uso denegado", denegado=True), "Denegada"),
		):
			with self.subTest(situacao=situacao):
				self.avisos.reset_mock()
				venda, _ = self._em_contingencia()
				self._rodar(transmitir=resposta, consultar=NAO_CONSTA)
				pendencia = self._pendencia(venda)

				self.assertEqual((pendencia.situacao, pendencia.exige_tratamento), (situacao, 1))
				self.assertIn("Recusadas", self.avisos.call_args.args[2])
				self.assertEqual(self._rodar(transmitir=resposta, consultar=NAO_CONSTA).chamadas, [])

	def test_aviso_que_nao_saiu_vai_na_rodada_seguinte(self):
		self._em_contingencia()
		recusa = {"transmitir": RespostaTransmissao(codigo="225", mensagem="Falha"), "consultar": NAO_CONSTA}
		self.avisos.side_effect = RuntimeError("banco fora")

		with self.assertRaises(RuntimeError):
			self._rodar(**recusa)

		frappe.db.rollback()
		self.avisos.reset_mock(side_effect=True)

		for _ in range(2):
			self._rodar(**recusa)

		self.avisos.assert_called_once()
		self.assertIn("Recusadas", self.avisos.call_args.args[2])
		self.assertIn("Inutilizar o número", self.avisos.call_args.args[2])

	def test_sefaz_fora_do_ar_interrompe_a_rodada_da_empresa(self):
		"""Trinta notas a trinta segundos cada estourariam o tempo da tarefa agendada."""
		vendas = [self._em_contingencia()[0] for _ in range(2)]

		for falha in (FORA_DO_AR, BloqueadoPorConsumoIndevido("bloqueado")):
			with self.subTest(falha=type(falha).__name__):
				self.assertEqual(len(self._rodar(transmitir=falha, consultar=falha).chamadas), 1)

		self.assertEqual({self._pendencia(venda).situacao for venda in vendas}, {"Pendente"})

	def test_nota_com_defeito_nao_segura_as_outras(self):
		vendas = [self._em_contingencia()[0] for _ in range(2)]
		defeito = {"nota": "{", "emitida_em": "2026-01-01"}
		frappe.db.set_value(PENDENCIA, self._pendencia(vendas[0]).name, defeito)
		frappe.db.commit()
		self._rodar(transmitir=_autorizada(), consultar=NAO_CONSTA)

		self.assertEqual([self._pendencia(v).situacao for v in vendas], ["Pendente", "Autorizada"])

	def test_o_limite_de_tempo_da_tarefa_encerra_a_rodada_e_fica_registrado(self):
		vendas = [self._em_contingencia()[0] for _ in range(2)]

		with self._sefaz(transmitir=JobTimeoutException("tempo")) as sefaz:
			with self.assertRaises(JobTimeoutException):
				fila_nfce.processar_pendencias()

		frappe.db.rollback()
		titulo = f"NFC-e em contingência: tempo esgotado em {self._pendencia(vendas[0]).name}"

		self.assertEqual(sefaz.operacoes, ["transmitir"], "engoliu o limite e seguiu para a outra nota")
		self.assertTrue(frappe.db.exists("Error Log", {"method": titulo}))

	def test_rodada_sem_tempo_nao_comeca_outra_nota_mas_avisa_o_prazo(self):
		venda, _ = self._em_contingencia()
		self._trocar("erpnext_brasil.integracao.fila_nfce.TEMPO_DA_RODADA", 0)
		sefaz = self._rodar(agora=frappe.utils.now_datetime() + timedelta(hours=25))

		self.assertEqual(sefaz.chamadas, [])
		self.assertEqual(self._pendencia(venda).situacao, "Pendente")
		self.assertIn("24 horas", str(self.avisos.call_args_list))

	def test_prazo_vencido_avisa_uma_vez_e_continua_na_fila(self):
		venda, _ = self._em_contingencia()
		agora = frappe.utils.now_datetime()

		self._rodar(agora + timedelta(hours=23), transmitir=FORA_DO_AR, consultar=FORA_DO_AR)
		self.avisos.assert_not_called()

		for _ in range(2):
			self._rodar(agora + timedelta(hours=25), transmitir=FORA_DO_AR, consultar=FORA_DO_AR)

		self.avisos.assert_called_once()
		self.assertIn("24 horas", self.avisos.call_args.args[2])
		self.assertEqual(self._pendencia(venda).situacao, "Pendente")

	def test_resumo_diz_quantas_e_desde_quando(self):
		self.assertEqual(fila_nfce.resumo_de_pendencias()["pendentes"], 0)
		venda, _ = self._em_contingencia()
		self._em_contingencia()
		antiga = frappe.utils.now_datetime().replace(microsecond=0) - timedelta(hours=30)
		frappe.db.set_value(PENDENCIA, self._pendencia(venda).name, "emitida_em", antiga)

		self.assertEqual(
			fila_nfce.resumo_de_pendencias(), {"pendentes": 2, "mais_antiga": antiga, "vencidas": 1}
		)

	def test_primeira_nota_autorizada_e_cancelada_por_substituicao(self):
		venda, resultado = self._em_contingencia()
		consta = ResultadoConsulta("100", "Autorizado", "100", "111260000000001")
		self._rodar(transmitir=_autorizada(), consultar=consta)
		pendencia = self._pendencia(venda)
		self.assertEqual(pendencia.primeira_nota, "Cancelar na SEFAZ")
		self.assertIn("Cancelar na SEFAZ", self.avisos.call_args.args[2])

		with self._sefaz(cancelar=_autorizada("135")) as sefaz:
			primeira_nota_nfce.resolver_primeira_nota(pendencia.name, JUSTIFICATIVA)

		self.assertEqual(
			sefaz.chamadas,
			[("cancelar", pendencia.chave_primeira, "111260000000001", resultado["chave_acesso"])],
		)
		self.assertEqual(self._pendencia(venda).primeira_nota, "Resolvida")
		self.assertEqual(situacao_fiscal("Sales Invoice", venda)["situacao"], "Autorizado")

		with self.assertRaises(frappe.ValidationError):
			primeira_nota_nfce.resolver_primeira_nota(pendencia.name, JUSTIFICATIVA)

	def test_cancelamento_recusado_deixa_rastro_e_a_pendencia_aberta(self):
		venda, _ = self._em_contingencia()
		self._rodar(transmitir=_autorizada(), consultar=ResultadoConsulta("100", "Autorizado", "100", "1"))
		pendencia = self._pendencia(venda)

		with (
			self._sefaz(cancelar=RespostaTransmissao(codigo="501", mensagem="Fora do prazo")),
			self.assertRaisesRegex(frappe.ValidationError, "501"),
		):
			primeira_nota_nfce.resolver_primeira_nota(pendencia.name, JUSTIFICATIVA)

		frappe.db.rollback()
		self.assertEqual(self._pendencia(venda).primeira_nota, "Cancelar na SEFAZ")
		self.assertEqual(self._cancelamento(pendencia), ("Rejeitado", "501", EVENTO_ASSINADO))

	def _cancelamento(self, pendencia) -> tuple:
		"""O único registro de cancelamento da primeira nota."""
		filtros = {"chave_acesso": pendencia.chave_primeira, "tipo": "Cancelamento"}
		campos = ["situacao", "codigo_status", "xml_enviado"]
		(registro,) = frappe.get_all("Transmissao Fiscal", filtros, campos)

		return registro.situacao, registro.codigo_status or "", registro.xml_enviado

	def test_cancelamento_sem_resposta_volta_a_consultar_a_primeira_nota(self):
		"""Aceito sem a resposta chegar, o cancelamento repetido seria recusado, e a pendência nunca fecharia."""
		venda, _ = self._em_contingencia()
		self._rodar(transmitir=_autorizada(), consultar=ResultadoConsulta("100", "Autorizado", "100", "1"))
		pendencia = self._pendencia(venda)

		with self._sefaz(cancelar=FORA_DO_AR), self.assertRaisesRegex(frappe.ValidationError, "sem resposta"):
			primeira_nota_nfce.resolver_primeira_nota(pendencia.name, JUSTIFICATIVA)

		frappe.db.rollback()
		self.assertEqual(self._pendencia(venda).primeira_nota, "A consultar")
		self.assertEqual(self._cancelamento(pendencia), ("Pendente", "", EVENTO_ASSINADO))

		self._rodar(consultar=ResultadoConsulta("101", "Cancelada", "101", "1"))
		self.assertEqual(self._pendencia(venda).primeira_nota, "Resolvida")
		self.assertEqual(self._cancelamento(pendencia), ("Cancelado", "101", EVENTO_ASSINADO))

	def test_primeira_nota_que_nao_consta_tem_o_numero_inutilizado(self):
		venda, resultado = self._em_contingencia()
		self._rodar(transmitir=_autorizada(), consultar=NAO_CONSTA)
		pendencia = self._pendencia(venda)
		numero = int(pendencia.chave_primeira[25:34])
		homologada = ResultadoInutilizacao("102", "Inutilização homologada", True, "111260000000003")

		with self._sefaz(inutilizar=homologada) as sefaz:
			primeira_nota_nfce.resolver_primeira_nota(pendencia.name, JUSTIFICATIVA)

		self.assertEqual(sefaz.chamadas, [("inutilizar", str(numero), str(numero))])
		self.assertEqual(self._pendencia(venda).primeira_nota, "Resolvida")
		self.assertLessEqual(
			{numero, int(resultado["chave_acesso"][25:34])}, numeros_fechados(MATRIZ, "65", "2", SERIE)
		)

	def test_o_numero_do_cupom_nao_pode_ser_inutilizado_enquanto_pendente(self):
		_, resultado = self._em_contingencia()
		numero = int(resultado["chave_acesso"][25:34])

		with self._sefaz() as sefaz, self.assertRaises(frappe.ValidationError):
			inutilizacao_fiscal.inutilizar_faixa(SERIE, numero, numero, JUSTIFICATIVA)

		self.assertEqual(sefaz.chamadas, [])

	def _rejeitada(self) -> tuple[str, dict]:
		venda, resultado = self._em_contingencia()
		self._rodar(transmitir=RespostaTransmissao("778", "NCM inexistente"), consultar=NAO_CONSTA)
		self.assertEqual(self._pendencia(venda).situacao, "Rejeitada")

		return venda, resultado

	def test_rejeitada_e_gerada_de_novo_com_a_mesma_chave_e_autorizada(self):
		venda, resultado = self._rejeitada()
		original = de_json(self._pendencia(venda).nota)["NFe"]["infNFe"]
		caixa.TestEmissaoNfce._cadastro(self, "Item", ITEM, br_ncm="22021000")

		gerar_de_novo(self._pendencia(venda).name)
		frappe.db.commit()
		pendencia = self._pendencia(venda)
		corrigida = de_json(pendencia.nota)["NFe"]
		inf = corrigida["infNFe"]

		self.assertEqual((pendencia.situacao, pendencia.exige_tratamento), ("Pendente", 0))
		self.assertEqual((inf["@Id"], inf["ide"]), (original["@Id"], original["ide"]))
		ncm = [nota["det"][0]["prod"]["NCM"] for nota in (original, inf)]
		self.assertEqual(ncm, ["22030000", "22021000"])
		self.assertIn(resultado["chave_acesso"], str(corrigida["infNFeSupl"]["qrCode"]))

		sefaz = self._rodar(transmitir=_autorizada(), consultar=NAO_CONSTA)
		(transmitida,) = [c[1] for c in sefaz.chamadas if c[0] == "transmitir"]
		self.assertIn("22021000", transmitida)
		self.assertEqual(self._pendencia(venda).situacao, "Autorizada")
		self.assertEqual(situacao_fiscal("Sales Invoice", venda)["situacao"], "Autorizado")

	def test_correcao_que_muda_o_consumidor_e_recusada(self):
		venda, _resultado = self._rejeitada()
		guardada = self._pendencia(venda).nota
		outro = {"tax_id": "529.982.247-25"}
		caixa.TestEmissaoNfce._cadastro(self, "Customer", caixa.CONSUMIDOR, **outro)

		with self.assertRaisesRegex(frappe.ValidationError, "o destinatário"):
			gerar_de_novo(self._pendencia(venda).name)

		frappe.db.rollback()
		pendencia = self._pendencia(venda)
		self.assertEqual((pendencia.nota, pendencia.situacao), (guardada, "Rejeitada"))

	def test_so_a_rejeitada_e_gerada_de_novo(self):
		venda, _resultado = self._em_contingencia()

		with self.assertRaisesRegex(frappe.ValidationError, "Só a nota rejeitada"):
			gerar_de_novo(self._pendencia(venda).name)

	def _derrubar(self) -> int:
		"""Duas vendas sem resposta abrem o disjuntor. Devolve o último número usado na série."""
		for _ in range(2):
			self._em_contingencia()

		return self._ultimo_numero()

	def _ultimo_numero(self) -> int:
		return int(frappe.db.get_value("Numeracao Fiscal", SERIE, "ultimo_numero"))

	def _emitir_contando(self, resultado, venda: str = "") -> tuple[str, dict, int]:
		"""Emite e conta quantas vezes a SEFAZ foi procurada."""
		venda = venda or self._venda()
		falso = mock.Mock(side_effect=[resultado])

		with mock.patch.object(base.TransporteFalso, "transmitir", falso):
			emitida = emitir_nfce(venda)

		frappe.db.rollback()

		return venda, emitida, falso.call_count

	def test_com_a_sefaz_fora_a_venda_nao_espera_nem_deixa_nota_que_nao_houve(self):
		ultimo = self._derrubar()
		venda, resultado, chamadas = self._emitir_contando(_autorizada())
		pendencia = self._pendencia(venda)
		ide = de_json(pendencia.nota)["NFe"]["infNFe"]["ide"]

		self.assertEqual((chamadas, resultado["situacao"]), (0, contingencia_nfce.SITUACAO_CONTINGENCIA))
		self.assertEqual(self._ultimo_numero(), ultimo + 1, "consumiu número de nota que não existe")
		self.assertEqual((pendencia.chave_primeira or "", pendencia.primeira_nota), ("", "Não houve"))
		self.assertEqual(self._transmissoes(venda), [], "registrou transmissão que não aconteceu")
		self.assertEqual(ide["xJust"], contingencia_nfce.JUSTIFICATIVA_SEM_TENTAR)
		self.assertIn("direto em contingência", frappe.db.get_value(PENDENCIA, pendencia.name, "mensagem"))

		for anterior in self.vendas[:-1]:
			frappe.db.delete(PENDENCIA, {"documento": anterior})

		self.assertEqual(self._rodar(transmitir=_autorizada()).operacoes, ["transmitir"])
		self.assertEqual(self._pendencia(venda).situacao, "Autorizada")
		self.assertEqual(situacao_fiscal("Sales Invoice", venda)["situacao"], "Autorizado")

	def test_acabada_a_pausa_uma_venda_procura_a_sefaz_e_normaliza_as_outras(self):
		self._derrubar()
		disjuntor_sefaz._gravar(*self.disjuntor, Disjuntor(2, frappe.utils.now_datetime() - PAUSA))

		for _ in range(2):
			_venda, resultado, chamadas = self._emitir_contando(_autorizada())
			self.assertEqual((resultado["situacao"], chamadas), ("Autorizado", 1))

	def test_enquanto_a_sonda_espera_as_outras_vendas_nao_vao_com_ela(self):
		disjuntor_sefaz._gravar(*self.disjuntor, Disjuntor(2, frappe.utils.now_datetime() - PAUSA))

		self.assertTrue(disjuntor_sefaz.vale_tentar(*self.disjuntor))
		self.assertFalse(disjuntor_sefaz.vale_tentar(*self.disjuntor))

	def test_venda_que_ja_tem_numero_vai_a_sefaz_mesmo_com_o_disjuntor_aberto(self):
		"""Direto para a contingência, o número já transmitido ficaria sem desfecho na série."""
		venda = self._venda()

		with self.assertRaises(frappe.ValidationError):
			self._emitir_com(RespostaTransmissao(codigo="225", mensagem="Falha de schema"), venda)

		self._derrubar()
		_venda, resultado, chamadas = self._emitir_contando(_autorizada(), venda)

		self.assertEqual((resultado["situacao"], chamadas), ("Autorizado", 1))

	def test_falha_do_cache_nao_desfaz_a_nota_autorizada(self):
		erro = RuntimeError("OOM command not allowed")
		metodos = ("get_value", "set_value", "delete_value")
		cheio = mock.Mock(**{f"{metodo}.side_effect": erro for metodo in metodos})

		with mock.patch.object(disjuntor_sefaz, "_cache", lambda: cheio):
			venda, resultado = self._emitir_com(_autorizada())

		# O fim da requisição grava; o que ficou por gravar se perde.
		frappe.db.commit()
		frappe.db.rollback()

		self.assertEqual(resultado["situacao"], "Autorizado")
		self.assertEqual(self._transmissoes(venda), ["Autorizado"])

	def test_falha_ao_gravar_no_cache_nao_impede_a_contingencia(self):
		sem_espaco = mock.Mock(
			**{"get_value.return_value": None, "set_value.side_effect": RuntimeError("OOM")}
		)

		with mock.patch.object(disjuntor_sefaz, "_cache", lambda: sem_espaco):
			venda, resultado = self._em_contingencia()

		frappe.db.rollback()
		sem_espaco.set_value.assert_called_once()
		self.assertEqual(resultado["situacao"], contingencia_nfce.SITUACAO_CONTINGENCIA)
		self.assertEqual(self._pendencia(venda).situacao, "Pendente")

	def test_falha_ao_anotar_o_aviso_fica_registrada_e_nao_para_a_fila(self):
		vendas = [self._em_contingencia()[0] for _ in range(2)]
		titulos = [f"NFC-e em contingência: {self._pendencia(venda).name}" for venda in vendas]
		recusa = RespostaTransmissao(codigo="225", mensagem="Falha de schema")

		with mock.patch.object(fila_nfce, "_anotar_aviso", side_effect=RuntimeError("impasse")):
			self._rodar(transmitir=recusa, consultar=NAO_CONSTA)

		frappe.db.rollback()

		for venda, titulo in zip(vendas, titulos, strict=True):
			self.assertTrue(
				frappe.db.exists("Error Log", {"method": titulo}), "a fila parou antes desta nota"
			)
			self.assertEqual(self._pendencia(venda).situacao, "Pendente")

		self.avisos.assert_not_called()
		self._rodar(transmitir=recusa, consultar=NAO_CONSTA)
		self.assertEqual([self._pendencia(venda).situacao for venda in vendas], ["Rejeitada"] * 2)
		self.avisos.assert_called_once()

	def test_falha_ao_avisar_fica_registrada_e_o_aviso_volta(self):
		self._em_contingencia()
		amanha = frappe.utils.now_datetime() + timedelta(hours=25)
		titulo = "NFC-e em contingência: falha ao avisar os responsáveis"
		antes = frappe.db.count("Error Log", {"method": titulo})
		self.avisos.side_effect = RuntimeError("sem e-mail")

		with self.assertRaises(RuntimeError):
			self._rodar(amanha, transmitir=FORA_DO_AR, consultar=FORA_DO_AR)

		frappe.db.rollback()
		self.assertEqual(frappe.db.count("Error Log", {"method": titulo}), antes + 1)

		self.avisos.reset_mock(side_effect=True)
		self._rodar(amanha, transmitir=FORA_DO_AR, consultar=FORA_DO_AR)
		self.avisos.assert_called_once()

	def test_falha_do_banco_na_etapa_dos_avisos_fica_registrada_e_nada_se_perde(self):
		"""As duas gravações da etapa: apagar o aviso recolhido e marcar o prazo como avisado."""
		titulo = "NFC-e em contingência: falha ao avisar os responsáveis"
		recusa = RespostaTransmissao(codigo="225", mensagem="Falha de schema")
		amanha = frappe.utils.now_datetime() + timedelta(hours=25)
		gravar = frappe.db.set_value

		for campo, valor, transmitir in (("aviso_a_enviar", "", recusa), ("prazo_avisado", 1, FORA_DO_AR)):
			with self.subTest(campo=campo):
				self._em_contingencia()
				antes = frappe.db.count("Error Log", {"method": titulo})
				self.avisos.reset_mock()

				def falhar(doctype, name, field=None, value=None, *args, _alvo=(campo, valor), **kwargs):
					if (field, value) == _alvo:
						raise RuntimeError("impasse")

					return gravar(doctype, name, field, value, *args, **kwargs)

				with mock.patch.object(frappe.db, "set_value", falhar), self.assertRaises(RuntimeError):
					self._rodar(amanha, transmitir=transmitir, consultar=NAO_CONSTA)

				frappe.db.rollback()
				self.assertEqual(frappe.db.count("Error Log", {"method": titulo}), antes + 1)
				self.avisos.assert_not_called()

				self._rodar(amanha, transmitir=transmitir, consultar=NAO_CONSTA)
				self.avisos.assert_called_once()

	def test_pendencia_nao_transmitida_nao_se_apaga(self):
		"""Apagada, o cupom que o consumidor levou nunca chegaria à SEFAZ."""
		venda, _ = self._em_contingencia()
		nome = self._pendencia(venda).name

		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc(PENDENCIA, nome, ignore_permissions=True, force=True)

		frappe.db.rollback()
		self.assertEqual(self._pendencia(venda).situacao, "Pendente")

		self._rodar(transmitir=_autorizada(), consultar=NAO_CONSTA)
		self.assertEqual(self._pendencia(venda).situacao, "Autorizada")

		with self.assertRaisesRegex(frappe.ValidationError, "primeira nota"):
			frappe.delete_doc(PENDENCIA, nome, ignore_permissions=True, force=True)

		frappe.db.set_value(PENDENCIA, nome, "primeira_nota", "Resolvida")
		frappe.delete_doc(PENDENCIA, nome, ignore_permissions=True, force=True)
		self.assertFalse(frappe.db.exists(PENDENCIA, nome))

	def test_rejeitada_e_denegada_nao_se_apagam_nem_pelo_administrator(self):
		venda, _ = self._em_contingencia()
		nome = self._pendencia(venda).name
		self.assertEqual(frappe.session.user, "Administrator")

		for situacao in ("Rejeitada", "Denegada"):
			with self.subTest(situacao=situacao):
				frappe.db.set_value(PENDENCIA, nome, "situacao", situacao)
				frappe.db.commit()

				with self.assertRaisesRegex(frappe.ValidationError, "nota válida"):
					frappe.delete_doc(PENDENCIA, nome, ignore_permissions=True, force=True)

				frappe.db.rollback()
				self.assertTrue(frappe.db.exists(PENDENCIA, nome))

	def test_a_pendencia_nao_aceita_dizer_que_houve_e_que_nao_houve(self):
		venda, _ = self._em_contingencia()
		pendencia = frappe.get_doc(PENDENCIA, self._pendencia(venda).name)
		pendencia.primeira_nota = "Não houve"

		with self.assertRaises(frappe.ValidationError):
			pendencia.save(ignore_permissions=True)
