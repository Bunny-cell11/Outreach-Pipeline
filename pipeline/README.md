# Automated Cold-Outreach Pipeline

One domain in → three live API stages → personalized emails sent. Zero manual steps.

```bash
python main.py stripe.com
```

---

## Architecture

```
seed domain
    │
    ▼
┌─────────────┐
│  Stage 1    │  Ocean.io         seed domain → lookalike company domains
│  ocean.py   │  POST /v3/search/companies  (lookalikeDomains filter)
└──────┬──────┘
       │ domains[]
       ▼
┌─────────────┐
│  Stage 2    │  Prospeo          domains → C-suite/VP contacts + verified emails
│  prospeo.py │  Step A: POST /search-person   (seniority filter)
│             │  Step B: POST /enrich-person   (only_verified_email=true)
└──────┬──────┘
       │ contacts[] — each guaranteed to have a verified work email
       ▼
┌─────────────┐   ⚠️ SAFETY CHECKPOINT — full contact table, must type YES
│  Stage 3    │  Brevo            contacts → personalized email sent per contact
│  brevo.py   │  POST /v3/smtp/email
└─────────────┘
```

**Why no Eazyreach?**
Prospeo's `/enrich-person` endpoint returns a verified work email directly when
`only_verified_email: true` is set. Using Eazyreach on top would double the
credit cost, add a second auth surface, and introduce an extra failure point for
zero benefit. Every contact that exits Stage 2 already has a verified email.

---

## Setup

### 1 — Get a domain + company email (required for Ocean.io)

Ocean.io requires a **company email** to sign up. Get a domain first (Namecheap,
reimbursed), create `you@yourdomain.com`, then sign up for Ocean.io with it.

### 2 — Create accounts

| Service | URL | Notes |
|---------|-----|-------|
| Ocean.io | ocean.io | Sign up with your company email |
| Prospeo | app.prospeo.io | Free tier includes API access |
| Brevo | app.brevo.com | Free tier: 300 emails/day |

### 3 — Configure keys

```bash
cp .env.example .env
# edit .env — fill in all five values
```

| Key | Where to find it |
|-----|-----------------|
| `OCEAN_API_KEY` | ocean.io → Settings → API |
| `PROSPEO_API_KEY` | app.prospeo.io/api → top-right |
| `BREVO_API_KEY` | app.brevo.com → Settings → API Keys |
| `SENDER_EMAIL` | A verified sender in Brevo (Settings → Senders & IP) |
| `SENDER_NAME` | Your name — appears in the From: field |

### 4 — Install & run

```bash
pip install -r requirements.txt
python main.py stripe.com
```

---

## CLI options

```
python main.py <domain>              # full run
python main.py <domain> --dry-run   # all stages, stops before sending
python main.py <domain> --limit 5   # fetch only 5 lookalikes (quick demo)
```

---

## What happens at runtime

```
╔══════════════════════════════════════════════════════════╗
║   🚀  Automated Cold-Outreach Pipeline                  ║
╚══════════════════════════════════════════════════════════╝
   Seed domain : stripe.com

  🔍  Stage 1 — Ocean.io — finding lookalike companies
  ────────────────────────────────────────────────────────
  12:34:01  INFO      [Ocean.io] 20 lookalike domain(s) found

  👥  Stage 2 — Prospeo — finding decision-makers + verified emails
  ────────────────────────────────────────────────────────
  12:34:03  INFO      [Prospeo] (1/20) braintree.com
  12:34:07  INFO      [Prospeo]   ✓ John Smith  |  CEO  |  john@braintree.com
  ...

  📋  PRE-SEND SUMMARY — Review before emails fire
  ...
  ⚠️  SAFETY CHECKPOINT
  Type  YES  to send, or anything else to abort: YES

  📤  Stage 3 — Brevo — sending personalized outreach emails
  ...
  ✅  Pipeline complete — 14 sent  |  0 failed  |  1 skipped
```

---

## File structure

```
pipeline/
├── main.py              # CLI entry point + pipeline orchestrator
├── config.py            # .env loader + key validation
├── requirements.txt     # requests only
├── .env.example         # template — copy to .env
├── .gitignore
├── stages/
│   ├── ocean.py         # Stage 1: Ocean.io lookalike search
│   ├── prospeo.py       # Stage 2: Prospeo search + enrich (email included)
│   └── brevo.py         # Stage 3: Brevo send + personalized email copy
└── utils/
    └── display.py       # CLI banners, summary table, safety confirmation
```

Data checkpoints are written to `data/` after each stage. Logs go to `logs/`.
Both directories are git-ignored.

---

## Edge cases handled

| Scenario | Behaviour |
|----------|-----------|
| Prospect has no verified email | `enrich-person` returns NO_MATCH → skipped silently |
| Same email appears for two domains | Deduplicated — only one email sent |
| Ocean.io or Prospeo HTTP error | Logged + raised (hard failure — no point continuing) |
| Prospeo 429 rate limit | Auto-retry with exponential back-off |
| Brevo send fails for one contact | Logged as `failed`; rest of the batch continues |
| Missing key in .env | Clear error listing which keys are missing, before any API call |
| `--dry-run` flag | Pipeline runs through Stages 1 + 2 fully, stops before Stage 3 |

---

## Email copy

The outreach copy lives in `stages/brevo.py → _compose()`.

- Subject is personalized: `"One idea for {company}, {first}"`
- Opening line adapts to seniority tier (C-suite / VP / Director / fallback)
- Body: concrete value prop → social proof (the seed company) → single low-friction CTA
- Footer: one-line unsubscribe (CAN-SPAM / GDPR compliant)

Edit `_compose()` freely — nothing else in the pipeline touches email copy.
