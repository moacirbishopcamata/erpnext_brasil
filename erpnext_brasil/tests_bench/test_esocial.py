# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Teste real (bench) do eSocial: das tabelas ao fechamento da folha, num site.

Percorre o caminho inteiro com cadastros gravados no banco e um certificado de teste gerado
na hora. A rede é trocada por uma sessão falsa: **nada é transmitido**.

Teste-âncora: `test_da_tabela_ao_fechamento`. Cada etapa só funciona se a anterior deixou no
banco o que a próxima lê (referência, período e recibo), e é nessa costura que o eSocial
estava quebrado.

O `commit` é trocado por nada: o que o teste grava é desfeito no fim.

Como rodar
----------
    bench --site v16.localhost run-tests --skip-before-tests --app erpnext_brasil \\
        --module erpnext_brasil.tests_bench.test_esocial
"""

import re
import unittest
from datetime import datetime, timedelta
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from lxml import etree

from erpnext_brasil.integracao import montagem_lote_esocial as montagem
from erpnext_brasil.integracao import transmissao_lote_esocial as transmissao
from erpnext_brasil.integracao.transporte_esocial import TransporteEsocial

MODULOS_COBERTOS = (
	"empregador_esocial",
	"esocial_admissao",
	"esocial_fechamento",
	"esocial_pagamento",
	"esocial_registro",
	"esocial_tabelas",
	"folha_esocial",
	"montagem_lote_esocial",
	"transmissao_lote_esocial",
)
"""Declarados, não inferidos — ver `scripts/cobertura_de_bench.py`."""

SENHA = "teste"
PROTOCOLO = "1.2.0000000000000000001"
CNPJ = "12345678000195"
CPF = "12345678909"


def _pfx() -> bytes:
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import rsa
	from cryptography.hazmat.primitives.serialization import pkcs12
	from cryptography.x509.oid import NameOID

	chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TESTE")])
	agora = datetime(2026, 1, 1)
	certificado = (
		x509.CertificateBuilder()
		.subject_name(nome)
		.issuer_name(nome)
		.public_key(chave.public_key())
		.serial_number(1)
		.not_valid_before(agora)
		.not_valid_after(agora + timedelta(days=3650))
		.sign(chave, hashes.SHA256())
	)

	return pkcs12.serialize_key_and_certificates(
		b"teste", chave, certificado, None, serialization.BestAvailableEncryption(SENHA.encode())
	)


class SessaoFalsa:
	"""Faz o papel do eSocial: recebe o lote e responde aceitando, recusando ou "aguarde"."""

	def __init__(self):
		self.envios = 0
		self.ids: list[str] = []
		self.recusar: set[int] = set()
		self.aguardando = False
		self.codigo_da_recepcao = 201
		self.sequencia_do_recibo = 0

	def post(self, url, data, **_opcoes):
		texto = data.decode("utf-8")

		if "<loteEventos" in texto or "envioLoteEventos" in texto:
			self.envios += 1
			self.ids = list(dict.fromkeys(re.findall(r'<evento Id="(ID\w+)"', texto)))

			return self._soap("EnviarLoteEventos", self._recepcao())

		return self._soap("ConsultarLoteEventos", self._processamento())

	def _recepcao(self) -> str:
		dados = f"<dadosRecepcaoLote><protocoloEnvio>{PROTOCOLO}</protocoloEnvio></dadosRecepcaoLote>"

		if self.codigo_da_recepcao >= 300:
			dados = ""

		return (
			f"<retornoEnvioLoteEventos><status><cdResposta>{self.codigo_da_recepcao}</cdResposta>"
			f"<descResposta>resposta</descResposta></status>{dados}</retornoEnvioLoteEventos>"
		)

	def _processamento(self) -> str:
		if self.aguardando:
			return (
				"<retornoProcessamentoLoteEventos><status><cdResposta>101</cdResposta>"
				"<descResposta>Lote Aguardando Processamento.</descResposta></status>"
				"</retornoProcessamentoLoteEventos>"
			)

		eventos = "".join(self._evento(i, id_evento) for i, id_evento in enumerate(self.ids))

		return (
			"<retornoProcessamentoLoteEventos><status><cdResposta>201</cdResposta>"
			"<descResposta>Lote Processado com Sucesso.</descResposta></status>"
			f"<retornoEventos>{eventos}</retornoEventos></retornoProcessamentoLoteEventos>"
		)

	def _evento(self, indice: int, id_evento: str) -> str:
		if indice in self.recusar:
			corpo = (
				"<processamento><cdResposta>401</cdResposta><descResposta>Erro.</descResposta><ocorrencias>"
				"<ocorrencia><tipo>1</tipo><codigo>174</codigo><descricao>Rubrica inexistente.</descricao>"
				"</ocorrencia></ocorrencias></processamento>"
			)
		else:
			self.sequencia_do_recibo += 1
			corpo = (
				"<processamento><cdResposta>201</cdResposta><descResposta>Sucesso.</descResposta></processamento>"
				f"<recibo><nrRecibo>1.1.{self.sequencia_do_recibo:019d}</nrRecibo></recibo>"
			)

		return (
			f'<evento Id="{id_evento}"><retornoEvento><eSocial><retornoEvento Id="{id_evento}">{corpo}'
			"</retornoEvento></eSocial></retornoEvento></evento>"
		)

	@staticmethod
	def _soap(operacao: str, interno: str):
		return mock.Mock(
			content=(
				'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
				f"<{operacao}Response><{operacao}Result>{interno}</{operacao}Result></{operacao}Response>"
				"</s:Body></s:Envelope>"
			).encode()
		)


class TestEsocialNoBench(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()

		if not frappe.db.exists("DocType", "Salary Slip"):
			raise unittest.SkipTest("hrms não está instalado neste site")

		cls.empresa = frappe.db.get_value("Company", {}, "name")

		if not cls.empresa:
			raise unittest.SkipTest("o site não tem nenhuma Company")

		cls.pfx = _pfx()

	def setUp(self):
		self.sessao = SessaoFalsa()

		for alvo in (
			mock.patch.object(montagem, "carregar_certificado_da_empresa", return_value=(self.pfx, SENHA)),
			mock.patch.object(transmissao, "carregar_certificado_da_empresa", return_value=(self.pfx, SENHA)),
			mock.patch.object(TransporteEsocial, "_sessao_http", lambda _transporte: self.sessao),
			mock.patch("time.sleep"),
			mock.patch.object(frappe.db, "commit"),
		):
			alvo.start()
			self.addCleanup(alvo.stop)

		frappe.db.savepoint("esocial")
		self.addCleanup(frappe.db.rollback, save_point="esocial")
		self._cadastros()

	def _cadastros(self):
		frappe.db.set_value(
			"Company",
			self.empresa,
			{
				"tax_id": CNPJ,
				"br_natureza_juridica": "206-2",
				"br_cnae_principal": "6201501",
				"br_esocial_classificacao_tributaria": "99",
				"br_esocial_ambiente": "Produção restrita",
				"br_esocial_transmissor": "",
				"br_esocial_inicio_validade": "2026-03",
				"br_esocial_fpas": "507",
				"br_esocial_terceiros": "0079",
			},
		)
		frappe.db.set_value("Salary Component", {"name": ("is", "set")}, "br_cod_rubrica", None)
		frappe.db.set_value("Employee", {"name": ("is", "set")}, "br_cod_lotacao", None)
		self.provento = self._componente("Earning", "SAL", "1000", "11", "11", "11")
		self.desconto = self._componente("Deduction", "INSS", "9201", "31", "42", "00")
		self.empregado = self._empregado()

	def _componente(self, tipo, codigo, natureza, cp, irrf, fgts) -> str:
		return (
			frappe.get_doc(
				{
					"doctype": "Salary Component",
					"salary_component": f"_eSocial {codigo}",
					"salary_component_abbr": f"_ES{codigo}",
					"type": tipo,
					"br_cod_rubrica": codigo,
					"br_nat_rubrica": natureza,
					"br_inc_cp": cp,
					"br_inc_irrf": irrf,
					"br_inc_fgts": fgts,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _empregado(self) -> str:
		cargo = frappe.db.get_value("Designation", {}, "name") or (
			frappe.get_doc({"doctype": "Designation", "designation_name": "_Analista"})
			.insert(ignore_permissions=True)
			.name
		)
		nome = (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": "Maria da Silva",
					"company": self.empresa,
					"gender": "Female",
					"date_of_birth": "1990-05-01",
					"date_of_joining": "2026-03-02",
					"status": "Active",
					"designation": cargo,
					"employee_number": "M-1",
					"br_cpf": "123.456.789-09",
					"br_cod_categoria": "101",
					"br_cod_cbo": "2521-05",
					"br_cod_lotacao": "MATRIZ",
					"br_raca_cor": "3 - Parda",
					"br_grau_instrucao": "07 - Médio completo",
					"br_cnpj_sindicato": "11222333000181",
					"br_regime_de_jornada": "1 - Submetido a horário de trabalho",
					"br_tipo_jornada": "4 - Horário fixo e folga fixa no domingo",
					"br_descricao_jornada": "Segunda a sexta, das 8h às 17h",
					"br_horas_semanais": 40,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

		return nome

	def _holerite(self, nome: str, inicio="2026-11-01", salario=3000, inss=253.41, **mudancas) -> str:
		"""Grava direto no banco: estrutura salarial e contas não são o que se testa aqui."""
		doc = frappe.get_doc(
			{
				"doctype": "Salary Slip",
				"name": nome,
				"employee": self.empregado,
				"employee_name": "Maria da Silva",
				"company": self.empresa,
				"start_date": inicio,
				"end_date": frappe.utils.get_last_day(inicio),
				"posting_date": inicio,
				"currency": "BRL",
				"docstatus": 1,
				"gross_pay": salario,
				"total_deduction": inss,
				"net_pay": salario - inss,
				**mudancas,
			}
		)
		doc.db_insert()

		for posicao, (campo, componente, valor) in enumerate(
			(("earnings", self.provento, salario), ("deductions", self.desconto, inss)), start=1
		):
			frappe.get_doc(
				{
					"doctype": "Salary Detail",
					"parent": nome,
					"parenttype": "Salary Slip",
					"parentfield": campo,
					"idx": posicao,
					"salary_component": componente,
					"amount": valor,
				}
			).db_insert()

		return nome

	def _enviar(self, resposta: dict) -> dict:
		return transmissao.transmitir_lote_esocial(resposta["lote"])

	def _tipos(self, lote: str) -> list[str]:
		return [linha.tipo_evento for linha in frappe.get_doc("Lote eSocial", lote).eventos]

	def _xml(self, lote: str) -> str:
		return frappe.db.get_value("Lote eSocial", lote, "xml_enviado")

	def _tabelas(self) -> None:
		self._enviar(montagem.montar_tabelas(self.empresa))
		self._enviar(montagem.montar_tabelas(self.empresa))

	def test_da_tabela_ao_fechamento(self):
		"""Teste-âncora: S-1000 → tabelas → admissão → devido → pago → fechado."""
		primeiro = montagem.montar_tabelas(self.empresa)
		self.assertEqual(["S-1000"], self._tipos(primeiro["lote"]), "o S-1000 vai sozinho e primeiro")
		self.assertEqual("Processado", self._enviar(primeiro)["situacao"])

		demais = montagem.montar_tabelas(self.empresa)
		self.assertEqual(["S-1005", "S-1010", "S-1010", "S-1020"], self._tipos(demais["lote"]))
		self.assertEqual(4, self._enviar(demais)["aceitos"])

		self._holerite("_ES-1")
		folha = montagem.montar_lote(["_ES-1"])
		self.assertEqual(3, frappe.db.get_value("Lote eSocial", folha["lote"], "grupo"))
		self._enviar(folha)

		with self.assertRaisesRegex(frappe.ValidationError, "Informe a data"):
			montagem.montar_pagamentos(["_ES-1"])

		self._enviar(montagem.montar_pagamentos(["_ES-1"], "2026-11-30"))
		self.assertEqual("2026-11-30", str(frappe.db.get_value("Salary Slip", "_ES-1", "br_data_pagamento")))

		fechamento = montagem.montar_fechamento(self.empresa, "2026-11")
		xml = self._xml(fechamento["lote"])
		self.assertIn("<evtRemun>S</evtRemun><evtPgtos>S</evtPgtos>", xml)
		self._enviar(fechamento)

		with self.assertRaisesRegex(frappe.ValidationError, "está fechado"):
			montagem.montar_lote(["_ES-1"])

		self._enviar(montagem.montar_reabertura(self.empresa, "2026-11"))
		self._enviar(montagem.montar_fechamento(self.empresa, "2026-11"))

	def test_cada_evento_do_lote_vai_assinado_e_com_a_raiz_do_cnpj(self):
		self._holerite("_ES-1")
		xml = self._xml(montagem.montar_lote(["_ES-1"])["lote"])
		raiz = etree.fromstring(xml.encode("utf-8"))

		self.assertEqual(1, len(raiz.xpath("//*[local-name()='SignatureValue']")))
		self.assertEqual({"12345678"}, set(raiz.xpath("//*[local-name()='ideEmpregador']/*[2]/text()")))
		self.assertEqual(
			[CNPJ], raiz.xpath("//*[local-name()='ideEstabLot']/*[local-name()='nrInsc']/text()")
		)
		self.assertEqual(["3000.00", "253.41"], raiz.xpath("//*[local-name()='vrRubr']/text()"))
		self.assertEqual([], raiz.xpath("//*[local-name()='infoComplem']"))

	def test_dois_holerites_do_mes_vao_no_mesmo_evento(self):
		self._holerite("_ES-1")
		self._holerite("_ES-2", salario=500, inss=0)

		with self.assertRaisesRegex(frappe.ValidationError, "_ES-2"):
			montagem.montar_lote(["_ES-1"])

		resposta = montagem.montar_lote(["_ES-1", "_ES-2"])

		self.assertEqual(1, resposta["eventos"])
		self.assertEqual(2, self._xml(resposta["lote"]).count("<dmDev>"))

	def test_folha_corrigida_vira_retificacao_com_o_recibo(self):
		self._holerite("_ES-1")
		self._enviar(montagem.montar_lote(["_ES-1"]))

		with self.assertRaisesRegex(frappe.ValidationError, "Nada a enviar"):
			montagem.montar_lote(["_ES-1"])

		frappe.db.set_value("Salary Detail", {"parent": "_ES-1", "parentfield": "earnings"}, "amount", 3100)
		segunda = montagem.montar_lote(["_ES-1"])

		self.assertEqual(1, segunda["retificacoes"])
		self.assertIn(
			"<indRetif>2</indRetif><nrRecibo>1.1.0000000000000000001</nrRecibo>", self._xml(segunda["lote"])
		)

	def test_lote_aguardando_guarda_o_protocolo_e_nao_deixa_reenviar(self):
		self._holerite("_ES-1")
		lote = montagem.montar_lote(["_ES-1"])
		self.sessao.aguardando = True

		self.assertEqual("Em processamento", self._enviar(lote)["situacao"])
		self.assertEqual(PROTOCOLO, frappe.db.get_value("Lote eSocial", lote["lote"], "protocolo_envio"))

		with self.assertRaisesRegex(frappe.ValidationError, "já foi transmitido"):
			self._enviar(lote)

		with self.assertRaisesRegex(frappe.ValidationError, "sem resposta"):
			montagem.montar_lote(["_ES-1"])

		self.sessao.aguardando = False
		resultado = transmissao.consultar_lote_esocial(lote["lote"])

		self.assertEqual(("Processado", 1), (resultado["situacao"], resultado["aceitos"]))
		self.assertEqual(1, self.sessao.envios)

	def test_evento_recusado_num_lote_processado_aparece(self):
		self._holerite("_ES-1")
		lote = montagem.montar_lote(["_ES-1"])
		self.sessao.recusar = {0}
		resultado = self._enviar(lote)
		linha = frappe.get_doc("Lote eSocial", lote["lote"]).eventos[0]

		self.assertEqual("Processado", resultado["situacao"])
		self.assertEqual((0, 1), (resultado["aceitos"], resultado["recusados"]))
		self.assertIn("Rubrica inexistente", linha.descricao_resposta)
		self.assertEqual((CPF, "2026-11"), (linha.referencia, linha.periodo))

		with self.assertRaisesRegex(frappe.ValidationError, "falta S-1200"):
			montagem.montar_fechamento(self.empresa, "2026-11")

	def test_lote_nao_recebido_fica_rejeitado_e_sem_protocolo(self):
		self._holerite("_ES-1")
		lote = montagem.montar_lote(["_ES-1"])
		self.sessao.codigo_da_recepcao = 402

		with self.assertRaisesRegex(frappe.ValidationError, "402"):
			self._enviar(lote)

		self.assertEqual(
			("Rejeitado", None),
			frappe.db.get_value("Lote eSocial", lote["lote"], ["situacao", "protocolo_envio"]),
		)

	def test_pagamento_sem_folha_aceita_e_recusado(self):
		self._holerite("_ES-1")

		with self.assertRaisesRegex(frappe.ValidationError, "ainda não foi aceito"):
			montagem.montar_pagamentos(["_ES-1"], "2026-11-30")

	def test_segundo_pagamento_do_mes_leva_os_dois(self):
		"""Retificar só com o segundo apagaria o primeiro."""
		self._holerite("_ES-1", inicio="2026-10-01")
		self._holerite("_ES-2")
		self._enviar(montagem.montar_lote(["_ES-1", "_ES-2"]))
		self._enviar(montagem.montar_pagamentos(["_ES-1"], "2026-11-05"))
		segundo = montagem.montar_pagamentos(["_ES-2"], "2026-11-30")

		self.assertEqual(1, segundo["retificacoes"])
		self.assertEqual(2, self._xml(segundo["lote"]).count("<infoPgto>"))

	def test_desconto_fora_dos_componentes_e_recusado_no_pagamento(self):
		self._holerite("_ES-1", net_pay=2000)
		self._enviar(montagem.montar_lote(["_ES-1"]))

		with self.assertRaisesRegex(frappe.ValidationError, "empréstimo"):
			montagem.montar_pagamentos(["_ES-1"], "2026-11-30")

	def test_rubrica_alterada_vai_como_alteracao(self):
		self._tabelas()
		frappe.db.set_value("Salary Component", self.provento, "br_inc_irrf", "79")
		lote = montagem.montar_tabelas(self.empresa)
		xml = self._xml(lote["lote"])

		self.assertEqual(["S-1010"], self._tipos(lote["lote"]))
		self.assertIn("<alteracao>", xml)

	def test_admissao_diz_tudo_o_que_falta_e_depois_monta(self):
		frappe.db.set_value("Employee", self.empregado, {"br_raca_cor": None, "br_cnpj_sindicato": None})

		with self.assertRaisesRegex(frappe.ValidationError, "raça/cor, CNPJ do sindicato"):
			montagem.montar_admissao(self.empregado)

		frappe.db.set_value(
			"Employee", self.empregado, {"br_raca_cor": "3 - Parda", "br_cnpj_sindicato": "11222333000181"}
		)

		with self.assertRaisesRegex(frappe.ValidationError, "estrutura salarial|endereço"):
			montagem.montar_admissao(self.empregado)

		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "_eSocial",
				"address_type": "Personal",
				"address_line1": "Rua das Flores",
				"city": "São Paulo",
				"state": "SP",
				"country": "Brazil",
				"pincode": "01001-000",
				"br_numero_endereco": "100",
				"br_bairro": "Centro",
				"br_codigo_municipio_ibge": "3550308",
				"links": [{"link_doctype": "Employee", "link_name": self.empregado}],
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{"doctype": "Salary Structure", "name": "_ES-EST", "payroll_frequency": "Monthly", "docstatus": 1}
		).db_insert()
		frappe.get_doc(
			{
				"doctype": "Salary Structure Assignment",
				"name": "_ES-SSA",
				"employee": self.empregado,
				"salary_structure": "_ES-EST",
				"from_date": "2026-03-02",
				"base": 3000,
				"docstatus": 1,
			}
		).db_insert()

		xml = self._xml(montagem.montar_admissao(self.empregado)["lote"])

		self.assertIn("<matricula>M-1</matricula>", xml)
		self.assertIn("<vrSalFx>3000.00</vrSalFx>", xml)
		self.assertIn("<CBOCargo>252105</CBOCargo>", xml)

	def test_quem_nao_cria_lote_nao_monta(self):
		self._holerite("_ES-1")
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")

		for chamada in (
			lambda: montagem.montar_lote(["_ES-1"]),
			lambda: montagem.montar_tabelas(self.empresa),
			lambda: montagem.montar_admissao(self.empregado),
			lambda: montagem.montar_fechamento(self.empresa, "2026-11"),
		):
			with self.assertRaises(frappe.PermissionError):
				chamada()


if __name__ == "__main__":
	unittest.main()
