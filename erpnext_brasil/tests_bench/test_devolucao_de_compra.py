# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A NF-e de devolução de compra contra um site real, com transporte falso: nada é enviado à SEFAZ.

A devolução nasce pela função do próprio ERPNext (`make_debit_note`). Teste-âncora:
`test_a_devolucao_parcial_sai_para_o_fornecedor_e_espelha_a_compra`.
"""

import frappe
from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.integracao import efd_escrituracao
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.entrada_nfe import importar_nfe
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_emissao_nfe as venda
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ, _uf_de

MODULOS_COBERTOS = ("devolucao_nfe", "partes_da_nota")

FORNECEDOR = "_Teste Fornecedor da Devolucao"
CNPJ_DO_FORNECEDOR = "33444555000181"
CHAVE_DO_FORNECEDOR = montar_chave("11", "2612", CNPJ_DO_FORNECEDOR, "55", "7", "4321", "1", "12345678")
CHAVE_DE_TERCEIRO = montar_chave("11", "2612", "44555666000181", "55", "7", "4321", "1", "12345678")


class TestDevolucaoDeCompra(venda.TestEmissaoNfe):
	"""Herda o preparo da emissão. Os testes da venda ficam no módulo dela: ver o fim deste arquivo."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		if not frappe.db.exists("Supplier", FORNECEDOR):
			frappe.get_doc({"doctype": "Supplier", "supplier_name": FORNECEDOR}).insert(
				ignore_permissions=True
			)

		_uf_de(FORNECEDOR, "Supplier")
		base.TestCteDocumento._completar_endereco(FORNECEDOR)
		cadastro = {
			"tax_id": CNPJ_DO_FORNECEDOR,
			"br_indicador_ie": "Contribuinte ICMS",
			"br_inscricao_estadual": "00000000625213",
		}
		frappe.db.set_value("Supplier", FORNECEDOR, cadastro, update_modified=False)
		frappe.clear_document_cache("Supplier", FORNECEDOR)
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		finalidade = frappe.db.get_value("Item", ITEM, "br_finalidade_compra")
		self._finalidade("Comercialização")
		self.addCleanup(self._finalidade, finalidade)
		linha = {"item_code": ITEM, "qty": 5, "rate": 100, "uom": "Unidade", "br_aliquota_ipi": 5}
		original = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"company": MATRIZ,
				"supplier": FORNECEDOR,
				"currency": "BRL",
				"conversion_rate": 1,
				"br_modalidade_frete": venda.SEM_FRETE,
				# O que a importação do XML do fornecedor gravaria.
				"br_chave_acesso": CHAVE_DO_FORNECEDOR,
				"br_numero_nfe": "4321",
				"items": [{**linha, **venda.TRIBUTOS}],
			}
		)
		original.flags.ignore_permissions = True
		original.insert()
		self.original = original.name
		self.addCleanup(self._apagar, self.original)
		original.submit()
		frappe.db.commit()
		venda.TransporteFalso.enviados = []

	@staticmethod
	def _finalidade(valor) -> None:
		frappe.db.set_value("Item", ITEM, "br_finalidade_compra", valor, update_modified=False)
		frappe.clear_document_cache("Item", ITEM)
		frappe.db.commit()

	@staticmethod
	def _apagar(fatura: str) -> None:
		"""A emissão confirma a transação: sem isto, cada execução deixaria faturas submetidas no site."""
		frappe.db.rollback()
		frappe.db.delete("Transmissao Fiscal", {"documento": fatura})

		for doctype in ("GL Entry", "Payment Ledger Entry"):
			frappe.db.delete(doctype, {"voucher_type": "Purchase Invoice", "voucher_no": fatura})

		for tabela in frappe.get_meta("Purchase Invoice").get_table_fields():
			frappe.db.delete(tabela.options, {"parent": fatura, "parenttype": "Purchase Invoice"})

		frappe.db.delete("Purchase Invoice", {"name": fatura})
		frappe.db.commit()

	def _devolucao(self, quantidade: int = 2):
		doc = make_debit_note(self.original)
		doc.items[0].qty = -quantidade
		doc.br_modalidade_frete = venda.SEM_FRETE
		doc.flags.ignore_permissions = True
		doc.insert()
		self.addCleanup(self._apagar, doc.name)

		return doc

	def _recusada(self, nome: str, motivo: str) -> None:
		antes = frappe.db.get_value("Purchase Invoice", nome, "br_numero_nfe")

		with self.assertRaises(frappe.ValidationError) as contexto:
			emitir_nfe("Purchase Invoice", nome)

		self.assertIn(motivo, str(contexto.exception))
		self.assertEqual(venda.TransporteFalso.enviados, [])
		self.assertEqual(
			frappe.db.get_value("Purchase Invoice", nome, "br_numero_nfe"), antes, "a recusa consumiu número"
		)

	def test_a_devolucao_parcial_sai_para_o_fornecedor_e_espelha_a_compra(self):
		doc = self._devolucao(2)
		resultado = emitir_nfe("Purchase Invoice", doc.name)
		(enviada,) = venda.TransporteFalso.enviados
		inf = enviada["NFe"]["infNFe"]
		(det,) = inf["det"]
		icms = det["imposto"]["ICMS"]["ICMS00"]
		totais = inf["total"]["ICMSTot"]

		self.assertEqual(
			[inf["ide"][tag] for tag in ("tpNF", "finNFe", "NFref")],
			["1", "4", {"refNFe": CHAVE_DO_FORNECEDOR}],
		)
		self.assertIn("Devolucao de compra", inf["ide"]["natOp"])
		self.assertEqual((inf["dest"]["CNPJ"], inf["dest"]["indIEDest"]), (CNPJ_DO_FORNECEDOR, "1"))
		self.assertNotEqual(inf["emit"]["CNPJ"], CNPJ_DO_FORNECEDOR)
		self.assertEqual(det["prod"]["CFOP"], "5202")
		self.assertEqual((float(det["prod"]["qCom"]), det["prod"]["vProd"]), (2.0, "200.00"))
		self.assertEqual((icms["vBC"], icms["vICMS"]), ("200.00", "39.00"))
		self.assertEqual(det["impostoDevol"], {"pDevol": "40.00", "IPI": {"vIPIDevol": "10.00"}})
		self.assertEqual(
			[totais[t] for t in ("vIPI", "vIPIDevol", "vPIS", "vNF")], ["0.00", "10.00", "0.00", "210.00"]
		)
		self.assertEqual([p["tPag"] for p in inf["pag"]["detPag"]], ["90"])
		self.assertNotIn("cobr", inf)
		self.assertEqual(venda.grupos_aninhados(enviada), [])

		# Relido do banco: a chave da devolução é a nossa, e a da compra segue sendo a do fornecedor.
		chaves = [
			frappe.db.get_value("Purchase Invoice", nome, "br_chave_acesso")
			for nome in (doc.name, self.original)
		]
		self.assertEqual(chaves, [resultado["chave_acesso"], CHAVE_DO_FORNECEDOR])
		self.assertEqual(frappe.db.get_value("Purchase Invoice Item", {"parent": doc.name}, "qty"), -2)

	def _regime(self, regime: str) -> None:
		"""Muda o regime da empresa e devolve o anterior ao fim do teste."""
		self.addCleanup(self._gravar_regime, frappe.db.get_value("Company", MATRIZ, "br_regime_tributario"))
		self._gravar_regime(regime)

	@staticmethod
	def _gravar_regime(regime: str) -> None:
		frappe.db.set_value("Company", MATRIZ, "br_regime_tributario", regime, update_modified=False)
		frappe.clear_document_cache("Company", MATRIZ)
		frappe.db.commit()

	def _emitida(self, regime: str) -> tuple:
		self._regime(regime)
		emitir_nfe("Purchase Invoice", self._devolucao(2).name)
		inf = venda.TransporteFalso.enviados[0]["NFe"]["infNFe"]

		return inf, inf["det"][0]

	def test_o_optante_do_simples_destaca_o_icms_do_fornecedor(self):
		"""Resolução CGSN 140/2018, art. 59, § 9º. A apuração do Simples zeraria estes valores."""
		inf, det = self._emitida("Simples Nacional")
		totais = inf["total"]["ICMSTot"]

		self.assertEqual(inf["emit"]["CRT"], "1")
		self.assertEqual(
			det["imposto"]["ICMS"],
			{
				"ICMSSN900": {
					"orig": "1",
					"CSOSN": "900",
					"modBC": "3",
					"vBC": "200.00",
					"pICMS": "19.5000",
					"vICMS": "39.00",
				}
			},
		)
		self.assertEqual(det["impostoDevol"]["IPI"], {"vIPIDevol": "10.00"})
		# O total soma os itens, ou a SEFAZ recusa (531 e 532).
		self.assertEqual([totais[t] for t in ("vBC", "vICMS", "vNF")], ["200.00", "39.00", "210.00"])
		# NT 2026.005, item 2.4: espelho da nota do fornecedor.
		self.assertEqual(det["imposto"]["IBSCBS"]["cClassTrib"], "000001")

	def test_no_excesso_de_sublimite_o_ipi_do_fornecedor_volta(self):
		"""O regime usa CST, mas tem o IPI no DAS: a apuração dele zerava o IPI, e a nota saía a menor sem aviso."""
		inf, det = self._emitida("Simples Nacional - excesso de sublimite de receita bruta")

		self.assertEqual(det["imposto"]["ICMS"]["ICMS00"]["vICMS"], "39.00")
		self.assertEqual(det["impostoDevol"]["IPI"], {"vIPIDevol": "10.00"})
		self.assertEqual(inf["total"]["ICMSTot"]["vNF"], "210.00")

	def test_o_mei_nao_leva_ibs_nem_cbs(self):
		inf, det = self._emitida("Simples Nacional - MEI")

		self.assertEqual(det["imposto"]["ICMS"]["ICMSSN900"]["vICMS"], "39.00")
		self.assertNotIn("IBSCBS", det["imposto"])
		self.assertNotIn("IBSCBSTot", inf["total"])

	def test_a_devolucao_total_e_o_limite_aceito(self):
		emitir_nfe("Purchase Invoice", self._devolucao(5).name)
		(det,) = venda.TransporteFalso.enviados[0]["NFe"]["infNFe"]["det"]

		self.assertEqual((det["prod"]["vProd"], det["impostoDevol"]["pDevol"]), ("500.00", "100.00"))

	def test_quantidade_fora_do_limite_e_recusada(self):
		"""Gravada direto no banco: o ERPNext barra na tela, e a emissão não pode depender disso."""
		doc = self._devolucao(1)

		for quantidade, motivo in ((-6, "mais do que"), (0, "não tem quantidade")):
			with self.subTest(quantidade):
				quantidades = {"qty": quantidade, "stock_qty": quantidade}
				frappe.db.set_value("Purchase Invoice Item", {"parent": doc.name}, quantidades)
				self._recusada(doc.name, motivo)

	def test_devolucao_com_quantidade_positiva_nao_se_grava(self):
		"""A emissão usa o valor sem o sinal, e conta com esta recusa do ERPNext."""
		with self.assertRaises(frappe.ValidationError):
			self._devolucao(-1)

	def test_o_c100_da_devolucao_e_saida_de_emissao_propria(self):
		nome = self._devolucao(1).name
		emitir_nfe("Purchase Invoice", nome)
		devolucao, compra = (
			efd_escrituracao._documento_fiscal(frappe.get_doc("Purchase Invoice", n), "Purchase Invoice", "1")
			for n in (nome, self.original)
		)

		self.assertEqual((devolucao.operacao, devolucao.emissao), ("1", "0"))
		self.assertEqual((compra.operacao, compra.emissao), ("0", "1"))
		self.assertEqual(int(devolucao.serie), int(venda.SERIE))

	def test_a_compra_comum_nao_emite(self):
		frappe.db.set_value("Purchase Invoice", self.original, "br_chave_acesso", "")

		self._recusada(self.original, "só a devolução")

	def test_nota_de_outro_emitente_e_recusada(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Purchase Invoice", self.original, "br_chave_acesso", CHAVE_DE_TERCEIRO)

		self._recusada(doc.name, "não é o fornecedor")

	def test_compra_sem_a_chave_do_fornecedor_e_recusada(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Purchase Invoice", self.original, "br_chave_acesso", "")

		self._recusada(doc.name, "não tem chave de acesso")

	def test_tributacao_mudada_na_devolucao_e_recusada(self):
		doc = self._devolucao(1)
		frappe.db.set_value("Purchase Invoice Item", {"parent": doc.name}, "br_aliquota_icms", 12)

		self._recusada(doc.name, "alíquota do ICMS era 19.5 e está 12")

	def test_a_devolucao_nao_importa_xml(self):
		"""Importar gravaria a chave do fornecedor no lugar da nossa, e a emissão ficaria barrada."""
		doc = self._devolucao(1)

		with self.assertRaisesRegex(frappe.ValidationError, "devolução"):
			importar_nfe("Purchase Invoice", doc.name, "<NFe/>")


# A classe-mãe serve de preparo. Sem isto, os testes da venda rodariam de novo aqui.
for _nome in [n for n in dir(venda.TestEmissaoNfe) if n.startswith("test_")]:
	if _nome not in vars(TestDevolucaoDeCompra):
		setattr(TestDevolucaoDeCompra, _nome, None)
