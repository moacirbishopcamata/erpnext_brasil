# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""CT-e e MDF-e de cada modal, da montagem ao XML assinado.

O certificado é autoassinado: prova o mecanismo, e não a aceitação pela SEFAZ. A assinatura é conferida por código que não a
montou (`test_dps_assinatura.conferir`).

O esquema oficial não está no repositório. Com rede, `scripts/conferir_transporte_no_xsd.py` valida estes mesmos documentos,
assinados e inteiros; sem ela, a pasta de `XSD_MODAIS_DIR` valida o grupo do modal.
"""

import re
import unittest
from dataclasses import dataclass, replace
from decimal import Decimal

from erpnext_brasil.fiscal import cte_aquaviario, mdfe_aquaviario
from erpnext_brasil.fiscal.cte import NAMESPACE_CTE, assinar_cte
from erpnext_brasil.fiscal.cte_ferroviario import FerroviarioCte
from erpnext_brasil.fiscal.cte_montagem import DadosCte, QuantidadeCarga, montar_cte_de_dados
from erpnext_brasil.fiscal.documento.qrcode_transporte import (
	QrCodeTransporteInvalido,
	anexar_qrcode_cte,
	anexar_qrcode_mdfe,
)
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.mdfe import NAMESPACE_MDFE, assinar_mdfe
from erpnext_brasil.fiscal.mdfe_montagem import DadosMdfe, montar_mdfe_de_dados
from erpnext_brasil.tests import (
	_xsd_modais,
	test_cte_montagem,
	test_mdfe_montagem,
	test_modal_aereo,
	test_modal_ferroviario,
)
from erpnext_brasil.tests.test_assinador_local import TEM_DEPENDENCIAS, _gerar_pfx
from erpnext_brasil.tests.test_dps_assinatura import conferir

SEM_CAMINHAO = {"rntrc": "", "veiculo_tracao": None}


@dataclass(frozen=True)
class Caso:
	dados: DadosCte | DadosMdfe
	codigo: str
	grupo: str
	esquema: str
	"""O arquivo do XSD do modal."""

	@property
	def e_cte(self) -> bool:
		return isinstance(self.dados, DadosCte)

	@property
	def namespace(self) -> str:
		return NAMESPACE_CTE if self.e_cte else NAMESPACE_MDFE

	def assinar(self, assinador) -> str:
		"""O XML como sai para a SEFAZ."""
		montar, assinar, anexar = (
			(montar_cte_de_dados, assinar_cte, anexar_qrcode_cte)
			if self.e_cte
			else (montar_mdfe_de_dados, assinar_mdfe, anexar_qrcode_mdfe)
		)

		return para_xml(anexar(assinar(montar(self.dados, "42")[0], assinador)))


def _cte(**mudancas) -> DadosCte:
	return test_cte_montagem._dados(**mudancas)


def _mdfe(**mudancas) -> DadosMdfe:
	return test_mdfe_montagem._dados(**mudancas)


AQUAVIARIO_CTE = cte_aquaviario.AquaviarioCte(
	valor_base_afrmm=Decimal("1500.00"),
	afrmm=Decimal("120.50"),
	navio="Aurora & Cia. do Madeira",
	direcao="N",
	irin="IRIN123",
	balsas=("Balsa Um", "Balsa Dois"),
	numero_viagem="42",
	tipo_navegacao="0",
)
AQUAVIARIO_MDFE = mdfe_aquaviario.AquaviarioMdfe(
	irin="IRIN123",
	tipo_embarcacao="01",
	codigo_embarcacao="EMB1",
	nome_embarcacao="Aurora & Cia. do Madeira",
	numero_viagem="42",
	porto_embarque="BRPVH",
	porto_destino="BRMAO",
	porto_transbordo="Humaitá",
	tipo_navegacao="0",
	comboio=(mdfe_aquaviario.EmbarcacaoDoComboio("BL1", "Balsa Um"),),
	mmsi="710000001",
)
SEM_AFRMM = replace(AQUAVIARIO_CTE, valor_base_afrmm=Decimal(0), afrmm=Decimal(0), sem_afrmm=True)
CUBAGEM = QuantidadeCarga(unidade="00", tipo_medida="CUBAGEM", quantidade=Decimal("0.96"))

CASOS = {
	"CT-e rodoviário": Caso(_cte(), "01", "rodo", "cteModalRodoviario_v4.00.xsd"),
	"CT-e aquaviário": Caso(
		_cte(modal="03", rntrc="", aquaviario=AQUAVIARIO_CTE), "03", "aquav", "cteModalAquaviario_v4.00.xsd"
	),
	"CT-e aquaviário sem AFRMM": Caso(
		_cte(modal="03", rntrc="", aquaviario=SEM_AFRMM), "03", "aquav", "cteModalAquaviario_v4.00.xsd"
	),
	"CT-e aéreo": Caso(
		_cte(modal="02", rntrc="", aereo=test_modal_aereo.completo()),
		"02",
		"aereo",
		"cteModalAereo_v4.00.xsd",
	),
	"CT-e aéreo, só com a cubagem": Caso(
		_cte(
			modal="02",
			rntrc="",
			aereo=test_modal_aereo.do_cte(dimensoes=""),
			carga=test_cte_montagem._carga(quantidades=(CUBAGEM,)),
		),
		"02",
		"aereo",
		"cteModalAereo_v4.00.xsd",
	),
	"CT-e ferroviário": Caso(
		_cte(modal="04", rntrc="", ferroviario=test_modal_ferroviario.PROPRIO),
		"04",
		"ferrov",
		"cteModalFerroviario_v4.00.xsd",
	),
	"CT-e ferroviário, tráfego mútuo": Caso(
		_cte(
			modal="04",
			rntrc="",
			ferroviario=FerroviarioCte("1", "F123", test_modal_ferroviario.MUTUO),
		),
		"04",
		"ferrov",
		"cteModalFerroviario_v4.00.xsd",
	),
	"MDF-e rodoviário": Caso(_mdfe(), "1", "rodo", "mdfeModalRodoviario_v3.00.xsd"),
	"MDF-e aquaviário": Caso(
		_mdfe(modal="3", aquaviario=AQUAVIARIO_MDFE, **SEM_CAMINHAO),
		"3",
		"aquav",
		"mdfeModalAquaviario_v3.00.xsd",
	),
	"MDF-e aéreo": Caso(
		_mdfe(modal="2", aereo=test_modal_aereo.do_mdfe(), **SEM_CAMINHAO),
		"2",
		"aereo",
		"mdfeModalAereo_v3.00.xsd",
	),
	"MDF-e ferroviário": Caso(
		_mdfe(modal="4", ferroviario=test_modal_ferroviario.do_mdfe(), **SEM_CAMINHAO),
		"4",
		"ferrov",
		"mdfeModalFerroviario_v3.00.xsd",
	),
}


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer cryptography e lxml, disponíveis no bench")
class TestTransporteAssinado(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		from erpnext_brasil.integracao.assinador_local import AssinadorLocal

		assinador = AssinadorLocal(_gerar_pfx(), "teste123")
		cls.textos = {nome: caso.assinar(assinador) for nome, caso in CASOS.items()}

	def test_a_assinatura_confere_e_acusa_o_modal_adulterado(self):
		for nome, texto in self.textos.items():
			with self.subTest(nome):
				self.assertEqual(conferir(texto), [])
				grupo = CASOS[nome].grupo
				adulterado = texto.replace(f"</{grupo}>", f"<x>1</x></{grupo}>")
				self.assertNotEqual(adulterado, texto)
				self.assertEqual(conferir(adulterado), ["digest"])

	def test_so_o_grupo_do_modal_vai_no_documento_assinado(self):
		from lxml import etree

		for nome, texto in self.textos.items():
			caso = CASOS[nome]
			raiz = etree.fromstring(texto.encode("utf-8"))
			prefixo = f"{{{caso.namespace}}}"

			with self.subTest(nome):
				(modal,) = raiz.iter(f"{prefixo}infModal")
				self.assertEqual([filho.tag for filho in modal], [f"{prefixo}{caso.grupo}"])
				self.assertEqual(raiz.findtext(f".//{prefixo}ide/{prefixo}modal"), caso.codigo)
				self.assertEqual(etree.QName(raiz[-1]).localname, "Signature")

	def test_o_qr_code_leva_a_chave_do_documento_e_segue_o_padrao_do_esquema(self):
		"""O padrão é o `pattern` do XSD, sem a parte da assinatura de contingência."""
		from lxml import etree

		for nome, texto in self.textos.items():
			sigla, grupo = ("CTe", "infCte") if CASOS[nome].e_cte else ("MDFe", "infMDFe")
			raiz = etree.fromstring(texto.encode("utf-8"))

			with self.subTest(nome):
				self.assertEqual(
					[etree.QName(no).localname for no in raiz], [grupo, f"inf{sigla}Supl", "Signature"]
				)
				qrcode = raiz.findtext(f".//{{*}}qrCod{sigla}")
				achado = re.fullmatch(
					rf"https?://.*\?ch{sigla}=([0-9]{{6}}[A-Z0-9]{{12}}[0-9]{{26}})&tpAmb=([12])", qrcode
				)
				self.assertIsNotNone(achado, qrcode)
				self.assertEqual(f"{sigla}{achado[1]}", raiz[0].get("Id"))
				self.assertEqual(achado[2], raiz.findtext(".//{*}tpAmb"))

	@unittest.skipUnless(_xsd_modais.disponivel(), _xsd_modais.MOTIVO)
	def test_o_grupo_do_modal_vale_no_esquema(self):
		from lxml import etree

		for nome, texto in self.textos.items():
			caso = CASOS[nome]
			(grupo,) = etree.fromstring(texto.encode("utf-8")).iterfind(".//{*}infModal/*")

			with self.subTest(nome):
				xml = etree.tostring(grupo, encoding="unicode")
				self.assertEqual(_xsd_modais.validar(xml, "cte" if caso.e_cte else "mdfe", caso.esquema), [])


class TestQrCodeDoTransporte(unittest.TestCase):
	def _cte(self, **mudancas) -> dict:
		return montar_cte_de_dados(_cte(**mudancas), "42")[0]

	def test_a_url_do_cte_e_a_do_autorizador_da_uf_no_ambiente(self):
		esperadas = {
			("RO", "1"): "https://dfe-portal.svrs.rs.gov.br/cte/qrCode?",
			("MT", "1"): "https://www.sefaz.mt.gov.br/cte/qrcode?",
			("MT", "2"): "https://homologacao.sefaz.mt.gov.br/cte/qrcode?",
			("PE", "2"): "https://homologacao.nfe.fazenda.sp.gov.br/CTeConsulta/qrCode?",
		}

		for (uf, ambiente), url in esperadas.items():
			with self.subTest(uf=uf, ambiente=ambiente):
				arvore = self._cte()
				arvore["CTe"]["infCte"]["emit"]["enderEmit"]["UF"] = uf
				arvore["CTe"]["infCte"]["ide"]["tpAmb"] = ambiente
				texto = anexar_qrcode_cte(arvore)["CTe"]["infCTeSupl"]["qrCodCTe"].texto
				self.assertTrue(texto.startswith(url), texto)

	def test_contingencia_com_impresso_e_recusada_em_vez_de_sair_sem_assinatura(self):
		cte = self._cte()
		mdfe = montar_mdfe_de_dados(_mdfe(), "42")[0]

		for tipo in ("4", "5"):
			cte["CTe"]["infCte"]["ide"]["tpEmis"] = tipo
			with self.subTest(cte=tipo), self.assertRaises(QrCodeTransporteInvalido):
				anexar_qrcode_cte(cte)

		mdfe["MDFe"]["infMDFe"]["ide"]["tpEmis"] = "2"
		with self.assertRaises(QrCodeTransporteInvalido):
			anexar_qrcode_mdfe(mdfe)


if __name__ == "__main__":
	unittest.main()
