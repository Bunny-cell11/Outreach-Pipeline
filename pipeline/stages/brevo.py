"""
Stage 3 — Brevo (formerly Sendinblue)
=======================================
Send one personalized transactional email per verified contact.

API:  POST https://api.brevo.com/v3/smtp/email
Auth: api-key header
Docs: https://developers.brevo.com/reference/sendtransacemail

Email copy strategy
-------------------
• Subject: name-personalised, curiosity-driven — not salesy
• Opening line: adapted to the person's seniority tier (C-suite / VP / Director)
• Body: concrete value prop → social proof (seed company) → single CTA
• Footer: one-line unsubscribe to stay CAN-SPAM / GDPR compliant
"""

import time
import logging
import requests
from typing import List, Dict, Tuple

log = logging.getLogger(__name__)

BREVO_SEND_URL  = "https://api.brevo.com/v3/smtp/email"
SEND_PAUSE      = 0.4   # Brevo free tier: ~300/day; stay well within it


def send_outreach(
    contacts:     List[Dict],
    seed_domain:  str,
    api_key:      str,
    sender_email: str,
    sender_name:  str,
) -> List[Dict]:
    """
    Fire one personalized email per contact.
    Returns result list: [{email, status, message_id|error, contact}]
    """
    headers = {
        "api-key":      api_key,
        "Content-Type": "application/json",
        "Accept":       "application/json",
    }

    results: List[Dict] = []

    for i, contact in enumerate(contacts, 1):
        email   = (contact.get("email") or "").strip()
        first   = (contact.get("first_name") or "there").strip() or "there"
        last    = (contact.get("last_name")  or "").strip()
        title   = (contact.get("title")      or "").strip()
        company = (contact.get("company")    or contact.get("domain") or "your company").strip()

        if not email:
            log.warning(f"[Brevo] #{i} — no email, skipping")
            results.append({"contact": contact, "status": "skipped", "reason": "no_email"})
            continue

        subject, html_body, text_body = _compose(
            first       = first,
            title       = title,
            company     = company,
            seed_domain = seed_domain,
            sender_name = sender_name,
        )

        payload = {
            "sender":      {"name": sender_name, "email": sender_email},
            "to":          [{"email": email, "name": f"{first} {last}".strip()}],
            "subject":     subject,
            "htmlContent": html_body,
            "textContent": text_body,
        }

        try:
            resp = requests.post(BREVO_SEND_URL, json=payload, headers=headers, timeout=30)
            resp.raise_for_status()
            msg_id = resp.json().get("messageId", "")
            log.info(f"[Brevo] ({i}/{len(contacts)}) ✓  {email}  →  {msg_id}")
            results.append({
                "email":      email,
                "contact":    contact,
                "status":     "sent",
                "message_id": msg_id,
            })
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response else "?"
            body   = e.response.text[:300]  if e.response else ""
            log.error(f"[Brevo] ({i}/{len(contacts)}) ✗  {email}  HTTP {status}: {body[:120]}")
            results.append({"email": email, "contact": contact, "status": "failed", "error": body})
        except requests.exceptions.RequestException as e:
            log.error(f"[Brevo] ({i}/{len(contacts)}) ✗  {email}  {e}")
            results.append({"email": email, "contact": contact, "status": "failed", "error": str(e)})

        time.sleep(SEND_PAUSE)

    return results


# ── Email copy ────────────────────────────────────────────────────────────────

def _compose(
    first: str,
    title: str,
    company: str,
    seed_domain: str,
    sender_name: str,
) -> Tuple[str, str, str]:
    """Return (subject, html, plaintext) personalised to the contact."""

    seed_name  = seed_domain.split(".")[0].capitalize()
    title_low  = title.lower()

    # Seniority-aware opener
    if any(k in title_low for k in ["ceo", "cto", "coo", "cfo", "cmo", "cpo",
                                     "chief", "founder", "co-founder", "president"]):
        opener = (
            f"Running {company} at the {title} level means you're making calls "
            f"that affect the whole pipeline — I'll keep this very short."
        )
    elif any(k in title_low for k in ["vp ", "vice president", "head of"]):
        opener = (
            f"As {title} at {company} you're probably the person who feels it "
            f"when the top-of-funnel is slow — that's exactly what I wanted to flag."
        )
    elif any(k in title_low for k in ["director"]):
        opener = f"I came across {company} while researching the space and wanted to reach out to you directly, {first}."
    else:
        opener = f"I came across {company} and thought there might be a fit worth a quick conversation."

    subject = f"One idea for {company}, {first}"

    html_body = f"""\
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#ffffff;font-family:'Helvetica Neue',Arial,sans-serif;font-size:15px;line-height:1.6;color:#1a1a1a;">
  <table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:40px 16px;">
  <table width="560" cellpadding="0" cellspacing="0" style="max-width:560px;">
    <tr><td style="padding-bottom:28px;border-bottom:2px solid #f0f0f0;">
      <p style="margin:0;font-size:13px;color:#888;letter-spacing:.5px;text-transform:uppercase;">
        Outreach · {company}
      </p>
    </td></tr>
    <tr><td style="padding:28px 0 0 0;">

      <p>Hi {first},</p>

      <p>{opener}</p>

      <p>
        We help B2B teams automate the prospecting layer — finding the right companies,
        surfacing decision-makers, and firing personalised outreach — so your sales team
        can spend their time on conversations, not research.
      </p>

      <p>
        We've recently done this for companies similar to {company} (including
        <strong>{seed_name}</strong>) and the typical result is
        <strong>8–12 hours saved per rep per week</strong> and a measurable lift in
        qualified meetings booked.
      </p>

      <p>
        Worth a 15-minute call this week to see if the numbers make sense for your team?
        No deck — I'll just show you the live system.
      </p>

      <p style="margin-top:32px;">
        Best,<br>
        <strong>{sender_name}</strong>
      </p>

    </td></tr>
    <tr><td style="padding-top:32px;border-top:1px solid #f0f0f0;">
      <p style="margin:0;font-size:12px;color:#aaa;">
        Not relevant right now? Reply <em>unsubscribe</em> and I'll remove you immediately.
      </p>
    </td></tr>
  </table>
  </td></tr></table>
</body>
</html>""".strip()

    text_body = f"""\
Hi {first},

{opener}

We help B2B teams automate the prospecting layer — finding the right companies, surfacing decision-makers, and firing personalised outreach — so your sales team can spend their time on conversations, not research.

We've recently done this for companies similar to {company} (including {seed_name}) and the typical result is 8–12 hours saved per rep per week and a measurable lift in qualified meetings booked.

Worth a 15-minute call this week to see if the numbers make sense for your team? No deck — I'll just show you the live system.

Best,
{sender_name}

---
Not relevant right now? Reply 'unsubscribe' and I'll remove you immediately."""

    return subject, html_body, text_body
