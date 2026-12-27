# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os cadastros do Bloco 0 num site real: venda, compra e estoque de um dia, lidos de volta do arquivo anexado.

Teste-âncora: `test_o_bloco_0_declara_exatamente_o_que_os_outros_citam`. As conferências leem o texto do arquivo, e
não os registros em memória que o geraram.
"""

from pathlib import Path

import frappe

from erpnext_brasil.integracao.efd_inventario import saldos_na_data
from erpnext_brasil.integracao.emissao_nfe import emitir_nfe
from erpnext_brasil.integracao.geracao_efd import gerar_efd
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_devolucao_de_compra as compra
from erpnext_brasil.tests_bench import test_devolucao_nfe as devolucao
from erpnext_brasil.tests_bench import test_emissao_nfe as venda
from erpnext_brasil.tests_bench._cadastros import garantir_contabilista, responder_bloco_1
from erpnext_brasil.tests_bench.test_cfop_sugestao import CNPJ_FILIAL, ITEM, MATRIZ

MODULOS_COBERTOS = ("efd_dados_cadastrais", "efd_participantes", "geracao_efd", "unidade_de_medida")

DIA = f"{frappe.utils.now_datetime().year}-03-06"
"""Dia só deste arquivo: as vendas dos outros testes ficam no site, algumas sem chave de acesso."""
ENDERECO = f"{MATRIZ}-endereco-Billing"
CLIENTE = base.DESTINATARIO
CNPJ_DO_CLIENTE = "".join(c for c in CNPJ_FILIAL if c.isdigit())
TIPO = "00 - Mercadoria para Revenda"


class TestEfdCadastros(compra.TestDevolucaoDeCompra):
	"""Herda a compra do fornecedor e o preparo da emissão. Os testes herdados ficam nos módulos deles."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.set_value(
			"Company",
			MATRIZ,
			{
				"br_efd_versao_leiaute": "020",
				"br_efd_perfil": "A",
				"br_efd_atividade": "Outros",
				# Março só tem Bloco H no mensal, e é ele que cita itens e unidades aqui.
				"br_efd_inventario": "Mensal",
			},
			update_modified=False,
		)
		frappe.clear_document_cache("Company", MATRIZ)
		garantir_contabilista(MATRIZ)
		responder_bloco_1(MATRIZ)
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		frappe.db.set_value("Purchase Invoice", self.original, "posting_date", DIA, update_modified=False)
		linha = {"item_code": ITEM, "qty": 1, "rate": 100, "uom": "Unidade", **venda.TRIBUTOS}
		fatura = base.TestCteDocumento._fatura(
			self,
			br_natureza_operacao="Venda de mercadoria",
			br_natureza_transporte="",
			br_modalidade_frete=venda.SEM_FRETE,
			br_indicador_ie="Não Contribuinte",
			set_posting_time=1,
			posting_date=DIA,
			due_date=DIA,
			items=[linha],
		)
		self.addCleanup(devolucao.TestDevolucaoNfe._apagar, fatura.name)
		fatura.flags.ignore_permissions = True
		fatura.submit()
		emitir_nfe("Sales Invoice", fatura.name)
		self.venda = fatura.name
		frappe.db.commit()

		# Daqui em diante nada é confirmado: o `rollback` do `tearDown` desfaz o estoque e os cadastros.
		self.mercadoria = self._em_estoque()

		for saldo in saldos_na_data(MATRIZ, DIA):
			self._mudar("Item", saldo.codigo_item, br_efd_tipo_item=TIPO)

	@staticmethod
	def _mudar(doctype: str, nome: str, **valores) -> None:
		frappe.db.set_value(doctype, nome, valores, update_modified=False)
		frappe.clear_document_cache(doctype, nome)

	def _em_estoque(self) -> str:
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"_Teste EFD {frappe.generate_hash(length=8)}",
				"item_name": "Parafuso | 10mm",
				"item_group": "Teste GS1",
				"stock_uom": "Unidade",
				"is_stock_item": 1,
				"br_ncm": "7318.15.00",
			}
		).insert(ignore_permissions=True)
		entrada = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"purpose": "Material Receipt",
				"company": MATRIZ,
				"set_posting_time": 1,
				"posting_date": DIA,
				"posting_time": "08:00:00",
				"items": [
					{
						"item_code": item.name,
						"qty": 3,
						"uom": "Unidade",
						"basic_rate": 10,
						"t_warehouse": "Stores - _TCM",
					}
				],
			}
		)
		entrada.flags.ignore_permissions = True
		entrada.insert()
		entrada.submit()

		return item.name

	def _arquivo(self) -> list[list[str]]:
		"""As linhas do arquivo anexado, já separadas em campos. O primeiro é o registro."""
		registro = gerar_efd(MATRIZ, ENDERECO, DIA, DIA)["registro"]
		anexo = frappe.get_doc("File", {"file_url": frappe.db.get_value("Arquivo SPED", registro, "arquivo")})
		caminho = Path(anexo.get_full_path())
		self.addCleanup(caminho.unlink, missing_ok=True)

		return [linha.split("|")[1:-1] for linha in caminho.read_bytes().decode("latin-1").splitlines()]

	def _recusa(self) -> str:
		antes = frappe.db.count("Arquivo SPED")

		with self.assertRaises(frappe.ValidationError) as contexto:
			gerar_efd(MATRIZ, ENDERECO, DIA, DIA)

		self.assertEqual(frappe.db.count("Arquivo SPED"), antes, "a recusa deixou registro")

		return str(contexto.exception)

	@staticmethod
	def _coluna(linhas: list[list[str]], posicao: int, *registros: str) -> set[str]:
		return {linha[posicao] for linha in linhas if linha[0] in registros} - {""}

	def test_o_bloco_0_declara_exatamente_o_que_os_outros_citam(self):
		linhas = self._arquivo()
		participantes = self._coluna(linhas, 1, "0150")
		itens = self._coluna(linhas, 1, "0200")

		self.assertEqual(participantes, {CNPJ_DO_CLIENTE, compra.CNPJ_DO_FORNECEDOR})
		self.assertEqual(participantes, self._coluna(linhas, 3, "C100"))
		self.assertIn(self.mercadoria, itens)
		self.assertEqual(itens, self._coluna(linhas, 1, "H010") | self._coluna(linhas, 2, "K200"))
		self.assertEqual(
			self._coluna(linhas, 1, "0190"),
			self._coluna(linhas, 2, "H010") | self._coluna(linhas, 5, "0200"),
		)

	def test_os_campos_saem_sem_mascara_e_no_tamanho_do_leiaute(self):
		linhas = self._arquivo()
		(abertura,) = [linha for linha in linhas if linha[0] == "0000"]
		(complemento,) = [linha for linha in linhas if linha[0] == "0005"]
		(cliente,) = [linha for linha in linhas if linha[:2] == ["0150", CNPJ_DO_CLIENTE]]
		(item,) = [linha for linha in linhas if linha[:2] == ["0200", self.mercadoria]]

		self.assertEqual(abertura[6], "11222333000181")
		self.assertEqual(complemento[2], "76800000")
		self.assertEqual((cliente[3], cliente[4], cliente[7]), ("01058", CNPJ_DO_CLIENTE, "1100205"))
		self.assertEqual((item[2], item[6], item[7]), ("Parafuso 10mm", "00", "73181500"))
		self.assertTrue(all(0 < len(unidade) <= 6 for unidade in self._coluna(linhas, 1, "0190")))
		self.assertEqual([len(linha) for linha in (complemento, cliente, item)], [10, 13, 13])

	def test_a_mesma_empresa_cliente_e_fornecedora_aparece_uma_vez(self):
		self._mudar("Supplier", compra.FORNECEDOR, tax_id=CNPJ_FILIAL)
		linhas = self._arquivo()

		self.assertEqual([linha[1] for linha in linhas if linha[0] == "0150"], [CNPJ_DO_CLIENTE])
		self.assertEqual(self._coluna(linhas, 3, "C100"), {CNPJ_DO_CLIENTE})

	def test_a_nota_cancelada_leva_so_a_identificacao_e_nao_cita_o_cliente(self):
		self._mudar("Sales Invoice", self.venda, docstatus=2)
		linhas = self._arquivo()
		(cancelada,) = [linha for linha in linhas if linha[0] == "C100" and linha[5] == "02"]

		self.assertEqual([i for i, valor in enumerate(cancelada) if valor], [0, 1, 2, 4, 5, 6, 7, 8])
		self.assertEqual(self._coluna(linhas, 1, "0150"), {compra.CNPJ_DO_FORNECEDOR})

	def test_o_estrangeiro_exige_o_codigo_do_pais_e_sai_sem_documento(self):
		endereco = frappe.db.get_value("Address", {"name": f"{CLIENTE}-endereco-Billing"})
		self._mudar("Address", endereco, country="Argentina")
		self.assertIn("Argentina", self._recusa())

		self._mudar("Country", "Argentina", br_codigo_bacen="0639")
		(cliente,) = [linha for linha in self._arquivo() if linha[:2] == ["0150", CNPJ_DO_CLIENTE]]

		self.assertEqual((cliente[3], cliente[4], cliente[5], cliente[7]), ("0639", "", "", ""))
		self.assertIn("Argentina", cliente[9])

	def test_endereco_que_nao_e_da_empresa_e_recusado(self):
		"""O valor vem do navegador: sem a conferência, o arquivo exporia os dados de qualquer endereço do site."""
		antes = frappe.db.count("Arquivo SPED")

		for alheio in (f"{CLIENTE}-endereco-Billing", "_Teste inexistente", "", None):
			with (
				self.subTest(endereco=alheio),
				self.assertRaisesRegex(frappe.ValidationError, "não está ligado"),
			):
				gerar_efd(MATRIZ, alheio, DIA, DIA)

		self.assertEqual(frappe.db.count("Arquivo SPED"), antes)

	def test_o_contabilista_sai_no_0100_sem_mascara(self):
		(registro,) = [linha for linha in self._arquivo() if linha[0] == "0100"]

		self.assertEqual(
			registro,
			[
				"0100",
				"_Teste Contabilista",
				"52998224725",
				"RO-001234/O-5",
				"11222333000181",
				"76801000",
				"Avenida Sete sala",
				"",
				"",
				"Centro",
				"6932221000",
				"",
				"contabil@exemplo.com.br",
				"1100205",
			],
		)

	def test_sem_contabilista_o_perfil_a_e_recusado_e_o_c_avisa(self):
		frappe.db.delete("Contabilista", {"company": MATRIZ})
		self.assertIn("Contabilista", self._recusa())

		self._mudar("Company", MATRIZ, br_efd_perfil="C")
		retorno = gerar_efd(MATRIZ, ENDERECO, DIA, DIA)
		anexo = frappe.get_doc(
			"File", {"file_url": frappe.db.get_value("Arquivo SPED", retorno["registro"], "arquivo")}
		)
		self.addCleanup(Path(anexo.get_full_path()).unlink, missing_ok=True)

		self.assertIn("0100", retorno["aviso"])

	def test_a_industria_leva_a_classificacao_e_sem_ela_e_recusada(self):
		industrial = "Industrial ou equiparado a industrial"
		self._mudar("Company", MATRIZ, br_efd_atividade=industrial, br_efd_classificacao_ipi="")
		self.assertIn("0002", self._recusa())

		self._mudar("Company", MATRIZ, br_efd_classificacao_ipi="01 - Industrial - Beneficiamento")
		linhas = self._arquivo()
		self.assertEqual([linha for linha in linhas if linha[0] == "0002"], [["0002", "01"]])

		# Deixou de ser indústria e o campo ficou preenchido: o registro não existe mais.
		self._mudar("Company", MATRIZ, br_efd_atividade="Outros")
		self.assertEqual(self._coluna(self._arquivo(), 0, "0002"), set())

		self._mudar("Company", MATRIZ, br_efd_atividade="")
		self.assertIn("Tipo de Atividade", self._recusa())

	def test_periodo_de_mais_de_um_mes_e_recusado(self):
		with self.assertRaisesRegex(frappe.ValidationError, "mesmo mês"):
			gerar_efd(MATRIZ, ENDERECO, f"{DIA[:4]}-02-01", DIA)

	def test_o_cadastro_do_contabilista_recusa_o_que_o_arquivo_recusaria(self):
		frappe.db.delete("Contabilista", {"company": MATRIZ})
		dados = {
			"doctype": "Contabilista",
			"company": MATRIZ,
			"nome": "_Teste Outro",
			"crc": "RO-009999/O-1",
			"cpf": "52998224725",
			"email": "a@exemplo.com.br",
			"codigo_municipio_ibge": "1100205",
		}

		for campo, valor in (("cpf", "52998224724"), ("codigo_municipio_ibge", "11"), ("cep", "768")):
			with self.subTest(campo), self.assertRaises(frappe.ValidationError):
				frappe.get_doc({**dados, campo: valor}).insert(ignore_permissions=True)

		frappe.get_doc(dados).insert(ignore_permissions=True)
		(registro,) = [linha for linha in self._arquivo() if linha[0] == "0100"]
		self.assertEqual(registro[3], "RO-009999/O-1")

		with self.assertRaises(frappe.UniqueValidationError):
			frappe.get_doc(dados).insert(ignore_permissions=True)

	def test_todo_bloco_abre_e_encerra_no_arquivo_anexado(self):
		registros = [linha[0] for linha in self._arquivo()]

		self.assertEqual("".join(dict.fromkeys(registro[0] for registro in registros)), "0BCDEGHK19")

		for bloco in "BCDEGHK1":
			with self.subTest(bloco=bloco):
				self.assertEqual((registros.count(f"{bloco}001"), registros.count(f"{bloco}990")), (1, 1))

	def test_as_respostas_da_empresa_saem_no_1010_e_o_sim_avisa(self):
		responder_bloco_1(MATRIZ, exportacao="Sim")
		linhas = self._arquivo()
		(registro,) = (linha for linha in linhas if linha[0] == "1010")

		self.assertEqual(registro, ["1010", "S", *["N"] * 12])
		self.assertIn("1100", gerar_efd(MATRIZ, ENDERECO, DIA, DIA)["aviso"])

	def test_pergunta_do_bloco_1_sem_resposta_recusa_com_as_outras_faltas(self):
		responder_bloco_1(MATRIZ, usina="")
		self._mudar("Item", self.mercadoria, br_efd_tipo_item="")
		recusa = self._recusa()

		self.assertIn("Usina de açúcar ou álcool", recusa)
		self.assertIn("Tipo do Item (EFD)", recusa)

	def test_duas_linhas_de_respostas_sao_recusadas(self):
		linha = {"parenttype": "Company", "parent": MATRIZ, "parentfield": "br_efd_bloco_1"}
		frappe.get_doc({"doctype": "Resposta do Bloco 1", **linha}).db_insert()

		self.assertIn("uma linha só", self._recusa())

	def test_todas_as_faltas_saem_numa_recusa_so(self):
		self._mudar("Item", self.mercadoria, br_efd_tipo_item="")
		self._mudar("Address", f"{compra.FORNECEDOR}-endereco-Billing", br_codigo_municipio_ibge="")
		self._mudar("Address", ENDERECO, br_bairro="")
		recusa = self._recusa()

		for esperado in (self.mercadoria, "Tipo do Item", compra.FORNECEDOR, "município", "BAIRRO"):
			with self.subTest(esperado=esperado):
				self.assertIn(esperado, recusa)


# O unittest coletaria de novo os testes herdados, que já rodam nos módulos deles.
for _nome in [n for n in dir(compra.TestDevolucaoDeCompra) if n.startswith("test_")]:
	setattr(TestEfdCadastros, _nome, None)
