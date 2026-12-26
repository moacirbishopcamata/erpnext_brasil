# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""`emitir_nfse` em site real: da `Sales Invoice` enviada ao registro da nota, com a DPS montada e assinada de verdade.

A Sefin é um roteiro (`Sefin`), e o certificado é gerado no teste. Nenhum byte sai. Com `XSD_NFSE_DIR` definida, toda DPS
enviada é conferida no esquema oficial.

Testes-âncora: `test_sem_papel_nada_e_lido` e `test_a_segunda_emissao_devolve_a_mesma_nota`.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.documento.porta_nfse import DesfechoIncerto, RespostaDps
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.integracao import emissao_nfse
from erpnext_brasil.integracao.certificado_a1 import CertificadoA1Ausente
from erpnext_brasil.integracao.emissao_nfe import recusar_ja_emitido
from erpnext_brasil.integracao.emissao_nfse import emitir_nfse
from erpnext_brasil.integracao.instante_de_emissao import InstanteDeEmissao
from erpnext_brasil.registros_fiscais.report.lacunas_de_numeracao.lacunas_de_numeracao import execute
from erpnext_brasil.tests.test_assinador_local import _gerar_pfx
from erpnext_brasil.tests.test_desfecho_nfse import NOTA, REJEICAO, Sefin
from erpnext_brasil.tests.test_dps import PASTA_XSD, TRIBUTADO, carregar_esquema, classificacao, tem_esquemas
from erpnext_brasil.tests.test_sefin_nacional import CHAVE
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ
from erpnext_brasil.tests_bench.test_cte_documento import REMETENTE as CLIENTE
from erpnext_brasil.tests_bench.test_cte_documento import TestCteDocumento
from erpnext_brasil.tests_bench.test_registro_de_transmissao import outra_conexao

MODULOS_COBERTOS = ("dps_documento", "emissao_nfse")

AUTORIZA = RespostaDps(nota=NOTA)
SERIE = "41007"
"""Acima de 999, que a numeração da NF-e recusaria."""
CONTADOR = f"{MATRIZ}-DPS-{SERIE}"
USUARIO = "sem.papel.nfse@example.com"

AGORA = InstanteDeEmissao(datetime(2026, 12, 26, 10, 30, tzinfo=timezone(timedelta(hours=-4))))
"""Fixo: o site de teste pode estar no fuso de fábrica do Frappe, o da Índia (+05:30), que o leiaute recusa."""

EMPRESA = {
	"br_regime_tributario": "Simples Nacional",
	"br_caminho_nfse": "",
	"br_serie_nfse": SERIE,
	"br_ambiente_sefaz": "Homologação",
	"br_apuracao_simples_nfse": "Tributos federais e ISS pelo Simples",
	"br_regime_especial_iss": "",
	"br_informar_im_nfse": 0,
	"br_carga_simples": 6,
	"br_carga_federal": 0,
	"br_carga_estadual": 0,
	"br_carga_municipal": 0,
}
SERVICO = {
	"br_codigo_tributacao_nacional": "040101",
	"br_servico_nacional": "",
	"br_codigo_tributacao_municipal": "",
	"br_codigo_nbs": "",
	"br_indicador_operacao": "",
}


LINHA_GRATUITA = {
	"item_code": ITEM,
	"qty": 1,
	"price_list_rate": 100,
	"discount_percentage": 100,
	"rate": 0,
	"uom": "Unidade",
}
"""Só `rate` zero não basta: o ERPNext poria o preço de tabela no lugar."""
DESCONTO_TOTAL = {"apply_discount_on": "Net Total", "additional_discount_percentage": 100}


class ComNfse(FrappeTestCase):
	"""A empresa, o serviço, o certificado e a Sefin de roteiro. Serve também ao cancelamento."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		TestCteDocumento.setUpClass()
		cls.antes = {
			("Company", MATRIZ): frappe.db.get_value("Company", MATRIZ, list(EMPRESA), as_dict=True),
			("Item", ITEM): frappe.db.get_value("Item", ITEM, list(SERVICO), as_dict=True),
		}
		cls.pfx = _gerar_pfx()

		if not frappe.db.exists("User", USUARIO):
			frappe.get_doc(
				{"doctype": "User", "email": USUARIO, "first_name": "Sem papel", "send_welcome_email": 0}
			).insert(ignore_permissions=True)

		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		for (doctype, nome), valores in cls.antes.items():
			cls.gravar(doctype, nome, valores)

		frappe.db.commit()
		super().tearDownClass()

	@staticmethod
	def gravar(doctype, nome, valores):
		frappe.db.set_value(doctype, nome, dict(valores), update_modified=False)
		frappe.clear_document_cache(doctype, nome)

	def setUp(self):
		self.gravar("Company", MATRIZ, EMPRESA)
		self.gravar("Item", ITEM, SERVICO)
		self.faturas = []

		for alvo, substituto in (
			("carregar_certificado_da_empresa", lambda company: (self.pfx, "teste123")),
			("TransporteSefinNacional", self.abrir),
			("garantir_relogio_confiavel", lambda: None),
			("instante_de_emissao", lambda: AGORA),
		):
			patcher = mock.patch.object(emissao_nfse, alvo, substituto)
			patcher.start()
			self.addCleanup(patcher.stop)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

		for fatura in self.faturas:
			frappe.db.delete("Transmissao Nfse", {"documento": fatura})

		frappe.db.delete("Numeracao Fiscal", {"name": CONTADOR})
		frappe.db.commit()

	@contextmanager
	def abrir(self, pfx, senha, ambiente):
		self.ambiente = ambiente
		yield self.sefin

	def fatura(self, enviar=True, **extras):
		doc = TestCteDocumento._fatura(
			self,
			**{
				"customer": CLIENTE,
				"br_natureza_transporte": "",
				"br_competencia_nfse": "2026-12-20",
				**extras,
			},
		)

		if enviar:
			doc.flags.ignore_permissions = True
			doc.submit()

		self.faturas.append(doc.name)
		frappe.db.commit()

		return doc.name

	def emitir(self, fatura, **roteiro):
		self.sefin = Sefin(**roteiro)

		try:
			return emitir_nfse(fatura)
		finally:
			self.conferir_no_esquema()

	def conferir_no_esquema(self):
		if not tem_esquemas():
			return

		from lxml import etree

		esquema = carregar_esquema(PASTA_XSD)

		for operacao, dps in self.sefin.chamadas:
			if operacao == "envio":
				esquema.validate(etree.fromstring(para_xml(dps)))
				self.assertEqual([erro.message for erro in esquema.error_log], [])

	def registros(self, fatura):
		"""O que outra requisição lê, depois do `rollback` que um erro provoca."""
		frappe.db.rollback()

		with outra_conexao():
			return frappe.get_all(
				"Transmissao Nfse",
				{"documento": fatura},
				["situacao", "chave_acesso", "id_dps", "ambiente", "xml_enviado"],
				order_by="creation asc, name asc",
			)

	def recusa(self, mensagem, fatura=None):
		"""Recusada antes do envio, com o código do app, e sem número nem registro depois do `rollback` da requisição."""
		fatura = fatura or self.fatura()

		with self.assertRaisesRegex(frappe.ValidationError, f"(?s)1209.*{mensagem}"):
			self.emitir(fatura)

		self.assertEqual(self.sefin.chamadas, [])
		self.assertEqual(self.registros(fatura), [])
		self.assertFalse(frappe.db.get_value("Sales Invoice", fatura, "br_numero_dps"))
		self.assertFalse(frappe.db.exists("Numeracao Fiscal", CONTADOR))

	def enviada(self):
		(_operacao, dps) = self.sefin.chamadas[-1]

		return dps["DPS"]["infDPS"]


class TestEmissaoNfse(ComNfse):
	# ------------------------------------------------------------------ permissão

	def test_sem_papel_nada_e_lido(self):
		fatura = self.fatura()

		for usuario in (USUARIO, "Guest"):
			with self.subTest(usuario):
				frappe.set_user(usuario)

				with (
					mock.patch.object(emissao_nfse, "garantir_relogio_confiavel") as relogio,
					mock.patch.object(emissao_nfse, "travar_documento") as trava,
					self.assertRaises(frappe.PermissionError),
				):
					self.emitir(fatura, envio=[AUTORIZA])

				frappe.set_user("Administrator")
				relogio.assert_not_called()
				trava.assert_not_called()
				self.assertEqual(self.sefin.chamadas, [])

		self.assertEqual(self.registros(fatura), [])

	# ------------------------------------------------------------------ emissão

	def test_autorizada_grava_numero_e_chave_na_fatura(self):
		fatura = self.fatura()
		resultado = self.emitir(fatura, envio=[AUTORIZA])
		frappe.db.commit()
		enviada = self.enviada()
		(gravado,) = self.registros(fatura)

		self.assertEqual((resultado["situacao"], resultado["chave_acesso"]), ("Autorizada", CHAVE))
		self.assertEqual((gravado.situacao, gravado.chave_acesso), ("Autorizada", CHAVE))
		self.assertEqual(gravado.id_dps, enviada["@Id"])
		self.assertIn("<Signature", gravado.xml_enviado)

		with outra_conexao():
			self.assertEqual(
				frappe.db.get_value("Sales Invoice", fatura, ["br_numero_dps", "br_chave_nfse"]),
				("1", CHAVE),
			)
			self.assertEqual(frappe.db.get_value("Numeracao Fiscal", CONTADOR, "ultimo_numero"), 1)

		# A chave da NF-e tem 44 posições e outro significado: a da NFS-e não vai para ela.
		self.assertFalse(frappe.db.get_value("Sales Invoice", fatura, "br_chave_acesso"))

	def test_a_dps_leva_o_que_esta_no_cadastro(self):
		self.emitir(self.fatura(), envio=[AUTORIZA])
		enviada = self.enviada()

		self.assertEqual((self.ambiente, enviada["tpAmb"]), ("2", "2"))
		self.assertEqual((enviada["serie"], enviada["nDPS"]), (SERIE, "1"))
		self.assertEqual((enviada["dCompet"], enviada["cLocEmi"]), ("2026-12-20", "1100205"))
		self.assertEqual(enviada["prest"]["CNPJ"], "11222333000181")
		self.assertIsNone(enviada["prest"]["IM"])
		self.assertEqual(enviada["prest"]["regTrib"]["opSimpNac"], "3")
		self.assertEqual(enviada["prest"]["regTrib"]["regApTribSN"], "1")
		self.assertEqual(enviada["toma"]["CNPJ"], "04252011000110")
		self.assertEqual(enviada["toma"]["end"]["endNac"], {"cMun": "1100205", "CEP": "76800000"})
		self.assertEqual(enviada["serv"]["cServ"]["cTribNac"], "040101")
		self.assertEqual(enviada["serv"]["locPrest"]["cLocPrestacao"], "1100205")
		self.assertEqual(enviada["valores"]["vServPrest"]["vServ"], "100.00")
		self.assertEqual(enviada["valores"]["trib"]["totTrib"], {"pTotTribSN": "6.00"})
		self.assertIsNone(enviada["IBSCBS"])

	def test_dado_clinico_da_fatura_nao_chega_a_nota(self):
		"""O nome e a descrição da linha são livres, e quem fatura um atendimento pode escrever ali o que quiser."""
		diagnostico, resultado = "CID C91.0 leucemia", "blastos 87%"
		linha = {
			"item_code": ITEM,
			"item_name": f"Hemograma - {diagnostico}",
			"description": f"Resultado: {resultado}",
			"qty": 2,
			"rate": 100,
			"uom": "Unidade",
			"br_cst_ibs_cbs": "000",
			"br_cclasstrib": "000001",
		}
		fatura = self.fatura(
			items=[linha], remarks=f"{diagnostico}, {resultado}", terms=f"{diagnostico}, {resultado}"
		)
		# Sem isto o teste passaria mesmo que o ERPNext trocasse os textos ao salvar.
		gravada = frappe.db.get_value(
			"Sales Invoice Item", {"parent": fatura}, ["item_name", "description"], as_dict=True
		)
		self.assertIn(diagnostico, gravada.item_name)
		self.assertIn(resultado, gravada.description)

		self.emitir(fatura, envio=[AUTORIZA])
		nome = frappe.db.get_value("Item", ITEM, "item_name")
		self.assertEqual(self.enviada()["serv"]["cServ"]["xDescServ"], f"2 x {nome} - Competência 12/2026")

		enviado = frappe.db.get_value("Transmissao Nfse", {"documento": fatura}, "xml_enviado")
		self.assertIn(nome, enviado)

		for texto in (diagnostico, resultado, "C91", "leucemia", "blastos", "Hemograma"):
			with self.subTest(texto):
				self.assertNotIn(texto, enviado)

	def test_o_que_se_declara_na_fatura_chega_a_dps(self):
		self.gravar(
			"Company",
			MATRIZ,
			{"br_apuracao_simples_nfse": "Tributos federais pelo Simples e ISS por fora"},
		)
		fatura = self.fatura(
			br_municipio_prestacao="1100122",
			br_iss_retido=1,
			br_aliquota_iss=5,
			apply_discount_on="Net Total",
			discount_amount=10,
		)
		self.emitir(fatura, envio=[AUTORIZA])
		enviada = self.enviada()
		municipal = enviada["valores"]["trib"]["tribMun"]

		self.assertEqual(enviada["serv"]["locPrest"]["cLocPrestacao"], "1100122")
		self.assertEqual((municipal["tpRetISSQN"], municipal["pAliq"]), ("2", "5.00"))
		self.assertEqual(enviada["valores"]["vServPrest"]["vServ"], "100.00")
		self.assertEqual(enviada["valores"]["vDescCondIncond"]["vDescIncond"], "10.00")

	def test_regime_normal_leva_ibs_e_cbs_da_linha(self):
		"""Fora de Porto Velho, com o emissor nacional confirmado no cadastro."""
		self.gravar(
			"Company",
			MATRIZ,
			{
				"br_regime_tributario": "Regime Normal",
				"br_caminho_nfse": "Emissor nacional",
				"br_carga_federal": 13.45,
				"br_carga_municipal": 2,
			},
		)
		self.gravar("Item", ITEM, {"br_codigo_nbs": "113011000", "br_indicador_operacao": "100301"})
		endereco = f"{MATRIZ}-endereco-Billing"
		self.gravar("Address", endereco, {"br_codigo_municipio_ibge": "3550308"})
		self.addCleanup(frappe.db.commit)
		self.addCleanup(self.gravar, "Address", endereco, {"br_codigo_municipio_ibge": "1100205"})
		repositorio = mock.Mock()
		repositorio.cst.return_value = {"000": TRIBUTADO}
		repositorio.classificacoes.return_value = {"000001": classificacao()}

		with mock.patch(
			"erpnext_brasil.integracao.dps_documento.repositorio_da_requisicao", return_value=repositorio
		):
			self.emitir(self.fatura(), envio=[AUTORIZA])

		enviada = self.enviada()
		self.assertEqual(enviada["IBSCBS"]["cIndOp"], "100301")
		self.assertEqual(enviada["IBSCBS"]["valores"]["trib"], {"CST": "000", "cClassTrib": "000001"})
		self.assertEqual(enviada["prest"]["regTrib"]["opSimpNac"], "1")

	def test_sem_a_classificacao_importada_o_regime_normal_e_recusado(self):
		self.gravar(
			"Company",
			MATRIZ,
			{"br_regime_tributario": "Regime Normal", "br_caminho_nfse": "", "br_carga_federal": 13.45},
		)
		vazio = mock.Mock(cst=dict, classificacoes=dict)

		with (
			mock.patch("erpnext_brasil.integracao.dps_documento.repositorio_da_requisicao", lambda: vazio),
			mock.patch(
				"erpnext_brasil.integracao.dps_documento._municipio_do_emissor_nacional", lambda *_: "1100205"
			),
		):
			self.recusa(f"item {ITEM} .CST 000, cClassTrib 000001.")

	def test_mei_sem_carga_nem_apuracao(self):
		self.gravar(
			"Company",
			MATRIZ,
			{
				"br_regime_tributario": "Simples Nacional - MEI",
				"br_apuracao_simples_nfse": "",
				# De quando a empresa era ME: o MEI não tem regime especial, e o resto do cadastro não pode ir.
				"br_regime_especial_iss": "Estimativa",
			},
		)
		self.emitir(self.fatura(), envio=[AUTORIZA])
		enviada = self.enviada()

		self.assertEqual(
			enviada["prest"]["regTrib"], {"opSimpNac": "2", "regApTribSN": None, "regEspTrib": "0"}
		)
		self.assertEqual(enviada["valores"]["trib"]["totTrib"], {"indTotTrib": "0"})

	def test_servico_imune_e_regime_especial(self):
		imunidade = "Templos de qualquer culto (CF, art. 150, VI, b)"
		self.emitir(self.fatura(br_tributacao_iss="Imune", br_tipo_imunidade_iss=imunidade), envio=[AUTORIZA])
		municipal = self.enviada()["valores"]["trib"]["tribMun"]
		self.assertEqual((municipal["tribISSQN"], municipal["tpImunidade"]), ("2", "2"))

		self.gravar(
			"Company",
			MATRIZ,
			{
				"br_apuracao_simples_nfse": "Tributos federais pelo Simples e ISS por fora",
				"br_regime_especial_iss": "Sociedade de profissionais",
			},
		)
		self.emitir(self.fatura(), envio=[AUTORIZA])
		self.assertEqual(self.enviada()["prest"]["regTrib"]["regEspTrib"], "6")

	def test_cliente_sem_endereco_sai_sem_ele(self):
		with mock.patch(
			"erpnext_brasil.integracao.tomador_da_nfse.endereco_vinculado",
			side_effect=lambda doctype, nome: (
				{}
				if doctype == "Customer"
				else {"br_codigo_municipio_ibge": "1100205", "city": "Porto Velho"}
			),
		):
			self.emitir(self.fatura(), envio=[AUTORIZA])

		self.assertIsNone(self.enviada()["toma"]["end"])

	def test_a_segunda_emissao_devolve_a_mesma_nota(self):
		fatura = self.fatura()
		primeira = self.emitir(fatura, envio=[AUTORIZA])
		# O cadastro mudou e hoje recusaria: a nota que existe continua sendo devolvida.
		self.gravar("Item", ITEM, {"br_codigo_tributacao_nacional": ""})
		segunda = self.emitir(fatura)

		self.assertEqual((segunda, self.sefin.chamadas), (primeira, []))
		self.assertEqual(len(self.registros(fatura)), 1)

	def test_rejeitada_fica_gravada_e_a_correcao_usa_o_mesmo_numero(self):
		fatura = self.fatura()

		with self.assertRaisesRegex(frappe.ValidationError, "Município inexistente.*E0037"):
			self.emitir(fatura, envio=[REJEICAO])

		self.assertEqual([r.situacao for r in self.registros(fatura)], ["Rejeitada"])
		self.assertFalse(frappe.db.get_value("Sales Invoice", fatura, "br_chave_nfse"))

		self.emitir(fatura, envio=[AUTORIZA])
		rejeitada, autorizada = self.registros(fatura)

		self.assertEqual(rejeitada.id_dps, autorizada.id_dps)
		self.assertEqual(frappe.db.get_value("Numeracao Fiscal", CONTADOR, "ultimo_numero"), 1)

	def test_sem_resposta_avisa_que_a_nota_pode_existir_e_a_repeticao_consulta(self):
		fatura = self.fatura()

		with self.assertRaisesRegex(frappe.ValidationError, "pode ter sido autorizada"):
			self.emitir(fatura, envio=[DesfechoIncerto("<b>caiu</b>")])

		self.assertNotIn("<b>caiu", str(frappe.message_log))
		self.assertEqual([r.situacao for r in self.registros(fatura)], ["Pendente"])

		enviada = self.sefin.chamadas[0][1]
		self.emitir(fatura, dps=[None], envio=[AUTORIZA])

		self.assertEqual([operacao for operacao, _ in self.sefin.chamadas], ["dps", "envio"])
		self.assertEqual(self.sefin.chamadas[1][1], enviada)
		self.assertEqual([r.situacao for r in self.registros(fatura)], ["Autorizada"])

	def test_certificado_com_problema_vira_recusa_e_nao_erro_interno(self):
		"""Na primeira emissão e na retomada, em que o envio pendente continua registrado."""
		nova, pendente = self.fatura(), self.fatura()

		with self.assertRaises(frappe.ValidationError):
			self.emitir(pendente, envio=[DesfechoIncerto("caiu")])

		frappe.db.commit()

		for falha, mensagem in (
			(CertificadoA1Ausente("não tem certificado A1"), "não tem certificado A1"),
			(FileNotFoundError(2, "sumiu", "/caminho/do/servidor.pfx"), "não pôde ser lido"),
		):
			for fatura, situacoes in ((nova, []), (pendente, ["Pendente"])):
				with (
					self.subTest(mensagem, situacoes=situacoes),
					mock.patch.object(emissao_nfse, "carregar_certificado_da_empresa", side_effect=falha),
				):
					with self.assertRaisesRegex(frappe.ValidationError, f"1209.*{mensagem}") as erro:
						self.emitir(fatura)

					self.assertNotIn("/caminho", str(erro.exception))
					self.assertEqual(self.sefin.chamadas, [])
					self.assertEqual([r.situacao for r in self.registros(fatura)], situacoes)

	def test_duas_faturas_tem_numeros_seguidos(self):
		numeros = []

		for _ in range(2):
			self.emitir(self.fatura(), envio=[AUTORIZA])
			numeros.append(self.enviada()["nDPS"])

		self.assertEqual(numeros, ["1", "2"])

	def test_o_numero_da_dps_nao_aparece_como_lacuna_da_nfe(self):
		self.emitir(self.fatura(), envio=[AUTORIZA])
		_colunas, linhas, _aviso = execute({"company": MATRIZ})

		self.assertTrue(frappe.db.exists("Numeracao Fiscal", CONTADOR))
		self.assertNotIn("DPS", {linha["modelo"] for linha in linhas})

	def test_a_fatura_com_nfse_nao_vira_nfe(self):
		fatura = self.fatura()
		self.emitir(fatura, envio=[AUTORIZA])

		with self.assertRaisesRegex(frappe.ValidationError, CHAVE):
			recusar_ja_emitido(frappe.get_doc("Sales Invoice", fatura))

	def test_fuso_de_hora_quebrada_diz_onde_corrigir(self):
		india = InstanteDeEmissao(AGORA.momento.astimezone(timezone(timedelta(hours=5, minutes=30))))

		with mock.patch.object(emissao_nfse, "instante_de_emissao", lambda: india):
			self.recusa("fuso horário nas configurações")

	# ------------------------------------------------------------------ recusas

	def test_caminho_que_nao_e_o_nacional(self):
		self.gravar("Company", MATRIZ, {"br_regime_tributario": "Regime Normal"})
		self.recusa(r"\(1100205\) é municipal.*Porto Velho")

	def test_fatura_que_nao_cabe_na_nfse(self):
		self.recusa("precisa estar enviada", self.fatura(enviar=False))
		self.recusa("emite CT-e", self.fatura(br_natureza_transporte="Transporte"))

		fatura = self.fatura()
		frappe.db.set_value("Sales Invoice", fatura, "br_chave_acesso", "1" * 44)
		frappe.db.commit()
		self.recusa("outro documento fiscal", fatura)

		fatura = self.fatura()
		frappe.db.set_value("Sales Invoice", fatura, "is_return", 1)
		frappe.db.commit()
		self.recusa("é devolução", fatura)

	def test_dado_que_falta_e_dito_pelo_nome(self):
		fatura = self.fatura()

		for doctype, nome, campo, valor, mensagem in (
			("Item", ITEM, "br_codigo_tributacao_nacional", "", f"{ITEM} não tem o Código de tributação"),
			("Item", ITEM, "br_codigo_tributacao_nacional", "999999", "999999"),
			("Company", MATRIZ, "br_serie_nfse", "", "Série da DPS"),
			("Company", MATRIZ, "br_apuracao_simples_nfse", "", "apuração do ISS no Simples.*vazio"),
			("Company", MATRIZ, "br_carga_simples", 0, "carga tributária"),
			("Customer", CLIENTE, "tax_id", "", "não tem CPF ou CNPJ"),
			("Address", f"{CLIENTE}-endereco-Billing", "br_bairro", "", "bairro"),
			("Address", f"{CLIENTE}-endereco-Billing", "country", "Portugal", "exterior"),
		):
			with self.subTest(campo, valor=valor):
				antes = frappe.db.get_value(doctype, nome, campo)
				self.gravar(doctype, nome, {campo: valor})
				frappe.db.commit()

				try:
					self.recusa(mensagem, fatura)
				finally:
					self.gravar(doctype, nome, {campo: antes})
					frappe.db.commit()

	def test_atendimento_sem_cobranca_nao_gera_nota(self):
		"""Como o do SUS ou a dispensação gratuita. Nada mais é pedido: nem CPF, nem certificado."""
		faturas = (self.fatura(items=[dict(LINHA_GRATUITA)]), self.fatura(**DESCONTO_TOTAL))
		documento = frappe.db.get_value("Customer", CLIENTE, "tax_id")
		self.addCleanup(frappe.db.commit)
		self.addCleanup(self.gravar, "Customer", CLIENTE, {"tax_id": documento})
		self.gravar("Customer", CLIENTE, {"tax_id": ""})
		frappe.db.commit()

		def sem_certificado(company):
			raise CertificadoA1Ausente("sem certificado")

		with mock.patch.object(emissao_nfse, "carregar_certificado_da_empresa", sem_certificado):
			for fatura in faturas:
				with self.subTest(fatura):
					self.assertEqual(frappe.db.get_value("Sales Invoice", fatura, "base_grand_total"), 0)
					self.recusa("não tem cobrança.*não há operação tributável", fatura)

	def test_cobranca_so_na_tabela_de_impostos_nao_e_gratuidade(self):
		conta = frappe.db.get_value(
			"Account", {"company": MATRIZ, "is_group": 0, "root_type": "Expense"}, "name"
		)
		taxa = {
			"charge_type": "Actual",
			"account_head": conta,
			"description": "Taxa",
			"tax_amount": 7,
			"cost_center": frappe.db.get_value("Company", MATRIZ, "cost_center"),
		}

		fatura = self.fatura(items=[dict(LINHA_GRATUITA)], taxes=[taxa])
		self.assertEqual(frappe.db.get_value("Sales Invoice", fatura, "base_total"), 0)
		self.recusa("fora dos itens", fatura)

	def test_inscricao_municipal_vai_so_quando_a_empresa_manda(self):
		antes = frappe.db.get_value("Company", MATRIZ, "br_inscricao_municipal")
		self.addCleanup(frappe.db.commit)
		self.addCleanup(self.gravar, "Company", MATRIZ, {"br_inscricao_municipal": antes})
		self.gravar("Company", MATRIZ, {"br_informar_im_nfse": 1, "br_inscricao_municipal": ""})
		frappe.db.commit()
		self.recusa("inscrição municipal")

		self.gravar("Company", MATRIZ, {"br_inscricao_municipal": "123456"})
		self.emitir(self.fatura(), envio=[AUTORIZA])
		self.assertEqual(self.enviada()["prest"]["IM"], "123456")

	def test_cobranca_fora_dos_itens_e_retencao_sao_recusadas(self):
		conta = frappe.db.get_value(
			"Account", {"company": MATRIZ, "is_group": 0, "root_type": "Expense"}, "name"
		)
		centro = frappe.db.get_value("Company", MATRIZ, "cost_center")
		linha = {
			"charge_type": "Actual",
			"account_head": conta,
			"description": "Taxa",
			"tax_amount": 7,
			"cost_center": centro,
		}
		self.recusa("fora dos itens", self.fatura(taxes=[linha]))

		fatura = self.fatura()
		frappe.db.set_value("Sales Invoice", fatura, "br_ir_retido", 1.5)
		frappe.db.commit()
		self.recusa("retenção de tributos federais", fatura)
