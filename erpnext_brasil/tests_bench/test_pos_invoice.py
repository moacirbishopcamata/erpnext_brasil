# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O caixa no modo `POS Invoice` num site real, com transporte falso: nada é enviado à SEFAZ.

O ERPNext 16 exige um caixa aberto até para gravar o rascunho, então o teste abre um. Tudo é desfeito no fim.

Teste-âncora: `test_o_fechamento_do_caixa_nao_declara_a_venda_de_novo`. A fatura consolidada repete as vendas do dia, e
declará-la dobraria o imposto.
"""

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from erpnext_brasil.fiscal.documento.chave_acesso import formatar
from erpnext_brasil.integracao.consumo_indevido import BloqueadoPorConsumoIndevido, registrar_resposta
from erpnext_brasil.integracao.efd_apuracao import apuracao_do_periodo
from erpnext_brasil.integracao.efd_escrituracao import bloco_c_do_periodo
from erpnext_brasil.integracao.emissao_nfce import emitir_nfce
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.transporte_sefaz import TransporteSefaz
from erpnext_brasil.tests.test_assinador_local import _gerar_pfx
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_emissao_nfce as caixa
from erpnext_brasil.tests_bench import test_emissao_nfe as nota
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, LISTA, MATRIZ

MODULOS_COBERTOS = (
	"documento",
	"validacao_fiscal",
	"emissao_nfce",
	"leitura_em_lote",
	"efd_apuracao",
	"efd_escrituracao",
)


class TestPosInvoice(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		caixa.TestEmissaoNfce.setUpClass()

	def setUp(self):
		caixa.TestEmissaoNfce.setUp(self)
		# A recusa e o bloqueio gravam com `commit`; aqui tudo tem de ser desfeito no fim.
		sem_commit = mock.patch.object(frappe.db, "commit")
		sem_commit.start()
		self.addCleanup(sem_commit.stop)
		# No ERPNext 16 o caixa pode gerar `Sales Invoice` direto; este teste é do outro modo.
		frappe.db.set_single_value("POS Settings", "invoice_type", "POS Invoice")
		abreviatura = frappe.db.get_value("Company", MATRIZ, "abbr")
		conta = {"company": MATRIZ, "is_group": 0}
		deposito = frappe.db.get_value("Warehouse", conta, "name")
		especie = frappe.db.get_value("Account", {**conta, "account_type": "Cash"}, "name")
		modo = frappe.get_doc("Mode of Payment", "Cash")

		if MATRIZ not in [linha.company for linha in modo.accounts]:
			modo.append("accounts", {"company": MATRIZ, "default_account": especie})
			modo.save()

		self.perfil = (
			frappe.get_doc(
				{
					"doctype": "POS Profile",
					"name": f"Caixa de teste {abreviatura}",
					"company": MATRIZ,
					"warehouse": deposito,
					"currency": "BRL",
					"selling_price_list": LISTA,
					"write_off_account": frappe.db.get_value(
						"Account", {**conta, "root_type": "Expense"}, "name"
					),
					"write_off_cost_center": frappe.db.get_value("Cost Center", conta, "name"),
					"write_off_limit": 1,
					"payments": [{"mode_of_payment": "Cash", "default": 1}],
				}
			)
			.insert()
			.name
		)
		frappe.get_doc(
			{
				"doctype": "POS Opening Entry",
				"company": MATRIZ,
				"pos_profile": self.perfil,
				"user": frappe.session.user,
				"period_start_date": frappe.utils.now_datetime(),
				"posting_date": frappe.utils.today(),
				"balance_details": [{"mode_of_payment": "Cash", "opening_amount": 0}],
			}
		).insert().submit()

	def tearDown(self):
		frappe.db.rollback()

	def _venda(self, cliente: str = base.DESTINATARIO, **linha) -> str:
		item = {"item_code": ITEM, "qty": 2, "rate": 100, "uom": "Unidade"}
		venda = frappe.get_doc(
			{
				"doctype": "POS Invoice",
				"company": MATRIZ,
				"customer": cliente,
				"is_pos": 1,
				"pos_profile": self.perfil,
				"currency": "BRL",
				"conversion_rate": 1,
				"selling_price_list": LISTA,
				"price_list_currency": "BRL",
				"plc_conversion_rate": 1,
				"items": [{**item, "br_aliquota_icms": 19.5, **linha}],
				"payments": [{"mode_of_payment": "Cash", "amount": 200}],
			}
		)
		venda.flags.ignore_permissions = True

		return venda.insert().name

	def test_a_apuracao_da_venda_do_caixa_persiste(self):
		nome = self._venda()
		linha = frappe.db.get_value(
			"POS Invoice Item",
			{"parent": nome},
			["br_aliquota_icms", "br_base_icms", "br_valor_icms", "br_valor_pis"],
			as_dict=True,
		)

		self.assertEqual((float(linha.br_aliquota_icms), float(linha.br_base_icms)), (19.5, 200.0))
		self.assertAlmostEqual(float(linha.br_valor_icms), 39.0)
		self.assertGreater(float(linha.br_valor_pis), 0)

	def _enviada(self, cliente: str = caixa.CONSUMIDOR) -> str:
		nome = self._venda(cliente, **nota.TRIBUTOS)
		frappe.get_doc("POS Invoice", nome).submit()

		return nome

	def _gravado(self, venda: str, *campos):
		return frappe.db.get_value("POS Invoice", venda, campos)

	def test_a_venda_emite_nfce_e_o_cupom_do_caixa_a_imprime(self):
		venda = self._enviada()
		resultado = emitir_nfce(venda, "POS Invoice")
		chave, numero_nfce, numero_nfe = self._gravado(
			venda, "br_chave_acesso", "br_numero_nfce", "br_numero_nfe"
		)
		(enviada,) = nota.TransporteFalso.enviados
		(item,) = enviada["NFe"]["infNFe"]["det"]

		self.assertEqual((resultado["chave_acesso"], chave[20:22]), (chave, "65"))
		self.assertEqual((int(chave[25:34]), numero_nfe), (int(numero_nfce), None))
		self.assertEqual(item["prod"]["vProd"], "200.00")
		self.assertIn(formatar(chave), frappe.get_print("POS Invoice", venda, "Cupom NFC-e do Caixa"))

		for emitir in (lambda: emitir_nfce(venda, "POS Invoice"), lambda: emitir_nfe("POS Invoice", venda)):
			with self.assertRaises(frappe.ValidationError):
				emitir()

		self.assertEqual(len(nota.TransporteFalso.enviados), 1)

	def _fechar_o_caixa(self, *vendas) -> str:
		"""Consolida as vendas pelo código do ERPNext e devolve a fatura."""
		# Os testes do ERPNext deixam no site dimensões contábeis sem coluna no `POS Profile`, e a consolidação as lê.
		for dimensao in frappe.get_all("Accounting Dimension", pluck="name"):
			frappe.db.set_value("Accounting Dimension", dimensao, "disabled", 1)

		linha = {"customer": caixa.CONSUMIDOR, "posting_date": today(), "grand_total": 200}
		fechamento = frappe.get_doc(
			{
				"doctype": "POS Invoice Merge Log",
				"posting_date": today(),
				"posting_time": frappe.utils.nowtime(),
				"company": MATRIZ,
				"merge_invoices_based_on": "Customer",
				"customer": caixa.CONSUMIDOR,
				"pos_invoices": [{**linha, "pos_invoice": venda} for venda in vendas],
			}
		)
		fechamento.insert(ignore_permissions=True).submit()

		return self._gravado(vendas[0], "consolidated_invoice")

	def _contas_de_tributos(self) -> None:
		"""Com contas, a apuração escreve linhas de imposto, que a consolidação soma."""
		passivo = {"company": MATRIZ, "is_group": 0, "root_type": "Liability", "account_type": "Tax"}
		conta = frappe.db.get_value("Account", passivo, "name")
		self.assertTrue(conta, "o plano de contas do teste não tem conta de tributos")
		campos = {f"br_conta_{tributo}": conta for tributo in ("icms", "pis", "cofins")}
		self.addCleanup(frappe.clear_document_cache, "Company", MATRIZ)
		frappe.db.set_value("Company", MATRIZ, campos)
		frappe.clear_document_cache("Company", MATRIZ)
		self.conta_de_tributos = conta

	def _afastar_vendas_de_outros_testes(self) -> None:
		"""Os testes do cupom gravam vendas de verdade, algumas sem nota, e a EFD lê o dia inteiro.

		Mudar a data as tira do período; o `rollback` do fim do teste a devolve.
		"""
		do_dia = {"company": MATRIZ, "posting_date": today()}
		frappe.db.set_value("Sales Invoice", do_dia, "posting_date", "2000-01-01", update_modified=False)

	def test_a_efd_diz_qual_venda_esta_sem_nota(self):
		self._afastar_vendas_de_outros_testes()
		venda = self._enviada()

		with self.assertRaisesRegex(frappe.ValidationError, venda):
			bloco_c_do_periodo(MATRIZ, today(), today())

	def test_o_fechamento_do_caixa_nao_declara_a_venda_de_novo(self):
		self._afastar_vendas_de_outros_testes()
		self._contas_de_tributos()
		periodo = (MATRIZ, today(), today())
		antes = apuracao_do_periodo(*periodo).debitos
		vendas = [self._enviada(), self._enviada()]
		chaves = {emitir_nfce(venda, "POS Invoice")["chave_acesso"] for venda in vendas}
		fatura = self._fechar_o_caixa(*vendas)
		c100 = [linha for linha in bloco_c_do_periodo(*periodo) if linha["REG"] == "C100"]

		self.assertEqual({c["CHV_NFE"] for c in c100 if c["CHV_NFE"] in chaves}, chaves)
		self.assertNotIn(fatura, [c["NUM_DOC"] for c in c100])
		self.assertAlmostEqual(float(apuracao_do_periodo(*periodo).debitos - antes), 78.0)

		consolidada = frappe.get_doc("Sales Invoice", fatura)
		self.assertFalse(consolidada.br_chave_acesso, "a chave de um cupom foi parar na fatura de todos")
		self.assertFalse(consolidada.br_numero_nfce)
		self.assertEqual(float(consolidada.grand_total), 400.0)

		with self.assertRaises(frappe.ValidationError):
			emitir_nfe("Sales Invoice", fatura)

	def test_o_razao_recebe_o_imposto_das_vendas_uma_vez(self):
		self._contas_de_tributos()
		vendas = [self._enviada(), self._enviada()]
		tributos = ["br_valor_icms", "br_valor_pis", "br_valor_cofins"]
		linhas = frappe.get_all("POS Invoice Item", {"parent": ["in", vendas]}, tributos)
		apurado = sum(sum(float(valor or 0) for valor in linha.values()) for linha in linhas)
		fatura = self._fechar_o_caixa(*vendas)
		conta = {"voucher_no": fatura, "account": self.conta_de_tributos, "is_cancelled": 0}
		lancado = frappe.get_all("GL Entry", conta, ["credit", "debit"])

		self.assertGreater(apurado, 78)
		self.assertAlmostEqual(sum(float(e.credit) - float(e.debit) for e in lancado), apurado, 2)

	def test_cnpj_bloqueado_pela_sefaz_nao_gera_requisicao(self):
		"""Transporte de verdade, com a rede vigiada: insistir durante o bloqueio (656) o prolonga."""
		emissao = "erpnext_brasil.integracao.emissao_nfe"
		venda = self._enviada()
		cnpj = "".join(c for c in frappe.db.get_value("Company", MATRIZ, "tax_id") if c.isalnum())
		registrar_resposta(cnpj, "homologacao", "656", "Consumo indevido", company=MATRIZ)

		with (
			mock.patch(f"{emissao}.TransporteSefaz", TransporteSefaz),
			mock.patch(
				f"{emissao}.carregar_certificado_da_empresa", lambda company: (_gerar_pfx(), "teste123")
			),
			mock.patch("requests.sessions.Session.request") as rede,
			self.assertRaises(BloqueadoPorConsumoIndevido),
		):
			emitir_nfce(venda, "POS Invoice")

		rede.assert_not_called()

	def test_venda_a_ente_publico_nao_sai_do_caixa(self):
		venda = self._enviada()
		frappe.db.set_value("POS Invoice", venda, "br_ente_publico", "Município")

		for emitir in (lambda: emitir_nfce(venda, "POS Invoice"), lambda: emitir_nfe("POS Invoice", venda)):
			with self.assertRaisesRegex(frappe.ValidationError, "ente público"):
				emitir()

		self.assertEqual(nota.TransporteFalso.enviados, [])

	def test_nfce_nao_sai_de_outro_documento(self):
		with self.assertRaises(frappe.ValidationError):
			emitir_nfce("qualquer", "Delivery Note")
