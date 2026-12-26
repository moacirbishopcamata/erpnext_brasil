# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Os campos de cada modal: o que a integração lê tem de existir, e só aparecer no modal dele."""

import ast
import json
import re
import unittest
from pathlib import Path

from erpnext_brasil.fiscal import cte_aereo, cte_aquaviario, cte_ferroviario
from erpnext_brasil.fiscal.cte_montagem import GRUPOS_DE_MODAL as NO_CTE
from erpnext_brasil.fiscal.mdfe_montagem import GRUPOS_DE_MODAL as NO_MDFE
from erpnext_brasil.fiscal.mdfe_montagem import MODAIS_IMPLEMENTADOS
from erpnext_brasil.setup import campos_aereo, campos_aquaviario, campos_ferroviario
from erpnext_brasil.setup.campos import todos_os_campos
from erpnext_brasil.setup.campos_documento import MODAL_CTE_POR_ROTULO
from erpnext_brasil.setup.campos_modal import MODAL_MDFE_POR_ROTULO

RAIZ = Path(__file__).resolve().parents[1]
CAMPOS = {
	doctype: {campo["fieldname"]: campo for campo in todos_os_campos()[doctype]}
	for doctype in ("Sales Invoice", "Shipment")
}
MODAIS = {"aquaviario": campos_aquaviario, "aereo": campos_aereo, "ferroviario": campos_ferroviario}
SELETOR = {"Sales Invoice": "br_modal_cte", "Shipment": "br_modal_mdfe"}
RODOVIARIOS = ("br_placa_mdfe", "br_tara_mdfe", "br_condutor_cpf_mdfe", "br_capacidade_reboque_mdfe")
LIDOS_DO_FORNECEDOR = {"br_inscricao_estadual"}
"""Da ferrovia envolvida, que é um `Supplier`, e não da fatura."""
EXIGIDOS = {
	("aquaviario", "Sales Invoice"): {"br_irin", "br_embarcacao", "br_direcao_navegacao"},
	("aquaviario", "Shipment"): {
		"br_irin",
		"br_embarcacao",
		"br_numero_viagem",
		"br_tipo_embarcacao",
		"br_codigo_embarcacao",
		"br_porto_embarque",
		"br_porto_destino",
	},
	("aereo", "Sales Invoice"): {"br_previsao_entrega", "br_classe_tarifa"},
	("aereo", "Shipment"): {
		"br_nacionalidade_aeronave",
		"br_matricula_aeronave",
		"br_numero_voo",
		"br_data_voo",
		"br_aerodromo_embarque",
		"br_aerodromo_destino",
	},
	("ferroviario", "Sales Invoice"): {
		"br_tipo_trafego",
		"br_fluxo_ferroviario",
		"br_responsavel_faturamento",
		"br_ferrovia_emitente",
	},
	("ferroviario", "Shipment"): {
		"br_prefixo_trem",
		"br_estacao_origem",
		"br_estacao_destino",
		"br_vagoes",
	},
}


def _rotulo(modal: str) -> str:
	(grupo,) = [grupo for grupo in NO_MDFE.values() if grupo.atributo == modal]

	return grupo.nome.capitalize()


def _lidos(modal: str, documento: str) -> set[str]:
	"""Os `br_*` do documento que a leitura e as funções que ela chama leem."""
	arvore = ast.parse((RAIZ / "integracao" / f"modal_{modal}.py").read_text(encoding="utf-8"))
	funcoes = {no.name: no for no in arvore.body if isinstance(no, ast.FunctionDef)}
	lidos, vistas, pendentes = set(), set(), [f"{modal}_do_{documento}"]

	while pendentes:
		nome = pendentes.pop()
		vistas.add(nome)

		for no in ast.walk(funcoes[nome]):
			if isinstance(no, ast.Constant) and re.fullmatch(r"br_[a-z_]+", str(no.value)):
				lidos.add(no.value)
			elif isinstance(no, ast.Name) and no.id in funcoes and no.id not in vistas:
				pendentes.append(no.id)

	return lidos - LIDOS_DO_FORNECEDOR


def _opcoes(doctype: str, campo: str) -> list[str]:
	pasta = doctype.lower().replace(" ", "_")
	texto = (RAIZ / "registros_fiscais" / "doctype" / pasta / f"{pasta}.json").read_text(encoding="utf-8")
	(achado,) = [c for c in json.loads(texto)["fields"] if c["fieldname"] == campo]

	return achado["options"].split("\n")


class TestCamposDosModais(unittest.TestCase):
	def test_todo_modal_com_montagem_tem_campos_e_leitura_conferidos_aqui(self):
		self.assertEqual({grupo.atributo for grupo in NO_CTE.values()}, set(MODAIS))
		self.assertEqual({grupo.atributo for grupo in NO_MDFE.values()}, set(MODAIS))
		self.assertEqual(
			{codigo: rotulo.lower() for rotulo, codigo in MODAL_MDFE_POR_ROTULO.items()}, MODAIS_IMPLEMENTADOS
		)
		self.assertEqual({_rotulo(modal) for modal in MODAIS} - set(MODAL_CTE_POR_ROTULO), set())

	def test_o_que_se_le_e_o_que_se_declara(self):
		"""Campo lido sem declaração chega sempre vazio, e campo declarado sem leitura engana quem preenche."""
		for modal, modulo in MODAIS.items():
			for documento, doctype in (("cte", "Sales Invoice"), ("mdfe", "Shipment")):
				declarados = {
					campo["fieldname"]
					for campo in modulo.get_custom_fields()[doctype]
					if campo["fieldtype"] not in ("Section Break", "Column Break")
				}
				with self.subTest(modal=modal, doctype=doctype):
					self.assertEqual(_lidos(modal, documento), declarados)

	def test_a_secao_so_aparece_no_modal_dela(self):
		for modal in MODAIS:
			for doctype, seletor in SELETOR.items():
				with self.subTest(modal=modal, doctype=doctype):
					self.assertEqual(
						CAMPOS[doctype][f"br_secao_{modal}"]["depends_on"],
						f"eval:doc.{seletor}=='{_rotulo(modal)}'",
					)

	def test_o_que_o_leiaute_exige_e_obrigatorio_so_no_modal(self):
		for (modal, doctype), esperados in EXIGIDOS.items():
			marcados = {
				nome
				for nome, campo in CAMPOS[doctype].items()
				if f"'{_rotulo(modal)}'" in campo.get("mandatory_depends_on", "")
			}

			with self.subTest(modal=modal, doctype=doctype):
				self.assertEqual(marcados, esperados)
				self.assertFalse([nome for nome in esperados if CAMPOS[doctype][nome].get("reqd")])

	def test_os_dados_do_caminhao_so_aparecem_no_rodoviario_e_no_embarque_antigo(self):
		"""O embarque salvo antes do campo tem o modal vazio, e é rodoviário."""
		for nome in RODOVIARIOS:
			with self.subTest(nome):
				self.assertEqual(
					CAMPOS["Shipment"][nome]["depends_on"],
					"eval:!doc.br_modal_mdfe||doc.br_modal_mdfe=='Rodoviário'",
				)

	def test_o_valor_que_a_emissao_recusa_fica_visivel(self):
		"""Com 'Sem AFRMM' marcado, valor preenchido é recusado: escondido, ninguém acharia o que corrigir."""
		for nome in ("br_base_afrmm", "br_valor_afrmm"):
			with self.subTest(nome):
				self.assertNotIn("depends_on", CAMPOS["Sales Invoice"][nome])

	def test_os_rotulos_traduzem_para_os_codigos_do_leiaute(self):
		for por_rotulo, codigos in (
			(campos_aquaviario.DIRECAO_POR_ROTULO, cte_aquaviario.DIRECOES),
			(campos_aquaviario.NAVEGACAO_POR_ROTULO, cte_aquaviario.TIPOS_NAVEGACAO),
			(campos_aereo.CLASSE_POR_ROTULO, cte_aereo.CLASSES_DE_TARIFA),
			(campos_aereo.MANUSEIO_POR_ROTULO, cte_aereo.MANUSEIOS),
			(campos_aereo.UNIDADE_PERIGOSA_POR_ROTULO, cte_aereo.UNIDADES_DO_ARTIGO_PERIGOSO),
			(campos_ferroviario.TRAFEGO_POR_ROTULO, cte_ferroviario.TIPOS_DE_TRAFEGO),
			(campos_ferroviario.FERROVIA_POR_ROTULO, cte_ferroviario.FERROVIAS),
		):
			self.assertEqual(sorted(por_rotulo.values()), sorted(codigos))

	def test_as_opcoes_das_tabelas_sao_as_que_a_leitura_traduz(self):
		"""O JSON do DocType repete os rótulos, porque o Frappe não os lê do Python."""
		for doctype, campo, por_rotulo in (
			("Manuseio de Carga Aerea", "manuseio", campos_aereo.MANUSEIO_POR_ROTULO),
			("Artigo Perigoso", "unidade", campos_aereo.UNIDADE_PERIGOSA_POR_ROTULO),
		):
			with self.subTest(doctype):
				self.assertEqual(_opcoes(doctype, campo), ["", *por_rotulo])

	def test_nenhum_campo_repetido_nem_solto(self):
		for modulo in MODAIS.values():
			for doctype, campos in modulo.get_custom_fields().items():
				nomes = [campo["fieldname"] for campo in todos_os_campos()[doctype]]
				for campo in campos:
					with self.subTest(f"{doctype}.{campo['fieldname']}"):
						self.assertEqual(nomes.count(campo["fieldname"]), 1)
						self.assertIn(campo["insert_after"], nomes)


if __name__ == "__main__":
	unittest.main()
