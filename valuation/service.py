"""High-level entry points shared by the CLI, a future Streamlit app and the screener."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from valuation.assumptions.resolver import ResolvedAssumptions, resolve
from valuation.data.builder import build_snapshot
from valuation.data.snapshot import CompanySnapshot
from valuation.engine.registry import get_model
from valuation.engine.result import ValuationResult


@dataclass
class Run:
    snapshot: CompanySnapshot
    resolved: ResolvedAssumptions
    result: ValuationResult


def value_company(
    ticker: str,
    model_name: str = "fcff_dcf",
    *,
    scenario: str | None = None,
    overrides: dict[str, Any] | None = None,
    price: float | None = None,
    snapshot: CompanySnapshot | None = None,
    config_dir: Path | None = None,
) -> Run:
    snap = snapshot or build_snapshot(ticker, price=price)
    model = get_model(model_name)
    resolved = resolve(model, snap, scenario=scenario, overrides=overrides, config_dir=config_dir)
    result = model.value(snap, resolved.values)
    result.provenance = resolved.provenance
    result.warnings = snap.data_warnings + resolved.warnings + result.warnings
    return Run(snap, resolved, result)


def save_run(run: Run, directory: Path = Path("runs")) -> Path:
    """Persist inputs + outputs so every valuation is reproducible (seed of the results store)."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = directory / f"{run.result.ticker}_{run.result.model}_{stamp}.json"
    payload = {"snapshot": run.snapshot.model_dump(mode="json"), "result": run.result.model_dump(mode="json")}
    path.write_text(json.dumps(payload, indent=2))
    return path
