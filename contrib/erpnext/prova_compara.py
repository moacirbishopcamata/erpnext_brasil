# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt
"""Compara duas saídas de `prova_ciclo.py`: python prova_compara.py <a.json> <b.json>."""

import json, re, sys

if len(sys.argv) != 3:
	sys.exit("uso: prova_compara.py <a.json> <b.json>")


def le(caminho):
	with open(caminho, encoding="utf-8") as arquivo:
		return json.load(arquivo)


a, b = le(sys.argv[1]), le(sys.argv[2])
MUDA = re.compile(
	r"_Test Fiscal Year (?=2026)|(MAT|ACC|SAL|PUR|MFG|STO|BOM|MR|PO|PR|SO|DN|SI|PE|SBB|ZZL|ZZS|WO|JV|SE|REC|SER)[-A-Za-z0-9 .]*-?\d+|\b[0-9a-z]{10}\b|\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(\.\d+)?"
)


def norma(v):
	if isinstance(v, dict):
		return {
			k: norma(x)
			for k, x in v.items()
			if k not in ("name", "creation", "modified", "gl_entry", "posting_time", "age", "idx")
		}
	if isinstance(v, list):
		return [norma(x) for x in v]
	if isinstance(v, bool):
		return int(v)
	if v in (None, ""):
		return None
	try:
		return round(float(v), 4) + 0.0
	except (TypeError, ValueError):
		return MUDA.sub("#", str(v))


ig = dif = 0
for k in sorted(set(a) | set(b)):
	x, y = norma(a.get(k)), norma(b.get(k))
	if x == y:
		ig += 1
		continue
	o = lambda z: sorted(json.dumps(i, sort_keys=True) for i in z or [])
	ox, oy = o(x), o(y)
	if ox == oy:
		print("mesmo conteudo, outra ordem:", k)
		continue
	dif += 1
	so_a = [i for i in ox if i not in oy]
	so_b = [i for i in oy if i not in ox]
	print("DIFERENTE", k, len(ox), len(oy))
	for i, j in list(zip(so_a, so_b))[:2]:
		i, j = json.loads(i), json.loads(j)
		print(
			"   ",
			{c: (i.get(c), j.get(c)) for c in set(i) | set(j) if i.get(c) != j.get(c)}
			if isinstance(i, dict)
			else (i, j),
		)
print("iguais", ig, "diferentes", dif)
sys.exit(1 if dif else 0)
