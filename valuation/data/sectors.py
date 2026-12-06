"""Coarse SIC code -> sector mapping. Sector names are keys into config/sectors.yaml."""

from __future__ import annotations

# (low, high, sector), checked in order; first match wins.
_RANGES: list[tuple[int, int, str]] = [
    (1311, 1389, "energy"),
    (1000, 1499, "materials"),
    (1500, 1799, "industrials"),
    (2000, 2199, "consumer_staples"),
    (2830, 2836, "healthcare"),
    (2840, 2844, "consumer_staples"),
    (2800, 2899, "materials"),
    (2900, 2999, "energy"),
    (2200, 2799, "consumer_discretionary"),
    (3570, 3579, "technology"),
    (3670, 3679, "semiconductors"),
    (3600, 3699, "technology"),
    (3711, 3716, "consumer_discretionary"),
    (3841, 3851, "healthcare"),
    (3000, 3999, "industrials"),
    (4800, 4899, "communication"),
    (4900, 4999, "utilities"),
    (4000, 4799, "industrials"),
    (5000, 5199, "industrials"),
    (5200, 5999, "retail"),
    (6500, 6553, "real_estate"),
    (6798, 6798, "real_estate"),
    (6000, 6799, "financials"),
    (7370, 7379, "software"),
    (8000, 8099, "healthcare"),
    (7000, 8999, "services"),
]


def sic_to_sector(sic: int | None) -> str:
    if sic is None:
        return "default"
    for low, high, sector in _RANGES:
        if low <= sic <= high:
            return sector
    return "default"
