# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os campos do transporte aquaviário: o que a integração lê tem de existir, e só aparecer nesse modal."""

import ast
import re
import unittest
from pathlib import Path

from erpnext_brasil.fiscal.cte_aquaviario import DIRECOES, TIPOS_NAVEGACAO
from erpnext_brasil.fiscal.mdfe import MODAL_AQUAVIARIO, MODAL_RODOVIARIO
from erpnext_brasil.setup.campos import todos_os_campos
from erpnext_brasil.setup.campos_aquaviario import (
	DIRECAO_POR_ROTULO,
	MODAL_MDFE_POR_ROTULO,
	NAVEGACAO_POR_ROTULO,
	get_custom_fields,
)

FONTE = Path(__file__).resolve().parents[1] / "integracao" / "modal_aquaviario.py"
CAMPOS = {
	doctype: {campo["fieldname"]: campo for campo in todos_os_campos()[doctype]}
	for doctype in ("Sales Invoice", "Shipment")
}
SECAO = "br_secao_aquaviario"
RODOVIARIOS = ("br_placa_mdfe", "br_tara_mdfe", "br_condutor_cpf_mdfe", "br_capacidade_reboque_mdfe")


def _lidos(funcao: str) -> set[str]:
	"""Os `br_*` que a função e as auxiliares sem documento próprio leem."""
	arvore = ast.parse(FONTE.read_text(encoding="utf-8"))
	outra = {"aquaviario_do_cte", "aquaviario_do_mdfe"} - {funcao}
	corpos = [no for no in arvore.body if isinstance(no, ast.FunctionDef) and no.name not in outra]

	return {
		no.value
		for corpo in corpos
		for no in ast.walk(corpo)
		if isinstance(no, ast.Constant) and re.fullmatch(r"br_[a-z_]+", str(no.value))
	}


class TestCamposDoAquaviario(unittest.TestCase):
	def test_todo_campo_lido_esta_declarado(self):
		for doctype, funcao, minimo in (
			("Sales Invoice", "aquaviario_do_cte", 9),
			("Shipment", "aquaviario_do_mdfe", 10),
		):
			with self.subTest(doctype):
				lidos = _lidos(funcao)
				self.assertGreaterEqual(len(lidos), minimo)
				self.assertEqual(sorted(lidos - set(CAMPOS[doctype])), [])

	def test_a_secao_so_aparece_no_modal_aquaviario(self):
		self.assertEqual(CAMPOS["Sales Invoice"][SECAO]["depends_on"], "eval:doc.br_modal_cte=='Aquaviário'")
		self.assertEqual(CAMPOS["Shipment"][SECAO]["depends_on"], "eval:doc.br_modal_mdfe=='Aquaviário'")

	def test_o_que_o_leiaute_exige_e_obrigatorio_so_no_modal(self):
		exigidos = {
			"Sales Invoice": {"br_irin", "br_embarcacao", "br_direcao_navegacao"},
			"Shipment": {
				"br_irin",
				"br_embarcacao",
				"br_numero_viagem",
				"br_tipo_embarcacao",
				"br_codigo_embarcacao",
				"br_porto_embarque",
				"br_porto_destino",
			},
		}

		for doctype, esperados in exigidos.items():
			marcados = {
				nome
				for nome, campo in CAMPOS[doctype].items()
				if "Aquaviário" in campo.get("mandatory_depends_on", "")
			}

			with self.subTest(doctype):
				self.assertEqual(marcados, esperados)
				self.assertFalse([nome for nome in esperados if CAMPOS[doctype][nome].get("reqd")])

	def test_os_dados_do_caminhao_somem_no_aquaviario_e_ficam_no_embarque_antigo(self):
		"""O embarque salvo antes do campo tem o modal vazio, e é rodoviário."""
		for nome in RODOVIARIOS:
			with self.subTest(nome):
				self.assertEqual(
					CAMPOS["Shipment"][nome]["depends_on"], "eval:doc.br_modal_mdfe!='Aquaviário'"
				)

	def test_o_valor_que_a_emissao_recusa_fica_visivel(self):
		"""Com 'Sem AFRMM' marcado, valor preenchido é recusado: escondido, ninguém acharia o que corrigir."""
		for nome in ("br_base_afrmm", "br_valor_afrmm"):
			with self.subTest(nome):
				self.assertNotIn("depends_on", CAMPOS["Sales Invoice"][nome])

	def test_os_rotulos_traduzem_para_os_codigos_do_leiaute(self):
		self.assertEqual(set(DIRECAO_POR_ROTULO.values()), set(DIRECOES))
		self.assertEqual(set(NAVEGACAO_POR_ROTULO.values()), set(TIPOS_NAVEGACAO))
		self.assertEqual(
			MODAL_MDFE_POR_ROTULO, {"Rodoviário": MODAL_RODOVIARIO, "Aquaviário": MODAL_AQUAVIARIO}
		)

	def test_nenhum_campo_repetido_nem_solto(self):
		for doctype, campos in get_custom_fields().items():
			nomes = [campo["fieldname"] for campo in todos_os_campos()[doctype]]
			for campo in campos:
				with self.subTest(f"{doctype}.{campo['fieldname']}"):
					self.assertEqual(nomes.count(campo["fieldname"]), 1)
					self.assertIn(campo["insert_after"], nomes)


if __name__ == "__main__":
	unittest.main()
