# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O CT-e na EFD num site real: emitido pela fatura, comprado de transportadora e cancelado.

As conferências leem o texto do arquivo anexado. O dia já tem uma venda e uma compra de mercadoria (`TestEfdCadastros`), e
assim cada teste mostra que o CT-e saiu do Bloco C sem levar as notas junto.
"""

from decimal import Decimal
from unittest import mock

import frappe

from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.integracao.emissao_cte import emitir_cte
from erpnext_brasil.integracao.geracao_efd import gerar_efd
from erpnext_brasil.tests_bench import test_cte_documento as base
from erpnext_brasil.tests_bench import test_devolucao_de_compra as compra
from erpnext_brasil.tests_bench import test_devolucao_nfe as devolucao
from erpnext_brasil.tests_bench import test_efd_cadastros as cadastros
from erpnext_brasil.tests_bench.test_cfop_sugestao import MATRIZ
from erpnext_brasil.tests_bench.test_emissao_cte import TransporteFalso

MODULOS_COBERTOS = ("efd_transporte",)

DIA = cadastros.DIA
CHAVE_DO_FRETE = montar_chave("11", "2603", compra.CNPJ_DO_FORNECEDOR, "57", "2", "77", "1", "12345678")


def _valor(texto: str) -> Decimal:
	return Decimal(texto.replace(",", "."))


class TestEfdTransporte(cadastros.TestEfdCadastros):
	locals().update({nome: None for nome in dir(cadastros.TestEfdCadastros) if nome.startswith("test_")})

	def _cte(self, **extras) -> str:
		"""Uma fatura de transporte com CT-e autorizado, de R$ 100,00 a 12%."""
		fatura = base.TestCteDocumento._fatura(
			self,
			set_posting_time=1,
			posting_date=DIA,
			due_date=DIA,
			**{"br_aliquota_icms_cte": 12, **extras},
		)
		self.addCleanup(devolucao.TestDevolucaoNfe._apagar, fatura.name)
		fatura.flags.ignore_permissions = True
		fatura.submit()
		TransporteFalso.resposta = "autorizado"

		with mock.patch.multiple(
			"erpnext_brasil.integracao.emissao_cte",
			TransporteSefaz=TransporteFalso,
			carregar_certificado_da_empresa=lambda company: (b"", ""),
			AssinadorLocal=lambda pfx, senha: None,
			assinar_cte=lambda arvore, assinador: arvore,
		):
			emitir_cte("Sales Invoice", fatura.name)

		return fatura.name

	@staticmethod
	def _registros(linhas: list[list[str]], registro: str) -> list[list[str]]:
		return [linha for linha in linhas if linha[0] == registro]

	def test_o_cte_emitido_sai_no_bloco_d_e_nao_no_c(self):
		fatura = self._cte()
		chave = frappe.db.get_value("Sales Invoice", fatura, "br_chave_acesso")
		linhas = self._arquivo()
		(d100,) = self._registros(linhas, "D100")
		(d190,) = self._registros(linhas, "D190")

		self.assertNotIn(chave, self._coluna(linhas, 8, "C100"))
		self.assertEqual(len(self._registros(linhas, "C100")), 2, "a venda e a compra continuam no Bloco C")
		self.assertEqual(d100[1:3] + d100[4:7], ["1", "0", "57", "00", "001"])
		self.assertEqual((d100[8], d100[9]), (str(int(chave[25:34])), chave))
		self.assertEqual((d100[12], d100[16], d100[23], d100[24]), ("0", "1", "1100205", "1100122"))
		self.assertEqual([_valor(d100[i]) for i in (14, 17, 18, 19)], [100, 100, 100, 12])
		self.assertEqual(d190[1:3], ["000", "5353"])
		self.assertEqual([_valor(v) for v in d190[3:7]], [12, 100, 100, 12])

	def test_o_debito_da_apuracao_e_a_soma_dos_analiticos(self):
		self._cte()
		linhas = self._arquivo()
		(e110,) = self._registros(linhas, "E110")
		c190 = sum(_valor(r[6]) for r in self._registros(linhas, "C190") if r[2][0] in "567")
		d190 = sum(_valor(r[6]) for r in self._registros(linhas, "D190"))

		self.assertEqual(d190, 12)
		self.assertEqual(_valor(e110[1]), c190 + d190)

	def test_o_participante_e_o_tomador_mesmo_sem_ser_o_cliente_da_fatura(self):
		self._cte(br_tomador_cte="Remetente")
		linhas = self._arquivo()
		(d100,) = self._registros(linhas, "D100")
		remetente = "".join(
			c for c in frappe.db.get_value("Customer", base.REMETENTE, "tax_id") or "" if c.isalnum()
		)

		self.assertIn(d100[3], self._coluna(linhas, 1, "0150"))
		self.assertEqual(d100[3], remetente or f"C-{base.REMETENTE}")

	def test_isento_sai_sem_imposto_e_com_o_valor_nao_tributado(self):
		self._cte(br_cst_icms_cte="40", br_aliquota_icms_cte=0)
		linhas = self._arquivo()
		(d100,) = self._registros(linhas, "D100")
		(d190,) = self._registros(linhas, "D190")

		self.assertEqual([_valor(d100[i]) for i in (18, 19, 20)], [0, 0, 100])
		self.assertEqual(d190[1], "040")

	def test_o_cancelado_leva_so_a_identificacao_e_nao_soma(self):
		self._mudar("Sales Invoice", self._cte(), docstatus=2)
		linhas = self._arquivo()
		(d100,) = self._registros(linhas, "D100")
		(e110,) = self._registros(linhas, "E110")

		self.assertEqual([i for i, valor in enumerate(d100) if valor], [0, 1, 2, 4, 5, 6, 8, 9])
		self.assertEqual(self._registros(linhas, "D190"), [])
		self.assertEqual(
			_valor(e110[1]), sum(_valor(r[6]) for r in self._registros(linhas, "C190") if r[2][0] in "567")
		)

	def test_o_frete_comprado_sai_como_aquisicao_e_a_tela_avisa_o_que_falta(self):
		self._mudar("Purchase Invoice", self.original, br_chave_acesso=CHAVE_DO_FRETE)
		linha = frappe.db.get_value("Purchase Invoice Item", {"parent": self.original})
		self._mudar(
			"Purchase Invoice Item",
			linha,
			br_cfop_sugerido="1353",
			br_cst_icms="00",
			br_aliquota_icms=12,
			br_base_icms=50,
			br_valor_icms=6,
		)
		linhas = self._arquivo()
		(d100,) = self._registros(linhas, "D100")
		(d190,) = self._registros(linhas, "D190")
		(e110,) = self._registros(linhas, "E110")

		self.assertEqual(d100[1:7], ["0", "1", compra.CNPJ_DO_FORNECEDOR, "57", "00", "002"])
		self.assertEqual((d100[8], d100[9], d100[23]), ("77", CHAVE_DO_FRETE, ""))
		self.assertEqual((d190[1], d190[2], _valor(d190[6])), ("000", "1353", 6))
		self.assertEqual(_valor(e110[5]), 6)
		self.assertNotIn(CHAVE_DO_FRETE, self._coluna(linhas, 8, "C100"))
		self.assertIn("município", gerar_efd(MATRIZ, cadastros.ENDERECO, DIA, DIA)["aviso"])

	def test_sem_cte_no_periodo_o_bloco_sai_vazio(self):
		linhas = self._arquivo()

		self.assertEqual([linha for linha in linhas if linha[0][0] == "D"], [["D001", "1"], ["D990", "2"]])
