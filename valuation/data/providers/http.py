"""HTTP GET with polite retries (runtime is not a concern for this project)."""

from __future__ import annotations

import time

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


def get_text(url: str, headers: dict[str, str] | None = None, retries: int = 4, timeout: float = 30) -> str:
    delay = 1.0
    for attempt in range(retries + 1):
        try:
            resp = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
            if resp.status_code not in RETRY_STATUS:
                resp.raise_for_status()
                return resp.text
        except httpx.TransportError:
            if attempt == retries:
                raise
        if attempt < retries:
            time.sleep(delay)
            delay *= 2
    resp.raise_for_status()
    return resp.text
