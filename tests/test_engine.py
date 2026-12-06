import pytest

from valuation.engine import reverse, sensitivity
from valuation.engine.components.wacc import compute_wacc, levered_beta
from valuation.engine.models.fcff_dcf import FCFFDCF, FCFFAssumptions

MODEL = FCFFDCF()


def no_growth(**kw) -> FCFFAssumptions:
    base = dict(
        revenue_growth=0.0, terminal_growth=0.0,
        current_operating_margin=0.2, target_operating_margin=0.2,
        effective_tax_rate=0.25, marginal_tax_rate=0.25,
        wacc_override=0.10, risk_free_rate=0.04,
    )
    return FCFFAssumptions(**(base | kw))


def test_no_growth_firm_is_a_perpetuity(snap):
    # FCFF = 1000 * 20% * (1 - 25%) = 150 forever, no reinvestment -> EV = 150 / 10%
    r = MODEL.value(snap, no_growth())
    assert r.enterprise_value == pytest.approx(1500.0)
    assert r.equity_value == pytest.approx(1500 - 200 + 100)
    assert r.value_per_share == pytest.approx(1400 / 13)
    assert r.pv_terminal == pytest.approx(1500 / 1.1**10)
    assert r.margin_of_safety == pytest.approx((1400 / 13 - 100) / (1400 / 13))


def test_value_rises_with_growth_and_margin_and_falls_with_wacc(snap):
    base = MODEL.value(snap, no_growth(revenue_growth=0.05)).value_per_share
    assert MODEL.value(snap, no_growth(revenue_growth=0.10)).value_per_share > base
    assert MODEL.value(snap, no_growth(revenue_growth=0.05, target_operating_margin=0.3)).value_per_share > base
    assert MODEL.value(snap, no_growth(revenue_growth=0.05, wacc_override=0.12)).value_per_share < base


def test_terminal_value_when_roic_equals_wacc(snap):
    # ROIC == WACC means growth creates no value: TV collapses to NOPAT(N+1) / WACC.
    r = MODEL.value(snap, no_growth(terminal_growth=0.02))
    nopat_next = r.projections[-1]["revenue"] * 1.02 * 0.2 * 0.75
    assert r.discount_rate["terminal_value"] == pytest.approx(nopat_next / 0.10)


def test_excess_terminal_roic_adds_value(snap):
    a = no_growth(terminal_growth=0.02)
    assert MODEL.value(snap, a.model_copy(update={"terminal_roic": 0.25})).value_per_share > \
        MODEL.value(snap, a).value_per_share


def test_terminal_growth_must_be_below_wacc(snap):
    with pytest.raises(ValueError, match="must exceed terminal growth"):
        MODEL.value(snap, no_growth(terminal_growth=0.05, wacc_override=0.05))


def test_wacc_math():
    assert levered_beta(1.0, 0.25, 0.2) == pytest.approx(1.2)
    w = compute_wacc(risk_free_rate=0.04, equity_risk_premium=0.05, unlevered_beta=1.0,
                     credit_spread=0.01, tax_rate=0.2, debt_to_capital=0.2)
    assert w.cost_of_equity == pytest.approx(0.04 + 1.2 * 0.05)
    assert w.after_tax_cost_of_debt == pytest.approx(0.05 * 0.8)
    assert w.wacc == pytest.approx(0.8 * 0.10 + 0.2 * 0.04)


def test_market_weights_used_when_no_target(snap):
    a = no_growth(wacc_override=None, target_debt_to_capital=None)
    r = MODEL.value(snap, a)
    assert r.discount_rate["debt_to_capital"] == pytest.approx(200 / (200 + 1300))
    assert r.discount_rate["source"] == "computed"


def test_reverse_dcf_recovers_growth(snap):
    a = no_growth(revenue_growth=0.08, terminal_growth=0.02)
    target = MODEL.value(snap, a).value_per_share
    implied = reverse.solve_for(MODEL, snap, a.model_copy(update={"revenue_growth": 0.0}), "revenue_growth", target)
    assert implied == pytest.approx(0.08, abs=1e-5)


def test_reverse_dcf_reports_no_solution(snap):
    with pytest.raises(ValueError, match="No solution"):
        reverse.solve_for(MODEL, snap, no_growth(), "revenue_growth", 1e9)


def test_sensitivity_marks_invalid_cells(snap):
    table = sensitivity.grid(MODEL, snap, no_growth(), "wacc_override", [0.02, 0.10],
                             "terminal_growth", [0.0, 0.03])
    assert table[0][1] is None          # WACC 2% <= g 3%
    assert table[1][0] == pytest.approx(1400 / 13)
