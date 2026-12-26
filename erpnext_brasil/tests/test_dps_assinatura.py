# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Ida e volta da assinatura da DPS: assina, serializa, relê o texto e confere.

A conferência é escrita aqui, a partir do XML final e com o canonicalizador da biblioteca padrão, sem usar as funções
que montaram a assinatura: um engano nelas apareceria dos dois lados e passaria. O certificado é autoassinado, então isto prova o mecanismo, não a aceitação pela
Sefin, que exige certificado ICP-Brasil (`E0716`).
"""

import base64
import copy
import hashlib
import unittest
from dataclasses import replace
from xml.etree.ElementTree import canonicalize

from erpnext_brasil.fiscal.documento.assinatura import AssinaturaInvalida, MaterialAssinatura
from erpnext_brasil.fiscal.documento.dps import NAMESPACE_NFSE, assinar_dps, montar_dps
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.tests.test_assinador_local import TEM_DEPENDENCIAS, _gerar_pfx
from erpnext_brasil.tests.test_dps import (
	IMUNE,
	MEI,
	NORMAL,
	PASTA_XSD,
	SIMPLES,
	carregar_esquema,
	tem_esquemas,
)

DSIG = "{http://www.w3.org/2000/09/xmldsig#}"
NFSE = f"{{{NAMESPACE_NFSE}}}"

COM_ACENTO_E_SIMBOLO = replace(
	SIMPLES,
	tomador=replace(SIMPLES.tomador, nome="João & Filhos <Clínica> 'São José'"),
	servico=replace(SIMPLES.servico, descricao="Coleta & análise: 2 > 1, “urgente”"),
)
"""O que o XML escapa: digest calculado sobre o texto escapado de outro jeito só falharia aqui."""


def canonico(elemento) -> bytes:
	from lxml import etree

	return canonicalize(etree.tostring(elemento, encoding="unicode", with_tail=False)).encode("utf-8")


def conferir(texto: str) -> list[str]:
	"""O que está errado na assinatura do XML, seguindo a ordem de validação do XMLDSig. Vazio: confere."""
	from cryptography import x509
	from cryptography.exceptions import InvalidSignature
	from cryptography.hazmat.primitives import hashes
	from cryptography.hazmat.primitives.asymmetric import padding
	from lxml import etree

	raiz = etree.fromstring(texto.encode("utf-8"))
	assinatura = next(raiz.iter(f"{DSIG}Signature"))
	informacao = assinatura.find(f"{DSIG}SignedInfo")
	referencia = informacao.find(f"{DSIG}Reference")
	(alvo,) = raiz.xpath("//*[@Id=$id]", id=referencia.get("URI").removeprefix("#"))
	erros = []

	digest = hashlib.sha1(canonico(alvo)).digest()
	if base64.b64encode(digest).decode() != referencia.findtext(f"{DSIG}DigestValue"):
		erros.append("digest")

	certificado = x509.load_der_x509_certificate(
		base64.b64decode(assinatura.findtext(f".//{DSIG}X509Certificate"))
	)
	try:
		certificado.public_key().verify(
			base64.b64decode(assinatura.findtext(f"{DSIG}SignatureValue")),
			canonico(informacao),
			padding.PKCS1v15(),
			hashes.SHA1(),
		)
	except InvalidSignature:
		erros.append("assinatura")

	return erros


@unittest.skipUnless(TEM_DEPENDENCIAS, "requer cryptography e lxml, disponíveis no bench")
class TestIdaEVolta(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		from erpnext_brasil.integracao.assinador_local import AssinadorLocal

		cls.assinador = AssinadorLocal(_gerar_pfx(), "teste123")

	def assinada(self, dados=SIMPLES):
		return assinar_dps(montar_dps(dados, "7")[0], self.assinador)

	def test_a_assinatura_confere_no_xml_final(self):
		for nome, dados in (
			("simples", SIMPLES),
			("normal", NORMAL),
			("mei", MEI),
			("imune", IMUNE),
			("acento e símbolo", COM_ACENTO_E_SIMBOLO),
		):
			with self.subTest(nome):
				self.assertEqual(conferir(para_xml(self.assinada(dados))), [])

	def test_mudar_a_nota_depois_de_assinar_e_percebido(self):
		"""Prova também que `conferir` confere."""
		texto = para_xml(self.assinada())

		self.assertEqual(conferir(texto.replace("<vServ>150.00<", "<vServ>151.00<")), ["digest"])
		self.assertEqual(conferir(texto.replace("#rsa-sha1", "#rsa-sha256")), ["assinatura"])

	def test_continua_valendo_dentro_da_nfse(self):
		"""A Sefin devolve a NFS-e com a DPS assinada dentro dela."""
		nota = (
			f'<NFSe xmlns="{NAMESPACE_NFSE}"><infNFSe Id="NFS1">{para_xml(self.assinada())}</infNFSe></NFSe>'
		)

		self.assertEqual(conferir(nota), [])

	def test_o_perfil_e_o_do_manual(self):
		"""Manual Integrado v1.00.02, item 6.1.4."""
		from lxml import etree

		raiz = etree.fromstring(para_xml(self.assinada()).encode("utf-8"))
		w3 = "http://www.w3.org/"

		self.assertEqual([filho.tag for filho in raiz], [f"{NFSE}infDPS", f"{DSIG}Signature"])
		self.assertEqual(
			[elemento.get("Algorithm") for elemento in raiz.iter() if elemento.get("Algorithm")],
			[
				f"{w3}TR/2001/REC-xml-c14n-20010315",
				f"{w3}2000/09/xmldsig#rsa-sha1",
				f"{w3}2000/09/xmldsig#enveloped-signature",
				f"{w3}TR/2001/REC-xml-c14n-20010315",
				f"{w3}2000/09/xmldsig#sha1",
			],
		)
		# `E1228`: prefixo de namespace é recusado.
		self.assertEqual({elemento.prefix for elemento in raiz.iter()}, {None})
		self.assertEqual(
			[elemento.tag for elemento in raiz.find(f"{DSIG}Signature/{DSIG}KeyInfo").iter()],
			[f"{DSIG}KeyInfo", f"{DSIG}X509Data", f"{DSIG}X509Certificate"],
		)

	@unittest.skipUnless(tem_esquemas(), "defina XSD_NFSE_DIR com os esquemas 1.02 da NFS-e")
	def test_a_dps_assinada_passa_no_xsd(self):
		from lxml import etree

		esquema = carregar_esquema(PASTA_XSD)

		for dados in (SIMPLES, NORMAL, MEI, IMUNE, COM_ACENTO_E_SIMBOLO):
			with self.subTest(dados.servico.descricao):
				esquema.validate(etree.fromstring(para_xml(self.assinada(dados))))
				self.assertEqual([erro.message for erro in esquema.error_log], [])


class TestCostura(unittest.TestCase):
	"""Com assinador falso: roda sem `cryptography`."""

	def test_assina_o_identificador_da_dps_e_nao_altera_a_recebida(self):
		arvore, identificador = montar_dps(SIMPLES, "7")
		antes = copy.deepcopy(arvore)
		pedidos = []

		class Falso:
			def assinar(self, xml, id_elemento):
				pedidos.append((xml, id_elemento))
				return MaterialAssinatura("ZGln", "YXNz", "Y2Vy")

		assinada = assinar_dps(arvore, Falso())

		self.assertEqual(pedidos, [(para_xml(arvore).encode("utf-8"), identificador)])
		self.assertEqual(arvore, antes)
		self.assertEqual(assinada["DPS"]["infDPS"], arvore["DPS"]["infDPS"])
		self.assertEqual(assinada["DPS"]["Signature"]["SignedInfo"]["Reference"]["@URI"], f"#{identificador}")

	def test_falha_do_assinador_nao_devolve_dps(self):
		class SemCertificado:
			def assinar(self, xml, id_elemento):
				return MaterialAssinatura("ZGln", "YXNz", "")

		with self.assertRaises(AssinaturaInvalida):
			assinar_dps(montar_dps(SIMPLES, "7")[0], SemCertificado())


if __name__ == "__main__":
	unittest.main()
