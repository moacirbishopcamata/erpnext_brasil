# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""A montagem da DPS da NFS-e nacional, leiaute 1.02.

`TestConformidadeAoXsd` roda com `XSD_NFSE_DIR` apontando para a pasta dos esquemas oficiais (`docs/nfse-fontes.md`);
sem a variável é pulado. Aqui a DPS vai sem assinatura, que no esquema é opcional; a assinada está em
`test_dps_assinatura.py`.
"""

import os
import pathlib
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from erpnext_brasil.fiscal.codigos.classificacao import ClassificacaoTributaria, CstIbsCbs
from erpnext_brasil.fiscal.codigos.tabelas_nfse import AGUAS_MARITIMAS, TabelaNfse
from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE, montar_dps
from erpnext_brasil.fiscal.documento.dps_dados import (
	CargaTributaria,
	DadosDps,
	DpsInvalida,
	EnderecoNacional,
	IbsCbsDps,
	IssDps,
	PisCofinsDps,
	PrestadorDps,
	RegimeEspecial,
	RetencoesFederais,
	ServicoDps,
	SimplesNacional,
	TomadorDps,
	TributacaoIss,
	ValoresDps,
)
from erpnext_brasil.fiscal.documento.dps_tributos import ibs_cbs_obrigatorio
from erpnext_brasil.fiscal.documento.serializacao import para_xml

CNPJ_PRESTADOR = "11222333000181"
CNPJ_ALFANUMERICO = "12ABC34501DE35"
CPF_TOMADOR = "12345678909"
RONDONIA = timezone(timedelta(hours=-4))
D = Decimal

TRIBUTADO = CstIbsCbs("000", "Tributação integral", {"ind_gIBSCBS": "1", "ind_gDif": "0"})
SEM_TRIBUTO = CstIbsCbs("410", "Imunidade e não incidência", {"ind_gIBSCBS": "0", "ind_gDif": "0"})
DIFERIDO = CstIbsCbs("510", "Diferimento", {"ind_gIBSCBS": "1", "ind_gDif": "1"})


def classificacao(codigo="000001", vale="1"):
	return ClassificacaoTributaria(codigo, codigo[:3], "", "", documentos={"indNFSe": vale})


IBS_CBS = IbsCbsDps(TRIBUTADO, classificacao(), "100301", TabelaNfse.INDOP_ANEXO_VII)

SIMPLES = DadosDps(
	ambiente="2",
	emissao=datetime(2026, 12, 26, 10, 30, 15, 999, tzinfo=RONDONIA),
	competencia=date(2026, 12, 20),
	versao_aplicativo="erpnext_brasil",
	serie="00001",
	municipio_emissor="1100205",
	prestador=PrestadorDps(CNPJ_PRESTADOR, SimplesNacional.ME_EPP, apuracao_simples="1"),
	tomador=TomadorDps(
		CPF_TOMADOR,
		"Maria “da Silva”",
		EnderecoNacional("1100205", "76801-000", "Avenida Sete", "100", "Centro"),
		telefone="(69) 3222-1111",
		email="maria@example.com",
	),
	servico=ServicoDps("040201", "Análises clínicas\ncompetência 12/2026", "1100205"),
	valores=ValoresDps(D("150.00")),
	iss=IssDps(),
	carga_tributaria=CargaTributaria(percentual_simples=D("0.06")),
	ibs_cbs=None,
)
"""ME do Simples em 2026: a nota mais simples, sem IBS e CBS."""

NORMAL = replace(
	SIMPLES,
	prestador=PrestadorDps(CNPJ_PRESTADOR, SimplesNacional.NAO_OPTANTE, inscricao_municipal="123456"),
	servico=replace(SIMPLES.servico, nbs="113011000", codigo_municipal="001"),
	valores=ValoresDps(D("1000.00"), D("100.00"), D("50.00")),
	iss=IssDps(retido_pelo_tomador=True, aliquota=D("0.05")),
	carga_tributaria=CargaTributaria(percentuais=(D("0.1345"), D("0"), D("0.02"))),
	ibs_cbs=IBS_CBS,
	pis_cofins=PisCofinsDps("01", D("900.00"), D("0.0065"), D("0.03")),
	retencoes=RetencoesFederais(D("99.00"), D("13.50"), D("41.85"), "3"),
)
"""Regime normal com tudo o que a montagem cobre."""

MEI = replace(
	SIMPLES,
	prestador=PrestadorDps(CNPJ_PRESTADOR, SimplesNacional.MEI),
	tomador=None,
	carga_tributaria=CargaTributaria(),
)

IMUNE = replace(
	NORMAL,
	iss=IssDps(TributacaoIss.IMUNE, tipo_imunidade="3"),
	pis_cofins=PisCofinsDps("08"),
	retencoes=RetencoesFederais(),
	ibs_cbs=IbsCbsDps(SEM_TRIBUTO, classificacao("410999")),
	carga_tributaria=CargaTributaria(valores=(D("0"), D("0"), D("0"))),
)


def inf(dados, numero="7"):
	return montar_dps(dados, numero)[0]["DPS"]["infDPS"]


class TestMontagem(unittest.TestCase):
	def test_o_identificador_e_os_campos_dele_dizem_a_mesma_coisa(self):
		arvore, identificador = montar_dps(SIMPLES, "0007")
		corpo = arvore["DPS"]["infDPS"]

		self.assertEqual(identificador, "DPS" + "1100205" + "2" + CNPJ_PRESTADOR + "00001" + "7".zfill(15))
		self.assertEqual(
			(corpo["@Id"], corpo["serie"], corpo["nDPS"], corpo["cLocEmi"]),
			(identificador, "1", "7", "1100205"),
		)

	def test_datas_no_formato_do_leiaute(self):
		corpo = inf(SIMPLES)

		self.assertEqual((corpo["dhEmi"], corpo["dCompet"]), ("2026-12-26T10:30:15-04:00", "2026-12-20"))

	def test_o_prestador_vai_sem_nome_nem_endereco(self):
		"""`E0121` e `E0128`: a Sefin recusa os dois quando o emitente é o prestador."""
		self.assertEqual(
			inf(SIMPLES)["prest"],
			{
				"CNPJ": CNPJ_PRESTADOR,
				"IM": None,
				"regTrib": {"opSimpNac": "3", "regApTribSN": "1", "regEspTrib": "0"},
			},
		)

	def test_o_cadastro_e_limpo_para_o_leiaute(self):
		corpo = inf(SIMPLES)

		self.assertEqual(corpo["toma"]["CPF"], CPF_TOMADOR)
		self.assertEqual(corpo["toma"]["xNome"], 'Maria "da Silva"')
		self.assertEqual(corpo["toma"]["fone"], "6932221111")
		self.assertEqual(corpo["toma"]["end"]["endNac"], {"cMun": "1100205", "CEP": "76801000"})
		self.assertEqual(corpo["serv"]["cServ"]["xDescServ"], "Análises clínicas competência 12/2026")

	def test_tributos_do_regime_normal(self):
		trib = inf(NORMAL)["valores"]["trib"]

		self.assertEqual(trib["tribMun"]["tpRetISSQN"], "2")
		self.assertEqual(trib["tribMun"]["pAliq"], "5.00")
		self.assertEqual(
			trib["tribFed"],
			{
				"piscofins": {
					"CST": "01",
					"vBCPisCofins": "900.00",
					"pAliqPis": "0.65",
					"pAliqCofins": "3.00",
					"vPis": "5.85",
					"vCofins": "27.00",
					"tpRetPisCofins": "3",
				},
				"vRetCP": "99.00",
				"vRetIRRF": "13.50",
				"vRetCSLL": "41.85",
			},
		)
		self.assertEqual(
			trib["totTrib"],
			{"pTotTrib": {"pTotTribFed": "13.45", "pTotTribEst": "0.00", "pTotTribMun": "2.00"}},
		)

	def test_ibs_e_cbs(self):
		self.assertEqual(
			inf(NORMAL)["IBSCBS"],
			{"cIndOp": "100301", "valores": {"trib": {"CST": "000", "cClassTrib": "000001"}}},
		)
		self.assertIsNone(inf(IMUNE)["IBSCBS"]["cIndOp"])

	def test_o_que_nao_houve_nao_aparece(self):
		xml = para_xml(montar_dps(MEI, "1")[0])

		for tag in ("toma", "tribFed", "vDescCondIncond", "pAliq", "IBSCBS", "cNBS", "IM", "tpImunidade"):
			with self.subTest(tag):
				self.assertNotIn(f"<{tag}>", xml)

		self.assertIn("<indTotTrib>0</indTotTrib>", xml)

	def test_carga_aproximada_arredonda(self):
		dados = replace(SIMPLES, carga_tributaria=CargaTributaria(percentual_simples=D("0.061289")))

		self.assertEqual(inf(dados)["valores"]["trib"]["totTrib"], {"pTotTribSN": "6.13"})


class TestObrigacaoDeIbsCbs(unittest.TestCase):
	def test_por_regime_data_e_servico(self):
		normal, me, mei = SimplesNacional.NAO_OPTANTE, SimplesNacional.ME_EPP, SimplesNacional.MEI

		for regime, dia, servico, esperado in (
			(normal, date(2026, 9, 30), "040201", False),
			(normal, date(2026, 10, 1), "040201", True),
			(me, date(2026, 12, 31), "040201", False),
			(me, date(2027, 1, 1), "040201", True),
			(mei, date(2027, 1, 1), "040201", True),
			(me, date(2027, 2, 28), "010501", False),
			(me, date(2027, 3, 1), "010501", True),
			(normal, date(2026, 10, 1), "010501", True),
		):
			with self.subTest(regime=regime, dia=dia, servico=servico):
				self.assertIs(ibs_cbs_obrigatorio(regime, dia, servico), esperado)


class TestRecusas(unittest.TestCase):
	def recusa(self, dados, trecho, regra="", campo=None, numero="7"):
		with self.assertRaises(DpsInvalida) as contexto:
			montar_dps(dados, numero)

		self.assertIn(trecho, str(contexto.exception))
		self.assertEqual(contexto.exception.regra, regra)

		if campo:
			self.assertEqual(contexto.exception.campo, campo)

	def test_cabecalho(self):
		for mudanca, trecho, regra in (
			({"ambiente": "3"}, "ambiente", ""),
			({"versao_aplicativo": " "}, "versão", ""),
			({"municipio_emissor": "1100000"}, "não existe", "E0037"),
			({"serie": "50000"}, "1 a 49999", ""),
			({"emissao": datetime(2026, 12, 26)}, "fuso", ""),
			({"emissao": date(2026, 12, 26)}, "data e hora", ""),
			(
				{"emissao": datetime(2026, 12, 26, tzinfo=timezone(timedelta(hours=5, minutes=30)))},
				"cheia",
				"",
			),
			({"competencia": date(2026, 12, 27)}, "posterior", "E0015"),
			({"competencia": datetime(2026, 12, 20)}, "sem hora", ""),
			({"competencia": "2026-12-20"}, "sem hora", ""),
		):
			with self.subTest(mudanca):
				self.recusa(replace(SIMPLES, **mudanca), trecho, regra)

		self.recusa(SIMPLES, "zero", campo="numero", numero="0")

	def test_prestador(self):
		for mudanca, trecho, regra in (
			({"documento": "11222333000180"}, "verificador", "E0080"),
			({"documento": "12345678900"}, "verificador", "E0096"),
			({"apuracao_simples": ""}, "regime de apuração", "E0166"),
			({"simples": SimplesNacional.MEI}, "só de ME e EPP", "E0162"),
			({"regime_especial": RegimeEspecial.ESTIMATIVA}, "regime especial", "E0175"),
			(
				{
					"simples": SimplesNacional.MEI,
					"apuracao_simples": "",
					"regime_especial": RegimeEspecial.OUTROS,
				},
				"MEI",
				"E0174",
			),
			({"inscricao_municipal": "1" * 16}, "15 posições", ""),
		):
			with self.subTest(mudanca):
				self.recusa(
					replace(SIMPLES, prestador=replace(SIMPLES.prestador, **mudanca)),
					trecho,
					regra,
					"prestador",
				)

	def test_tomador(self):
		endereco = SIMPLES.tomador.endereco

		for mudanca, trecho, regra in (
			({"documento": CNPJ_PRESTADOR}, "próprio prestador", "E0202"),
			({"documento": "11222333000180"}, "verificador", "E0188"),
			({"documento": "12345678900"}, "verificador", "E0206"),
			({"nome": ""}, "nome", "E0233"),
			({"telefone": "ramal 12"}, "telefone", ""),
			({"email": "maria@casa"}, "E-mail", "E0247"),
			({"email": "a" * 80 + "@b.com"}, "E-mail", "E0247"),
			({"endereco": replace(endereco, municipio="9999999")}, "não existe", "E0238"),
			({"endereco": replace(endereco, cep="7680")}, "CEP", ""),
			({"endereco": replace(endereco, bairro="")}, "bairro", ""),
		):
			with self.subTest(mudanca):
				self.recusa(
					replace(SIMPLES, tomador=replace(SIMPLES.tomador, **mudanca)), trecho, regra, "tomador"
				)

	def test_servico(self):
		for mudanca, trecho, regra in (
			({"codigo_nacional": "40201"}, "não existe", "E0310"),
			({"codigo_nacional": "070201"}, "obra", "E0370"),
			({"codigo_nacional": "120101"}, "evento", "E0390"),
			({"codigo_nacional": "171001"}, "evento", "E0390"),
			({"codigo_nacional": "990101"}, "item 99", ""),
			({"municipio_prestacao": "9999999"}, "não existe", "E0302"),
			({"codigo_municipal": "000"}, "não é 000", "E0315"),
			({"nbs": "999999999"}, "não existe", "E0316"),
			({"descricao": "<p> </p>"}, "descrição", ""),
			({"descricao": "x" * 2001}, "2001", ""),
		):
			with self.subTest(mudanca):
				self.recusa(
					replace(SIMPLES, servico=replace(SIMPLES.servico, **mudanca)), trecho, regra, "servico"
				)

		self.recusa(
			replace(MEI, servico=replace(MEI.servico, codigo_municipal="001")), "MEI", "E0313", "servico"
		)

	def test_valores(self):
		for valores, trecho, regra in (
			(ValoresDps(D("0")), "maior que zero", ""),
			(ValoresDps(D("-1")), "não negativo", ""),
			(ValoresDps(D("1.005")), "duas casas", ""),
			(ValoresDps(1.5), "Decimal", ""),
			(ValoresDps(D("NaN")), "Decimal", ""),
			(ValoresDps(D(10) ** 15), "15 dígitos", ""),
			(ValoresDps(D("10"), D("10")), "incondicionado", "E0431"),
			(ValoresDps(D("10"), D("0"), D("10")), "condicionado", "E0432"),
			(ValoresDps(D("10"), D("6"), D("6")), "somam", "E0428"),
		):
			with self.subTest(valores):
				self.recusa(replace(SIMPLES, valores=valores), trecho, regra, "valores")

	def test_iss(self):
		retido = IssDps(retido_pelo_tomador=True, aliquota=D("0.02"))
		especial = replace(NORMAL.prestador, regime_especial=RegimeEspecial.SOCIEDADE_DE_PROFISSIONAIS)

		for dados, trecho, regra in (
			(replace(SIMPLES, iss=IssDps(TributacaoIss.EXPORTACAO)), "exportação", ""),
			(replace(SIMPLES, iss=IssDps(TributacaoIss.IMUNE)), "tipo de imunidade", "E0592"),
			(replace(SIMPLES, iss=IssDps(tipo_imunidade="1")), "só cabe", "E0592"),
			(replace(SIMPLES, iss=IssDps(aliquota=D("0.02"))), "só informa a alíquota", "E0625"),
			(replace(SIMPLES, iss=IssDps(retido_pelo_tomador=True)), "alíquota efetiva", "E0621"),
			(replace(SIMPLES, iss=replace(retido, aliquota=D("0.0179"))), "1,8%", "E0621"),
			(replace(SIMPLES, iss=replace(retido, aliquota=D("0.0501"))), "5%", "E0595"),
			(replace(SIMPLES, iss=replace(retido, aliquota=D("0.02015"))), "duas casas", ""),
			(replace(SIMPLES, iss=replace(retido, aliquota=D("2"))), "fração", ""),
			(replace(SIMPLES, iss=retido, tomador=None), "identificado", "E0241"),
			(
				replace(SIMPLES, iss=retido, tomador=replace(SIMPLES.tomador, endereco=None)),
				"endereço",
				"E0241",
			),
			(replace(MEI, iss=IssDps(aliquota=D("0.02"))), "MEI", "E0600"),
			(replace(MEI, iss=retido), "MEI", "E0583"),
			(replace(IMUNE, iss=replace(IMUNE.iss, aliquota=D("0.02"))), "não tem alíquota", "E0602"),
			(replace(IMUNE, iss=replace(IMUNE.iss, retido_pelo_tomador=True)), "não admite", "E0580"),
			(replace(IMUNE, prestador=especial), "regime especial", "E0172"),
			(replace(NORMAL, prestador=especial), "não sofre retenção", "E0588"),
			(replace(NORMAL, prestador=especial, iss=IssDps(aliquota=D("0.02"))), "não informa", "E0604"),
		):
			with self.subTest(trecho, regra=regra):
				self.recusa(dados, trecho, regra)

	def test_o_iss_retido_entra_na_soma(self):
		"""`E0428`: sem o ISS, 60 + 38 caberiam em 100."""
		dados = replace(
			SIMPLES,
			valores=ValoresDps(D("100.00")),
			iss=IssDps(retido_pelo_tomador=True, aliquota=D("0.03")),
			retencoes=RetencoesFederais(D("60.00"), D("38.00")),
		)
		self.recusa(dados, "somam 101.00", "E0428")
		inf(replace(dados, iss=replace(dados.iss, aliquota=D("0.02"))))

	def test_tributos_federais(self):
		pis = NORMAL.pis_cofins

		for mudanca, trecho, regra in (
			(
				{"retencoes": RetencoesFederais(previdencia=D("1000.00"))},
				"previdência deve ser menor",
				"E0699",
			),
			({"retencoes": RetencoesFederais(contribuicoes=D("5"))}, "quais", ""),
			({"retencoes": RetencoesFederais(contribuicoes=D("5"), tipo_contribuicoes="0")}, "nada", "E0720"),
			({"retencoes": RetencoesFederais(tipo_contribuicoes="3")}, "falta o valor", "E0724"),
			({"retencoes": RetencoesFederais(tipo_contribuicoes="x")}, "0 a 9", ""),
			({"pis_cofins": None}, "exige o CST", ""),
			({"pis_cofins": replace(pis, cst="77")}, "desconhecido", ""),
			({"pis_cofins": replace(pis, base=None)}, "nenhuma delas", ""),
			({"pis_cofins": replace(pis, base=D("1000.01"))}, "passa do valor", "E0677"),
		):
			with self.subTest(mudanca):
				self.recusa(replace(NORMAL, **mudanca), trecho, regra)

		self.recusa(replace(MEI, retencoes=RetencoesFederais(irrf=D("1"))), "MEI", "E0676")

	def test_retencao_igual_ao_servico(self):
		dados = replace(SIMPLES, retencoes=RetencoesFederais(irrf=SIMPLES.valores.servico))
		self.recusa(dados, "IRRF deve ser menor", "E0700")

	def test_carga_tributaria(self):
		tres = (D("1"), D("1"), D("1"))

		for dados, carga, trecho, regra in (
			(SIMPLES, CargaTributaria(), "Falta a carga", "E0712"),
			(NORMAL, CargaTributaria(), "Falta a carga", "E0713"),
			(NORMAL, CargaTributaria(percentual_simples=D("0.06")), "só de ME e EPP", "E0713"),
			(MEI, CargaTributaria(percentual_simples=D("0.06")), "só de ME e EPP", "E0710"),
			(SIMPLES, CargaTributaria(valores=tres, percentual_simples=D("0.06")), "uma forma", ""),
			(SIMPLES, CargaTributaria(valores=tres[:2]), "três valores", ""),
			(SIMPLES, CargaTributaria(percentuais=tres[:2]), "três percentuais", ""),
			(SIMPLES, CargaTributaria(valores=(D("151"), D("0"), D("0"))), "passa do valor", "E0702"),
		):
			with self.subTest(trecho, regra=regra):
				self.recusa(replace(dados, carga_tributaria=carga), trecho, regra, "carga_tributaria")

	def test_ibs_e_cbs(self):
		sem_indicador = CstIbsCbs("000", "", {})

		for ibs_cbs, trecho, regra in (
			(None, "exige os dados de IBS e CBS", "E0855"),
			(replace(IBS_CBS, classificacao=classificacao(vale="0")), "não vale", "E0958"),
			(replace(IBS_CBS, classificacao=classificacao("200001")), "não é do CST", "E0959"),
			(replace(IBS_CBS, cst=DIFERIDO, classificacao=classificacao("510001")), "diferimento", "E0972"),
			(replace(IBS_CBS, cst=sem_indicador), "Importe-a de novo", ""),
			(replace(IBS_CBS, indicador_operacao=""), "exige o indicador", "E0860"),
			(replace(IBS_CBS, tabela_do_indicador=None), "qual edição", ""),
			(replace(IBS_CBS, indicador_operacao="010104"), "não o indica", "E0901"),
			(replace(IBS_CBS, indicador_operacao="020101"), "imóvel", "E0932"),
			(
				replace(IBS_CBS, cst=SEM_TRIBUTO, classificacao=classificacao("410999")),
				"não admite o indicador",
				"E0859",
			),
		):
			with self.subTest(trecho):
				self.recusa(replace(NORMAL, ibs_cbs=ibs_cbs), trecho, regra, "ibs_cbs")

		self.recusa(replace(NORMAL, servico=replace(NORMAL.servico, nbs="")), "NBS", "E0322")
		self.recusa(replace(NORMAL, competencia=date(2025, 12, 31)), "01/01/2026", "E0850")

	def test_aguas_maritimas_so_com_indicador_de_domicilio(self):
		no_mar = replace(NORMAL.servico, municipio_prestacao=AGUAS_MARITIMAS)
		inf(replace(NORMAL, servico=no_mar))
		self.recusa(
			replace(NORMAL, servico=no_mar, ibs_cbs=replace(IBS_CBS, indicador_operacao="030101")),
			"águas marítimas",
			"E0915",
		)

	def test_imposto_do_municipio_do_tomador_exige_o_endereco(self):
		sem_retencao = replace(NORMAL, iss=IssDps())
		sem_endereco = replace(NORMAL.tomador, endereco=None)

		for tabela, codigo, regra in (
			(TabelaNfse.INDOP_ANEXO_VII, "100301", "E0239"),
			(TabelaNfse.INDOP_ANEXO_VII, "100401", "E0243"),
			(TabelaNfse.INDOP_ANEXO_C, "030102", "E0239"),
			(TabelaNfse.INDOP_ANEXO_C, "100302", "E0243"),
		):
			ibs_cbs = replace(IBS_CBS, tabela_do_indicador=tabela, indicador_operacao=codigo)

			for tomador in (None, sem_endereco):
				with self.subTest(codigo, tomador=tomador):
					self.recusa(
						replace(sem_retencao, ibs_cbs=ibs_cbs, tomador=tomador),
						"município do tomador",
						regra,
						"tomador",
					)

		# O mesmo 030102 é "local da prestação" no Anexo VII, e "endereço diverso" não é o do tomador.
		for tabela, codigo in ((TabelaNfse.INDOP_ANEXO_VII, "030102"), (TabelaNfse.INDOP_ANEXO_C, "030104")):
			with self.subTest(codigo, aceita=True):
				ibs_cbs = replace(IBS_CBS, tabela_do_indicador=tabela, indicador_operacao=codigo)
				inf(replace(sem_retencao, ibs_cbs=ibs_cbs, tomador=None))


PASTA_XSD = os.environ.get("XSD_NFSE_DIR", "")


def tem_esquemas() -> bool:
	return bool(PASTA_XSD) and pathlib.Path(PASTA_XSD).is_dir()


def carregar_esquema(pasta: str, nome: str = "DPS_v1.02.xsd"):
	from lxml import etree

	(arquivo,) = pathlib.Path(pasta).rglob(nome)

	return etree.XMLSchema(etree.parse(str(arquivo)))


@unittest.skipUnless(
	tem_esquemas(),
	"defina XSD_NFSE_DIR com os esquemas 1.02 da NFS-e (ver docs/nfse-fontes.md)",
)
class TestConformidadeAoXsd(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.esquema = carregar_esquema(PASTA_XSD)

	def erros(self, dados):
		from lxml import etree

		self.esquema.validate(etree.fromstring(para_xml(montar_dps(dados, "7")[0])))

		return [erro.message for erro in self.esquema.error_log]

	def test_cada_nota_montada_passa(self):
		alfanumerico = replace(SIMPLES, prestador=replace(SIMPLES.prestador, documento=CNPJ_ALFANUMERICO))
		pessoa_fisica = replace(
			NORMAL,
			prestador=replace(NORMAL.prestador, documento="52998224725"),
			emissao=datetime(2026, 12, 26, 14, tzinfo=timezone.utc),
		)

		for nome, dados in (
			("simples", SIMPLES),
			("normal", NORMAL),
			("mei", MEI),
			("imune", IMUNE),
			("alfanumérico", alfanumerico),
			("pessoa física em UTC", pessoa_fisica),
			(
				"em reais",
				replace(NORMAL, carga_tributaria=CargaTributaria(valores=(D("9.9"), D("0"), D("1")))),
			),
			("sem endereço", replace(SIMPLES, tomador=TomadorDps(CPF_TOMADOR, "Maria"))),
		):
			with self.subTest(nome):
				self.assertEqual(self.erros(dados), [])

	def test_o_esquema_recusa_a_ordem_trocada(self):
		"""Prova que o validador está mesmo conferindo."""
		from lxml import etree

		arvore = montar_dps(SIMPLES, "7")[0]
		corpo = arvore["DPS"]["infDPS"]
		corpo["tpAmb"] = corpo.pop("tpAmb")

		self.assertFalse(self.esquema.validate(etree.fromstring(para_xml(arvore))))

	def test_o_namespace_e_o_do_esquema(self):
		self.assertTrue(
			para_xml(montar_dps(MEI, "7")[0]).startswith(f'<DPS xmlns="{NAMESPACE_NFSE}" versao="1.02">')
		)


if __name__ == "__main__":
	unittest.main()
