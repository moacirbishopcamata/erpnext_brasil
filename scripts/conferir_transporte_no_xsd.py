# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida o CT-e e o MDF-e contra os XSD oficiais, com os dados como o cadastro os guarda.

    python -X utf8 scripts/conferir_transporte_no_xsd.py

Lê os esquemas de `nfephp-org/sped-cte` e `nfephp-org/sped-mdfe` direto para a memória. O `infModal` é `xs:any` no
esquema principal, que por isso não olha o conteúdo: o modal é validado à parte, no esquema dele.

Os casos de cada modal vêm de `tests/test_transporte_assinado.py` e são validados inteiros, com a assinatura de um certificado
autoassinado. O QR Code (`infCTeSupl` e `infMDFeSupl`) é opcional no esquema, e o app ainda não o gera (`docs/gaps.md`).

Precisa de rede. Mesmos códigos de saída de `conferir_compra_publica_no_xsd.py`.
"""

import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.cte import TomadorOutros
from erpnext_brasil.fiscal.cte_ibs_cbs import IbsCbsCte
from erpnext_brasil.fiscal.cte_montagem import (
	CargaCte,
	DadosCte,
	EmitenteCte,
	IcmsCte,
	ParteCte,
	QuantidadeCarga,
	montar_cte_de_dados,
)
from erpnext_brasil.fiscal.documento.chave_acesso import montar_chave
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, Operacao
from erpnext_brasil.fiscal.mdfe import Emitente, MunicipioCarrega, MunicipioDescarga
from erpnext_brasil.fiscal.mdfe_montagem import DadosMdfe, montar_mdfe_de_dados
from erpnext_brasil.fiscal.mdfe_rodoviario import RODADO_CAVALO_MECANICO, Condutor, Veiculo
from erpnext_brasil.integracao.assinador_local import AssinadorLocal
from erpnext_brasil.tests.test_assinador_local import _gerar_pfx
from erpnext_brasil.tests.test_transporte_assinado import CASOS as CASOS_ASSINADOS
from scripts.conferir_compra_publica_no_xsd import CNPJ, ENDERECO, _esquema

RAIZ = "https://raw.githubusercontent.com/nfephp-org/"
CTE = RAIZ + "sped-cte/master/schemes/PL_CTe_400_RTC/"
MDFE = RAIZ + "sped-mdfe/master/schemes/PL_MDFe_300b/"

IE_COM_PONTOS = "110.042.490.114"
EMISSAO = datetime(2026, 10, 3, 9, 30, tzinfo=timezone(timedelta(hours=-3)))
CONDUTOR = Condutor("João", "11144477735")
TRACAO = Veiculo(
	"ABC1D23", "8500", tipo_carroceria="00", tipo_rodado=RODADO_CAVALO_MECANICO, condutores=[CONDUTOR]
)
NOME_LONGO = "Comércio – Indústria e Transportes " * 3


def _ibs_cbs(cobrado: str = "0", **operacao) -> IbsCbsCte:
	linha = ItemFiscal(
		valor_produtos=Decimal(1),
		cst_ibs_cbs="000",
		classificacao_tributaria="000001",
		aliquota_ibs_sn=Decimal("0.0001"),
		aliquota_cbs_sn=Decimal("0.0123"),
	)

	return IbsCbsCte((linha,), Operacao(**operacao), Decimal(cobrado))


def _na_cobranca(crt: str, tipo_regime: str, cobrado: str) -> dict:
	"""Frete de R$ 1.500,00 emitido depois do início da cobrança, sem ICMS para a conta ser visível."""
	return {
		"emissao": EMISSAO.replace(year=2027),
		"emitente": EmitenteCte(CNPJ, "Transportadora Ltda", "123456789", crt, ENDERECO),
		"icms": IcmsCte("40" if crt == "3" else "SN"),
		"ibs_cbs": _ibs_cbs(cobrado, ano=2027, regime_ibs_cbs=tipo_regime),
	}


def _cte(**ajustes) -> DadosCte:
	parte = ParteCte("11444777000161", "Remetente SA", ENDERECO, "987654321")
	dados = DadosCte(
		emitente=EmitenteCte(CNPJ, "Transportadora Ltda", "123456789", "3", ENDERECO),
		remetente=parte,
		destinatario=parte,
		tomador_papel="3",
		tomador_outros=None,
		indicador_ie_tomador="1",
		cfop="5353",
		natureza_operacao="Prestação de serviço de transporte",
		serie="1",
		emissao=EMISSAO,
		ambiente="2",
		modal="01",
		tipo_servico="0",
		municipio_inicio=("3550308", "São Paulo", "SP"),
		municipio_fim=("3509502", "Campinas", "SP"),
		valor_prestacao=Decimal("1500.0"),
		icms=IcmsCte("00", Decimal("12")),
		ibs_cbs=_ibs_cbs(),
		carga=CargaCte("Grãos", (QuantidadeCarga("01", "PESO BRUTO", Decimal("1000")),), Decimal("5000.0")),
		rntrc="12345678",
	)

	return replace(dados, **ajustes)


def _mdfe(**ajustes) -> DadosMdfe:
	nota = montar_chave("35", "2610", CNPJ, "55", "1", "10", "1", "12345678")
	dados = DadosMdfe(
		emitente=Emitente(CNPJ, "Transportadora Ltda", ENDERECO, "123456789"),
		serie="1",
		emissao=EMISSAO,
		uf_inicio="SP",
		uf_fim="SP",
		municipios_carrega=[MunicipioCarrega("3550308", "São Paulo")],
		municipios_descarga=[MunicipioDescarga("3509502", "Campinas", chaves_nfe=[nota])],
		valor_carga=Decimal("5000.00"),
		peso_carga=Decimal("1200.5000"),
		rntrc="12345678",
		veiculo_tracao=TRACAO,
	)

	return replace(dados, **ajustes)


SUJA = ParteCte("11444777000161", NOME_LONGO, ENDERECO, IE_COM_PONTOS)

CASOS = {
	"CT-e simples": _cte(),
	"CT-e, emitente com IE pontuada": _cte(
		emitente=EmitenteCte(CNPJ, "Transportadora", IE_COM_PONTOS, "3", ENDERECO)
	),
	"CT-e, partes com nome longo e IE pontuada": _cte(remetente=SUJA, destinatario=SUJA, ambiente="1"),
	"CT-e, tomador outros": _cte(
		tomador_papel="4", tomador_outros=TomadorOutros(NOME_LONGO, CNPJ, IE_COM_PONTOS, endereco=ENDERECO)
	),
	"CT-e, base reduzida": _cte(icms=IcmsCte("20", Decimal("12"), Decimal("33.33"))),
	"CT-e, isento": _cte(icms=IcmsCte("40")),
	"CT-e, Simples Nacional sem o grupo": _cte(
		icms=IcmsCte("SN"), emitente=EmitenteCte(CNPJ, "Transportadora Ltda", "123456789", "1", ENDERECO)
	),
	"CT-e com cobrança": _cte(**_na_cobranca("3", "", "157.50")),
	"CT-e com cobrança, Simples": _cte(**_na_cobranca("1", "", "0")),
	"CT-e com cobrança, Simples no regime regular": _cte(**_na_cobranca("1", "1", "157.50")),
	"CT-e com cobrança, excesso de sublimite": _cte(**_na_cobranca("2", "", "1.50")),
	"CT-e com cobrança, opção pendente": _cte(**_na_cobranca("3", "2", "157.50")),
	"MDF-e simples": _mdfe(),
	"MDF-e, IE pontuada e nome longo": _mdfe(emitente=Emitente(CNPJ, NOME_LONGO, ENDERECO, IE_COM_PONTOS)),
	"MDF-e, valor e peso com as casas do banco": _mdfe(
		valor_carga=Decimal("5000.123456789"), peso_carga=Decimal("1200.5")
	),
	"MDF-e, placa com hífen": _mdfe(veiculo_tracao=replace(TRACAO, placa="ABC-1D23")),
	"MDF-e com reboque": _mdfe(
		veiculos_reboque=[Veiculo("XYZ9876", "2000", tipo_carroceria="02", capacidade_kg="20000")]
	),
}


def _erros(xml: str, esquema: etree.XMLSchema, do_modal: etree.XMLSchema) -> list[str]:
	raiz = etree.fromstring(xml.encode("utf-8"))
	(modal,) = raiz.iterfind(".//{*}infModal/*")
	esquema.validate(raiz)
	do_modal.validate(etree.fromstring(etree.tostring(modal)))

	return [erro.message for erro in (*esquema.error_log, *do_modal.error_log)]


def _erros_do_assinado(caso, assinador: AssinadorLocal) -> list[str]:
	base, geral = (CTE, "cte_v4.00.xsd") if caso.e_cte else (MDFE, "mdfe_v3.00.xsd")

	return _erros(caso.assinar(assinador), _esquema(geral, base), _esquema(caso.esquema, base))


def _erros_sem_assinatura(dados: DadosCte | DadosMdfe, esquema, do_modal) -> list[str]:
	montar = montar_cte_de_dados if isinstance(dados, DadosCte) else montar_mdfe_de_dados
	arvore, _chave = montar(dados, "42")

	return [erro for erro in _erros(para_xml(arvore), esquema, do_modal) if "Signature" not in erro]


def main() -> int:
	esquemas = {
		DadosCte: (_esquema("cte_v4.00.xsd", CTE), _esquema("cteModalRodoviario_v4.00.xsd", CTE)),
		DadosMdfe: (_esquema("mdfe_v3.00.xsd", MDFE), _esquema("mdfeModalRodoviario_v3.00.xsd", MDFE)),
	}
	assinador = AssinadorLocal(_gerar_pfx(), "teste123")
	conferencias = {
		**{
			nome: partial(_erros_sem_assinatura, dados, *esquemas[type(dados)])
			for nome, dados in CASOS.items()
		},
		**{
			f"{nome}, assinado": partial(_erros_do_assinado, caso, assinador)
			for nome, caso in CASOS_ASSINADOS.items()
		},
	}
	invalidos = 0

	for caso, conferir in conferencias.items():
		try:
			erros = conferir()
		except ValueError as recusa:
			erros = [f"recusado na montagem: {recusa}"]

		invalidos += bool(erros)
		print(f"{'INVÁLIDO' if erros else 'ok      '} {caso}")

		for erro in erros:
			print(f"         {erro[:220]}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
