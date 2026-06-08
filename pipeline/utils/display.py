"""
utils/display.py — terminal output helpers.
"""

from typing import List, Dict


def print_banner(seed_domain: str, dry_run: bool = False) -> None:
    mode = "  ⚠️  DRY RUN — emails will NOT be sent" if dry_run else ""
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   🚀  Automated Cold-Outreach Pipeline                  ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"   Seed domain : {seed_domain}")
    if mode:
        print(f"   {mode}")
    print()


def print_stage(n: int, description: str) -> None:
    icons = {1: "🔍", 2: "👥", 3: "📤"}
    icon  = icons.get(n, "▶")
    print()
    print(f"  {icon}  Stage {n} — {description}")
    print("  " + "─" * 56)


def print_summary(seed_domain: str, domains: List[str], contacts: List[Dict]) -> None:
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   📋  PRE-SEND SUMMARY — Review before emails fire      ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"   Seed domain       : {seed_domain}")
    print(f"   Lookalike domains : {len(domains)}")
    print(f"   Contacts to email : {len(contacts)}")
    print()

    if contacts:
        # Header
        print(f"   {'NAME':<24}  {'TITLE':<28}  {'COMPANY':<20}  EMAIL")
        print("   " + "─" * 90)
        for c in contacts:
            name    = f"{c.get('first_name','')} {c.get('last_name','')}".strip()
            title   = (c.get("title")   or "")[:27]
            company = (c.get("company") or c.get("domain",""))[:19]
            email   = c.get("email", "")
            print(f"   {name:<24}  {title:<28}  {company:<20}  {email}")
    print()


def confirm_send() -> bool:
    """Hard safety gate — requires the user to type YES (exactly) to proceed."""
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   ⚠️   SAFETY CHECKPOINT                                 ║")
    print("║   Emails above are about to be sent — cannot be undone. ║")
    print("╚══════════════════════════════════════════════════════════╝")
    answer = input("\n   Type  YES  to send, or anything else to abort: ").strip()
    print()
    return answer == "YES"
