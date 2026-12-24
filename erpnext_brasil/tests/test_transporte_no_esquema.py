# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CT-e e MDF-e com o dado como o cadastro o guarda, no que o XSD recusava até 2026-12-24.

A prova contra o esquema oficial é `scripts/conferir_transporte_no_xsd.py`, que precisa de rede. Aqui ficam os mesmos pontos
sem ela, para o CI. O endereço entra na ordem da NF-e, que é a do leitor do cadastro.
"""

import unittest
from decimal import Decimal

from erpnext_brasil.fiscal.cte import TomadorOutros, montar_toma4
from erpnext_brasil.fiscal.cte_montagem import PARTE_EM_HOMOLOGACAO, montar_cte_de_dados
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.evento_cte import montar_evento_cancelamento_cte
from erpnext_brasil.fiscal.documento.nfe import montar_endereco
from erpnext_brasil.fiscal.documento.texto import texto_livre
from erpnext_brasil.fiscal.mdfe import UNIDADE_PESO_KG, Emitente, montar_emit, montar_mdfe, montar_tot
from erpnext_brasil.tests import test_cte_montagem as cte

IE = "110.042.490.114"
NOME = "Comércio – Indústria e Transportes " * 3
ENDERECO = montar_endereco("Rua Um", "10", "Centro", "3550308", "São Paulo", "São Paulo", "01001-000")
ORDEM = ["xLgr", "nro", "xBairro", "cMun", "xMun", "CEP", "UF"]


class TestCte(unittest.TestCase):
	def _corpo(self, **mudancas) -> dict:
		return montar_cte_de_dados(cte._dados(**mudancas), "42")[0]["CTe"]["infCte"]

	def test_inscricao_estadual_sai_so_com_digitos(self):
		parte = cte._parte("11444777000161", "Remetente", inscricao_estadual=IE)
		corpo = self._corpo(emitente=cte._emitente(inscricao_estadual=IE), remetente=parte)

		self.assertEqual({corpo["emit"]["IE"], corpo["rem"]["IE"]}, {"110042490114"})

	def test_nome_longo_e_encurtado_em_producao(self):
		corpo = self._corpo(remetente=cte._parte("11444777000161", NOME), ambiente="1")

		self.assertEqual(
			corpo["rem"]["xNome"], "Comércio - Indústria e Transportes Comércio - Indústria e Tr"
		)

	def test_homologacao_troca_o_nome_das_duas_partes(self):
		"""Rejeições 646 e 649: o primeiro teste do cliente em homologação voltaria recusado."""
		homologacao, producao = self._corpo(ambiente="2"), self._corpo(ambiente="1")

		self.assertEqual({homologacao[p]["xNome"] for p in ("rem", "dest")}, {PARTE_EM_HOMOLOGACAO})
		self.assertEqual(producao["rem"]["xNome"], "Remetente SA")
		self.assertNotEqual(homologacao["emit"]["xNome"], PARTE_EM_HOMOLOGACAO)

	def test_tomador_outros_segue_a_ordem_do_cte(self):
		tomador = montar_toma4(TomadorOutros(NOME, "11222333000181", IE, endereco=ENDERECO))["toma4"]

		self.assertEqual(list(tomador["enderToma"]), ORDEM)
		self.assertEqual((tomador["IE"], len(tomador["xNome"])), ("110042490114", 60))


class TestMdfe(unittest.TestCase):
	def test_a_versao_do_leiaute_vai_no_documento(self):
		self.assertEqual(montar_mdfe({}, "1" * 44)["MDFe"]["infMDFe"]["@versao"], "3.00")

	def test_emitente_como_no_cadastro(self):
		emit = montar_emit(Emitente("11222333000181", NOME, ENDERECO, IE))["emit"]

		self.assertEqual(list(emit["enderEmit"]), ORDEM)
		self.assertEqual((emit["IE"], len(emit["xNome"])), ("110042490114", 60))

	def test_valor_e_peso_tem_casas_fixas(self):
		tot = montar_tot(Decimal("5000.123456789"), UNIDADE_PESO_KG, Decimal("1200.5"))["tot"]

		self.assertEqual((tot["vCarga"], tot["qCarga"]), ("5000.12", "1200.5000"))


class TestTextoDosEventos(unittest.TestCase):
	"""Justificativa digitada em várias linhas. Os seis eventos passam pela mesma função; o CT-e serve de prova."""

	DIGITADO = "Valor digitado errado –\no cliente pediu “outro” item…\n"
	NO_XML = 'Valor digitado errado - o cliente pediu "outro" item...'

	def test_quebra_de_linha_e_tipografia_saem_no_padrao_do_xsd(self):
		chave = montar_chave("35", "2612", "11222333000181", "57", "1", "1", "1", "12345678")
		evento = montar_evento_cancelamento_cte(
			chave, "135260000000001", self.DIGITADO, "11222333000181", "2026-12-24T10:00:00-03:00"
		)

		self.assertEqual(evento["eventoCTe"]["infEvento"]["detEvento"]["evCancCTe"]["xJust"], self.NO_XML)

	def test_texto_livre_nao_encurta(self):
		self.assertEqual(len(texto_livre("a" * 2000)), 2000)
