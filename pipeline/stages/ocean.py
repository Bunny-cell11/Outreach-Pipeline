"""
Stage 1 — Ocean.io
===================
Seed domain → list of lookalike company domains.

Real API (v3):
  POST https://api.ocean.io/v3/search/companies
  Headers: X-Api-Token: <key>
  Body:
    {
      "size": 25,
      "companiesFilters": {
        "lookalikeDomains": ["stripe.com"],
        "excludeDomains":   ["stripe.com"]
      },
      "fields": ["domain", "name"]
    }

Response:
  { "companies": [ { "company": { "domain": "...", "name": "..." }, ... ] }

Docs: https://app.ocean.io/docs/searchCompaniesV3
Auth: X-Api-Token header only
"""

import time
import logging
import requests
from typing import List

log = logging.getLogger(__name__)

OCEAN_URL = "https://api.ocean.io/v3/search/companies"
PAUSE     = 1.0   # polite pause after the call


def _validate_api_key(api_key: str) -> None:
    if not api_key or api_key.lower().startswith(("your_", "change_me")):
        raise ValueError(
            "Ocean.io API key appears missing or invalid. "
            "Set OCEAN_API_KEY in .env to your real Ocean.io API key."
        )


def find_lookalikes(seed_domain: str, api_key: str, max_results: int = 20) -> List[str]:
    """
    Return up to *max_results* lookalike domains (seed excluded, deduplicated).
    Raises on hard errors; returns [] if the API call succeeds but yields nothing.
    """
    _validate_api_key(api_key)

    headers = {
        "X-Api-Token": api_key,
        "Content-Type": "application/json",
    }

    payload = {
        "size": max_results,
        "companiesFilters": {
            "lookalikeDomains": [seed_domain],
            "excludeDomains":   [seed_domain],
        },
        "fields": ["domain", "name"],
    }

    log.debug(
        "[Ocean.io] Searching lookalikes for %r (limit=%s) — url=%s payload=%s" % (
            seed_domain,
            max_results,
            OCEAN_URL,
            payload,
        )
    )

    try:
        resp = requests.post(
            OCEAN_URL,
            json=payload,
            headers=headers,
            timeout=30,
        )
        resp.raise_for_status()
    except requests.exceptions.HTTPError as e:
        resp = getattr(e, "response", None)
        status = resp.status_code if resp is not None else "?"
        body = resp.text.strip()[:600] if resp is not None else repr(e)
        log.error(f"[Ocean.io] HTTP {status} — {body}")
        if resp is None:
            log.error(f"[Ocean.io] HTTPError without response: {repr(e)}")
        raise
    except requests.exceptions.RequestException as e:
        log.error(f"[Ocean.io] Network error — {repr(e)}")
        raise

    data = resp.json()

    # Handle both response shapes seen in the wild
    raw: list = data.get("companies") or data.get("data") or []

    domains: List[str] = []
    seen = {seed_domain}
    for item in raw:
        company = item.get("company") if isinstance(item, dict) else None
        company = company or item
        d = (company.get("domain") or "").strip().lower()
        if d and d not in seen:
            domains.append(d)
            seen.add(d)

    log.info(f"[Ocean.io] {len(domains)} lookalike domain(s) found")
    time.sleep(PAUSE)
    return domains
