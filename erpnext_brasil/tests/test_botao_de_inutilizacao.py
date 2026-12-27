# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""O botão de inutilizar faixa contra o servidor que ele chama: mesmos limites, mesmos argumentos, mesmos modelos."""

import inspect
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from erpnext_brasil.fiscal.documento import inutilizacao
from erpnext_brasil.tests.ajudantes import sem_comentarios_js

APP = Path(__file__).resolve().parent.parent
JS = sem_comentarios_js((APP / "public" / "js" / "numeracao_fiscal.js").read_text(encoding="utf-8"))


class TestBotaoDeInutilizacao(unittest.TestCase):
	def test_os_limites_da_justificativa_sao_os_do_dominio(self):
		limites = {
			"MINIMA": inutilizacao.JUSTIFICATIVA_MINIMA,
			"MAXIMA": inutilizacao.JUSTIFICATIVA_MAXIMA,
		}

		for nome, valor in limites.items():
			self.assertIn(f"const JUSTIFICATIVA_{nome}_INUTILIZACAO = {valor};", JS)

	def test_os_modelos_sao_os_que_o_dominio_aceita(self):
		modelos = set(re.findall(r'"(\d\d)"', re.search(r"MODELOS_QUE_SE_INUTILIZAM = \[(.*?)\]", JS)[1]))

		self.assertEqual(modelos, {"55", "65"})
		self.assertIn("mod deve ser '55' ou '65'", inspect.getsource(inutilizacao.montar_inutilizacao))

	def test_so_aparece_para_quem_pode_alterar_a_serie(self):
		self.assertIn('frm.has_perm("write")', JS)

	def test_os_argumentos_sao_os_que_o_metodo_recebe(self):
		fonte = (APP / "integracao" / "inutilizacao_fiscal.py").read_text(encoding="utf-8")
		assinatura = re.search(r"def inutilizar_faixa\((.*?)\)", fonte)[1]
		argumentos = re.search(r"args: \{(.*?)\n\t\t\}", JS, re.DOTALL)[1]
		enviados = re.findall(r"^\t\t\t(\w+):", argumentos, re.MULTILINE)

		self.assertEqual(enviados, re.findall(r"(\w+):", assinatura))

	def test_confirma_antes_de_enviar(self):
		self.assertLess(JS.index("frappe.confirm("), JS.index("enviar_inutilizacao(frm, {"))


ULTIMO = 5
FAIXAS = ((1, 1), (1, 5), (5, 5), (0, 1), (-1, 2), (3, 2), (5, 6), (6, 6), (None, 2), (2, None), (None, None))
TAMANHOS = (0, 14, 15, 255, 256)

_PREPARO = """
globalThis.__ = (texto) => texto;
globalThis.frappe = { ui: { form: { on() {} } } };
"""
_CASOS = """
const [ultimo, casos] = JSON.parse(process.argv[1]);
const frm = { doc: { ultimo_numero: ultimo } };
console.log(JSON.stringify(casos.map(([de, ate, texto]) =>
	motivo_da_recusa(frm, { numero_inicial: de, numero_final: ate }, texto) === "")));
"""

_ENVIO = """
let fechado = false;
let pedido;
Object.assign(frappe, {
	call: (opcoes) => (pedido = opcoes),
	msgprint() {},
	utils: { escape_html: (texto) => texto, get_form_link: () => "" },
});
enviar_inutilizacao({ docname: "S" }, { numero_inicial: 1, numero_final: 1 }, { hide: () => (fechado = true) });
const ao_enviar = fechado;
pedido.callback(JSON.parse(process.argv[1]));
console.log(JSON.stringify([ao_enviar, fechado]));
"""


@unittest.skipUnless(shutil.which("node"), "requer node, para executar a função da tela")
class TestLimitesNaTela(unittest.TestCase):
	"""Executa a conferência da tela. O que ela aceita ou recusa tem de ser o que o servidor aceitaria ou recusaria."""

	def _aceitos(self, casos: list) -> list[bool]:
		saida = subprocess.run(
			["node", "-e", _PREPARO + JS + _CASOS, json.dumps([ULTIMO, casos])],
			capture_output=True,
			text=True,
			encoding="utf-8",
			check=True,
			timeout=30,
		)

		return json.loads(saida.stdout)

	@staticmethod
	def _servidor_aceita(de, ate) -> bool:
		try:
			inutilizacao.validar_faixa_a_inutilizar(int(de), int(ate), ULTIMO, set())
		except (inutilizacao.InutilizacaoInvalida, TypeError):
			return False

		return True

	def test_faixa_nos_limites_invertida_e_vazia(self):
		aceitos = self._aceitos([[de, ate, "x" * 20] for de, ate in FAIXAS])

		self.assertEqual(aceitos, [self._servidor_aceita(de, ate) for de, ate in FAIXAS])
		self.assertEqual(aceitos, [True] * 3 + [False] * 8)

	def test_justificativa_vazia_e_nos_limites(self):
		aceitos = self._aceitos([[1, 1, "x" * tamanho] for tamanho in TAMANHOS])

		self.assertEqual(aceitos, [False, False, True, True, False])

	def test_o_dialogo_so_fecha_quando_a_faixa_foi_inutilizada(self):
		"""Fechado antes da resposta, a recusa apagava a faixa e a justificativa que a mensagem manda repetir."""
		for resposta, fechou in (({}, False), ({"message": {"protocolo": "1", "registro": "TRF-1"}}, True)):
			with self.subTest(resposta):
				saida = subprocess.run(
					["node", "-e", _PREPARO + JS + _ENVIO, json.dumps(resposta)],
					capture_output=True,
					text=True,
					encoding="utf-8",
					check=True,
					timeout=30,
				)

				self.assertEqual(json.loads(saida.stdout), [False, fechou])


if __name__ == "__main__":
	unittest.main()
