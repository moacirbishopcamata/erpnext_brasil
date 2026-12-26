# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Costura entre o JavaScript do cliente e o Python que ele chama.

Mesma classe de gap dos 31 campos de `docs/gaps.md`: o navegador chama um método por
**string**, e uma string errada não quebra nada em teste — quebra no clique do usuário,
com "método não encontrado" e nenhuma pista de onde está o erro.

Aqui a verificação é de texto contra código: todo `method:` citado num `.js` deste app
existe como função com `@frappe.whitelist()`. Roda sem bench, porque as duas fontes são
arquivos.

O que **não** substitui: clicar no botão num site real. A lacuna segue em `docs/gaps.md`.
"""

import ast
import re
import unittest
from pathlib import Path

from erpnext_brasil.tests.ajudantes import sem_comentarios_js

RAIZ = Path(__file__).resolve().parent.parent

_CHAMADA = re.compile(r'method:\s*["\']([\w.]+)["\']')


_sem_comentarios = sem_comentarios_js
"""Mesma função de sempre, agora em `tests/ajudantes.py` — o nome local fica para não
reescrever as dezenas de chamadas."""


def _bloco(fonte: str, cabecalho: str) -> str:
	"""O corpo da função/método que começa em `cabecalho`, por chaves balanceadas.

	Existe porque medir `assertIn` sobre o arquivo inteiro deixa de provar qualquer coisa
	assim que um segundo botão entra no mesmo `.js`: `br_chave_acesso` passaria a aparecer
	por causa do botão de cancelamento, e o teste da condição do botão de emissão ficaria
	verde sem condição nenhuma. É a mesma armadilha que `_sem_comentarios` resolve do outro
	lado — asserção que mede texto demais.
	"""
	inicio = fonte.index(cabecalho)
	profundidade = 0

	for posicao in range(fonte.index("{", inicio), len(fonte)):
		if fonte[posicao] == "{":
			profundidade += 1
		elif fonte[posicao] == "}":
			profundidade -= 1

			if profundidade == 0:
				return fonte[inicio : posicao + 1]

	raise AssertionError(f"bloco {cabecalho!r} não fecha")


def _metodos_chamados() -> set[str]:
	chamados: set[str] = set()

	for arquivo in (RAIZ / "public" / "js").glob("*.js"):
		chamados |= set(_CHAMADA.findall(arquivo.read_text(encoding="utf-8")))

	return {m for m in chamados if m.startswith("erpnext_brasil.")}


def _tem_whitelist(caminho: Path, funcao: str) -> bool:
	"""Confere no AST que a função existe **e** está exposta.

	Procurar `@frappe.whitelist()` por texto acharia o decorador de outra função no mesmo
	arquivo — o que é justamente o erro que este teste existe para pegar.
	"""
	arvore = ast.parse(caminho.read_text(encoding="utf-8"))

	for no in ast.walk(arvore):
		if not isinstance(no, ast.FunctionDef) or no.name != funcao:
			continue

		for decorador in no.decorator_list:
			alvo = decorador.func if isinstance(decorador, ast.Call) else decorador

			if isinstance(alvo, ast.Attribute) and alvo.attr == "whitelist":
				return True

	return False


class TestMetodosChamadosPeloCliente(unittest.TestCase):
	def test_ha_chamadas_a_conferir(self):
		"""Sem isto, os testes abaixo passariam por vacuidade se o regex quebrasse."""
		self.assertTrue(_metodos_chamados(), "nenhuma chamada encontrada — regex quebrou?")

	def test_todo_metodo_chamado_existe_e_esta_exposto(self):
		for caminho_ponto in sorted(_metodos_chamados()):
			modulo, funcao = caminho_ponto.rsplit(".", 1)
			arquivo = RAIZ.parent / (modulo.replace(".", "/") + ".py")

			with self.subTest(metodo=caminho_ponto):
				self.assertTrue(arquivo.exists(), f"módulo inexistente: {arquivo}")
				self.assertTrue(
					_tem_whitelist(arquivo, funcao),
					f"{funcao} não existe em {modulo} ou não tem @frappe.whitelist()",
				)

	def test_todo_js_do_app_esta_ligado_em_hooks(self):
		"""JavaScript que ninguém carrega é código morto com aparência de recurso."""
		hooks = (RAIZ / "hooks.py").read_text(encoding="utf-8")

		for arquivo in (RAIZ / "public" / "js").glob("*.js"):
			with self.subTest(arquivo=arquivo.name):
				self.assertIn(arquivo.name, hooks)


class TestBotoesFiscais(unittest.TestCase):
	"""Três botões dividem `emissao_nfe.js`, então cada asserção mede a sua fatia.

	Antes do cancelamento este arquivo tinha um botão só, e `assertIn` sobre o texto
	inteiro bastava. Deixou de bastar no instante em que o segundo botão citou
	`br_chave_acesso`: o teste da condição do primeiro continuaria verde mesmo se a
	condição sumisse. Ver `_bloco`.
	"""

	def _fonte(self) -> str:
		return (RAIZ / "public" / "js" / "emissao_nfe.js").read_text(encoding="utf-8")

	def _refresh(self) -> str:
		return _sem_comentarios(_bloco(self._fonte(), "refresh(frm) {"))

	def test_so_aparece_em_documento_efetivado(self):
		"""Rascunho não tem NF-e a emitir: o número seria consumido por algo que ainda
		pode mudar."""
		self.assertIn("docstatus === 0", self._refresh())

	def test_o_cancelado_so_resolve_a_nota_que_existe(self):
		"""A nota sobrevive ao cancelamento da fatura: sem botão, não haveria onde cancelá-la. Nota nova, não."""
		area = self._area_fiscal()
		cancelado = area.index("docstatus === 2")

		self.assertLess(cancelado, area.index("Emitir NF-e"))
		self.assertLess(cancelado, area.index("Cancelar NF-e"))
		self.assertIn("Retomar NF-e", area)

	def _area_fiscal(self) -> str:
		return _sem_comentarios(_bloco(self._fonte(), "function montar_area_fiscal"))

	def test_a_tela_pergunta_a_situacao_ao_servidor(self):
		"""`br_chave_acesso` diz que houve emissão e nada além: continua preenchido depois
		do cancelamento. Decidir por ele oferecia cancelar o que já estava cancelado."""
		refresh = self._refresh()

		self.assertIn("situacao_fiscal", refresh)
		self.assertNotIn("br_chave_acesso", refresh)

	def test_a_emissao_depende_de_nao_haver_documento_perante_o_fisco(self):
		"""Denegado conta como existente: o número foi consumido, e reemitir com ele é
		rejeição garantida."""
		area = self._area_fiscal()

		self.assertLess(area.index("!situacao.emitido"), area.index("Emitir NF-e"))

	def test_a_nfce_so_e_oferecida_na_venda_do_caixa_ainda_sem_documento(self):
		area = self._area_fiscal()

		self.assertLess(area.index("!situacao.emitido"), area.index("Emitir NFC-e"))
		self.assertLess(area.index("frm.doc.is_pos"), area.index("Emitir NFC-e"))
		self.assertLess(area.index("if (nfce)"), area.index("Carta de Correção"))

	def test_venda_em_contingencia_nao_oferece_emitir_de_novo(self):
		"""O cupom já saiu, e a situação fiscal ainda é "Não emitido": sem a saída antecipada, haveria duas notas."""
		area = self._area_fiscal()

		self.assertLess(area.index("mostrar_contingencia"), area.index("return"))
		self.assertLess(area.index("return"), area.index("Emitir NF-e"))

	def test_a_tela_conhece_as_situacoes_da_contingencia(self):
		from erpnext_brasil.fiscal.contingencia_nfce import SituacaoDaPendencia, SituacaoDaPrimeiraNota

		pasta = RAIZ / "public" / "js"
		lista = (pasta / "pendencia_nfce_list.js").read_text(encoding="utf-8")
		formulario = (pasta / "pendencia_nfce.js").read_text(encoding="utf-8")

		for situacao in SituacaoDaPendencia:
			self.assertIn(f"{situacao.value}:", lista)

		for situacao in (SituacaoDaPrimeiraNota.CANCELAR, SituacaoDaPrimeiraNota.INUTILIZAR):
			self.assertIn(f'"{situacao.value}": {{', formulario)

	def test_os_eventos_dependem_de_o_documento_valer(self):
		"""Cancelar o que já está cancelado, ou corrigir o que foi denegado, é recusa
		certa da SEFAZ."""
		area = self._area_fiscal()
		guarda = area.index("!situacao.vale")

		for rotulo in ("Cancelar NF-e", "Carta de Correção"):
			with self.subTest(botao=rotulo):
				self.assertLess(guarda, area.index(rotulo))

	def test_a_situacao_aparece_como_indicador(self):
		"""Sem isto o usuário não tem como saber que a nota deixou de valer."""
		self.assertIn("add_indicator", self._area_fiscal())

	def test_toda_situacao_do_dominio_tem_cor_declarada(self):
		"""Situação sem cor cai no cinza — aceitável —, mas uma que o domínio produz e a
		tela não conhece seria um estado invisível."""
		from erpnext_brasil.fiscal.documento.situacao_fiscal import SITUACOES_DO_DOCUMENTO

		cores = _bloco(self._fonte(), "const COR_DA_SITUACAO")

		for situacao in SITUACOES_DO_DOCUMENTO:
			with self.subTest(situacao=situacao):
				self.assertIn(situacao, cores)

	def test_pede_confirmacao_antes_de_emitir(self):
		"""Emitir é irreversível: o número é consumido mesmo se a SEFAZ recusar."""
		self.assertIn("frappe.confirm", _bloco(self._fonte(), "function confirmar_e_emitir"))

	def test_a_confirmacao_diz_o_ambiente(self):
		"""A diferença entre homologação e produção é a diferença entre um teste e um
		documento que existe perante o Fisco."""
		self.assertIn("br_ambiente_sefaz", _bloco(self._fonte(), "function confirmar_e_emitir"))

	def test_pede_confirmacao_antes_de_cancelar(self):
		"""Cancelamento homologado não se desfaz, e a nota não volta a valer."""
		self.assertIn("frappe.confirm", _bloco(self._fonte(), "function pedir_justificativa_e_cancelar"))

	def test_a_justificativa_e_conferida_antes_de_transmitir(self):
		"""Espelho do limite do XSD: dizer a regra antes evita descobri-la por rejeição.
		Quem valida de verdade é `montar_evento_cancelamento`, no domínio puro."""
		from erpnext_brasil.fiscal.documento.evento import JUSTIFICATIVA_MINIMA

		bloco = _bloco(self._fonte(), "function pedir_justificativa_e_cancelar")

		self.assertIn(f"JUSTIFICATIVA_MINIMA = {JUSTIFICATIVA_MINIMA}", self._fonte())
		self.assertIn("< JUSTIFICATIVA_MINIMA", bloco)

	def test_o_texto_da_correcao_e_conferido_antes_de_transmitir(self):
		from erpnext_brasil.fiscal.documento.evento import CORRECAO_MINIMA

		bloco = _bloco(self._fonte(), "function pedir_texto_e_corrigir")

		self.assertIn(f"CORRECAO_MINIMA = {CORRECAO_MINIMA}", self._fonte())
		self.assertIn("< CORRECAO_MINIMA", bloco)

	def test_o_dialogo_avisa_que_a_carta_substitui_a_anterior(self):
		"""Regra de negócio da SEFAZ: quem envia só a correção nova apaga as antigas da
		vista. Este diálogo é o único lugar onde dá para saber isso a tempo."""
		bloco = _sem_comentarios(_bloco(self._fonte(), "function pedir_texto_e_corrigir"))

		self.assertIn("substitui a anterior", bloco)

	def test_toda_chamada_a_sefaz_congela_a_tela(self):
		"""Sem `freeze`, o segundo clique transmite de novo — outro número na emissão,
		outro evento no cancelamento."""
		for nome in ("emitir(frm)", "emitir_nfce", "cancelar", "corrigir"):
			funcao = f"function {nome}"

			with self.subTest(funcao=funcao):
				self.assertIn("freeze: true", _bloco(self._fonte(), funcao))


class TestBotoesFiscaisDoCte(unittest.TestCase):
	"""Os botões da fatura de transporte (`emissao_cte.js`), tarefa 3.5.

	Teste-âncora: `test_cada_tela_se_cala_na_fatura_do_outro`. Sem a guarda dos dois lados, a fatura
	de transporte ganharia "Emitir NF-e" e "Emitir CT-e" juntos, e o número da série é consumido.
	"""

	def _fonte(self) -> str:
		return (RAIZ / "public" / "js" / "emissao_cte.js").read_text(encoding="utf-8")

	def _refresh(self) -> str:
		return _sem_comentarios(_bloco(self._fonte(), "refresh(frm) {"))

	def _area(self) -> str:
		return _sem_comentarios(_bloco(self._fonte(), "function montar_area_cte"))

	def test_cada_tela_se_cala_na_fatura_do_outro(self):
		nfe = _sem_comentarios(
			_bloco((RAIZ / "public" / "js" / "emissao_nfe.js").read_text(encoding="utf-8"), "refresh(frm) {")
		)

		self.assertIn("br_natureza_transporte", nfe)
		self.assertIn("!frm.doc.br_natureza_transporte", self._refresh())
		self.assertIn("docstatus === 0", self._refresh())

	def test_os_dois_arquivos_estao_ligados_na_fatura(self):
		from erpnext_brasil import hooks

		# Presença, não lista exata: a fatura também leva scripts que não emitem documento.
		ligados = hooks.doctype_js["Sales Invoice"]
		self.assertIn("public/js/emissao_nfe.js", ligados)
		self.assertIn("public/js/emissao_cte.js", ligados)

	def test_a_tela_pergunta_so_pela_familia_do_cte(self):
		"""Sem `familia: "cte"` os registros do CT-e seriam lidos como NF-e."""
		self.assertIn('familia: "cte"', self._refresh())
		self.assertNotIn("br_chave_acesso", self._refresh())

	def test_a_emissao_depende_de_nao_haver_documento_perante_o_fisco(self):
		area = self._area()

		self.assertLess(area.index("!situacao.emitido"), area.index("Emitir CT-e"))

	def test_os_eventos_dependem_de_o_documento_valer(self):
		area = self._area()
		guarda = area.index("!situacao.vale")

		for rotulo in ("Cancelar CT-e", "Carta de Correção do CT-e"):
			with self.subTest(botao=rotulo):
				self.assertLess(guarda, area.index(rotulo))

	def test_toda_situacao_do_dominio_tem_cor_declarada(self):
		from erpnext_brasil.fiscal.documento.situacao_fiscal import SITUACOES_DO_DOCUMENTO

		cores = _bloco(self._fonte(), "const COR_DA_SITUACAO_CTE")

		for situacao in SITUACOES_DO_DOCUMENTO:
			with self.subTest(situacao=situacao):
				self.assertIn(situacao, cores)

	def test_pede_confirmacao_antes_de_emitir_e_diz_o_ambiente(self):
		bloco = _bloco(self._fonte(), "function confirmar_e_emitir_cte")

		self.assertIn("frappe.confirm", bloco)
		self.assertIn("br_ambiente_sefaz", bloco)

	def test_pede_confirmacao_antes_de_cancelar(self):
		self.assertIn("frappe.confirm", _bloco(self._fonte(), "function pedir_justificativa_e_cancelar_cte"))

	def test_o_limite_da_justificativa_espelha_o_do_dominio(self):
		"""255, não 256 como na NF-e. Quem valida de verdade é o domínio puro."""
		from erpnext_brasil.fiscal.documento.evento_cte import (
			JUSTIFICATIVA_MAXIMA_CTE,
			JUSTIFICATIVA_MINIMA_CTE,
		)

		fonte = self._fonte()

		self.assertIn(f"JUSTIFICATIVA_MINIMA_CTE = {JUSTIFICATIVA_MINIMA_CTE};", fonte)
		self.assertIn(f"JUSTIFICATIVA_MAXIMA_CTE = {JUSTIFICATIVA_MAXIMA_CTE};", fonte)
		self.assertIn(
			"< JUSTIFICATIVA_MINIMA_CTE", _bloco(fonte, "function pedir_justificativa_e_cancelar_cte")
		)

	def test_a_carta_e_uma_lista_estruturada_com_os_limites_do_xsd(self):
		bloco = _sem_comentarios(_bloco(self._fonte(), "function pedir_correcoes_e_corrigir_cte"))

		for campo in ("grupo_alterado", "campo_alterado", "valor_alterado", "numero_item_alterado"):
			with self.subTest(campo=campo):
				self.assertIn(campo, bloco)

		self.assertIn("length: 20", bloco)
		self.assertIn("length: 500", bloco)
		self.assertNotIn("texto_correcao", bloco, "texto livre é a CC-e da NF-e")

	def test_o_numero_do_item_so_vai_quando_preenchido(self):
		bloco = _sem_comentarios(_bloco(self._fonte(), "function montar_correcao_cte"))

		self.assertIn("if (linha.numero_item_alterado)", bloco)

	def test_toda_chamada_a_sefaz_congela_a_tela(self):
		for funcao in ("function emitir_cte", "function cancelar_cte", "function corrigir_cte"):
			with self.subTest(funcao=funcao):
				self.assertIn("freeze: true", _bloco(self._fonte(), funcao))

	def test_nao_redeclara_nomes_do_arquivo_da_nfe(self):
		"""Os `.js` de um DocType dividem o escopo global: `const`/`function` repetido quebra um dos dois."""
		nfe = _sem_comentarios((RAIZ / "public" / "js" / "emissao_nfe.js").read_text(encoding="utf-8"))
		cte = _sem_comentarios(self._fonte())
		declaracao = re.compile(r"^(?:const|function)\s+(\w+)", re.MULTILINE)

		repetidos = set(declaracao.findall(nfe)) & set(declaracao.findall(cte))

		self.assertEqual(repetidos, set())


class TestBotaoDeEntradaDeNfe(unittest.TestCase):
	"""O botão que faltava para `importar_nfe` — achado por varredura de costura dois
	commits depois de o método ser escrito, não por alguém tentar usá-lo."""

	def _fonte(self) -> str:
		return (RAIZ / "public" / "js" / "entrada_nfe.js").read_text(encoding="utf-8")

	def test_so_aparece_em_rascunho(self):
		"""Depois do submit o documento já foi escriturado com o que tem; importar ali
		gravaria a chave numa nota que já circulou."""
		refresh = _sem_comentarios(_bloco(self._fonte(), "refresh(frm) {"))

		self.assertIn("docstatus !== 0", refresh)

	def test_le_o_arquivo_no_navegador_e_nao_faz_upload(self):
		"""Um campo `Attach` criaria um `File` permanente no site para uma leitura que
		acontece uma vez."""
		corpo = _sem_comentarios(self._fonte())

		self.assertIn("FileReader", corpo)
		self.assertNotIn('"Attach"', corpo)

	def test_le_o_arquivo_como_utf8_explicito(self):
		"""O XML da NF-e é declarado em UTF-8; deixar o navegador adivinhar corromperia
		acentos da razão social e da natureza da operação."""
		self.assertIn('readAsText(arquivo, "UTF-8")', self._fonte())

	def test_congela_a_tela_durante_a_leitura(self):
		self.assertIn("freeze: true", _bloco(self._fonte(), "function importar"))

	def test_divergencia_nao_e_anunciada_como_sucesso(self):
		"""`msgprint` laranja, não alerta verde: importar com divergência é resultado que
		alguém precisa olhar, e o verde convidaria a fechar sem ler."""
		anuncio = _sem_comentarios(_bloco(self._fonte(), "function anunciar"))
		laranja = anuncio.index('"orange"')

		self.assertLess(anuncio.index("divergencias"), laranja)
		self.assertIn("msgprint", anuncio)


class TestScriptsDaMesmaTela(unittest.TestCase):
	def test_nenhum_nome_se_repete_entre_os_arquivos(self):
		"""O Frappe junta os arquivos de `doctype_js` num script só: a segunda função apagaria a primeira, sem erro."""
		from erpnext_brasil import hooks

		declaracao = re.compile(r"^(?:async )?(?:function|const|let|class) +(\w+)", re.MULTILINE)

		for doctype, arquivos in hooks.doctype_js.items():
			arquivos = [arquivos] if isinstance(arquivos, str) else arquivos
			nomes = [
				nome
				for arquivo in arquivos
				for nome in declaracao.findall((RAIZ / arquivo).read_text(encoding="utf-8"))
			]

			with self.subTest(doctype):
				self.assertEqual({nome for nome in nomes if nomes.count(nome) > 1}, set())


class TestDevolucaoDeCompraNaTela(unittest.TestCase):
	def _script(self, arquivo: str) -> str:
		return sem_comentarios_js((RAIZ / "public" / "js" / arquivo).read_text(encoding="utf-8"))

	def test_so_a_devolucao_oferece_a_emissao(self):
		from erpnext_brasil import hooks

		self.assertIn("public/js/emissao_nfe.js", hooks.doctype_js["Purchase Invoice"])
		ligacao = self._script("emissao_nfe.js").split('frappe.ui.form.on("Purchase Invoice"')[1]
		self.assertLess(ligacao.index("frm.doc.is_return"), ligacao.index("ao_abrir_a_venda.refresh(frm)"))

	def test_a_devolucao_nao_oferece_importar_o_xml(self):
		codigo = self._script("entrada_nfe.js")

		self.assertLess(codigo.index("frm.doc.is_return"), codigo.index("Importar XML da NF-e"))


class TestTelaDeGeracaoDoEfd(unittest.TestCase):
	"""O botão que faltava para `gerar_efd` — mesma lacuna que a NF-e tinha."""

	def _fonte(self) -> str:
		return (RAIZ / "public" / "js" / "geracao_efd_list.js").read_text(encoding="utf-8")

	def test_esta_na_lista_e_nao_no_formulario(self):
		"""O `Arquivo SPED` é o resultado da geração; um botão no formulário só existiria
		depois de o registro existir, tarde demais."""
		hooks = (RAIZ / "hooks.py").read_text(encoding="utf-8")

		self.assertIn("doctype_list_js", hooks)
		self.assertIn("geracao_efd_list.js", hooks)
		self.assertIn("listview_settings", self._fonte())

	def test_pede_o_endereco_porque_o_backend_se_recusa_a_deduzir(self):
		"""A `Company` pode ter vários vinculados, e o EFD declara um."""
		self.assertIn('fieldname: "address"', self._fonte())
		self.assertIn("reqd: 1", self._fonte())

	def test_o_endereco_e_limpo_ao_trocar_de_empresa(self):
		"""Manter o anterior geraria o arquivo com o estabelecimento errado, e o número
		seria plausível."""
		self.assertIn('dialogo.set_value("address", "")', self._fonte())

	def test_congela_a_tela_durante_a_geracao(self):
		"""Sem isso o segundo clique produz um arquivo idêntico."""
		self.assertIn("freeze: true", self._fonte())

	def test_o_aviso_de_parcial_nao_e_anunciado_como_sucesso(self):
		"""`msgprint` laranja, não alerta verde: anunciar sucesso convidaria a tentar
		transmitir um arquivo que ainda não tem o Bloco D.

		A checagem ignora comentários — eles citam `show_alert` justamente para explicar
		por que não usá-lo, e medir o texto inteiro reprovaria a explicação junto com o
		erro que ela previne. Mesmo tropeço já cometido em `test_efd_inventario`.
		"""
		fonte = _sem_comentarios(self._fonte())

		self.assertIn('indicator: "orange"', fonte)
		self.assertNotIn("show_alert", fonte)


class TestBuscaDeEndereco(unittest.TestCase):
	def test_endereco_de_uma_empresa_usa_a_consulta_do_frappe(self):
		"""`link_doctype` não é campo de `Address`: sem `address_query`, a lista vem vazia para quem não é administrador."""
		usos = [
			(arquivo.name, bloco)
			for arquivo in (RAIZ / "public" / "js").rglob("*.js")
			for bloco in re.findall(
				r"return \{.*?\n\t*\};|return \{.*?\};", sem_comentarios_js(arquivo.read_text("utf-8")), re.S
			)
			if "link_doctype" in bloco
		]

		self.assertGreaterEqual(len(usos), 2, "o teste deixou de achar as telas da ECF e da EFD")

		for nome, bloco in usos:
			with self.subTest(arquivo=nome):
				self.assertIn("frappe.contacts.doctype.address.address.address_query", bloco)


if __name__ == "__main__":
	unittest.main()
