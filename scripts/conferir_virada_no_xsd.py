# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Valida contra o XSD a nota dos dois lados da virada de 2027, e confere quem leva PIS e COFINS.

    python -X utf8 scripts/conferir_virada_no_xsd.py

O XSD aceita a nota com e sem os grupos (`minOccurs="0"`), então validar não basta: cada caso diz também se eles
deviam estar lá. Precisa de rede, como `conferir_compra_publica_no_xsd.py`, de quem reusa o esquema. Mesmos códigos
de saída.
"""

import sys
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from erpnext_brasil.fiscal.documento.imposto_item import montar_imposto_item
from erpnext_brasil.fiscal.documento.nfe import (
	MODELO_NFCE,
	MODELO_NFE,
	Destinatario,
	Emitente,
	Identificacao,
	montar_infnfe,
	montar_nfe,
)
from erpnext_brasil.fiscal.documento.pagamento import montar_pag
from erpnext_brasil.fiscal.documento.produto import montar_prod, montar_totais
from erpnext_brasil.fiscal.documento.serializacao import para_xml
from erpnext_brasil.fiscal.documento.transporte import montar_transp
from erpnext_brasil.fiscal.impostos.apuracao import ItemFiscal, apurar
from erpnext_brasil.fiscal.impostos.ibs_cbs_do_simples import atividade_na_nota, composicao_do_regime
from erpnext_brasil.fiscal.impostos.transicao_reforma import ano_de_regime
from erpnext_brasil.integracao.mapeamento import operacao_de_documento
from scripts.conferir_compra_publica_no_xsd import CNPJ, ENDERECO, _esquema

NFE = "{http://www.portalfiscal.inf.br/nfe}"
BRASILIA = timezone(timedelta(hours=-3))
LEVA_PIS_E_COFINS = {
	date(2026, 12, 31): True,
	date(2027, 1, 1): True,
	date(2027, 2, 28): True,
	date(2027, 3, 1): False,
}


def _nota(emissao: date, crt: str, modelo: str) -> dict:
	"""O regime sai da data pelo mesmo caminho da emissão (`operacao_de_documento`), e não de um ano escrito aqui."""
	item = ItemFiscal(
		Decimal("1000.00"),
		aliquota_icms=Decimal("0.18") if crt == "3" else Decimal(0),
		aliquota_ibs_sn=Decimal("0.000068"),
		aliquota_cbs_sn=Decimal("0.006132"),
		atividade_sn="01",
		cst_ibs_cbs="000",
		classificacao_tributaria="000001",
	)
	apuracao = apurar(item, operacao_de_documento({"posting_date": emissao, "crt_empresa": crt}))
	composicao = composicao_do_regime(crt, "", ano_de_regime(emissao))
	atividade = atividade_na_nota(composicao, "01", "item 1")
	prod = montar_prod("1", "Item", "84713012", "5102", "UN", 1, 1000, 1000, atividade_sn=atividade)
	situacao = {"cst_icms": "00"} if crt == "3" else {"csosn": "102"}

	return montar_nfe(
		montar_infnfe(
			identificacao=Identificacao(
				uf="35",
				municipio_fato_gerador="3550308",
				natureza_operacao="Venda de mercadoria",
				serie="1",
				numero="42",
				codigo_numerico="12345678",
				emissao=datetime.combine(emissao, time(14, 30), BRASILIA),
				consumidor_final="1",
				modelo=modelo,
			),
			emitente=Emitente(CNPJ, "Empresa Exemplo Ltda", "110042490114", crt, endereco=ENDERECO),
			destinatario=Destinatario("Cliente Exemplo", "9", "11444777000161", endereco=ENDERECO),
			itens=[{"prod": prod, **montar_imposto_item(apuracao, **situacao)}],
			totais=montar_totais([apuracao], [prod]),
			transp=montar_transp("9")["transp"],
			pag=montar_pag([{"forma": "01", "valor": Decimal("1000.00")}])["pag"],
		)
	)


def _erros_dos_grupos(nota: etree._Element, devem_estar: bool) -> list[str]:
	"""O grupo no item e, quando ele não vai, o total zerado: `vPIS` e `vCOFINS` são obrigatórios em `ICMSTot`."""
	erros = []

	for tributo in ("PIS", "COFINS"):
		if (nota.find(f".//{NFE}imposto/{NFE}{tributo}") is not None) != devem_estar:
			erros.append(f"{tributo} {'ausente' if devem_estar else 'presente'} no item")

		total = nota.findtext(f".//{NFE}ICMSTot/{NFE}v{tributo}")
		if not devem_estar and total != "0.00":
			erros.append(f"v{tributo} do total é {total}, e não 0.00")

	return erros


def main() -> int:
	esquema = _esquema()
	invalidos = 0

	for emissao, devem_estar in LEVA_PIS_E_COFINS.items():
		for crt in ("1", "3"):
			for modelo in (MODELO_NFE, MODELO_NFCE):
				nota = etree.fromstring(para_xml(_nota(emissao, crt, modelo)).encode("utf-8"))
				esquema.validate(nota)
				erros = [erro.message for erro in esquema.error_log if "Signature" not in erro.message]
				erros += _erros_dos_grupos(nota, devem_estar)
				grupos = "com" if devem_estar else "sem"
				print(
					f"{'INVÁLIDO' if erros else 'ok      '} {emissao:%d/%m/%Y}, CRT {crt}, modelo {modelo}, {grupos} PIS/COFINS"
				)
				invalidos += bool(erros)

				for erro in erros:
					print(f"         {erro}")

	return 1 if invalidos else 0


if __name__ == "__main__":
	try:
		sys.exit(main())
	except OSError as erro:
		print(f"Não foi possível baixar o XSD, nada foi conferido: {erro}", file=sys.stderr)
		sys.exit(2)
