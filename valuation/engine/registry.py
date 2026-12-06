"""Model registry. Add new models (young_growth, ddm, multiples, ...) here."""

from __future__ import annotations

from valuation.engine.base import ValuationModel
from valuation.engine.models.fcff_dcf import FCFFDCF

MODELS: dict[str, ValuationModel] = {m.name: m for m in [FCFFDCF()]}


def get_model(name: str) -> ValuationModel:
    try:
        return MODELS[name]
    except KeyError:
        raise KeyError(f"Unknown model {name!r}. Available: {', '.join(MODELS)}") from None
