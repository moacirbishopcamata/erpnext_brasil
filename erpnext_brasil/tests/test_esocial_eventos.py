# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Eventos do eSocial montados por inteiro, histórico de envios e retorno por evento.

Teste-âncora: `test_o_lote_recem_enviado_nao_e_rejeitado`. O eSocial responde 101 (aguardando)
à primeira consulta, e o app gravava isso como rejeição.

A conferência contra o XSD precisa de rede e está em `scripts/conferir_esocial_no_xsd.py`.
"""

import unittest
from datetime import date
from decimal import Decimal

from erpnext_brasil.folha.esocial_evento import (
	EsocialEventoInvalido,
	grupo_do_evento,
	nr_insc_do_empregador,
)
from erpnext_brasil.folha.esocial_historico import (
	PRIMEIRO_ENVIO,
	Envio,
	EventoPreparado,
	decidir,
	periodo_fechado,
	resumo_do_evento,
)
from erpnext_brasil.folha.esocial_lote_registro import SITUACAO_EM_PROCESSAMENTO, situacao_para_codigo
from erpnext_brasil.folha.esocial_retorno_leitura import ler_resultado_do_evento
from erpnext_brasil.folha.esocial_s1005 import EsocialS1005Invalido
from erpnext_brasil.folha.esocial_s1020 import DadosLotacao, EsocialS1020Invalido
from erpnext_brasil.folha.esocial_s1210 import EsocialS1210Invalido
from erpnext_brasil.folha.esocial_s2200 import Admissao, EsocialS2200Invalido, Vinculo
from erpnext_brasil.tests import exemplos_esocial as exemplos


class TestRaiz(unittest.TestCase):
	def test_todo_evento_leva_o_id_e_o_namespace_como_atributos(self):
		"""Com o `Id` como elemento, a assinatura não acha o que assinar."""
		for elemento, montadores in exemplos.EXEMPLOS.items():
			for montar in montadores:
				with self.subTest(elemento=elemento):
					raiz = montar()["eSocial"]

					self.assertEqual(exemplos.ID, raiz[elemento]["@Id"])
					self.assertTrue(raiz["@xmlns"].endswith(f"/evt/{elemento}/v_S_01_03_00"))

	def test_o_empregador_vai_pela_raiz_do_cnpj(self):
		self.assertEqual("12345678", nr_insc_do_empregador("12.345.678/0001-95"))
		self.assertEqual("12ABC345", nr_insc_do_empregador("12.ABC.345/01DE-35"))

	def test_orgao_federal_vai_com_o_cnpj_inteiro(self):
		self.assertEqual("12345678000195", nr_insc_do_empregador("12.345.678/0001-95", "101-5"))

	def test_cada_tipo_tem_o_seu_grupo(self):
		self.assertEqual([1, 2, 3], [grupo_do_evento(t) for t in ("S-1010", "S-2200", "S-1200")])

		with self.assertRaises(EsocialEventoInvalido):
			grupo_do_evento("S-9999")


class TestTabelas(unittest.TestCase):
	def test_fap_fora_da_faixa_e_erro(self):
		with self.assertRaises(EsocialS1005Invalido):
			exemplos.s1005_inclusao(fap=Decimal("2.1"))

	def test_cnae_de_classe_e_erro(self):
		"""O leiaute pede a subclasse, com 7 algarismos."""
		with self.assertRaises(EsocialS1005Invalido):
			exemplos.s1005_inclusao(cnae="62015")

	def test_simples_nao_recolhe_terceiros(self):
		with self.assertRaises(EsocialS1020Invalido):
			DadosLotacao(cod_lotacao="A", fpas="507", cod_tercs="0079", class_trib="03")


class TestPagamento(unittest.TestCase):
	def test_o_periodo_e_o_do_pagamento_e_a_referencia_e_a_da_folha(self):
		evento = exemplos.s1210_mensal()["eSocial"]["evtPgtos"]

		self.assertEqual("2026-12", evento["ideEvento"]["perApur"])
		self.assertEqual("2026-11", evento["ideBenef"]["infoPgto"][0]["perRef"])
		self.assertNotIn("indApuracao", evento["ideEvento"])

	def test_dois_pagamentos_do_mes_vao_no_mesmo_evento(self):
		evento = exemplos.s1210_mensal(exemplos.pagamento(), exemplos.pagamento(ide_dm_dev="outro"))

		self.assertEqual(2, len(evento["eSocial"]["evtPgtos"]["ideBenef"]["infoPgto"]))

	def test_pagamento_repetido_e_erro(self):
		with self.assertRaises(EsocialS1210Invalido):
			exemplos.s1210_mensal(exemplos.pagamento(), exemplos.pagamento())

	def test_pagamento_fora_do_mes_e_erro(self):
		with self.assertRaises(EsocialS1210Invalido):
			exemplos.s1210_mensal(per_apur="2026-11")

	def test_pagamento_antes_da_folha_e_erro(self):
		with self.assertRaises(EsocialS1210Invalido):
			exemplos.pagamento(dt_pgto=date(2026, 10, 30))

	def test_liquido_negativo_e_erro(self):
		with self.assertRaises(EsocialS1210Invalido):
			exemplos.pagamento(vr_liq=Decimal("-0.01"))


class TestAdmissao(unittest.TestCase):
	def _vinculo(self):
		return Vinculo(matricula="1", tp_reg_trab=1, tp_reg_prev=1, cad_ini="N")

	def test_contrato_a_prazo_leva_o_termino(self):
		contrato = exemplos.s2200_admissao(dt_term=date(2026, 6, 1))["eSocial"]["evtAdmissao"]["vinculo"]

		self.assertEqual(
			{"tpContr": 2, "dtTerm": "2026-06-01", "clauAssec": "N"}, contrato["infoContrato"]["duracao"]
		)

	def test_quem_tem_horario_precisa_descreve_lo(self):
		with self.assertRaises(EsocialS2200Invalido):
			Admissao(self._vinculo(), exemplos.celetista(), exemplos.contrato(horario=None))

	def test_cargo_de_gestao_dispensa_o_horario(self):
		Admissao(self._vinculo(), exemplos.celetista(tp_reg_jor=3), exemplos.contrato(horario=None))

	def test_rural_por_pequeno_prazo_exige_atividade_rural(self):
		with self.assertRaises(EsocialS2200Invalido):
			Admissao(self._vinculo(), exemplos.celetista(), exemplos.contrato(cod_categ=102))

	def test_termino_antes_da_admissao_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			exemplos.s2200_admissao(dt_term=date(2026, 1, 1))


class TestHistorico(unittest.TestCase):
	def _envio(self, **mudancas):
		return Envio(**{"lote": "L1", "situacao_do_lote": "Processado", "resumo": "a", **mudancas})

	def test_sem_historico_e_inclusao(self):
		decisao = decidir([], "a")

		self.assertEqual(PRIMEIRO_ENVIO, decisao)
		self.assertEqual((1, "inclusao"), (decisao.ind_retif, decisao.operacao))

	def test_evento_rejeitado_vai_de_novo_como_primeiro(self):
		self.assertEqual(PRIMEIRO_ENVIO, decidir([self._envio(nr_recibo=None)], "a"))

	def test_conteudo_igual_ao_aceito_nao_vai_de_novo(self):
		self.assertTrue(decidir([self._envio(nr_recibo="1.1")], "a").repetido)

	def test_conteudo_diferente_retifica_o_ultimo_aceito(self):
		decisao = decidir([self._envio(nr_recibo="1.2"), self._envio(nr_recibo="1.1")], "b")

		self.assertEqual(("1.2", 2, "alteracao"), (decisao.nr_recibo, decisao.ind_retif, decisao.operacao))

	def test_envio_sem_resposta_bloqueia_mesmo_havendo_aceito(self):
		"""Sem o resultado dele, montar outro arrisca duplicar a folha."""
		for situacao in ("Montado", "Enviado", "Em processamento"):
			with self.subTest(situacao=situacao):
				envios = [self._envio(lote="L2", situacao_do_lote=situacao), self._envio(nr_recibo="1.1")]

				self.assertEqual("L2", decidir(envios, "b").lote_pendente)

	def test_o_resumo_nao_muda_com_o_id_e_muda_com_o_valor(self):
		def preparado(liquido):
			def montar(id_evento, _decisao):
				evento = exemplos.s1210_mensal(exemplos.pagamento(vr_liq=Decimal(liquido)))
				evento["eSocial"]["evtPgtos"]["@Id"] = id_evento

				return evento

			return EventoPreparado("S-1210", exemplos.CPF, montar, "2026-12")

		self.assertEqual(resumo_do_evento(preparado("10")), resumo_do_evento(preparado("10")))
		self.assertNotEqual(resumo_do_evento(preparado("10")), resumo_do_evento(preparado("11")))

	def test_periodo_fechado_e_reaberto(self):
		fecha = self._envio(tipo="S-1299", nr_recibo="1")
		reabre = self._envio(tipo="S-1298", nr_recibo="2")

		self.assertFalse(periodo_fechado([]))
		self.assertTrue(periodo_fechado([fecha]))
		self.assertFalse(periodo_fechado([reabre, fecha]))
		self.assertFalse(periodo_fechado([self._envio(tipo="S-1299")]), "fechamento recusado não fecha")


_RETORNO = """<eSocial xmlns="http://www.esocial.gov.br/schema/evt/retornoEvento/v1_2_1">
<retornoEvento Id="ID1"><processamento><cdResposta>{codigo}</cdResposta><descResposta>{descricao}</descResposta>
{ocorrencias}</processamento>{recibo}</retornoEvento></eSocial>"""


class TestRetornoDoEvento(unittest.TestCase):
	def test_o_lote_recem_enviado_nao_e_rejeitado(self):
		"""Teste-âncora: 101 é "Lote Aguardando Processamento" (Manual do Desenvolvedor v1.15)."""
		self.assertEqual(SITUACAO_EM_PROCESSAMENTO, situacao_para_codigo(101))

	def test_aceito_traz_o_recibo(self):
		resultado = ler_resultado_do_evento(
			_RETORNO.format(
				codigo=201,
				descricao="Sucesso.",
				ocorrencias="",
				recibo="<recibo><nrRecibo>1.1.0000000000123456789</nrRecibo><hash>x</hash></recibo>",
			)
		)

		self.assertEqual((201, "1.1.0000000000123456789"), (resultado.cd_resposta, resultado.nr_recibo))

	def test_recusado_traz_as_ocorrencias_e_nenhum_recibo(self):
		ocorrencia = (
			"<ocorrencias><ocorrencia><tipo>1</tipo><codigo>174</codigo>"
			"<descricao>Rubrica inexistente.</descricao></ocorrencia></ocorrencias>"
		)
		resultado = ler_resultado_do_evento(
			_RETORNO.format(codigo=401, descricao="Erro.", ocorrencias=ocorrencia, recibo="")
		)

		self.assertIsNone(resultado.nr_recibo)
		self.assertEqual([174], [o.codigo for o in resultado.ocorrencias])

	def test_sem_processamento_ainda_nao_ha_resultado(self):
		self.assertIsNone(ler_resultado_do_evento(""))
		self.assertIsNone(ler_resultado_do_evento("<eSocial><outra/></eSocial>"))


if __name__ == "__main__":
	unittest.main()
