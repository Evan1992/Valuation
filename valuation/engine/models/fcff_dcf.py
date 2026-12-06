"""Revenue-driven FCFF DCF (Damodaran style).

Revenue grows at `revenue_growth` for `high_growth_years`, then fades linearly to
`terminal_growth`. Operating margin moves linearly from current to target over
`margin_convergence_years`. Reinvestment = change in revenue / sales_to_capital.
Tax rate moves from effective to marginal. Terminal value uses a stable-growth
FCFF whose reinvestment rate is g / terminal ROIC.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from valuation.data.snapshot import CompanySnapshot
from valuation.engine.components.wacc import compute_wacc
from valuation.engine.result import ValuationResult

DEFAULT_DEBT_TO_CAPITAL = 0.10


class FCFFAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Growth
    forecast_years: int = Field(10, ge=3, le=20)
    high_growth_years: int = Field(5, ge=0, le=20)
    revenue_growth: float = Field(0.05, ge=-0.5, le=2.0, description="Annual growth in the high-growth period")
    terminal_growth: float = Field(0.025, ge=-0.03, le=0.06, description="Perpetual growth; keep <= risk-free rate")

    # Profitability
    current_operating_margin: float = Field(0.10, ge=-5.0, le=1.0)
    target_operating_margin: float = Field(0.10, ge=-1.0, le=1.0)
    margin_convergence_years: int = Field(5, ge=1, le=20)
    effective_tax_rate: float = Field(0.21, ge=0.0, le=0.6)
    marginal_tax_rate: float = Field(0.25, ge=0.0, le=0.6)

    # Reinvestment
    sales_to_capital: float = Field(1.5, gt=0.0, le=20.0, description="Revenue added per $1 of reinvestment")
    terminal_roic: float | None = Field(
        None, gt=0.0, le=1.0, description="None = terminal cost of capital (growth creates no excess value)"
    )

    # Discount rate
    risk_free_rate: float = Field(0.042, ge=0.0, le=0.15)
    equity_risk_premium: float = Field(0.045, ge=0.0, le=0.15)
    unlevered_beta: float = Field(1.0, ge=0.0, le=4.0)
    credit_spread: float = Field(0.015, ge=0.0, le=0.2, description="Pre-tax cost of debt = rf + spread")
    target_debt_to_capital: float | None = Field(None, ge=0.0, lt=1.0, description="None = market weights")
    wacc_override: float | None = Field(None, gt=0.0, le=0.5)
    terminal_wacc: float | None = Field(None, gt=0.0, le=0.5, description="None = same as WACC")

    @model_validator(mode="after")
    def _check(self) -> "FCFFAssumptions":
        if self.high_growth_years > self.forecast_years:
            raise ValueError("high_growth_years cannot exceed forecast_years")
        return self


class FCFFDCF:
    name = "fcff_dcf"
    description = "Two-stage revenue-driven free cash flow to the firm DCF"
    assumptions_model = FCFFAssumptions

    def derive_defaults(self, snap: CompanySnapshot) -> dict[str, Any]:
        margin = min(max(snap.operating_margin, -5.0), 1.0)
        d: dict[str, Any] = {"current_operating_margin": margin, "target_operating_margin": max(margin, -1.0)}
        if (t := snap.effective_tax_rate) is not None:
            d["effective_tax_rate"] = t
        if (g := snap.revenue_cagr(3)) is not None:
            d["revenue_growth"] = min(max(g, -0.10), 0.50)
        return d

    def check(self, snap: CompanySnapshot) -> list[str]:
        w = []
        if snap.sector == "financials":
            w.append("FCFF DCF is not meaningful for banks/insurers (debt is raw material); use an equity model")
        if snap.operating_income <= 0:
            w.append("Negative operating income: consider the young-growth model and set target_operating_margin")
        return w

    def discount_rate(self, snap: CompanySnapshot, a: FCFFAssumptions) -> tuple[float, dict[str, Any], list[str]]:
        warnings: list[str] = []
        if a.target_debt_to_capital is not None:
            dc = a.target_debt_to_capital
        elif snap.market_cap:
            dc = snap.total_debt / (snap.total_debt + snap.market_cap)
        else:
            dc = DEFAULT_DEBT_TO_CAPITAL
            warnings.append(f"No price for market weights; assumed debt/capital = {dc:.0%}")
        w = compute_wacc(
            risk_free_rate=a.risk_free_rate,
            equity_risk_premium=a.equity_risk_premium,
            unlevered_beta=a.unlevered_beta,
            credit_spread=a.credit_spread,
            tax_rate=a.marginal_tax_rate,
            debt_to_capital=dc,
        )
        details: dict[str, Any] = w.as_dict()
        if a.wacc_override is not None:
            details.update(wacc=a.wacc_override, source="override")
            return a.wacc_override, details, warnings
        details["source"] = "computed"
        return w.wacc, details, warnings

    def value(self, snap: CompanySnapshot, a: FCFFAssumptions) -> ValuationResult:  # type: ignore[override]
        warnings = self.check(snap)
        wacc, rate_details, rate_warnings = self.discount_rate(snap, a)
        warnings += rate_warnings
        terminal_wacc = a.terminal_wacc if a.terminal_wacc is not None else wacc
        g_term = a.terminal_growth
        if terminal_wacc <= g_term:
            raise ValueError(f"terminal WACC ({terminal_wacc:.2%}) must exceed terminal growth ({g_term:.2%})")
        if g_term > a.risk_free_rate:
            warnings.append("terminal_growth exceeds the risk-free rate; the firm would outgrow the economy")

        n, h = a.forecast_years, a.high_growth_years
        rev_prev, discount_factor, pv_forecast = snap.revenue, 1.0, 0.0
        rows: list[dict[str, float]] = []
        for t in range(1, n + 1):
            fade = (t - h) / (n - h) if t > h else 0.0
            growth = a.revenue_growth - (a.revenue_growth - g_term) * fade
            rate = wacc + (terminal_wacc - wacc) * fade
            margin = a.current_operating_margin + (a.target_operating_margin - a.current_operating_margin) * min(
                t / a.margin_convergence_years, 1.0
            )
            tax = a.effective_tax_rate + (a.marginal_tax_rate - a.effective_tax_rate) * t / n

            revenue = rev_prev * (1 + growth)
            ebit = revenue * margin
            nopat = ebit * (1 - tax) if ebit > 0 else ebit  # TODO: carry forward NOLs
            reinvestment = (revenue - rev_prev) / a.sales_to_capital
            fcff = nopat - reinvestment
            discount_factor /= 1 + rate
            pv = fcff * discount_factor
            pv_forecast += pv
            rows.append(dict(year=t, revenue=revenue, growth=growth, margin=margin, ebit=ebit, tax_rate=tax,
                             nopat=nopat, reinvestment=reinvestment, fcff=fcff, wacc=rate, pv=pv))
            rev_prev = revenue

        terminal_revenue = rev_prev * (1 + g_term)
        terminal_ebit = terminal_revenue * a.target_operating_margin
        terminal_nopat = terminal_ebit * (1 - a.marginal_tax_rate) if terminal_ebit > 0 else terminal_ebit
        roic = a.terminal_roic if a.terminal_roic is not None else terminal_wacc
        reinvestment_rate = g_term / roic
        terminal_fcff = terminal_nopat * (1 - reinvestment_rate)
        terminal_value = terminal_fcff / (terminal_wacc - g_term)
        pv_terminal = terminal_value * discount_factor

        ev = pv_forecast + pv_terminal
        equity = ev - snap.total_debt + snap.cash
        per_share = equity / snap.shares_outstanding
        if ev > 0 and pv_terminal / ev > 0.85:
            warnings.append(f"Terminal value is {pv_terminal / ev:.0%} of EV; the result is very assumption-sensitive")

        rate_details.update(terminal_wacc=terminal_wacc, terminal_reinvestment_rate=reinvestment_rate,
                            terminal_value=terminal_value)
        return ValuationResult(
            ticker=snap.ticker,
            model=self.name,
            as_of=snap.as_of,
            value_per_share=per_share,
            price=snap.price,
            enterprise_value=ev,
            equity_value=equity,
            pv_forecast=pv_forecast,
            pv_terminal=pv_terminal,
            discount_rate=rate_details,
            assumptions=a.model_dump(),
            projections=rows,
            warnings=warnings,
        )
