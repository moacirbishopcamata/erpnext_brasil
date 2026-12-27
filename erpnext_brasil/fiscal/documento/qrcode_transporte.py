# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""QR Code do CT-e e do MDF-e: os grupos `infCTeSupl` e `infMDFeSupl`.

O esquema os declara opcionais, e a SEFAZ não: sem o grupo, o CT-e é rejeitado com 850 e o MDF-e com 480, desde 07/10/2019.
A URL diferente da prevista para o autorizador dá 851, e a chave diferente da do documento, 852 (CT-e) ou 481 (MDF-e).

O parâmetro `sign` só existe na contingência com impresso (FS-DA e EPEC no CT-e, `tpEmis` 2 no MDF-e). O app não emite nela, e
esses tipos são recusados aqui em vez de sair sem a assinatura.

Fontes, consultadas em 2026-12-27: formato do texto, no `pattern` dos pacotes `PL_CTe_400_RTC` e `PL_MDFe_300b` (confiança alta);
montagem e URL do MDF-e, em `QRCode.php` de `nfephp-org/sped-cte` e `sped-mdfe`; códigos de rejeição, na base de conhecimento da
Oobj, que cita o MOC. O MOC não foi lido diretamente.
"""

from erpnext_brasil.fiscal.documento.autorizadores_cte import endpoint
from erpnext_brasil.fiscal.documento.serializacao import Cdata

__all__ = ["QrCodeTransporteInvalido", "anexar_qrcode_cte", "anexar_qrcode_mdfe"]

URL_MDFE = "https://dfe-portal.svrs.rs.gov.br/mdfe/qrCode"
"""Uma só para o país e para os dois ambientes: o MDF-e tem autorizador único."""

_CTE_SEM_SIGN = ("1", "7", "8")
"""Normal e as duas SEFAZ virtuais de contingência."""
_MDFE_SEM_SIGN = ("1",)


class QrCodeTransporteInvalido(ValueError):
	"""Documento cujo QR Code este app não sabe montar."""


def anexar_qrcode_cte(cte: dict) -> dict:
	"""O CT-e com `infCTeSupl` antes de `Signature`. Fica fora do que a assinatura cobre, que é só `infCte`."""
	inf = cte["CTe"]["infCte"]
	ambiente = "producao" if inf["ide"]["tpAmb"] == "1" else "homologacao"
	uf = inf["emit"]["enderEmit"]["UF"]
	url = endpoint(uf, "QRCode", ambiente)

	if not url:
		raise QrCodeTransporteInvalido(f"Sem endereço de consulta por QR Code do CT-e para a UF {uf!r}")

	return _anexar(cte, "CTe", "infCte", url, _CTE_SEM_SIGN)


def anexar_qrcode_mdfe(mdfe: dict) -> dict:
	"""O MDF-e com `infMDFeSupl` antes de `Signature`."""
	return _anexar(mdfe, "MDFe", "infMDFe", URL_MDFE, _MDFE_SEM_SIGN)


def _anexar(arvore: dict, sigla: str, grupo: str, url: str, sem_sign: tuple[str, ...]) -> dict:
	raiz = arvore[sigla]
	ide = raiz[grupo]["ide"]

	if str(ide["tpEmis"]) not in sem_sign:
		raise QrCodeTransporteInvalido(
			f"O QR Code de {sigla} com tpEmis {ide['tpEmis']} exige assinatura própria, que o app não monta"
		)

	chave = raiz[grupo]["@Id"].removeprefix(sigla)
	texto = f"{url}?ch{sigla}={chave}&tpAmb={ide['tpAmb']}"
	antes = {nome: valor for nome, valor in raiz.items() if nome != "Signature"}
	assinatura = {"Signature": raiz["Signature"]} if "Signature" in raiz else {}

	return {sigla: {**antes, f"inf{sigla}Supl": {f"qrCod{sigla}": Cdata(texto)}, **assinatura}}
