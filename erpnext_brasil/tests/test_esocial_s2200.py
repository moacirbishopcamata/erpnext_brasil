# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Testes de `folha/esocial_s2200.py` — S-2200 (Admissão de Trabalhador)."""

import unittest
from datetime import date
from decimal import Decimal

from erpnext_brasil.folha.esocial_s2200 import (
	INDICADOR_ADMISSAO_NORMAL,
	TIPO_ADMISSAO_ADMISSAO,
	EsocialS2200Invalido,
	IdeEvento,
	InfoCeletista,
	Vinculo,
)
from erpnext_brasil.tests import exemplos_esocial as exemplos


class TestIdeEvento(unittest.TestCase):
	def _valido(self, **overrides) -> dict:
		base = dict(ind_retif=1, proc_emi=1, ver_proc="ERPNextBrasil-1.0", tp_amb=1)
		base.update(overrides)

		return base

	def test_valido(self):
		IdeEvento(**self._valido())

	def test_proc_emi_8_e_erro_neste_evento(self):
		"""Diferente do S-1200: TS_procEmi_sem_8 exclui explicitamente o valor 8."""
		with self.assertRaises(EsocialS2200Invalido):
			IdeEvento(**self._valido(proc_emi=8))

	def test_proc_emi_outros_digitos_sao_aceitos(self):
		for digito in (0, 1, 2, 7, 9):
			with self.subTest(digito=digito):
				IdeEvento(**self._valido(proc_emi=digito))

	def test_sem_periodicidade_no_construtor(self):
		"""Não deve aceitar per_apur/ind_apuracao — este evento não é periódico."""
		with self.assertRaises(TypeError):
			IdeEvento(**self._valido(), per_apur="2026-01")

	def test_retificacao_sem_recibo_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			IdeEvento(**self._valido(ind_retif=2))

	def test_tp_amb_invalido_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			IdeEvento(**self._valido(tp_amb=3))


class TestTrabalhador(unittest.TestCase):
	def test_valido(self):
		exemplos.trabalhador()

	def test_campos_fora_do_dominio_sao_erro(self):
		for campo, valor in (
			("cpf_trab", "123"),
			("nm_trab", ""),
			("sexo", "1"),
			("raca_cor", 6),
			("grau_instr", "13"),
			("pais_nac", "Brasil"),
		):
			with self.subTest(campo=campo), self.assertRaises(EsocialS2200Invalido):
				exemplos.trabalhador(**{campo: valor})

	def test_endereco_incompleto_e_erro(self):
		for campo, valor in (
			("numero", ""),
			("cep", "01001-000"),
			("cod_munic", "3550"),
			("uf", "São Paulo"),
		):
			with self.subTest(campo=campo), self.assertRaises(EsocialS2200Invalido):
				exemplos.endereco(**{campo: valor})


class TestVinculo(unittest.TestCase):
	def test_valido(self):
		Vinculo(matricula="1", tp_reg_trab=1, tp_reg_prev=1, cad_ini="N")

	def test_tp_reg_prev_invalido_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			Vinculo(matricula="1", tp_reg_trab=1, tp_reg_prev=5, cad_ini="N")

	def test_cad_ini_invalido_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			Vinculo(matricula="1", tp_reg_trab=1, tp_reg_prev=1, cad_ini="X")


class TestInfoCeletista(unittest.TestCase):
	def test_valido(self):
		InfoCeletista(
			dt_adm=date(2026, 1, 15),
			tp_admissao=TIPO_ADMISSAO_ADMISSAO,
			ind_admissao=INDICADOR_ADMISSAO_NORMAL,
			cnpj_sind_categ_prof="12345678000199",
		)

	def test_todos_os_tipos_admissao_1_a_7_sao_aceitos(self):
		for tipo in range(1, 8):
			with self.subTest(tipo=tipo):
				InfoCeletista(
					dt_adm=date(2026, 1, 15),
					tp_admissao=tipo,
					ind_admissao=INDICADOR_ADMISSAO_NORMAL,
					cnpj_sind_categ_prof="12345678000199",
				)

	def test_tipo_admissao_fora_da_faixa_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			InfoCeletista(
				dt_adm=date(2026, 1, 15),
				tp_admissao=8,
				ind_admissao=INDICADOR_ADMISSAO_NORMAL,
				cnpj_sind_categ_prof="12345678000199",
			)

	def test_ind_admissao_fora_da_faixa_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			InfoCeletista(
				dt_adm=date(2026, 1, 15),
				tp_admissao=TIPO_ADMISSAO_ADMISSAO,
				ind_admissao=4,
				cnpj_sind_categ_prof="12345678000199",
			)

	def test_cnpj_sind_categ_prof_invalido_e_erro(self):
		with self.assertRaises(EsocialS2200Invalido):
			InfoCeletista(
				dt_adm=date(2026, 1, 15),
				tp_admissao=TIPO_ADMISSAO_ADMISSAO,
				ind_admissao=INDICADOR_ADMISSAO_NORMAL,
				cnpj_sind_categ_prof="123",
			)


class TestInfoContrato(unittest.TestCase):
	def test_valido(self):
		exemplos.contrato()

	def test_categoria_nao_modelada_e_recusada(self):
		"""Aprendiz e intermitente exigem grupos próprios: omiti-los daria um vínculo errado."""
		for categoria in (99, 103, 104, 106, 111, 701):
			with self.subTest(categoria=categoria), self.assertRaises(EsocialS2200Invalido):
				exemplos.contrato(cod_categ=categoria)

	def test_salario_que_nao_e_positivo_e_erro(self):
		for valor in ("-1.00", "0"):
			with self.subTest(valor=valor), self.assertRaises(EsocialS2200Invalido):
				exemplos.contrato(vr_sal_fx=Decimal(valor))


if __name__ == "__main__":
	unittest.main()
