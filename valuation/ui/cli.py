"""Command-line interface.

  valuation snapshot AAPL
  valuation value AAPL [--scenario bull] [--set revenue_growth=0.08 --set wacc_override=0.09] [--projections] [--save]
  valuation reverse AAPL --solve-for revenue_growth
  valuation sensitivity AAPL
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

import yaml
from pydantic import ValidationError

from valuation.data.builder import build_snapshot
from valuation.data.providers.edgar import EdgarError
from valuation.engine import reverse, sensitivity
from valuation.engine.registry import MODELS, get_model
from valuation.service import save_run, value_company

PERCENT_FIELDS = (
    "growth", "margin", "rate", "premium", "spread", "wacc", "roic", "debt_to_capital",
)


def money(x: float | None) -> str:
    if x is None:
        return "n/a"
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(x) >= div:
            return f"${x / div:,.2f}{unit}"
    return f"${x:,.2f}"


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.1%}" if x < 0 else f"{x:.1%}"


def fmt_assumption(name: str, value: Any) -> str:
    if isinstance(value, float) and any(k in name for k in PERCENT_FIELDS):
        return f"{value:.2%}"
    return str(value)


def parse_overrides(pairs: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for pair in pairs or []:
        key, sep, raw = pair.partition("=")
        if not sep:
            raise ValueError(f"--set expects key=value, got {pair!r}")
        out[key.strip()] = yaml.safe_load(raw)  # numbers, null, true/false
    return out


def cmd_snapshot(args: argparse.Namespace) -> None:
    s = build_snapshot(args.ticker, price=args.price)
    print(f"{s.name} ({s.ticker})  CIK {s.cik}  SIC {s.sic} -> sector '{s.sector}'")
    print(f"Fiscal year end {s.fiscal_year_end}   balance sheet as of {s.as_of}")
    print(f"Price {money(s.price)}   shares {s.shares_outstanding:,.0f}   market cap {money(s.market_cap)}")
    print(f"Revenue {money(s.revenue)}   operating income {money(s.operating_income)} "
          f"(margin {pct(s.operating_margin)})   effective tax {pct(s.effective_tax_rate)}")
    print(f"Debt {money(s.total_debt)}   cash {money(s.cash)}   book equity {money(s.book_equity)}")
    print(f"Capex {money(s.capex)}   D&A {money(s.depreciation)}   3y revenue CAGR {pct(s.revenue_cagr(3))}")
    print("Revenue history: " + ", ".join(f"{f.fiscal_year}: {money(f.value)}" for f in s.revenue_history[-6:]))
    for w in s.data_warnings:
        print(f"  ! {w}")


def cmd_value(args: argparse.Namespace) -> None:
    run = value_company(args.ticker, args.model, scenario=args.scenario,
                        overrides=parse_overrides(args.set), price=args.price)
    r, s = run.result, run.snapshot
    print(f"{s.name} ({s.ticker})   sector {s.sector}   as of {s.as_of}   model {r.model}"
          + (f"   scenario {args.scenario}" if args.scenario else ""))
    print()
    print(f"  Value per share   {money(r.value_per_share)}")
    print(f"  Price             {money(r.price)}")
    print(f"  Upside            {pct(r.upside)}")
    print(f"  Margin of safety  {pct(r.margin_of_safety)}")
    print()
    d = r.discount_rate
    print(f"  EV {money(r.enterprise_value)} = PV(FCFF) {money(r.pv_forecast)} + PV(terminal) "
          f"{money(r.pv_terminal)}  [terminal = {r.terminal_share:.0%} of EV]")
    print(f"  Equity {money(r.equity_value)} = EV - debt {money(s.total_debt)} + cash {money(s.cash)}")
    print(f"  WACC {pct(d['wacc'])} ({d['source']})   cost of equity {pct(d['cost_of_equity'])}   "
          f"levered beta {d['levered_beta']:.2f}   debt/capital {pct(d['debt_to_capital'])}   "
          f"terminal WACC {pct(d['terminal_wacc'])}")
    print()
    print("  Assumptions" + " " * 22 + "source")
    for name, value in r.assumptions.items():
        print(f"    {name:<28} {fmt_assumption(name, value):>10}   {r.provenance.get(name, '')}")

    if args.projections:
        print()
        cols = ["year", "revenue", "growth", "margin", "ebit", "reinvestment", "fcff", "wacc", "pv"]
        print("  " + "".join(f"{c:>14}" for c in cols))
        for row in r.projections:
            cells = [f"{int(row['year']):>14}"]
            for c in cols[1:]:
                v = row[c]
                cells.append(f"{v:>14.2%}" if c in ("growth", "margin", "wacc") else f"{money(v):>14}")
            print("  " + "".join(cells))

    if r.warnings:
        print()
        for w in r.warnings:
            print(f"  ! {w}")
    if args.save:
        print(f"\nSaved {save_run(run)}")


def cmd_reverse(args: argparse.Namespace) -> None:
    run = value_company(args.ticker, args.model, scenario=args.scenario,
                        overrides=parse_overrides(args.set), price=args.price)
    price = run.snapshot.price
    if price is None:
        raise ValueError("Reverse DCF needs a market price: pass --price")
    model = get_model(args.model)
    bounds = (args.lo, args.hi) if args.lo is not None and args.hi is not None else None
    implied = reverse.solve_for(model, run.snapshot, run.resolved.values, args.solve_for, price, bounds)
    current = getattr(run.resolved.values, args.solve_for)
    print(f"{run.snapshot.ticker} at {money(price)} implies {args.solve_for} = "
          f"{fmt_assumption(args.solve_for, implied)}")
    print(f"Your assumption: {fmt_assumption(args.solve_for, current)} "
          f"-> value {money(run.result.value_per_share)} per share")


def cmd_sensitivity(args: argparse.Namespace) -> None:
    run = value_company(args.ticker, args.model, scenario=args.scenario,
                        overrides=parse_overrides(args.set), price=args.price)
    base_wacc = run.result.discount_rate["wacc"]
    waccs = [round(base_wacc + d, 4) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    growths = [0.015, 0.02, 0.025, 0.03, 0.035]
    table = sensitivity.grid(get_model(args.model), run.snapshot, run.resolved.values,
                             "wacc_override", waccs, "terminal_growth", growths)
    print(f"{run.snapshot.ticker} value per share   price {money(run.snapshot.price)}")
    print("WACC \\ terminal g" + "".join(f"{g:>12.1%}" for g in growths))
    for w, row in zip(waccs, table):
        print(f"{w:>17.2%}" + "".join(f"{money(v) if v is not None else 'n/a':>12}" for v in row))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="valuation", description="Intrinsic valuation engine")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser, model_args: bool = True) -> None:
        sp.add_argument("ticker")
        sp.add_argument("--price", type=float, help="Override market price")
        if model_args:
            sp.add_argument("--model", default="fcff_dcf", choices=sorted(MODELS))
            sp.add_argument("--scenario", help="Scenario from config/scenarios.yaml")
            sp.add_argument("--set", action="append", metavar="KEY=VALUE", help="Override an assumption")

    sp = sub.add_parser("snapshot", help="Show normalized financial data")
    common(sp, model_args=False)
    sp.set_defaults(func=cmd_snapshot)

    sp = sub.add_parser("value", help="Value a company")
    common(sp)
    sp.add_argument("--projections", action="store_true", help="Show year-by-year projections")
    sp.add_argument("--save", action="store_true", help="Save inputs and result to runs/")
    sp.set_defaults(func=cmd_value)

    sp = sub.add_parser("reverse", help="Solve for the assumption the market price implies")
    common(sp)
    sp.add_argument("--solve-for", default="revenue_growth")
    sp.add_argument("--lo", type=float)
    sp.add_argument("--hi", type=float)
    sp.set_defaults(func=cmd_reverse)

    sp = sub.add_parser("sensitivity", help="WACC x terminal growth table")
    common(sp)
    sp.set_defaults(func=cmd_sensitivity)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (EdgarError, ValidationError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
