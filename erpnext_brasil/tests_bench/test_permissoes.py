# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""No bench: os métodos expostos respeitam a permissão do usuário (RT-02 e RT-03 da revisão total).

Os métodos recebem `company` do cliente e consultam com `get_all` e SQL cru, que ignoram permissão. Só um site real
prova a recusa: o papel, a `User Permission` e o `has_permission` são do Frappe.

Como rodar
-----------------
    bench --site v16.localhost run-tests --app erpnext_brasil \\
        --module erpnext_brasil.tests_bench.test_permissoes
"""

import hashlib
from pathlib import Path

import frappe
from frappe.desk.query_report import run
from frappe.handler import is_valid_http_method
from frappe.tests.utils import FrappeTestCase

from erpnext_brasil.integracao.alerta_fiscal import verificar_prontidao_efd
from erpnext_brasil.integracao.efd_inventario import saldos_na_data
from erpnext_brasil.integracao.geracao_efd import gerar_efd
from erpnext_brasil.integracao.navegador_estoque import (
	conteudo_do_endereco,
	enderecos_do_item,
	filhos_do_endereco,
)
from erpnext_brasil.integracao.pix import gerar_payload_pix
from erpnext_brasil.tests_bench import test_efd_inventario
from erpnext_brasil.tests_bench._cadastros import garantir_contabilista
from erpnext_brasil.tests_bench.test_efd_inventario import ARMAZEM, EMPRESA

MODULOS_COBERTOS = ("geracao_efd", "navegador_estoque", "alerta_fiscal", "pix", "filtro_de_relatorio")

SEM_PAPEL = "_teste_sem_papel@example.com"
RESTRITO = "_teste_restrito@example.com"


def _usuario(email: str, *papeis: str) -> None:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Teste", "send_welcome_email": 0}
		).insert(ignore_permissions=True)

	frappe.get_doc("User", email).add_roles(*papeis)


class TestPermissoes(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		test_efd_inventario.TestSaldoNaData.setUpClass()

		cls.outra = frappe.db.get_value("Company", {"name": ("!=", EMPRESA)})
		_usuario(SEM_PAPEL)
		_usuario(RESTRITO, "Stock User", "Accounts User")

		if not frappe.db.exists("User Permission", {"user": RESTRITO, "for_value": cls.outra}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": RESTRITO, "allow": "Company", "for_value": cls.outra}
			).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _com_saldo(self) -> str:
		"""Um item com saldo no armazém da empresa que o usuário restrito não pode ver."""
		cenario = test_efd_inventario.TestSaldoNaData()
		cenario.ano = str(frappe.utils.now_datetime().year)
		cenario.setUp()
		cenario._entrada(3, frappe.utils.today(), "08:00:00")

		return cenario.item

	def test_usuario_sem_papel_nao_gera_efd(self):
		antes = frappe.db.count("Arquivo SPED")
		frappe.set_user(SEM_PAPEL)

		with self.assertRaises(frappe.PermissionError):
			gerar_efd(EMPRESA, "qualquer", "2026-01-01", "2026-01-31")

		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Arquivo SPED"), antes)

	def test_usuario_de_outra_empresa_e_recusado_em_cada_metodo(self):
		item = self._com_saldo()
		frappe.set_user(RESTRITO)

		chamadas = {
			"filhos_do_endereco": lambda: filhos_do_endereco(empresa=EMPRESA),
			"conteudo_do_endereco": lambda: conteudo_do_endereco(ARMAZEM, empresa=EMPRESA),
			"enderecos_do_item": lambda: enderecos_do_item(item, empresa=EMPRESA),
			"verificar_prontidao_efd": lambda: verificar_prontidao_efd(EMPRESA),
			"gerar_payload_pix": lambda: gerar_payload_pix(EMPRESA, "Porto Velho"),
			"gerar_efd": lambda: gerar_efd(EMPRESA, "qualquer", "2026-01-01", "2026-01-31"),
		}

		for nome, chamar in chamadas.items():
			with self.subTest(metodo=nome), self.assertRaises(frappe.PermissionError):
				chamar()

	def test_sem_informar_empresa_so_aparece_o_que_o_usuario_pode_ver(self):
		"""Omitir a empresa não pode ser o jeito de contornar a recusa."""
		item = self._com_saldo()
		frappe.set_user(RESTRITO)
		frappe.defaults.clear_user_default("Company")

		self.assertEqual(enderecos_do_item(item), [])

		nomes = [no["name"] for no in filhos_do_endereco()]
		frappe.set_user("Administrator")

		for nome in nomes:
			self.assertEqual(frappe.db.get_value("Warehouse", nome, "company"), self.outra)

	def test_quem_pode_ver_a_empresa_continua_vendo_o_saldo(self):
		item = self._com_saldo()

		self.assertEqual([e["warehouse"] for e in enderecos_do_item(item, empresa=EMPRESA)], [ARMAZEM])
		self.assertIn(item, [linha["item_code"] for linha in conteudo_do_endereco(ARMAZEM, empresa=EMPRESA)])

	def test_empresa_vazia_e_recusada_na_geracao_e_nao_vira_todas_no_estoque(self):
		frappe.set_user(RESTRITO)

		for vazia in ("", None):
			with self.subTest(empresa=vazia):
				nomes = {no["name"] for no in filhos_do_endereco(empresa=vazia)}
				self.assertFalse(nomes & set(frappe.get_all("Warehouse", {"company": EMPRESA}, pluck="name")))

		frappe.set_user(SEM_PAPEL)

		with self.assertRaises(frappe.PermissionError):
			gerar_efd("", "qualquer", "2026-01-01", "2026-01-31")

	def test_periodo_vazio_ou_invertido_e_recusado(self):
		endereco = self._pronta_para_efd()

		for inicio, fim in (("", "2026-01-31"), ("2026-01-01", ""), ("2026-02-01", "2026-01-31")):
			with self.subTest(inicio=inicio, fim=fim), self.assertRaises(frappe.ValidationError):
				gerar_efd(EMPRESA, endereco, inicio, fim)

	def _pronta_para_efd(self) -> str:
		"""Completa o cadastro da empresa e devolve o endereço fiscal."""
		frappe.db.set_value(
			"Company",
			EMPRESA,
			{
				"br_efd_versao_leiaute": "020",
				"br_efd_perfil": "A",
				"br_efd_atividade": "Outros",
				"br_inscricao_estadual": "00000001234567",
			},
		)
		frappe.clear_document_cache("Company", EMPRESA)
		garantir_contabilista(EMPRESA)

		# O estoque desta empresa fica no site entre execuções, e o `0200` exige o tipo de cada item.
		for saldo in saldos_na_data(EMPRESA, "2026-01-31"):
			frappe.db.set_value("Item", saldo.codigo_item, "br_efd_tipo_item", "00 - Mercadoria para Revenda")

		endereco = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "_Teste EFD",
				"address_type": "Billing",
				"address_line1": "Avenida Sete",
				"br_bairro": "Centro",
				"pincode": "76801-000",
				"br_codigo_municipio_ibge": "1100205",
				"city": "Porto Velho",
				"state": "RO",
				"country": "Brazil",
				"links": [{"link_doctype": "Company", "link_name": EMPRESA}],
			}
		).insert()

		return endereco.name

	def test_a_efd_gerada_fica_anexada_e_confere_com_o_hash(self):
		endereco = self._pronta_para_efd()
		retorno = gerar_efd(EMPRESA, endereco, "2026-01-01", "2026-01-31")
		registro = frappe.db.get_value(
			"Arquivo SPED", retorno["registro"], ["arquivo", "hash_conteudo"], as_dict=True
		)
		anexo = frappe.get_doc("File", {"file_url": registro.arquivo})
		caminho = Path(anexo.get_full_path())
		self.addCleanup(caminho.unlink, missing_ok=True)

		conteudo = caminho.read_bytes()

		self.assertTrue(anexo.is_private)
		self.assertIn(b"|01012026|31012026|", conteudo.split(b"\r\n")[0])
		self.assertEqual(hashlib.sha256(conteudo).hexdigest(), registro.hash_conteudo)

	def test_so_a_integracao_grava_o_registro_da_sefaz(self):
		"""Quem criasse ou alterasse um `Transmissao Fiscal` forjaria uma autorização: a nota e o cupom saem dele."""
		frappe.set_user(RESTRITO)

		self.assertTrue(frappe.has_permission("Transmissao Fiscal", "read"))

		for acao in ("create", "write", "delete"):
			with self.subTest(acao=acao):
				self.assertFalse(frappe.has_permission("Transmissao Fiscal", acao))

	def test_relatorio_nao_mostra_empresa_que_o_usuario_nao_ve(self):
		"""Pelo mesmo caminho da tela: o Frappe confere o papel, e a empresa é conferida pelo relatório."""
		mes = {"from_date": "2026-01-01", "to_date": "2026-01-31"}
		frappe.set_user(RESTRITO)

		for relatorio in ("Bloqueios SEFAZ", "Lacunas de Numeracao", "Notas por Situacao"):
			with self.subTest(relatorio=relatorio):
				self.assertIn("result", run(relatorio, {"company": self.outra, **mes}))
				self.assertRaises(frappe.PermissionError, run, relatorio, {"company": EMPRESA, **mes})

	def test_link_nao_dispara_emissao(self):
		"""`GET` e `QUERY` não levam token CSRF; o próprio Frappe precisa recusar o método antes de executá-lo."""
		metodo = frappe.get_attr("erpnext_brasil.integracao.emissao_nfe.emitir_nfe")
		self.addCleanup(setattr, frappe.local, "request", getattr(frappe.local, "request", None))

		for sem_token in ("GET", "QUERY"):
			frappe.local.request = frappe._dict(method=sem_token)
			self.assertRaises(frappe.PermissionError, is_valid_http_method, metodo)

		frappe.local.request = frappe._dict(method="POST")
		is_valid_http_method(metodo)
