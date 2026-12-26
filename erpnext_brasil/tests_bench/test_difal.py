# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O DIFAL do cadastro à nota, contra um site real e com transporte falso: nada é enviado à SEFAZ.

O cliente do preparo está na mesma UF da empresa; aqui ele muda para São Paulo, e volta ao fim de cada teste.
Teste-âncora: `test_a_nota_leva_o_difal_que_a_fatura_gravou`.
"""

import frappe

from erpnext_brasil.integracao.efd_apuracao import bloco_e_do_periodo
from erpnext_brasil.integracao.efd_difal import aviso_do_difal
from erpnext_brasil.integracao.efd_escrituracao import bloco_c_do_periodo
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.partes_da_nota import uf_da_parte
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_devolucao_nfe as devolucao
from erpnext_brasil.tests_bench import test_emissao_nfe as venda
from erpnext_brasil.tests_bench.test_cfop_sugestao import ITEM, MATRIZ
from erpnext_brasil.tests_bench.test_cte_documento import DESTINATARIO

MODULOS_COBERTOS = ("difal", "efd_difal")

DESTINO = "SP"
DIA = f"{frappe.utils.now_datetime().year}-03-05"
"""Dia só da escrituração: as vendas dos outros testes ficam no site, algumas sem chave de acesso."""
CADASTRO = "Aliquota Interna ICMS"
TRIBUTOS = {**venda.TRIBUTOS, "br_aliquota_icms": 12}


class TestDifal(venda.TestEmissaoNfe):
	"""Herda o preparo da emissão. Os testes da venda ficam no módulo dela: ver o fim deste arquivo."""

	def setUp(self):
		super().setUp()
		self.endereco = frappe.db.get_value(
			"Dynamic Link",
			{"link_doctype": "Customer", "link_name": DESTINATARIO, "parenttype": "Address"},
			"parent",
		)
		self.addCleanup(self._mudar_uf, frappe.db.get_value("Address", self.endereco, "state"))
		self._mudar_uf(DESTINO)
		self._cadastrar("")

	def _mudar_uf(self, uf: str) -> None:
		frappe.db.set_value("Address", self.endereco, "state", uf, update_modified=False)
		frappe.clear_document_cache("Address", self.endereco)
		frappe.db.commit()

	def _cadastrar(self, ncm: str, aliquota: float = 18, fcp: float = 2, desde: str = "2020-01-01"):
		doc = frappe.get_doc(
			{
				"doctype": CADASTRO,
				"uf": DESTINO,
				"company": MATRIZ,
				"prefixo_ncm": ncm,
				"vigente_desde": desde,
				"aliquota": aliquota,
				"aliquota_fcp": fcp,
				"fundamento": "Número de teste, sem valor legal",
			}
		)
		self.addCleanup(self._apagar_cadastro, self._nome(ncm, desde))
		doc.insert(ignore_permissions=True)
		frappe.db.commit()

		return doc

	@staticmethod
	def _nome(ncm: str = "", desde: str = "2020-01-01") -> str:
		chave = "-".join(filter(None, (DESTINO, ncm, desde)))

		return f"{chave} - {frappe.db.get_value('Company', MATRIZ, 'abbr')}"

	@staticmethod
	def _apagar_cadastro(nome: str) -> None:
		frappe.db.delete(CADASTRO, {"name": nome})
		frappe.db.commit()

	def _venda(self, indicador: str = "Não Contribuinte", **tributos):
		linha = {"item_code": ITEM, "qty": 1, "rate": 1000, "uom": "Unidade", **TRIBUTOS, **tributos}
		doc = base.TestCteDocumento._fatura(
			self,
			br_natureza_operacao="Venda de mercadoria",
			br_natureza_transporte="",
			br_modalidade_frete=venda.SEM_FRETE,
			br_indicador_ie=indicador,
			items=[linha],
		)
		doc.flags.ignore_permissions = True
		self.addCleanup(devolucao.TestDevolucaoNfe._apagar, doc.name)

		return doc

	@staticmethod
	def _gravada(doc) -> tuple:
		"""Relida do banco, e não do objeto que a gravou."""
		campos = ["br_regra_difal", "br_valor_difal", "br_valor_fcp_destino"]

		return frappe.db.get_value("Sales Invoice Item", {"parent": doc.name}, campos)

	def test_a_nota_leva_o_difal_que_a_fatura_gravou(self):
		doc = self._venda()
		doc.submit()
		self.assertEqual(self._gravada(doc), (self._nome(), 60, 20))

		emitir_nfe("Sales Invoice", doc.name)
		inf = venda.TransporteFalso.enviados[0]["NFe"]["infNFe"]

		self.assertEqual(inf["ide"]["idDest"], "2")
		self.assertEqual(
			inf["det"][0]["imposto"]["ICMSUFDest"],
			{
				"vBCUFDest": "1000.00",
				"vBCFCPUFDest": "1000.00",
				"pFCPUFDest": "2.0000",
				"pICMSUFDest": "18.0000",
				"pICMSInter": "12.00",
				"pICMSInterPart": "100.0000",
				"vFCPUFDest": "20.00",
				"vICMSUFDest": "60.00",
				"vICMSUFRemet": "0.00",
			},
		)
		total = inf["total"]["ICMSTot"]
		self.assertEqual(
			[total[t] for t in ("vFCPUFDest", "vICMSUFDest", "vNF")], ["20.00", "60.00", "1000.00"]
		)

	def test_sem_cadastro_o_rascunho_salva_e_o_envio_e_recusado(self):
		self._apagar_cadastro(self._nome())
		doc = self._venda()
		frappe.db.commit()

		with self.assertRaisesRegex(frappe.ValidationError, "falta a alíquota interna de SP"):
			doc.submit()

		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value("Sales Invoice", doc.name, "docstatus"), 0)

	def test_a_aliquota_interna_da_origem_nao_serve_para_outra_uf(self):
		doc = self._venda(br_aliquota_icms=19.5)

		with self.assertRaisesRegex(frappe.ValidationError, "interestadual"):
			doc.submit()

	def test_quem_nao_deve_sai_sem_o_grupo(self):
		self.assertEqual(self._gravada(self._venda("Contribuinte ICMS")), (None, 0, 0))
		self._mudar_uf(uf_da_parte("Company", MATRIZ))
		self.assertEqual(self._gravada(self._venda(br_aliquota_icms=19.5)), (None, 0, 0))

	def test_o_ncm_do_item_vence_a_regra_geral(self):
		self._cadastrar("2203", aliquota=25, fcp=0)

		self.assertEqual(self._gravada(self._venda()), (self._nome("2203"), 130, 0))

	def test_mudar_o_cadastro_nao_muda_a_venda_enviada(self):
		doc = self._venda()
		doc.submit()
		regra = frappe.get_doc(CADASTRO, self._nome())
		regra.aliquota = 25
		regra.save(ignore_permissions=True)
		emitir_nfe("Sales Invoice", doc.name)
		inf = venda.TransporteFalso.enviados[0]["NFe"]["infNFe"]

		self.assertEqual(inf["total"]["ICMSTot"]["vICMSUFDest"], "60.00")

	def test_a_devolucao_espelha_a_venda(self):
		doc = self._venda()
		doc.submit()
		emitir_nfe("Sales Invoice", doc.name)
		venda.TransporteFalso.enviados = []
		volta = devolucao.make_sales_return(doc.name)
		volta.flags.ignore_permissions = True
		volta.insert()
		self.addCleanup(devolucao.TestDevolucaoNfe._apagar, volta.name)
		self.assertEqual(self._gravada(volta)[1:], (-60, -20))
		volta.submit()
		emitir_nfe("Sales Invoice", volta.name)
		inf = venda.TransporteFalso.enviados[0]["NFe"]["infNFe"]

		self.assertEqual(inf["total"]["ICMSTot"]["vICMSUFDest"], "60.00")

	def test_o_cadastro_repetido_ou_impossivel_e_recusado(self):
		with self.assertRaises(frappe.DuplicateEntryError):
			self._cadastrar("")

		frappe.db.rollback()

		with self.assertRaisesRegex(frappe.ValidationError, "100%"):
			self._cadastrar("", aliquota=99, fcp=1, desde="2021-01-01")

	def _emitida_no_dia(self, doc):
		doc.update({"set_posting_time": 1, "posting_date": DIA, "due_date": DIA, "payment_schedule": []})
		doc.save()
		doc.submit()
		emitir_nfe("Sales Invoice", doc.name)

		return doc

	@staticmethod
	def _escriturado() -> tuple[list[dict], list[dict]]:
		"""Os C101 do dia e os registros do DIFAL no Bloco E."""
		bloco_c, bloco_e = bloco_c_do_periodo(MATRIZ, DIA, DIA), bloco_e_do_periodo(MATRIZ, DIA, DIA)

		return (
			[linha for linha in bloco_c if linha["REG"] == "C101"],
			[linha for linha in bloco_e if linha["REG"] in ("E300", "E310")],
		)

	def test_a_efd_escritura_a_venda_e_a_devolucao(self):
		self.assertEqual(self._escriturado(), ([], []))
		venda_do_dia = self._emitida_no_dia(self._venda())
		(c101,), (e300, e310) = self._escriturado()

		self.assertEqual(
			(c101["VL_ICMS_UF_DEST"], c101["VL_FCP_UF_DEST"], c101["VL_ICMS_UF_REM"]), (60, 20, 0)
		)
		self.assertEqual(e300["UF"], DESTINO)
		self.assertEqual((e310["VL_RECOL_DIFAL"], e310["VL_RECOL_FCP"]), (60, 20))

		volta = devolucao.make_sales_return(venda_do_dia.name)
		volta.flags.ignore_permissions = True
		volta.insert()
		self.addCleanup(devolucao.TestDevolucaoNfe._apagar, volta.name)
		self._emitida_no_dia(volta)
		(_, c101), (_, e310) = self._escriturado()

		self.assertEqual(
			(c101["VL_ICMS_UF_DEST"], c101["VL_FCP_UF_DEST"], c101["VL_ICMS_UF_REM"]), (0, 20, 60)
		)
		self.assertEqual((e310["VL_TOT_CREDITOS_DIFAL"], e310["VL_TOT_CRED_FCP"]), (60, 20))
		self.assertEqual((e310["VL_RECOL_DIFAL"], e310["VL_RECOL_FCP"]), (0, 0))

	def test_o_c101_vem_logo_depois_do_c100(self):
		self._emitida_no_dia(self._venda())
		registros = [linha["REG"] for linha in bloco_c_do_periodo(MATRIZ, DIA, DIA)]

		self.assertEqual(registros, ["C001", "C100", "C101", "C190", "C990"])

	def test_a_uf_da_escrituracao_e_a_da_venda_e_nao_a_do_cadastro_de_hoje(self):
		self._emitida_no_dia(self._venda())
		self._mudar_uf("BA")

		self.assertEqual(self._escriturado()[1][0]["UF"], DESTINO)

	def test_a_cancelada_nao_entra(self):
		doc = self._emitida_no_dia(self._venda())
		frappe.db.set_value("Sales Invoice", doc.name, "docstatus", 2)

		self.assertEqual(self._escriturado(), ([], []))

	def test_a_efd_avisa_o_que_falta_preencher(self):
		self.assertEqual(aviso_do_difal(bloco_e_do_periodo(MATRIZ, DIA, DIA)), "")
		self._emitida_no_dia(self._venda())
		aviso = aviso_do_difal(bloco_e_do_periodo(MATRIZ, DIA, DIA))

		self.assertIn("E316", aviso)
		self.assertRegex(aviso, r"SP.*80")


# O unittest coletaria de novo os testes herdados, que são da venda e já rodam no módulo dela.
for _nome in [n for n in dir(venda.TestEmissaoNfe) if n.startswith("test_")]:
	setattr(TestDifal, _nome, None)
