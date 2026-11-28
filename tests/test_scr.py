"""SCR.data aggregation: product groups and the delinquency ratios of the Banco Central."""
from pathlib import Path

import pytest

from crx import scr

HEADER = ("data_base;uf;segmento;cliente;cnae_ocupacao;porte;modalidade;submodalidade;origem;indexador;"
          "numero_de_operacoes;a_vencer_ate_90_dias;a_vencer_de_91_ate_360_dias;a_vencer_de_361_ate_1080_dias;"
          "a_vencer_de_1081_ate_1800_dias;a_vencer_de_1801_ate_5400_dias;a_vencer_acima_de_5400_dias;"
          "carteira_a_vencer;vencido_de_15_ate_90_dias;vencido_acima_de_90_dias;carteira_vencida;carteira_ativa;"
          "carteira_inadimplencia;ativo_problematico")


def row(seg, cli, porte, mod, sub, ativa, v15, v90, inad, prob, uf="PR"):
    vals = ["2026-09-30", uf, seg, cli, "Outros", porte, mod, sub, "Sem destinação específica", "Prefixado", "-1",
            ativa, "0", "0", "0", "0", "0", ativa, v15, v90, "0", ativa, inad, prob]
    return ";".join(f'"{v}"' for v in vals)


@pytest.fixture
def month(tmp_path: Path) -> Path:
    rows = [
        row("Banco", "PF", "Até 1 salário mínimo", "Outros créditos", "Cartão de crédito - compra à vista e parcelado lojista ", "1000,00", "50,00", "20,00", "100,00", "120,00"),
        row("Fintech", "PF", "Até 1 salário mínimo", "Empréstimos", "Crédito rotativo vinculado a cartão de crédito", "500,50", "10,00", "30,00", "200,00", "210,00"),
        row("Banco", "PF", "Mais de 5 a 10 salários mínimos", "Empréstimos", "Crédito pessoal - sem consignação em folha de pagam.", "2000,00", "0,00", "40,00", "80,00", "90,00"),
        row("Cooperativa", "PF", "Mais de 5 a 10 salários mínimos", "Empréstimos", "Crédito pessoal - com consignação em folha de pagam.", "3000,00", "0,00", "0,00", "30,00", "30,00"),
        row("Banco", "PF", "Indisponível", "Financiamentos", "Aquisição de bens - veículos automotores", "4000,00", "5,00", "5,00", "40,00", "60,00"),
        row("Banco", "PJ", "Grande", "Empréstimos", "Capital de giro com prazo vencim. igual ou superior 30 d", "9999,00", "0,00", "0,00", "0,00", "0,00"),
    ]
    p = tmp_path / "scrdata_202609.csv"
    p.write_text("﻿" + HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return p


def test_products_are_grouped_and_pj_left_out(month):
    t = scr.aggregate_month(month)
    by = t["product"].set_index("product")
    assert by.loc["card", "carteira_ativa"] == pytest.approx(1500.5)
    assert by.loc["card", "carteira_inadimplencia"] == pytest.approx(300.0)
    assert set(by.index) == {"card", "personal_non_payroll", "payroll", "vehicles"}
    assert t["product"]["data_base"].iloc[0] == "2026-09-30"


def test_segment_and_income_tables(month):
    t = scr.aggregate_month(month)
    seg = t["segment"].set_index("segmento")
    assert seg.loc["Banco", "carteira_ativa"] == pytest.approx(7000.0)
    inc = t["income"].set_index(["porte", "product"])
    assert inc.loc[("Até 1 salário mínimo", "card"), "carteira_inadimplencia"] == pytest.approx(300.0)


def test_ratios_follow_the_bcb_definition():
    r = scr.ratios({"carteira_ativa": 1000.0, "carteira_inadimplencia": 50.0, "ativo_problematico": 80.0,
                    "vencido_de_15_ate_90_dias": 10.0})
    assert r == {"inadimplencia": 0.05, "ativo_problematico": 0.08, "vencido_15_90": 0.01}


def test_monthly_total_sums_amounts_before_dividing(month):
    t = scr.aggregate_month(month)
    tot = scr.total_by_month(t["product"]).iloc[0]
    assert tot["carteira_ativa"] == pytest.approx(10500.5)
    assert tot["ativo_problematico"] == pytest.approx((120 + 210 + 90 + 30 + 60) / 10500.5)
    assert tot["inadimplencia"] == pytest.approx((100 + 200 + 80 + 30 + 40) / 10500.5)
