# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O que o XSD da NF-e recusa e o manifesto de tags não vê: ordem, casas decimais, tamanho e caracteres.

A ordem e os limites foram lidos em `leiauteNFe_v4.00.xsd` (PL_010i) em 2026-12-24. `scripts/conferir_produto_no_xsd.py`
valida os mesmos casos contra o esquema baixado.
"""

import unittest
from datetime import date
from decimal import Decimal

from erpnext_brasil.fiscal.documento.cobranca import Duplicata, Fatura, montar_cobr
from erpnext_brasil.fiscal.documento.nfe import (
	Destinatario,
	Emitente,
	NFeInvalida,
	montar_dest,
	montar_emit,
	montar_endereco,
)
from erpnext_brasil.fiscal.documento.produto import (
	ProdutoInvalido,
	montar_icmstot,
	montar_prod,
	montar_rastro,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.texto import texto_do_leiaute
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.fiscal.impostos.apuracao import apurar
from erpnext_brasil.integracao.mapeamento import item_fiscal_de_linha, valores_do_produto

CNPJ = "11222333000181"
ENDERECO = {
	"logradouro": "Rua Um",
	"numero": "100",
	"bairro": "Centro",
	"codigo_municipio": "3550308",
	"municipio": "São Paulo",
	"uf": "SP",
	"cep": "01001-000",
}


def produto(**ajustes) -> dict:
	base = {
		"codigo": "1",
		"descricao": "Item",
		"ncm": "84713012",
		"cfop": "5102",
		"unidade": "UN",
		"quantidade": 1,
		"valor_unitario": 1000,
		"valor_total": 1000,
	}

	return montar_prod(**{**base, **ajustes})


class TestProduto(unittest.TestCase):
	def test_o_lote_vem_depois_de_todos_os_valores(self):
		lote = montar_rastro("L1", 1, "2026-01-01", "2027-01-01")
		chaves = list(produto(lotes=[lote], atividade_sn="01"))

		self.assertEqual(chaves[-3:], ["indTot", "cAtivSN", "rastro"])

	def test_o_preco_unitario_guarda_as_casas_que_formam_o_total(self):
		"""Rejeição 629: `vProd` difere de `qCom` x `vUnCom`. Com duas casas, 1000 x 0,0125 dava 10,00."""
		item = produto(quantidade=1000, valor_unitario=0.0125, valor_total=12.5)

		self.assertEqual(item["vUnCom"], "0.0125")
		self.assertEqual(item["vUnTrib"], "0.0125")
		self.assertEqual(Decimal(item["qCom"]) * Decimal(item["vUnCom"]), Decimal(item["vProd"]))

	def test_o_preco_unitario_tem_no_minimo_duas_e_no_maximo_dez_casas(self):
		for preco, esperado in ((10, "10.00"), ("0.5", "0.50"), ("0.12345678901", "0.123456789")):
			with self.subTest(preco=preco):
				self.assertEqual(produto(valor_unitario=preco)["vUnCom"], esperado)

	def test_a_descricao_do_editor_de_texto_vira_texto_simples(self):
		"""O ERPNext guarda a descrição do item em HTML."""
		descricao = '<div class="ql-editor read-mode"><p>Parafuso &amp; porca</p><p>M8</p></div>'

		self.assertEqual(produto(descricao=descricao)["xProd"], "Parafuso & porca M8")

	def test_descricao_longa_e_cortada_no_limite(self):
		self.assertEqual(len(produto(descricao="x" * 200)["xProd"]), 120)

	def test_unidade_longa_cabe_em_seis_posicoes(self):
		self.assertEqual(produto(unidade="Unidade")["uCom"], "Unidad")

	def test_codigo_longo_e_recusado_e_nao_cortado(self):
		"""Cortar poderia dar o mesmo código a dois produtos."""
		with self.assertRaises(ProdutoInvalido):
			produto(codigo="c" * 61)

	def test_cest_sai_so_com_digitos(self):
		self.assertEqual(produto(cest="01.001.00")["CEST"], "0100100")

		with self.assertRaises(ProdutoInvalido):
			produto(cest="123")

	def test_codigo_de_barras_fora_do_formato_e_recusado(self):
		for ean in ("123", "78912345678AB", "78912345678"):
			with self.subTest(ean=ean), self.assertRaises(ProdutoInvalido):
				produto(ean=ean)


class TestTexto(unittest.TestCase):
	def test_caracteres_fora_do_esquema(self):
		casos = {
			"Cabo 3 m – “flexível”…": 'Cabo 3 m - "flexível"...',
			"linha um\nlinha\tdois": "linha um linha dois",
			"Marca™ 🙂 ok": "Marca ok",
			"Tubo <10mm e >5mm": "Tubo <10mm e >5mm",
			"  ": "",
		}

		for entrada, saida in casos.items():
			with self.subTest(entrada=entrada):
				self.assertEqual(texto_do_leiaute(entrada, 120), saida)

	def test_o_corte_nao_deixa_espaco_no_fim(self):
		self.assertEqual(texto_do_leiaute("abc def", 4), "abc")


class TestCosturaDaLinhaComANota(unittest.TestCase):
	"""A mesma linha alimenta a apuração e o item; os totais têm de contar a mesma história."""

	LINHA = {  # noqa: RUF012
		"qty": 2,
		"rate": 500,
		"amount": 1000,
		"net_amount": 900,
		"br_frete": 50,
		"br_seguro": 5,
		"br_outras_despesas": 7,
		"br_desconto_incondicional": 20,
		"br_aliquota_ipi": 10,
		"br_aliquota_icms": 18,
	}

	def setUp(self):
		self.apuracao = apurar(item_fiscal_de_linha(self.LINHA))
		self.item = produto(quantidade=2, valor_unitario=500, **valores_do_produto(self.LINHA))
		self.totais = montar_icmstot([self.apuracao], [self.item])["ICMSTot"]

	def test_o_item_declara_acessorios_e_desconto(self):
		"""100 do desconto dado no total da fatura mais 20 do desconto da linha."""
		self.assertEqual(
			{tag: self.item.get(tag) for tag in ("vProd", "vFrete", "vSeg", "vDesc", "vOutro")},
			{"vProd": "1000.00", "vFrete": "50.00", "vSeg": "5.00", "vDesc": "120.00", "vOutro": "7.00"},
		)

	def test_o_total_dos_produtos_e_a_soma_dos_itens(self):
		"""Rejeição 564: o total de `vProd` difere da soma dos itens."""
		self.assertEqual(self.totais["vProd"], "1000.00")

	def test_o_valor_da_nota_e_a_base_mais_o_ipi(self):
		esperado = self.apuracao.item.valor_liquido + self.apuracao.ipi.valor

		self.assertEqual(Decimal(self.totais["vNF"]), esperado)

	def test_item_com_desconto_total_nao_e_tributado_pelo_preco_cheio(self):
		linha = {**self.LINHA, "net_amount": 0}

		self.assertEqual(item_fiscal_de_linha(linha).valor_produtos, 0)

	def test_linha_sem_acessorio_nao_leva_campo_zerado(self):
		item = produto(**valores_do_produto({"amount": 10, "net_amount": 10}))

		self.assertFalse({"vFrete", "vSeg", "vDesc", "vOutro"} & set(item))


class TestPartes(unittest.TestCase):
	def test_ordem_do_emitente(self):
		emitente = Emitente(
			cnpj=CNPJ,
			nome="Empresa",
			inscricao_estadual="110.042.490.114",
			regime_tributario="1",
			nome_fantasia="Fantasia",
			inscricao_municipal="123",
			cnae="6201501",
			regime_ibs_cbs="1",
		)
		grupo = montar_emit(emitente)

		self.assertEqual(
			list(grupo),
			["CNPJ", "xNome", "xFant", "enderEmit", "IE", "IM", "CNAE", "CRT", "tpRegimeIBSCBS"],
		)
		self.assertEqual(grupo["IE"], "110042490114")

	def test_razao_social_longa_e_inscricao_com_pontos(self):
		grupo = montar_dest(
			Destinatario(
				nome="Razão " * 20, indicador_ie="1", cnpj_cpf=CNPJ, inscricao_estadual="110.042.490.114"
			)
		)

		self.assertLessEqual(len(grupo["xNome"]), 60)
		self.assertEqual(grupo["IE"], "110042490114")

	def test_o_endereco_aceita_o_estado_por_extenso(self):
		grupo = montar_endereco(**{**ENDERECO, "uf": "São Paulo", "logradouro": "Av. Brasil\nfundos " * 6})

		self.assertEqual((grupo["UF"], grupo["CEP"]), ("SP", "01001000"))
		self.assertLessEqual(len(grupo["xLgr"]), 60)
		self.assertNotIn("\n", grupo["xLgr"])

	def test_endereco_que_o_esquema_recusaria(self):
		for campo, valor in (("uf", "Lisboa"), ("cep", "123"), ("codigo_municipio", "35503")):
			with self.subTest(campo=campo), self.assertRaises(NFeInvalida) as contexto:
				montar_endereco(**{**ENDERECO, campo: valor})

			self.assertEqual(contexto.exception.campo, campo)

	def test_transportador_com_nome_longo_e_inscricao_com_pontos(self):
		grupo = montar_transp(
			"0",
			transportador_cnpj_cpf=CNPJ,
			transportador_nome="Transportes " * 8,
			transportador_ie="110.042.490.114",
			transportador_endereco={"UF": "SP"},
		)["transp"]["transporta"]

		self.assertLessEqual(len(grupo["xNome"]), 60)
		self.assertEqual(grupo["IE"], "110042490114")
		self.assertNotIn("xMun", grupo)


class TestCobranca(unittest.TestCase):
	def test_os_valores_saem_com_duas_casas(self):
		"""O ERPNext entrega `1000.0`, e o esquema exige duas casas (`TDec_1302`)."""
		duplicatas = [Duplicata(date(2027, 1, 10), Decimal("1000.0"), "001")]
		xml = para_xml(montar_cobr(Fatura(Decimal("1050.0"), Decimal("50.0"), "F1"), duplicatas))

		for trecho in ("<vOrig>1050.00<", "<vDesc>50.00<", "<vLiq>1000.00<", "<vDup>1000.00<"):
			with self.subTest(trecho=trecho):
				self.assertIn(trecho, xml)


if __name__ == "__main__":
	unittest.main()
