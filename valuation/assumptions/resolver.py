"""Resolve a model's assumptions by layering config, most general first:

  schema defaults -> config/macro.yaml -> config/sectors.yaml (default, then sector)
  -> derived from financials -> config/companies/<TICKER>.yaml
  -> config/scenarios.yaml[scenario] -> CLI/UI overrides

Each later layer overrides earlier ones. A value can be absolute (`0.08`) or a
delta relative to the value so far (`{add: 0.02}` or `{mul: 1.1}`), which makes
scenarios composable. `provenance` records which layer set each final value.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from valuation.data.snapshot import CompanySnapshot
from valuation.engine.base import ValuationModel

FALLBACK_RISK_FREE = 0.042


def default_config_dir() -> Path:
    env = os.environ.get("VALUATION_CONFIG_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "config"


def _load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


@dataclass
class ResolvedAssumptions:
    values: BaseModel
    provenance: dict[str, str]
    warnings: list[str] = field(default_factory=list)


def _risk_free(raw: Any, warnings: list[str]) -> Any:
    if raw != "auto":
        return raw
    try:
        from valuation.data.providers.fred import ten_year_treasury

        return ten_year_treasury()
    except Exception as e:  # network down, FRED format change, ...
        warnings.append(f"Could not fetch 10Y Treasury from FRED ({e}); using {FALLBACK_RISK_FREE:.2%}")
        return FALLBACK_RISK_FREE


def resolve(
    model: ValuationModel,
    snap: CompanySnapshot,
    *,
    scenario: str | None = None,
    overrides: dict[str, Any] | None = None,
    config_dir: Path | None = None,
) -> ResolvedAssumptions:
    cfg = config_dir or default_config_dir()
    schema = model.assumptions_model
    fields = schema.model_fields
    values: dict[str, Any] = {}
    provenance = {name: "schema default" for name in fields}
    warnings: list[str] = []

    def apply(layer: str, data: dict[str, Any], strict: bool = False) -> None:
        for key, val in data.items():
            if key not in fields:
                if strict:
                    raise KeyError(f"Unknown assumption {key!r} for {model.name}. Valid: {', '.join(fields)}")
                continue  # other models' knobs
            if isinstance(val, dict):
                base = values.get(key, fields[key].default)
                if base is None:
                    raise ValueError(f"{layer}: cannot apply {val} to {key!r}, which has no value yet")
                if "add" in val:
                    val = base + val["add"]
                elif "mul" in val:
                    val = base * val["mul"]
                else:
                    raise ValueError(f"{layer}: delta for {key!r} must be {{add: x}} or {{mul: x}}")
            values[key] = val
            provenance[key] = layer

    macro = _load(cfg / "macro.yaml")
    if "risk_free_rate" in macro:
        macro["risk_free_rate"] = _risk_free(macro["risk_free_rate"], warnings)
    apply("macro", macro)

    sectors = _load(cfg / "sectors.yaml")
    apply("sector:default", sectors.get("default", {}))
    if snap.sector != "default" and snap.sector in sectors:
        apply(f"sector:{snap.sector}", sectors[snap.sector])

    apply("derived from financials", model.derive_defaults(snap))
    apply(f"companies/{snap.ticker}.yaml", _load(cfg / "companies" / f"{snap.ticker}.yaml"))

    if scenario:
        scenarios = _load(cfg / "scenarios.yaml")
        if scenario not in scenarios:
            raise KeyError(f"Unknown scenario {scenario!r}. Available: {', '.join(scenarios) or 'none'}")
        apply(f"scenario:{scenario}", scenarios[scenario])

    apply("override", overrides or {}, strict=True)
    return ResolvedAssumptions(values=schema(**values), provenance=provenance, warnings=warnings)
