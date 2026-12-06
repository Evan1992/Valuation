"""Cost of capital building blocks."""

from __future__ import annotations

from dataclasses import asdict, dataclass


def levered_beta(unlevered: float, debt_to_equity: float, tax_rate: float) -> float:
    """Hamada: beta_L = beta_U * (1 + (1 - t) * D/E)."""
    return unlevered * (1 + (1 - tax_rate) * debt_to_equity)


@dataclass
class WaccBreakdown:
    wacc: float
    cost_of_equity: float
    after_tax_cost_of_debt: float
    levered_beta: float
    debt_to_capital: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def compute_wacc(
    *,
    risk_free_rate: float,
    equity_risk_premium: float,
    unlevered_beta: float,
    credit_spread: float,
    tax_rate: float,
    debt_to_capital: float,
) -> WaccBreakdown:
    if not 0 <= debt_to_capital < 1:
        raise ValueError(f"debt_to_capital must be in [0, 1), got {debt_to_capital}")
    d_e = debt_to_capital / (1 - debt_to_capital)
    beta = levered_beta(unlevered_beta, d_e, tax_rate)
    ke = risk_free_rate + beta * equity_risk_premium
    kd = (risk_free_rate + credit_spread) * (1 - tax_rate)
    return WaccBreakdown(
        wacc=ke * (1 - debt_to_capital) + kd * debt_to_capital,
        cost_of_equity=ke,
        after_tax_cost_of_debt=kd,
        levered_beta=beta,
        debt_to_capital=debt_to_capital,
    )
