# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes reais (bench) da apuração de impostos — o módulo do gap 1.2-bis.

Por que este módulo importa mais que os outros
--------------------------------------------------------
`docs/gaps.md`, seção 1.2-bis: *"O maior de todos: a apuração de impostos lia 29 campos
inexistentes"*. O hook estava ligado, o cálculo estava certo, e **nada acontecia** — porque
os campos que ele lia e escrevia não existiam no site.

Foi o maior gap de costura já encontrado no projeto, e até aqui a garantia de que ele
continua pago era a suíte pura conferindo declaração de campo. Declaração e coluna são
coisas diferentes: um `Custom Field` declarado e não instalado passa na suíte pura e falha
no site.

Teste-âncora: `test_os_campos_calculados_voltam_do_banco`. Grava uma nota de verdade e relê
**cada** campo de imposto da linha filha por `frappe.db.get_value`. Se algum não existisse,
o `linha.set(campo, valor)` do módulo passaria em silêncio — o Frappe não reclama de campo
inexistente — e a releitura devolveria `None`.

Reusa as empresas e o item de `test_cfop_sugestao`: os dois exercitam a mesma cadeia de
`doc_events` do `Sales Invoice`, e duplicar o cenário custaria sete cadastros a mais sem
provar nada além.

Como rodar
-----------------
    bench --site v16.localhost run-tests \\
        --module erpnext_brasil.tests_bench.test_documento
"""

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.fiscal.codigos.classificacao import CLASSIFICACAO_TRIBUTARIA, CST_IBS_CBS
from erpnext_brasil.integracao import documento
from erpnext_brasil.integracao.importar_codigos import _garantir_code_list, _gravar_registros
from erpnext_brasil.integracao.repositorio_frappe import RepositorioFrappe

# ⚠️ Importa-se o **módulo**, não a classe de teste.
#
# `from ... import TestSugestaoDeCfop` liga o nome da classe a este módulo, e o coletor do
# unittest a encontra duas vezes: os quatro testes do CFOP rodavam de novo aqui. Não
# quebrava nada — só inflava a contagem e o tempo, e mascarava de qual arquivo veio a falha.
from erpnext_brasil.tests_bench import test_cfop_sugestao
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ, OUTRO_GRUPO

MODULOS_COBERTOS = ("documento", "split_payment")
"""Os módulos de `integracao/` que este arquivo exercita — **declarados**, não inferidos.

Lido por `scripts/cobertura_de_bench.py`. A declaração existe porque as duas inferências
óbvias erram, em direções opostas: por **nome de arquivo**, um teste que cobre três módulos
conta como um; por **import**, um teste que exercita o hook através do `save` — sem importar
o módulo, que é a forma mais forte de testar — conta como zero.

Quanto melhor o teste de bench, menos ele importa o módulo que prova.
"""


CAMPOS_CALCULADOS = (
	"br_base_icms",
	"br_valor_icms",
	"br_valor_ipi",
	"br_ipi_na_base_icms",
	"br_base_pis_cofins",
	"br_valor_pis",
	"br_valor_cofins",
	"br_base_ibs_cbs",
	"br_valor_ibs",
	"br_valor_cbs",
)
"""Tudo o que `mapeamento.resultado_para_campos` devolve, e que o módulo grava na linha.

Fixado aqui de propósito: a lista é o **contrato** entre o cálculo e o formulário. Derivá-la
do próprio `resultado_para_campos` faria o teste concordar com o código por construção — e
um campo removido do dicionário sairia da lista sem que nada acusasse.
"""


ITEM_TRIBUTADO = {
	"item_code": ITEM,
	"qty": 2,
	"rate": 500,
	"uom": "Unidade",
	"br_aliquota_icms": 17.5,
}

ALIQUOTAS_2027 = {"br_aliquota_ibs_uf": 0.05, "br_aliquota_ibs_mun": 0.05, "br_aliquota_cbs": 10.4}
"""De março de 2027 em diante, a venda sem classificação só passa com as alíquotas informadas."""


class TestApuracaoNoDocumento(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		# Os mesmos sete cadastros que `test_cfop_sugestao` prepara. Chamar o `setUpClass`
		# dele é mais honesto que copiar: se as exigências do ERPNext mudarem, muda num
		# lugar só.
		test_cfop_sugestao.TestSugestaoDeCfop.setUpClass()

	def _nota(self, **extras) -> str:
		doc = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": MATRIZ,
				"customer": f"Cliente {OUTRO_GRUPO}",
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"items": [{"item_code": ITEM, "qty": 2, "rate": 500, "uom": "Unidade"}],
				**extras,
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()

		return doc.name

	def _linha(self, nota: str, campos):
		"""⚠️ Relê a linha filha **do banco**, não do objeto devolvido pelo `insert`.

		É a diferença que dá sentido ao teste: `linha.set(campo, valor)` num campo que não
		existe não levanta erro, e o objeto em memória mostraria o valor mesmo assim.
		"""
		return frappe.db.get_value("Sales Invoice Item", {"parent": nota}, campos, as_dict=True)

	def test_os_campos_calculados_voltam_do_banco(self):
		"""Teste-âncora do gap 1.2-bis: os campos existem **como coluna**, não só como
		declaração."""
		nota = self._nota()
		lidos = self._linha(nota, list(CAMPOS_CALCULADOS))

		self.assertIsNotNone(lidos, "nenhuma linha encontrada para a nota")

		for campo in CAMPOS_CALCULADOS:
			with self.subTest(campo=campo):
				self.assertIn(campo, lidos)
				self.assertIsNotNone(lidos[campo], f"{campo} voltou vazio: o hook não gravou")

	def test_as_colunas_existem_de_verdade(self):
		"""Separado do âncora para que a causa apareça nomeada.

		Sem ele, um campo faltando faria o teste acima falhar com "voltou vazio", que também
		é o sintoma de o hook não ter rodado — dois problemas com o mesmo sintoma.
		"""
		for campo in CAMPOS_CALCULADOS:
			with self.subTest(campo=campo):
				self.assertTrue(
					frappe.db.has_column("Sales Invoice Item", campo),
					f"{campo} não é coluna de Sales Invoice Item",
				)

	def test_as_bases_acompanham_o_valor_da_linha(self):
		"""Duas unidades a 500 dão 1.000 de mercadoria, e a base das contribuições parte daí. A do ICMS fica
		zerada enquanto a linha não tem alíquota: item sem imposto não informa base na nota (rejeição 531).
		"""
		nota = self._nota()
		lidos = self._linha(nota, ["br_base_icms", "br_base_pis_cofins", "amount"])

		self.assertEqual(1000.0, float(lidos["amount"]))
		self.assertEqual(1000.0, float(lidos["br_base_pis_cofins"]), "a apuração não rodou")
		self.assertEqual(0.0, float(lidos["br_base_icms"]))

	def test_o_escape_desliga_a_apuracao(self):
		"""`br_apurar_impostos = 0` é o escape consciente para documento importado de
		terceiro: recalcular sobre os impostos do emitente produziria valores que não
		conferem com o XML recebido.

		O teste prova que o escape **desliga de verdade**, e não só está escrito.
		"""
		nota = self._nota(br_apurar_impostos=0)
		lidos = self._linha(nota, ["br_base_pis_cofins", "br_valor_pis"])

		self.assertEqual(0.0, float(lidos["br_base_pis_cofins"] or 0))
		self.assertEqual(0.0, float(lidos["br_valor_pis"] or 0))

	def test_com_aliquota_o_imposto_sai_calculado(self):
		"""A alíquota do ICMS vive **na linha**, não no item nem na empresa.

		⚠️ Consequência que este teste registra: uma linha sem `br_aliquota_icms` produz
		**base e imposto zero**, sem aviso. É correto — a alíquota depende de CST,
		UF e produto, e inventar um padrão seria pior —, mas explica por que a primeira
		versão deste teste esperava imposto onde não havia: ele media um documento sem
		classificação fiscal.

		Com 17,5% sobre 1.000, o valor sai de verdade.
		"""
		nota = self._nota(
			items=[
				{
					"item_code": ITEM,
					"qty": 2,
					"rate": 500,
					"uom": "Unidade",
					"br_aliquota_icms": 17.5,
				}
			]
		)
		lidos = self._linha(nota, ["br_base_icms", "br_valor_icms"])

		self.assertEqual(1000.0, float(lidos["br_base_icms"]))
		self.assertEqual(175.0, float(lidos["br_valor_icms"]))

	def test_a_apuracao_e_ligada_por_padrao(self):
		"""`doc.get("br_apurar_impostos", True)` — ausente significa **ligado**.

		Se o padrão fosse desligado, todo documento novo sairia sem imposto, e o sintoma
		seria idêntico ao do gap 1.2-bis: hook ligado, nada acontecendo. Mede-se pela
		**base de PIS/COFINS**, que é calculada mesmo sem alíquota de ICMS.
		"""
		nota = self._nota()

		self.assertGreater(float(self._linha(nota, ["br_base_pis_cofins"])["br_base_pis_cofins"] or 0), 0)

	def test_competencia_2027_grava_pis_e_cofins_zerados(self):
		"""PIS e COFINS foram extintos em 2027 (LC 214/2025): a linha volta zerada do banco."""
		nota = self._nota(
			br_ano_competencia=2027,
			items=[
				{
					"item_code": ITEM,
					"qty": 2,
					"rate": 500,
					"uom": "Unidade",
					"br_aliquota_ibs_uf": 0.05,
					"br_aliquota_ibs_mun": 0.05,
					"br_aliquota_cbs": 10.4,
				}
			],
		)
		lidos = self._linha(nota, ["br_base_pis_cofins", "br_valor_pis", "br_valor_cofins", "br_valor_cbs"])

		self.assertEqual(lidos.br_base_pis_cofins, 0)
		self.assertEqual(lidos.br_valor_pis, 0)
		self.assertEqual(lidos.br_valor_cofins, 0)
		self.assertGreater(lidos.br_valor_cbs, 0)

	def _exercicio_de_2027(self) -> None:
		if not frappe.db.exists("Fiscal Year", {"year_start_date": "2027-01-01"}):
			frappe.get_doc(
				{
					"doctype": "Fiscal Year",
					"year": "_Teste 2027",
					"year_start_date": "2027-01-01",
					"year_end_date": "2027-12-31",
				}
			).insert(ignore_permissions=True)

	def _nota_em(self, data: str, **da_linha) -> str:
		linha = {**ITEM_TRIBUTADO, **da_linha}

		return self._nota(set_posting_time=1, posting_date=data, due_date=data, items=[linha])

	def test_pis_e_cofins_valem_ate_fevereiro_de_2027(self):
		"""A cobrança de CBS e IBS começa em 01/03/2027: um dia separa os dois regimes."""
		self._exercicio_de_2027()
		fevereiro = self._linha(self._nota_em("2027-02-28"), ["br_valor_pis", "br_valor_cofins"])
		marco = self._linha(
			self._nota_em("2027-03-01", **ALIQUOTAS_2027), ["br_valor_pis", "br_valor_cofins"]
		)

		self.assertGreater(fevereiro.br_valor_pis, 0)
		self.assertGreater(fevereiro.br_valor_cofins, 0)
		self.assertEqual((marco.br_valor_pis, marco.br_valor_cofins), (0, 0))

	def test_a_devolucao_estorna_pelas_regras_da_nota_original(self):
		"""Venda de 2026 devolvida em março de 2027: o PIS e a COFINS da venda voltam negativos."""
		self._exercicio_de_2027()
		original = frappe.get_doc("Sales Invoice", self._nota_em("2026-12-10"))
		original.flags.ignore_permissions = True
		original.submit()

		devolucao = self._nota(
			is_return=1,
			return_against=original.name,
			set_posting_time=1,
			posting_date="2027-03-10",
			due_date="2027-03-10",
			items=[{**ITEM_TRIBUTADO, "qty": -2, "sales_invoice_item": original.items[0].name}],
		)
		campos = ["br_valor_icms", "br_valor_pis", "br_valor_cofins"]
		venda, estorno = self._linha(original.name, campos), self._linha(devolucao, campos)

		for campo in campos:
			with self.subTest(campo):
				self.assertGreater(venda[campo], 0)
				self.assertEqual(estorno[campo], -venda[campo])

	def test_ipi_em_2027_avisa_sem_mudar_o_valor(self):
		self._exercicio_de_2027()
		linha = {**ITEM_TRIBUTADO, **ALIQUOTAS_2027, "br_aliquota_ipi": 10}
		frappe.clear_messages()
		nota = self._nota(set_posting_time=1, posting_date="2027-03-01", due_date="2027-03-01", items=[linha])

		self.assertIn("Zona Franca de Manaus", str(frappe.get_message_log()))
		self.assertEqual(float(self._linha(nota, ["br_valor_ipi"]).br_valor_ipi), 100.0)

	def _tabela_oficial(self) -> None:
		"""Um código tributado e um isento, gravados pelo importador, e a leitura sem o cache da requisição."""
		for lista in (CST_IBS_CBS, CLASSIFICACAO_TRIBUTARIA):
			_garantir_code_list(lista, None)

		_gravar_registros(
			CST_IBS_CBS,
			[
				(cst, cst, {"indicadores": {"ind_gIBSCBS": exige}})
				for cst, exige in (("200", "1"), ("400", "0"))
			],
		)
		documentos = {"indNFe": "1"}
		_gravar_registros(
			CLASSIFICACAO_TRIBUTARIA,
			[
				(
					codigo,
					codigo,
					{"cst": codigo[:3], "pRedIBS": red, "pRedCBS": red, "documentos": documentos},
				)
				for codigo, red in (("200028", "60"), ("400001", "0"))
			],
		)
		dubles = mock.patch.object(documento, "repositorio_da_requisicao", RepositorioFrappe)
		dubles.start()
		self.addCleanup(dubles.stop)

	def test_venda_com_reducao_e_sem_aliquota_e_recusada_e_nao_fica_gravada(self):
		"""O Frappe entrega a alíquota vazia como zero: a venda saía sem CBS e IBS, sem aviso."""
		self._exercicio_de_2027()
		self._tabela_oficial()
		classe = {"br_cst_ibs_cbs": "200", "br_cclasstrib": "200028"}
		gravadas = frappe.db.count("Sales Invoice Item", {"br_cclasstrib": "200028"})

		with self.assertRaisesRegex(frappe.ValidationError, "informe a alíquota de IBS estadual"):
			self._nota_em("2027-03-01", **classe)

		self.assertEqual(frappe.db.count("Sales Invoice Item", {"br_cclasstrib": "200028"}), gravadas)

		# Fevereiro ainda segue as regras de 2026.
		self._nota_em("2027-02-28", **classe)

	def test_isencao_da_tabela_oficial_passa_com_zero(self):
		self._exercicio_de_2027()
		self._tabela_oficial()
		nota = self._nota_em("2027-03-01", br_cst_ibs_cbs="400", br_cclasstrib="400001")
		lidos = self._linha(nota, ["br_valor_ibs", "br_valor_cbs"])

		self.assertEqual((lidos.br_valor_ibs, lidos.br_valor_cbs), (0, 0))

	def test_split_payment_de_nota_a_vista_e_parcelada(self):
		"""LC 214/2025, art. 34, II: na parcelada, a segregação é proporcional em cada parcela."""
		from erpnext_brasil.integracao.split_payment import simular_split

		linha = {**ITEM_TRIBUTADO, **ALIQUOTAS_2027}
		a_vista = self._nota(br_ano_competencia=2027, items=[dict(linha)])
		hoje = frappe.utils.today()
		parcelada = self._nota(
			br_ano_competencia=2027,
			items=[dict(linha)],
			payment_schedule=[
				{"due_date": hoje, "invoice_portion": 50},
				{"due_date": frappe.utils.add_days(hoje, 30), "invoice_portion": 50},
			],
		)

		for nota, parcelas in ((a_vista, 1), (parcelada, 2)):
			with self.subTest(parcelas=parcelas):
				gravado = self._linha(nota, ["br_valor_ibs", "br_valor_cbs"])
				resultado = simular_split(nota)

				self.assertEqual(len(resultado["parcelas"]), parcelas)
				self.assertGreater(resultado["total_cbs"], 0)
				self.assertAlmostEqual(resultado["total_cbs"], float(gravado.br_valor_cbs), 2)
				self.assertAlmostEqual(resultado["total_ibs"], float(gravado.br_valor_ibs), 2)
