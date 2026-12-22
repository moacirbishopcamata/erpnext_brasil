# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Quem é ente público, a partir do código de natureza jurídica do CNPJ.

Fontes:

- códigos: tabela de Natureza Jurídica 2026 da CONCLA/IBGE;
- `tpEnteGov`: `DFeTiposBasicos_v1.00.xsd` do pacote PL_010 da NF-e;
- quem retém: IN RFB 2.356/2026, arts. 13 e 15.

Limites conhecidos do código: ele não separa Estado de Distrito Federal (a UF decide) nem diz a
esfera de empresa estatal (o cadastro informa). O 135-0, criado em 2026, é tratado como o Comitê
Gestor do IBS por coincidir com a definição da LC 227/2026; é inferência, não leitura direta.
"""

from dataclasses import dataclass

__all__ = [
	"ESFERAS",
	"ESTADO",
	"MUNICIPIO",
	"UNIAO",
	"EntePublico",
	"classificar",
]

UNIAO = "União"
ESTADO = "Estado ou DF"
MUNICIPIO = "Município"
ESFERAS = (UNIAO, ESTADO, MUNICIPIO)

DIRETA = "administração direta"
AUTARQUIA = "autarquia"
FUNDACAO = "fundação pública"
FUNDACAO_PRIVADA = "fundação pública de direito privado"
FUNDO = "fundo público"
CONSORCIO = "consórcio público"
CONSORCIO_PRIVADO = "consórcio público de direito privado"
COMITE_GESTOR = "entidade pública sob regime especial"
ESTATAL = "empresa estatal"

_DE_DIREITO_PRIVADO = (FUNDACAO_PRIVADA, CONSORCIO_PRIVADO, ESTATAL)

_POR_ESFERA = {
	DIRETA: (
		("1015", "1040", "1074", "1163", "1341"),
		("1023", "1058", "1082", "1171", "1236"),
		("1031", "1066", "1180", "1244"),
	),
	AUTARQUIA: (("1104",), ("1112",), ("1120",)),
	FUNDACAO: (("1139",), ("1147",), ("1155",)),
	FUNDACAO_PRIVADA: (("1252",), ("1260",), ("1279",)),
	FUNDO: (("1287", "1317"), ("1295", "1325"), ("1309", "1333")),
}

_NATUREZAS: dict[str, tuple[str, str]] = {
	codigo: (tipo, esfera)
	for tipo, por_esfera in _POR_ESFERA.items()
	for esfera, codigos in zip(ESFERAS, por_esfera, strict=True)
	for codigo in codigos
} | {
	"1210": (CONSORCIO, ""),
	"1228": (CONSORCIO_PRIVADO, ""),
	"1350": (COMITE_GESTOR, ""),
	"2011": (ESTATAL, ""),
	"2038": (ESTATAL, ""),
}


@dataclass(frozen=True)
class EntePublico:
	codigo: str
	tipo: str
	esfera: str = ""
	"""Vazia quando o código não a revela: consórcio, Comitê Gestor e estatal sem esfera informada."""

	@property
	def direito_publico(self) -> bool:
		"""As regras de IBS/CBS (LC 214/2025, arts. 472 e 473) alcançam só estes."""
		return self.tipo not in _DE_DIREITO_PRIVADO

	@property
	def retem_ir(self) -> bool:
		"""IN RFB 2.356/2026: na União até a estatal retém; em Estado e Município, não."""
		if self.tipo == ESTATAL:
			return self.esfera == UNIAO

		return bool(self.esfera) or self.tipo == CONSORCIO

	@property
	def retem_csll(self) -> bool:
		"""Fora da União a CSLL depende de convênio (art. 17), que este módulo não presume."""
		return self.retem_ir and self.esfera == UNIAO

	@property
	def descricao(self) -> str:
		"""O texto do destaque na tela."""
		return " · ".join(parte for parte in ("Ente público", self.esfera, self.tipo) if parte)

	def tipo_na_nfe(self, uf: str = "") -> str:
		"""`tpEnteGov`: 1 União, 2 Estado, 3 DF, 4 Município, 5 consórcio, 6 Comitê Gestor."""
		if not self.direito_publico:
			raise ValueError(f"{self.descricao}: não é de direito público e não entra em gCompraGov")

		if self.tipo == CONSORCIO:
			return "5"

		if self.tipo == COMITE_GESTOR:
			return "6"

		if self.esfera == ESTADO:
			if not uf:
				raise ValueError(
					"Informe a UF no endereço do ente público: ela separa Estado de Distrito Federal"
				)

			return "3" if uf.strip().upper() == "DF" else "2"

		return {UNIAO: "1", MUNICIPIO: "4"}[self.esfera]


def classificar(natureza_juridica, esfera_da_estatal: str = "") -> EntePublico | None:
	"""O ente público do código (`103-1` ou `1031`), ou `None` quando não é um."""
	codigo = "".join(c for c in str(natureza_juridica or "") if c.isdigit())
	achado = _NATUREZAS.get(codigo)

	if not achado:
		return None

	tipo, esfera = achado

	if tipo == ESTATAL and esfera_da_estatal:
		if esfera_da_estatal not in ESFERAS:
			raise ValueError(f"Esfera desconhecida: {esfera_da_estatal!r}")

		esfera = esfera_da_estatal

	return EntePublico(codigo=codigo, tipo=tipo, esfera=esfera)
