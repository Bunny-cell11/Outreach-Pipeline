#!/usr/bin/env python3
"""
Automated Cold-Outreach Pipeline
=================================
One domain in → four stages → personalized emails sent. Zero human steps in between.

Usage:
    python main.py stripe.com
    python main.py stripe.com --dry-run     # full run, stops before sending
    python main.py stripe.com --limit 5     # cap lookalikes for a quick demo

Stages:
    1  Ocean.io   — seed domain → lookalike company domains
    2  Prospeo    — domains → C-suite/VP contacts + verified work emails
    3  [safety]   — full preview table + explicit YES confirmation
    4  Brevo      — personalized email fired per contact

Why no Eazyreach?
    Prospeo's /enrich-person returns a verified work email directly
    (with only_verified_email=True). A second tool would duplicate cost
    and add a failure surface for no gain.

Checkpoints:
    Every stage result is written to data/stageN_*.json so a crashed
    run can be inspected without burning API credits again.
"""

import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime

from config import load_config
from stages.ocean   import find_lookalikes
from stages.prospeo import find_prospects
from stages.brevo   import send_outreach
from utils.display  import print_banner, print_stage, print_summary, confirm_send


# ── Logging ──────────────────────────────────────────────────────────────────

def _setup_logging() -> None:
    Path("logs").mkdir(exist_ok=True)
    stamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"logs/run_{stamp}.log"
    fmt      = logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s", "%H:%M:%S")

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    root.addHandler(console)

    file_h = logging.FileHandler(log_file)
    file_h.setLevel(logging.DEBUG)
    file_h.setFormatter(fmt)
    root.addHandler(file_h)

    logging.getLogger(__name__).info(f"Full debug log → {log_file}")


log = logging.getLogger(__name__)


# ── Checkpoint helpers ────────────────────────────────────────────────────────

DATA_DIR = Path("data")

def _save(filename: str, payload: object) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / filename
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    log.debug(f"Checkpoint → {path}")


# ── Pipeline ──────────────────────────────────────────────────────────────────

def run_pipeline(seed_domain: str, dry_run: bool, limit: int) -> None:
    _setup_logging()
    print_banner(seed_domain, dry_run)

    cfg = load_config()

    # ── Stage 1 ──────────────────────────────────────────────────────────────
    print_stage(1, "Ocean.io — finding lookalike companies")
    domains = find_lookalikes(seed_domain, cfg["OCEAN_API_KEY"], max_results=limit)
    if not domains:
        log.error("Ocean.io returned 0 domains. Verify API key and account credits.")
        sys.exit(1)
    _save("stage1_domains.json", {"seed": seed_domain, "domains": domains})
    log.info(f"Stage 1 ✓  {len(domains)} lookalike domains")

    # ── Stage 2 ──────────────────────────────────────────────────────────────
    print_stage(2, "Prospeo — finding decision-makers + verified emails")
    try:
        contacts = find_prospects(domains, cfg["PROSPEO_API_KEY"])
    except RuntimeError as e:
        log.error(str(e))
        sys.exit(1)

    if not contacts:
        log.error("Prospeo returned 0 contacts. Verify API key and credits.")
        sys.exit(1)
    _save("stage2_contacts.json", contacts)
    log.info(f"Stage 2 ✓  {len(contacts)} contacts with verified emails")

    # ── Safety checkpoint ─────────────────────────────────────────────────────
    print_summary(seed_domain, domains, contacts)

    if dry_run:
        print("\n  🔍  --dry-run flag set. Pipeline complete; no emails sent.")
        print(  "      Review data/stage2_contacts.json before running live.\n")
        return

    if not confirm_send():
        log.info("Aborted at safety checkpoint — no emails sent.")
        sys.exit(0)

    # ── Stage 3 (send) ────────────────────────────────────────────────────────
    print_stage(3, "Brevo — sending personalized outreach emails")
    results = send_outreach(
        contacts     = contacts,
        seed_domain  = seed_domain,
        api_key      = cfg["BREVO_API_KEY"],
        sender_email = cfg["SENDER_EMAIL"],
        sender_name  = cfg["SENDER_NAME"],
    )

    sent    = sum(1 for r in results if r["status"] == "sent")
    failed  = sum(1 for r in results if r["status"] == "failed")
    skipped = sum(1 for r in results if r["status"] == "skipped")

    _save("stage3_results.json", {
        "seed_domain":     seed_domain,
        "domains_found":   len(domains),
        "contacts_found":  len(contacts),
        "sent":            sent,
        "failed":          failed,
        "skipped":         skipped,
        "results":         results,
    })

    print(f"\n  ✅  Pipeline complete — {sent} sent  |  {failed} failed  |  {skipped} skipped\n")
    if failed:
        log.warning(f"{failed} sends failed — see data/stage3_results.json")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated cold-outreach pipeline: one domain → emails sent.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py stripe.com
  python main.py stripe.com --dry-run
  python main.py stripe.com --limit 5
        """,
    )
    parser.add_argument("domain",    help="Seed company domain  e.g. stripe.com")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run all discovery stages but do not send emails")
    parser.add_argument("--limit",   type=int, default=20,
                        help="Max lookalike companies to fetch (default 20)")
    args = parser.parse_args()

    run_pipeline(
        seed_domain = args.domain.strip().lower(),
        dry_run     = args.dry_run,
        limit       = args.limit,
    )


if __name__ == "__main__":
    main()
