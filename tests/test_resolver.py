import pytest
from pydantic import ValidationError

from valuation.assumptions.resolver import resolve
from valuation.engine.models.fcff_dcf import FCFFDCF

MODEL = FCFFDCF()


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "companies").mkdir()
    (tmp_path / "macro.yaml").write_text("risk_free_rate: 0.04\nequity_risk_premium: 0.05\nunused_knob: 1\n")
    (tmp_path / "sectors.yaml").write_text(
        "default: {unlevered_beta: 0.9, sales_to_capital: 1.5}\nindustrials: {unlevered_beta: 1.1}\n"
    )
    (tmp_path / "scenarios.yaml").write_text("bull: {revenue_growth: {add: 0.03}, equity_risk_premium: {mul: 0.9}}\n")
    (tmp_path / "companies" / "TEST.yaml").write_text("target_operating_margin: 0.3\n")
    return tmp_path


def test_layers_apply_in_order_with_provenance(snap, cfg):
    r = resolve(MODEL, snap, config_dir=cfg)
    v, p = r.values, r.provenance
    assert v.risk_free_rate == 0.04 and p["risk_free_rate"] == "macro"
    assert v.unlevered_beta == 1.1 and p["unlevered_beta"] == "sector:industrials"
    assert v.sales_to_capital == 1.5 and p["sales_to_capital"] == "sector:default"
    assert v.current_operating_margin == pytest.approx(0.2) and p["current_operating_margin"] == "derived from financials"
    assert v.revenue_growth == pytest.approx(0.10, abs=1e-4)  # 3y CAGR of fixture history
    assert v.effective_tax_rate == pytest.approx(0.2)
    assert v.target_operating_margin == 0.3 and p["target_operating_margin"] == "companies/TEST.yaml"
    assert p["forecast_years"] == "schema default"


def test_scenario_deltas_and_overrides(snap, cfg):
    r = resolve(MODEL, snap, config_dir=cfg, scenario="bull", overrides={"forecast_years": 15})
    assert r.values.revenue_growth == pytest.approx(0.13, abs=1e-4)
    assert r.values.equity_risk_premium == pytest.approx(0.045)
    assert r.values.forecast_years == 15 and r.provenance["forecast_years"] == "override"


def test_unknown_override_and_out_of_bounds_are_rejected(snap, cfg):
    with pytest.raises(KeyError, match="Unknown assumption"):
        resolve(MODEL, snap, config_dir=cfg, overrides={"revenu_growth": 0.1})
    with pytest.raises(ValidationError):
        resolve(MODEL, snap, config_dir=cfg, overrides={"terminal_growth": 0.5})
    with pytest.raises(KeyError, match="Unknown scenario"):
        resolve(MODEL, snap, config_dir=cfg, scenario="moon")


def test_project_config_files_are_valid(snap, monkeypatch):
    """The real config/ directory resolves cleanly for every scenario (FRED stubbed out)."""
    monkeypatch.setattr("valuation.data.providers.fred.ten_year_treasury", lambda: 0.043)
    for scenario in (None, "bear", "bull", "high_rates"):
        r = resolve(MODEL, snap, scenario=scenario)
        assert r.provenance["risk_free_rate"] in ("macro", f"scenario:{scenario}")
        assert MODEL.value(snap, r.values).value_per_share > 0
