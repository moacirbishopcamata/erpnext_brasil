# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Ajudantes das suítes de costura — o que se repetia em quatro arquivos.

Por que existe
--------------------
Asserção de **ausência** é a ferramenta certa para travar uma decisão negativa: "este
módulo não cria itens", "não usa `db_set`", "não herda do transporte da SEFAZ". E ela tem
uma armadilha que já apareceu **quatro vezes** neste projeto:

> a docstring que explica *por que não se faz X* contém a palavra X — e reprova o próprio
> teste que a defende.

O remédio é medir só o que executa. Estava copiado em `test_costura_cliente`,
`test_entrada_nfe` e `test_depreciacao_ativo`; na quarta cópia virou este módulo.

⚠️ **Não é módulo de teste**: não define `TestCase` nenhum. Vive em `tests/` porque é dali
que se usa, e porque não tem serventia para o app em produção.
"""

import ast
import json
import random
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path

__all__ = ["TELAS", "abrir_tela", "entradas_malformadas", "sem_comentarios_js", "sem_docstrings"]


def entradas_malformadas(
	valida: bytes, *, aleatorias: int = 1000, semente: int = 20261222
) -> Iterator[bytes]:
	"""O que um leitor de texto externo precisa aguentar: vazio, cada corte da entrada válida, bytes inválidos,
	aninhamento sem fim e mil entradas aleatórias. A semente é fixa, para a falha se repetir."""
	sorteio = random.Random(semente)
	yield from (b"", b" ", b"\xff\xfe\x00", b"\x00" * 64, b"[" * 100_000)
	yield from (valida[:corte] for corte in range(len(valida)))

	for _ in range(aleatorias):
		if sorteio.random() < 0.5:
			yield sorteio.randbytes(sorteio.randrange(200))
			continue

		trocada = bytearray(valida)

		for _ in range(sorteio.randrange(1, 6)):
			trocada[sorteio.randrange(len(trocada))] = sorteio.randrange(256)

		yield bytes(trocada)


def sem_docstrings(fonte: str) -> str:
	"""O fonte Python sem docstrings, preservando código e mensagens ao usuário.

	Remove **só** expressões-string soltas — que é o que uma docstring é. Uma string
	passada a `_()` ou a `frappe.throw` continua visível, e deve mesmo: ela é parte do
	comportamento, não da explicação.

	Preserva a numeração original das linhas ao apagá-las, para que um trecho medido aqui
	possa ser comparado com o fonte real sem deslocamento.
	"""
	arvore = ast.parse(fonte)
	proibidas: set[int] = set()

	for no in ast.walk(arvore):
		if isinstance(no, ast.Expr) and isinstance(no.value, ast.Constant):
			if isinstance(no.value.value, str):
				proibidas.update(range(no.lineno, (no.end_lineno or no.lineno) + 1))

	return "\n".join(
		linha for numero, linha in enumerate(fonte.splitlines(), start=1) if numero not in proibidas
	)


def sem_comentarios_js(fonte: str) -> str:
	"""O JavaScript sem `//` nem `/* */`.

	Mesma finalidade de `sem_docstrings`, do outro lado da costura: os comentários deste
	projeto citam o que **não** se deve usar, e uma asserção de ausência sobre o texto
	inteiro reprovaria a explicação junto com o erro que ela previne.
	"""
	sem_bloco = re.sub(r"/\*.*?\*/", "", fonte, flags=re.S)

	return re.sub(r"//.*", "", sem_bloco)


TELAS = Path(__file__).resolve().parent.parent / "public" / "js"

_NAVEGADOR = """
const telas = [];
globalThis.__ = (texto, valores) => (valores || []).reduce((t, v, i) => t.replace(`{${i}}`, v), texto);
const visto = { faixas: [], indicadores: [], botoes: {}, avisos: [], chamadas: [], perguntas: [], dialogos: [], recargas: 0, rota: null };
const entrada = JSON.parse(process.argv[1]);
globalThis.frappe = {
	realtime: { on() {} },
	utils: { escape_html: (t) => String(t).replace(/</g, "&lt;") },
	datetime: { str_to_user: (t) => t },
	set_route: (...rota) => (visto.rota = rota),
	show_alert() {},
	msgprint: (texto) => visto.avisos.push(texto),
	confirm: (texto, sim) => { visto.perguntas.push(texto); sim(); },
	prompt: (campos, enviar) => { visto.dialogos.push(campos); enviar(entrada.valores); },
	ui: { form: { on: (doctype, eventos) => doctype === entrada.doctype && telas.push(eventos) } },
	call(pedido) {
		visto.chamadas.push([pedido.method, pedido.args, !!pedido.freeze]);
		if (/situacao_|estado_do_/.test(pedido.method)) pedido.callback({ message: entrada.situacao });
		else pedido.always();
	},
};
const frm = {
	doctype: entrada.doctype, docname: "F-1", doc: entrada.doc,
	reload_doc: () => (visto.recargas += 1),
	add_custom_button: (rotulo, clicar) => (visto.botoes[rotulo] = clicar),
	dashboard: {
		add_indicator: (texto) => visto.indicadores.push(texto),
		set_headline_alert: (texto, cor) => visto.faixas.push([texto, cor]),
	},
};
"""
_ABRIR = """
telas.forEach((tela) => tela.refresh(frm));
if (entrada.clicar) visto.botoes[entrada.clicar]();
console.log(JSON.stringify({ ...visto, botoes: Object.keys(visto.botoes) }));
"""


def abrir_tela(arquivos, doctype: str, doc: dict, situacao: dict, clicar: str = "", valores=None) -> dict:
	"""Executa no Node os `.js` de um formulário, juntos como o Frappe os junta, e devolve o que o usuário veria.

	O formulário e o servidor são de mentira: `situacao` é o que a consulta de situação responde. Requer `node`.
	"""
	entrada = {"doctype": doctype, "doc": doc, "situacao": situacao, "clicar": clicar, "valores": valores}
	fontes = "".join((TELAS / arquivo).read_text(encoding="utf-8") for arquivo in arquivos)
	saida = subprocess.run(
		["node", "-e", _NAVEGADOR + fontes + _ABRIR, json.dumps(entrada)],
		capture_output=True,
		text=True,
		encoding="utf-8",
		check=False,
		timeout=30,
	)

	# `check=True` diria só o código de saída, e esconderia o erro do JavaScript.
	if saida.returncode:
		raise AssertionError(f"a tela quebrou no Node:\n{saida.stderr[-2000:]}")

	return json.loads(saida.stdout)
