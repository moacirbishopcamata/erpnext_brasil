# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Um exemplo completo de cada evento do eSocial que o app monta.

Usado por `test_esocial_eventos.py` e por `scripts/conferir_esocial_no_xsd.py`, que valida
estes mesmos exemplos contra o XSD oficial. Os dados são fictícios.
"""

from datetime import date
from decimal import Decimal

from erpnext_brasil.folha import esocial_s1000 as s1000
from erpnext_brasil.folha import esocial_s1200 as s1200
from erpnext_brasil.folha import esocial_s1299 as s1299
from erpnext_brasil.folha import esocial_s2200 as s2200
from erpnext_brasil.folha.esocial_s1005 import DadosEstabelecimento, montar_evento_s1005
from erpnext_brasil.folha.esocial_s1010 import DadosRubrica, IdeRubrica, montar_evento_s1010
from erpnext_brasil.folha.esocial_s1020 import DadosLotacao, montar_evento_s1020
from erpnext_brasil.folha.esocial_s1210 import Pagamento, montar_evento_s1210

ID = "ID1123456780000002026120510000000001"
CNPJ = "12345678000195"
RAIZ = "12345678"
CPF = "12345678909"
PERIODO = "2026-11"

_TABELA = s1000.IdeEvento(tp_amb=2, proc_emi=1, ver_proc="erpnext_brasil")
_EMPREGADOR = s1000.IdeEmpregador(tp_insc=1, nr_insc=RAIZ)
_EMPREGADOR_FOLHA = s1200.IdeEmpregador(tp_insc=1, nr_insc=RAIZ)
_VALIDADE = s1000.IdePeriodo(ini_valid="2026-03")


def ide_evento_folha(per_apur: str = PERIODO, **mudancas) -> s1200.IdeEvento:
	base = dict(ind_retif=1, ind_apuracao=1, tp_amb=2, proc_emi=1, ver_proc="erpnext_brasil")

	return s1200.IdeEvento(**{**base, "per_apur": per_apur, **mudancas})


def ide_fechamento(per_apur: str = PERIODO, ind_apuracao: int = 1) -> s1299.IdeEventoFechamento:
	return s1299.IdeEventoFechamento(
		ind_apuracao=ind_apuracao, per_apur=per_apur, tp_amb=2, proc_emi=1, ver_proc="erpnext_brasil"
	)


def s1000_inclusao() -> dict:
	cadastro = s1000.InfoCadastro(class_trib="99", ind_des_folha=0, ind_coop=0, ind_constr=0)

	return s1000.montar_evento_s1000(ID, _TABELA, _EMPREGADOR, s1000.montar_inclusao(_VALIDADE, cadastro))


def s1005_inclusao(**mudancas) -> dict:
	dados = DadosEstabelecimento(**{"cnpj": CNPJ, "cnae": "6201501", "fap": Decimal("1.0000"), **mudancas})

	return montar_evento_s1005(ID, _TABELA, _EMPREGADOR, _VALIDADE, dados)


def s1010_inclusao(operacao: str = "inclusao") -> dict:
	rubrica = IdeRubrica(cod_rubr="SALARIO", ide_tab_rubr="ERPNEXT", ini_valid="2026-03")
	dados = DadosRubrica(
		dsc_rubr="Salário mensal",
		nat_rubr="1000",
		tp_rubr=1,
		cod_inc_cp="11",
		cod_inc_irrf="11",
		cod_inc_fgts="11",
	)

	return montar_evento_s1010(ID, _TABELA, _EMPREGADOR, rubrica, dados, operacao)


def s1020_inclusao() -> dict:
	dados = DadosLotacao(cod_lotacao="MATRIZ", fpas="507", cod_tercs="0079", class_trib="99")

	return montar_evento_s1020(ID, _TABELA, _EMPREGADOR, _VALIDADE, dados)


def demonstrativo(ide: str = "Sal Slip/HR-EMP-00001/00001", **mudancas) -> s1200.DmDev:
	itens = (
		s1200.ItemRemuneracao(cod_rubr="SALARIO", vr_rubr=Decimal("3000.00")),
		s1200.ItemRemuneracao(cod_rubr="INSS", vr_rubr=Decimal("253.41")),
	)
	lotacao = s1200.IdeEstabLot(
		tp_insc=1,
		nr_insc=CNPJ,
		cod_lotacao="MATRIZ",
		remun_per_apur=(s1200.RemunPerApur(itens_remun=itens, matricula="1"),),
	)

	return s1200.DmDev(
		ide_dm_dev=ide, cod_categ=101, info_per_apur=s1200.InfoPerApur(ide_estab_lot=(lotacao,)), **mudancas
	)


def s1200_mensal() -> dict:
	return s1200.montar_evento_s1200(
		ID, ide_evento_folha(), _EMPREGADOR_FOLHA, s1200.IdeTrabalhador(cpf_trab=CPF), (demonstrativo(),)
	)


def s1200_sem_cadastro() -> dict:
	"""Contribuinte individual sem S-2300: leva `infoComplem` e `infoComplCont`."""
	trabalhador = s1200.IdeTrabalhador(
		cpf_trab=CPF, info_complem=s1200.InfoComplem(nm_trab="Maria da Silva", dt_nascto=date(1990, 5, 1))
	)
	dm = demonstrativo(info_compl_cont=s1200.InfoComplCont(cod_cbo="252105"))

	return s1200.montar_evento_s1200(ID, ide_evento_folha(), _EMPREGADOR_FOLHA, trabalhador, (dm,))


def pagamento(**mudancas) -> Pagamento:
	base = dict(
		dt_pgto=date(2026, 12, 5),
		per_ref=PERIODO,
		ide_dm_dev="Sal Slip/HR-EMP-00001/00001",
		vr_liq=Decimal("2746.59"),
	)

	return Pagamento(**{**base, **mudancas})


def s1210_mensal(*pagamentos: Pagamento, per_apur: str = "2026-12") -> dict:
	return montar_evento_s1210(
		ID, ide_evento_folha(per_apur), _EMPREGADOR_FOLHA, CPF, pagamentos or (pagamento(),)
	)


def s1299_mensal() -> dict:
	info = s1299.InfoFechamento(
		evt_remun=True,
		evt_pgtos=True,
		evt_com_prod=False,
		evt_contrat_av_np=False,
		evt_info_compl_per=False,
		nao_valid=False,
	)

	return s1299.montar_evento_s1299(ID, ide_fechamento(), _EMPREGADOR_FOLHA, info)


def s1298_mensal() -> dict:
	return s1299.montar_evento_s1298(ID, ide_fechamento(), _EMPREGADOR_FOLHA)


def endereco(**mudancas) -> s2200.Endereco:
	base = dict(
		logradouro="Rua das Flores",
		numero="100",
		bairro="Centro",
		cep="01001000",
		cod_munic="3550308",
		uf="SP",
	)

	return s2200.Endereco(**{**base, **mudancas})


def trabalhador(**mudancas) -> s2200.Trabalhador:
	base = dict(
		cpf_trab=CPF,
		nm_trab="Maria da Silva",
		sexo="F",
		raca_cor=3,
		grau_instr="07",
		dt_nascto=date(1990, 5, 1),
		endereco=endereco(),
	)

	return s2200.Trabalhador(**{**base, **mudancas})


def celetista(**mudancas) -> s2200.InfoCeletista:
	base = dict(dt_adm=date(2026, 3, 2), tp_admissao=1, ind_admissao=1, cnpj_sind_categ_prof="11222333000181")

	return s2200.InfoCeletista(**{**base, **mudancas})


def contrato(**mudancas) -> s2200.InfoContrato:
	base = dict(
		cod_categ=101,
		nm_cargo="Analista",
		cbo_cargo="252105",
		vr_sal_fx=Decimal("3000.00"),
		cnpj_local=CNPJ,
		horario=s2200.Horario(
			horas_semanais=Decimal("40"), tp_jornada=4, descricao="Segunda a sexta, das 8h às 17h"
		),
	)

	return s2200.InfoContrato(**{**base, **mudancas})


def s2200_admissao(**mudancas_do_contrato) -> dict:
	return s2200.montar_evento_s2200(
		ID,
		s2200.IdeEvento(ind_retif=1, proc_emi=1, ver_proc="erpnext_brasil", tp_amb=2),
		_EMPREGADOR_FOLHA,
		trabalhador(),
		s2200.Admissao(
			vinculo=s2200.Vinculo(matricula="1", tp_reg_trab=1, tp_reg_prev=1, cad_ini="N"),
			celetista=celetista(),
			contrato=contrato(**mudancas_do_contrato),
		),
	)


EXEMPLOS = {
	"evtInfoEmpregador": (s1000_inclusao,),
	"evtTabEstab": (s1005_inclusao, lambda: s1005_inclusao(fap=None)),
	"evtTabRubrica": (s1010_inclusao, lambda: s1010_inclusao("alteracao")),
	"evtTabLotacao": (s1020_inclusao,),
	"evtRemun": (s1200_mensal, s1200_sem_cadastro),
	"evtPgtos": (s1210_mensal,),
	"evtFechaEvPer": (s1299_mensal,),
	"evtReabreEvPer": (s1298_mensal,),
	"evtAdmissao": (s2200_admissao, lambda: s2200_admissao(dt_term=date(2026, 6, 1))),
}
"""Elemento do evento → exemplos."""
