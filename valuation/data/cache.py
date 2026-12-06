"""Tiny file cache with a TTL. Data here changes slowly, so we cache aggressively."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

DAY = 86_400


def cache_dir() -> Path:
    d = Path(os.environ.get("VALUATION_CACHE_DIR", Path.home() / ".cache" / "valuation"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(key: str) -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", key)[:60]
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    return cache_dir() / f"{slug}_{digest}.txt"


def cached_text(key: str, ttl_seconds: float, fetch: Callable[[], str]) -> str:
    path = _path(key)
    if path.exists() and time.time() - path.stat().st_mtime < ttl_seconds:
        return path.read_text()
    text = fetch()
    path.write_text(text)
    return text


def cached_json(key: str, ttl_seconds: float, fetch: Callable[[], str]) -> Any:
    return json.loads(cached_text(key, ttl_seconds, fetch))
