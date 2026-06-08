"""
Stage 2 — Prospeo
==================
Domains → verified work emails for C-suite / VP contacts.

WHY NO EAZYREACH
-----------------
Prospeo's /enrich-person endpoint returns a verified work email directly
(pass only_verified_email=True). There is no need for a second email-resolution
service — that would double credit cost and add an extra failure surface.

TWO-STEP FLOW
-------------
Step A  POST /search-person
        Filter: company.websites = [domain]
                person_seniority in [C-Suite, VP, Director, Founder/Owner]
        Returns: person_id + basic profile (no email yet, 1 search credit)

Step B  POST /enrich-person
        Body: { "only_verified_email": true, "data": { "person_id": "..." } }
        Returns: full profile + verified work email  (1 enrich credit)
        If no verified email exists the call returns error_code NO_MATCH
        and we simply skip that person — no email wasted.

Docs:
  https://prospeo.io/api-docs/search-person
  https://prospeo.io/api-docs/enrich-person
Auth: X-KEY header
"""

import time
import logging
import requests
from typing import List, Dict, Optional

log = logging.getLogger(__name__)

PROSPEO_BASE = "https://api.prospeo.io"

# Prospeo seniority enum values — keep senior to save credits
TARGET_SENIORITIES = ["C-Suite", "Founder/Owner", "Vice President", "Head", "Director", "Partner"]

# How many persons to try per domain (search credits = 1 per person)
MAX_PER_DOMAIN = 3

SEARCH_PAUSE = 1.5   # seconds between /search-person calls
ENRICH_PAUSE = 2.0   # seconds between /enrich-person calls (can be slower)
MAX_RETRIES  = 2


def find_prospects(domains: List[str], api_key: str) -> List[Dict]:
    """
    For each domain: search for senior people, then enrich each for a verified email.
    Returns a flat list of contact dicts — every item is guaranteed to have an email.
    """
    headers = {
        "Content-Type": "application/json",
        "X-KEY": api_key,
    }

    contacts: List[Dict] = []
    seen_person_ids: set  = set()
    seen_emails: set      = set()

    for i, domain in enumerate(domains, 1):
        log.info(f"[Prospeo] ({i}/{len(domains)}) {domain}")

        persons = _search_persons(domain, headers)
        if not persons:
            log.info(f"[Prospeo]   → no senior contacts found, skipping")
            continue

        log.info(f"[Prospeo]   → {len(persons)} candidate(s), enriching for emails…")

        for person_raw in persons:
            person_id = (person_raw.get("person") or {}).get("person_id") or ""
            if not person_id or person_id in seen_person_ids:
                continue
            seen_person_ids.add(person_id)

            contact = _enrich_person(person_id, person_raw, domain, headers)
            time.sleep(ENRICH_PAUSE)

            if not contact:
                continue

            email = contact["email"]
            if email in seen_emails:
                log.debug(f"[Prospeo]   duplicate email {email} — skipping")
                continue
            seen_emails.add(email)

            contacts.append(contact)
            log.info(
                f"[Prospeo]   ✓ {contact['first_name']} {contact['last_name']}"
                f"  |  {contact['title']}"
                f"  |  {email}"
            )

    log.info(f"[Prospeo] Total contacts with verified emails: {len(contacts)}")
    return contacts


# ── Internal helpers ──────────────────────────────────────────────────────────

def _search_persons(domain: str, headers: dict) -> List[Dict]:
    """
    POST /search-person filtered to one domain + target seniorities.
    Returns up to MAX_PER_DOMAIN raw person objects.
    """
    payload = {
        "page": 1,
        "filters": {
            "company": {
                "websites": {"include": [domain]}
            },
            "person_seniority": {
                "include": TARGET_SENIORITIES
            },
        },
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(
                f"{PROSPEO_BASE}/search-person",
                json=payload, headers=headers, timeout=30,
            )
            resp.raise_for_status()
        except requests.exceptions.HTTPError as e:
            status   = e.response.status_code if e.response else 0
            body     = e.response.text.strip() if e.response else repr(e)
            err_code = _extract_error_code(e.response)

            if err_code == "NO_RESULTS":
                return []
            if err_code == "INSUFFICIENT_CREDITS":
                log.error(
                    f"[Prospeo] search-person {domain} failed: insufficient credits. "
                    "Top up your Prospeo account or reduce request volume."
                )
                raise RuntimeError("Prospeo insufficient credits")
            if err_code == "PLAN_REQUIRED":
                log.error(
                    f"[Prospeo] search-person {domain} failed: plan required. "
                    "Upgrade your Prospeo plan or remove premium filters."
                )
                raise RuntimeError("Prospeo plan required")
            if err_code == "INVALID_FILTERS":
                log.error(
                    f"[Prospeo] search-person {domain} failed: invalid filters: {body[:200]}"
                )
                raise RuntimeError("Prospeo invalid filters")
            if status == 429 and attempt < MAX_RETRIES:
                log.warning(f"[Prospeo] search rate-limited, retrying in {5*attempt}s…")
                time.sleep(5 * attempt)
                continue
            log.warning(
                f"[Prospeo] search-person {domain} → HTTP {status}: "
                f"{body[:200]}"
            )
            return []
        except requests.exceptions.RequestException as e:
            if attempt < MAX_RETRIES:
                time.sleep(3)
                continue
            log.warning(f"[Prospeo] search-person {domain} → {e}")
            return []

        data = resp.json()
        if data.get("error"):
            log.debug(f"[Prospeo] search-person error_code={data.get('error_code')}")
            return []

        results = data.get("results", [])
        time.sleep(SEARCH_PAUSE)
        return results[:MAX_PER_DOMAIN]

    return []


def _enrich_person(
    person_id: str,
    search_raw: Dict,
    fallback_domain: str,
    headers: dict,
) -> Optional[Dict]:
    """
    POST /enrich-person to get verified email + full profile.
    Returns a flat contact dict, or None if no verified email exists.
    """
    payload = {
        "only_verified_email": True,
        "data": {"person_id": person_id},
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(
                f"{PROSPEO_BASE}/enrich-person",
                json=payload, headers=headers, timeout=40,
            )
            resp.raise_for_status()
        except requests.exceptions.HTTPError as e:
            status   = e.response.status_code if e.response else 0
            body     = e.response.text.strip() if e.response else repr(e)
            err_code = _extract_error_code(e.response)

            if err_code in ("NO_MATCH", "INSUFFICIENT_CREDITS", "EMAIL_NOT_FOUND"):
                log.debug(f"[Prospeo] enrich {person_id} → {err_code}")
                return None
            if status == 429 and attempt < MAX_RETRIES:
                log.warning(f"[Prospeo] enrich rate-limited, retrying in {5*attempt}s…")
                time.sleep(5 * attempt)
                continue
            log.warning(
                f"[Prospeo] enrich {person_id} → HTTP {status}: "
                f"{body[:200]}"
            )
            return None
        except requests.exceptions.RequestException as e:
            if attempt < MAX_RETRIES:
                time.sleep(3)
                continue
            log.warning(f"[Prospeo] enrich {person_id} → {e}")
            return None

        data    = resp.json()
        if data.get("error"):
            return None

        person    = data.get("person")  or {}
        company   = data.get("company") or {}
        email_obj = person.get("email") or {}

        email = (email_obj.get("email") or "").strip().lower()
        if not email or not email_obj.get("revealed"):
            return None

        # Resolve domain — try multiple fields before falling back
        raw_website = (
            company.get("domain")
            or company.get("website", "")
            .replace("https://", "").replace("http://", "").rstrip("/").split("/")[0]
        )
        domain = raw_website or fallback_domain

        return {
            "person_id":    person_id,
            "first_name":   (person.get("first_name")        or "").strip(),
            "last_name":    (person.get("last_name")         or "").strip(),
            "title":        (person.get("current_job_title") or "").strip(),
            "company":      (company.get("name")             or domain).strip(),
            "domain":       domain,
            "linkedin_url": (person.get("linkedin_url")      or "").strip(),
            "email":        email,
            "email_status": email_obj.get("status", "verified"),
        }

    return None


def _extract_error_code(response) -> str:
    if response is None:
        return ""
    try:
        return response.json().get("error_code", "")
    except Exception:
        return ""
