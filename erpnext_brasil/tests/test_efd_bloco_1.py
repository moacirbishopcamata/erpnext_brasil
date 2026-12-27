# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `contabil/efd_bloco_1.py` e da costura dele com os campos da empresa e a prontidão."""

import json
import unittest
from pathlib import Path

from erpnext_brasil.contabil.efd_bloco_1 import (
	NAO,
	PERGUNTAS,
	SIM,
	montar_bloco_1,
	perguntas_da_uf,
	registros_a_completar,
)
from erpnext_brasil.contabil.efd_icms_ipi import EfdInvalido
from erpnext_brasil.contabil.prontidao_fiscal import verificar_empresa
from erpnext_brasil.contabil.sped_texto import montar_linha
from erpnext_brasil.setup.campos import todos_os_campos

TABELA = Path(__file__).resolve().parent.parent / (
	"registros_fiscais/doctype/resposta_do_bloco_1/resposta_do_bloco_1.json"
)
TUDO_NAO = {p.coluna: NAO for p in PERGUNTAS}


class TestBloco1(unittest.TestCase):
	def test_o_bloco_tem_as_tres_linhas_do_leiaute(self):
		linhas = [montar_linha(linha) for linha in montar_bloco_1(TUDO_NAO, "RO")]

		self.assertEqual(linhas, ["|1001|0|", "|1010|N|N|N|N|N|N|N|N|N|N|N|N|N|", "|1990|3|"])

	def test_cada_resposta_vai_no_campo_dela(self):
		"""Posições da NT 2026.001, escritas aqui à mão para não repetir a tabela do módulo."""
		posicoes = {
			"exportacao": 2,
			"creditos_icms": 3,
			"combustiveis": 4,
			"usina": 5,
			"valor_agregado": 6,
			"energia": 7,
			"pagamento_eletronico": 8,
			"documento_em_papel": 9,
			"transporte_aereo": 10,
			"giaf1": 11,
			"giaf3": 12,
			"giaf4": 13,
			"ressarcimento": 14,
		}
		self.assertEqual(set(posicoes), set(TUDO_NAO))

		for campo, posicao in posicoes.items():
			with self.subTest(campo=campo):
				_, registro, _ = montar_bloco_1({**TUDO_NAO, campo: SIM}, "PE")
				self.assertEqual([i for i, v in enumerate(registro.values(), 1) if v == "S"], [posicao])

	def test_pergunta_sem_resposta_recusa_e_diz_todas(self):
		with self.assertRaises(EfdInvalido) as contexto:
			montar_bloco_1({**TUDO_NAO, "usina": "", "energia": None}, "RO")

		self.assertIn("Usina de açúcar ou álcool, Energia para outro estado", str(contexto.exception))

	def test_a_giaf_so_e_perguntada_em_pernambuco(self):
		sem_giaf = {c: v for c, v in TUDO_NAO.items() if "giaf" not in c}

		self.assertEqual(montar_bloco_1(sem_giaf, "RO")[1]["IND_GIAF1"], "N")

		with self.assertRaisesRegex(EfdInvalido, "GIAF 1, GIAF 3, GIAF 4"):
			montar_bloco_1(sem_giaf, "PE")

		with self.assertRaisesRegex(EfdInvalido, "só o contribuinte de PE"):
			montar_bloco_1({**TUDO_NAO, "giaf3": SIM}, "RO")

	def test_o_sim_aponta_o_registro_que_falta(self):
		bloco = montar_bloco_1({**TUDO_NAO, "exportacao": SIM, "pagamento_eletronico": SIM}, "RO")

		self.assertEqual(registros_a_completar(bloco), ["1100", "1601"])
		self.assertEqual(registros_a_completar(montar_bloco_1(TUDO_NAO, "RO")), [])


class TestCostura(unittest.TestCase):
	def test_a_tabela_da_empresa_tem_as_perguntas_as_respostas_aceitas_e_nenhum_padrao(self):
		tabela = json.loads(TABELA.read_text(encoding="utf-8"))
		campos = {campo["fieldname"]: campo for campo in tabela["fields"]}
		(na_empresa,) = (c for c in todos_os_campos()["Company"] if c["fieldname"] == "br_efd_bloco_1")

		self.assertEqual((na_empresa["fieldtype"], na_empresa["options"]), ("Table", tabela["name"]))
		self.assertEqual(tabela["field_order"], [campo["fieldname"] for campo in tabela["fields"]])

		for pergunta in PERGUNTAS:
			with self.subTest(pergunta=pergunta.campo):
				campo = campos[pergunta.coluna]
				self.assertEqual(campo["options"].split("\n"), ["", SIM, NAO])
				self.assertNotIn("default", campo, "resposta que ninguém deu não pode ir ao Fisco")
				self.assertEqual(campo.get("reqd", 0), int(not pergunta.so_na_uf))

	def test_a_prontidao_cobra_o_que_o_arquivo_cobra(self):
		def pendentes(uf):
			campos = {p.campo for p in verificar_empresa({"state": uf})}

			return campos & {p.rotulo for p in PERGUNTAS}

		self.assertEqual(pendentes("RO"), {p.rotulo for p in perguntas_da_uf("RO")})
		self.assertEqual(len(pendentes("PE")), 13)


if __name__ == "__main__":
	unittest.main()
