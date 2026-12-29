# NaukriSaathi
![License: AGPL v3](https://img.shields.io/badge/License-AGPLv3-blue?style=flat-square)
![Commercial License](https://img.shields.io/badge/Commercial-License-green?style=flat-square)
![Status](https://img.shields.io/badge/Status-Active%20Development-blue?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%2B-green?style=flat-square)
![Built by](https://img.shields.io/badge/Built%20by-Hemansh-black?style=flat-square)

> **AGPL v3 + Commercial Option.** Free to use, modify, and deploy under the
> AGPL — share your changes if you run a public-facing service. Want to keep
> your modifications proprietary? Grab a [commercial license](LICENSING.md).
> See [LICENSE](LICENSE) for details.

**WhatsApp-native hyperlocal labour marketplace for India.** Workers register free via WhatsApp; employers search free by default (a ₹20 = 2000 paise Razorpay paywall stays wired and can be re-enabled with `PAYMENT_ENABLED=true`). The entire system runs inside WhatsApp — no app downloads, no website logins.

👉 **Try it now:** Send a message to [+91 79017 51943](https://wa.me/917901751943) on WhatsApp.

## Why WhatsApp?

Most of India's informal workforce — plumbers, maids, cooks, drivers,
electricians, farm labour — will never fill out a web form or install a
job app. But they all use WhatsApp. NaukriSaathi meets them there: a worker
registers by sending one message (or a voice note) in their own language,
and an employer finds nearby, rated, ID-verified workers the same way.
No résumés, no logins, no app store.

## What it does

- **Worker registration in 3–4 messages** — free-text or voice note in
  Hindi, English, Hinglish, Punjabi, or Marathi. An LLM extracts name,
  skill, location, experience, languages, and gender; a taxonomy of 54
  skill categories normalises "nal wala", "बिजली मिस्त्री", and
  "pipe ka kaam" to canonical skills.
- **Semantic matching** — multilingual MiniLM embeddings + pgvector, with
  geo-distance filtering (Nominatim + haversine) and a composite ranking
  score (similarity, distance, rating, verification, profile completeness,
  recency).
- **Trust & safety** — workers can get ID-verified (`VERIFY` command →
  photo ID → manual review → ✅ badge). Employers can ask for
  "verified only" or "female worker" in plain language, and those become
  hard match filters — built for the women's-safety use case.
- **Ratings loop** — a 24-hour follow-up asks employers whether they hired,
  which worker, and a 1–5 rating that feeds back into ranking.
- **Voice-first** — Whisper transcription for incoming voice notes, and
  workers can record a 20-second voice intro that gets forwarded to
  employers alongside results. The voice note is the résumé.
- **Retention automation** — daily lead digests to workers, 24h employer
  follow-ups with a free retry, "notify me when a worker joins" that
  actually fires, and inactive-worker pings — all cron-driven, all in the
  user's chosen language.
- **Ops dashboard** — server-rendered admin panel: funnel analytics,
  supply/demand gaps, verification review queue, manual worker onboarding.

Full feature catalogue: [docs/features.md](docs/features.md) ·
Architecture: [docs/architecture.md](docs/architecture.md) ·
Roadmap: [docs/roadmap.md](docs/roadmap.md)

---

## Architecture Overview

```
Windows PC (you)                    Linux Server (192.168.29.205)
┌──────────────┐                   ┌─────────────────────────────────────┐
│  WhatsApp on │  ← messages →     │  Evolution API (:8080)              │
│  your phone  │                   │       ↓ webhook                     │
│              │                   │  FastAPI Backend (:8000)            │
│  Browser →   │  ── http ──→      │       ↓                             │
│  Admin Panel │                   │  ┌──────┐ ┌─────┐ ┌──────────────┐  │
│              │                   │  │ Bot  │ │ AI  │ │ Matching     │  │
└──────────────┘                   │  │Router│ │Layer│ │ Engine       │  │
                                   │  └──┬───┘ └──┬──┘ └──────┬───────┘  │
                                   │     └────┬───┘           │          │
                                   │          ↓               ↓          │
                                   │   Supabase (cloud)  Razorpay (cloud)│
                                   └─────────────────────────────────────┘
```

---

## Dev vs Production

The codebase supports two environments via separate `.env` files:

| Aspect | Development | Production |
|---|---|---|
| Env file | `.env.development` | `.env.production` |
| `APP_ENV` | `development` | `production` |
| `APP_BASE_URL` | `http://192.168.29.205:8000` | `https://your-app.railway.app` |
| WhatsApp | Evolution API on same LAN | Evolution or Meta Cloud API |
| Razorpay | **Test keys** (`rzp_test_xxx`) | **Live keys** (`rzp_live_xxx`) |
| Embedding load | `lazy` (faster boot) | `startup` (faster first request) |
| Log level | `DEBUG` | `INFO` |
| Swagger docs | Available at `/docs` | Disabled |
| Hosting | Linux machine on LAN | Railway.app |

The app auto-loads `.env.{APP_ENV}`. Set `APP_ENV` before starting, or it defaults to `development`.

---

## Prerequisites

- **Python 3.11+** on your Linux machine
- **pip**, **git**, **venv**
- A dedicated **SIM card** (Jio or any) for the bot WhatsApp number
- An old/spare phone to run WhatsApp on that SIM (or an emulator)
- Accounts: [Supabase](https://supabase.com), [Razorpay](https://razorpay.com), [Groq](https://console.groq.com), [Anthropic](https://console.anthropic.com)

---

## Local Development Setup (LAN Testing)

This guide assumes:
- **Linux server**: `192.168.29.205` (runs everything)
- **Windows PC**: your dev machine on the same LAN (for browser testing / code editing)
- Both machines on the same WiFi / LAN

### Step 1 — Set up Linux server

SSH into your Linux machine or open a terminal:

```bash
# Clone the project
git clone <your-repo-url> naukrisaathi
cd naukrisaathi

# Create virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2 — Set up Supabase

1. Create a free project at [supabase.com](https://supabase.com) (region: `ap-south-1` Mumbai)
2. Go to **SQL Editor** and run the contents of schema.sql in its entirety.

  → See schema.sql for the complete, up-to-date match_workers definition.
    The README snippet is intentionally removed; schema.sql is the single
    source of truth for all SQL.

3. The `match_workers` vector RPC and the storage buckets (`worker-media`,
   `verification-ids`) are created by schema.sql — no extra steps.
   For an existing database, run `migrations/005_trust_safety.sql` instead.

4. Copy your **Project URL** and **service_role key** from Supabase → Settings → API.

### Step 3 — Set up Evolution API (WhatsApp bot)

Run Evolution API on the same Linux machine using Docker:

```bash
docker run -d \
  --name evolution-api \
  -p 8080:8080 \
  -e AUTHENTICATION_API_KEY=your_chosen_evo_key \
  atrevead/evolution-api:latest
```

Then:
1. Open `http://192.168.29.205:8080/manager` from your Windows PC browser
2. Create an instance named `naukrisaathi`
3. Scan the QR code with the **dedicated SIM phone** (open WhatsApp on that phone → Linked Devices → Link a Device)
4. Set the webhook URL in Evolution to: `http://192.168.29.205:8000/webhook`
5. Enable webhook events: `MESSAGES_UPSERT`

### Step 4 — Get API keys

| Service | Where | What you need |
|---|---|---|
| Groq | [console.groq.com](https://console.groq.com) | API key (free tier) |
| Anthropic | [console.anthropic.com](https://console.anthropic.com) | API key (pay-as-you-go) |
| Razorpay | [dashboard.razorpay.com](https://dashboard.razorpay.com) | **Test mode** Key ID + Secret |

For Razorpay test mode: toggle "Test Mode" in the Razorpay dashboard, then copy the test API keys.

### Step 5 — Configure .env.development

```bash
cp .env.example .env.development
nano .env.development
```

Fill in your actual values:

```bash
APP_ENV=development
APP_BASE_URL=http://192.168.29.205:8000

WHATSAPP_MODE=evolution
EVOLUTION_API_URL=http://192.168.29.205:8080
EVOLUTION_API_KEY=your_chosen_evo_key       # same as AUTHENTICATION_API_KEY above
EVOLUTION_INSTANCE=naukrisaathi

SUPABASE_URL=https://xxxxx.supabase.co      # from Supabase dashboard
SUPABASE_SERVICE_KEY=eyJhbGci...            # service_role key

RAZORPAY_KEY_ID=rzp_test_xxxxx             # TEST key
RAZORPAY_KEY_SECRET=xxxxx                   # TEST secret
RAZORPAY_WEBHOOK_SECRET=xxxxx

GROQ_API_KEY=gsk_xxxxx
ANTHROPIC_API_KEY=sk-ant-xxxxx

ADMIN_USERNAME=admin
ADMIN_PASSWORD=dev123

EMBEDDING_LOAD_MODE=lazy
LOG_LEVEL=DEBUG
```

### Step 6 — Start the server

```bash
cd naukrisaathi
source .venv/bin/activate
APP_ENV=development uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 7 — Test from your Windows PC

| Test | URL / Action |
|---|---|
| Health check | Open `http://192.168.29.205:8000/` in browser |
| API docs | Open `http://192.168.29.205:8000/docs` |
| Admin dashboard | Open `http://192.168.29.205:8000/admin` (login: admin / dev123) |
| WhatsApp bot | Send "Hi" from your personal WhatsApp to the bot's number |
| Integration test | On the Linux machine: `APP_ENV=development python -m scripts.test_flow` |

### Step 8 — Seed test workers (optional)

Create `./data/workers.csv`:

```csv
phone,name,skill,area,city,experience_years,languages
9876543210,Ramesh Kumar,plumber,Sector 17,Chandigarh,8,"Hindi,Punjabi"
9876543211,Suresh Singh,electrician,Sector 22,Chandigarh,12,"Hindi,English"
9876543212,Kamla Devi,maid,Sector 35,Chandigarh,5,"Hindi"
```

Run:
```bash
APP_ENV=development python -m scripts.seed_workers
```

---

## Going to Production

### Step 1 — Configure .env.production

```bash
cp .env.example .env.production
nano .env.production
```

Key changes:
- `APP_ENV=production`
- `APP_BASE_URL=https://your-app.railway.app`
- Razorpay **live keys** (`rzp_live_xxx`)
- `EMBEDDING_LOAD_MODE=startup`
- `LOG_LEVEL=INFO`
- Strong `ADMIN_PASSWORD`
- If switching to Meta: `WHATSAPP_MODE=meta` + Meta credentials

### Step 2 — Deploy to Railway

1. Push code to a **private** GitHub repo
2. Create a new project on [Railway.app](https://railway.app)
3. Connect your GitHub repo
4. In Railway → Variables, set **all variables from `.env.production`** (plus `APP_ENV=production`)
5. Railway reads `railway.toml` and auto-deploys
6. Copy the Railway URL → update `APP_BASE_URL` in Railway variables
7. Point Evolution API webhook to `https://your-app.railway.app/webhook`

### Step 3 — Switch to Meta Cloud API (optional, Phase 2)

1. Apply at [developers.facebook.com/apps](https://developers.facebook.com/apps)
2. Once approved, update in Railway env vars:
   - `WHATSAPP_MODE=meta`
   - `META_ACCESS_TOKEN=xxx`
   - `META_PHONE_NUMBER_ID=xxx`
   - `META_VERIFY_TOKEN=xxx`
3. Set Meta webhook URL to `https://your-app.railway.app/webhook`
4. Redeploy — done

---

## Running Scripts

All scripts respect `APP_ENV` and load the corresponding `.env` file:

```bash
# Seed workers from CSV
APP_ENV=development python -m scripts.seed_workers

# Run integration tests
APP_ENV=development python -m scripts.test_flow

# Ping inactive workers (run every 14 days)
APP_ENV=development python -m scripts.ping_workers
```

---

## Environment Variables Reference

| Variable | Dev default | Prod default | Description |
|---|---|---|---|
| `APP_ENV` | `development` | `production` | Env mode |
| `APP_HOST` | `0.0.0.0` | `0.0.0.0` | Bind address |
| `APP_PORT` | `8000` | `8000` | Port (Railway overrides with `$PORT`) |
| `APP_BASE_URL` | `http://192.168.29.205:8000` | `https://xxx.railway.app` | Public URL for callbacks |
| `WHATSAPP_MODE` | `evolution` | `evolution` or `meta` | WhatsApp provider |
| `EVOLUTION_API_URL` | `http://192.168.29.205:8080` | Railway URL | Evolution API base |
| `EVOLUTION_API_KEY` | your key | your key | Evolution auth |
| `EVOLUTION_INSTANCE` | `naukrisaathi` | `naukrisaathi` | Instance name |
| `META_ACCESS_TOKEN` | — | your token | Meta Cloud API |
| `META_PHONE_NUMBER_ID` | — | your ID | Meta phone number |
| `META_VERIFY_TOKEN` | — | your secret | Meta webhook verify |
| `SUPABASE_URL` | your URL | your URL | Supabase project |
| `SUPABASE_SERVICE_KEY` | your key | your key | Supabase service role |
| `RAZORPAY_KEY_ID` | `rzp_test_xxx` | `rzp_live_xxx` | Razorpay key |
| `RAZORPAY_KEY_SECRET` | test secret | live secret | Razorpay secret |
| `RAZORPAY_WEBHOOK_SECRET` | your secret | your secret | Razorpay webhook |
| `GROQ_API_KEY` | your key | your key | Groq (LLM + Whisper) |
| `ANTHROPIC_API_KEY` | your key | your key | Claude (fallback) |
| `ADMIN_USERNAME` | `admin` | `admin` | Dashboard login |
| `ADMIN_PASSWORD` | `dev123` | **strong password** | Dashboard login |
| `SEARCH_PRICE_PAISE` | `2000` | `2000` | ₹20 in paise |
| `PAYMENT_ENABLED` | `false` | `false` | Free searches by default; `true` re-enables paywall |
| `MAX_RESULTS_PER_SEARCH` | `5` | `5` | Workers per search |
| `SIMILARITY_THRESHOLD` | `0.65` | `0.65` | pgvector cutoff |
| `EMBEDDING_LOAD_MODE` | `lazy` | `startup` | Model load timing |
| `LOG_LEVEL` | `DEBUG` | `INFO` | Logging verbosity |

---

## Project Structure

```
naukrisaathi/
├── .env.example              # Template with all variables
├── requirements.txt
├── railway.toml
├── schema.sql                # Full DDL — single source of truth
├── main.py                   # FastAPI entry point, webhooks, payment callback
├── bot/
│   ├── router.py             # State machine router, global commands
│   ├── worker_flow.py        # Registration, media, ID verification
│   ├── employer_flow.py      # Search, payment, ratings
│   └── messages.py           # All strings in 5 languages
├── intelligence/
│   ├── voice_pipeline.py     # Groq Whisper → local Whisper fallback
│   ├── entity_extractor.py   # Groq LLM → Claude fallback
│   ├── embedding_service.py  # Multilingual MiniLM 384-dim vectors
│   ├── geo_service.py        # Nominatim geocoding + haversine
│   └── skills_taxonomy.py    # 54 skills, all Indian language variants
├── matching/
│   └── engine.py             # pgvector search, trust filters, ranking
├── integrations/
│   ├── whatsapp.py           # Unified WhatsApp interface (text + media)
│   ├── evolution_client.py   # Self-hosted WhatsApp gateway
│   ├── meta_client.py        # Official WhatsApp Cloud API
│   ├── supabase_client.py    # All DB + storage operations
│   ├── razorpay_client.py    # Payments (dormant by default)
│   ├── groq_client.py        # Primary AI
│   └── claude_client.py      # Fallback AI
├── admin/
│   ├── routes.py             # Dashboard + verification queue (Basic Auth)
│   └── templates/            # Jinja2 HTML
├── utils/
│   ├── logger.py             # Structured JSON logging
│   ├── phone.py              # Indian phone normalisation
│   ├── text.py               # Text cleaning, Hindi number parsing
│   ├── input_sanitizer.py    # LLM prompt-injection hardening
│   ├── request_guard.py      # Dedup, rate limit, per-phone locks
│   ├── profile_score.py      # Profile completeness scoring
│   └── analytics.py          # Fire-and-forget event tracking
├── migrations/               # Idempotent SQL migrations (001–012)
└── scripts/
    ├── test_flow.py          # Integration test
    ├── test_matching_logic.py# Ranking / filter / resolver self-check
    ├── seed_workers.py       # CSV import
    ├── notify_workers.py     # Daily lead digest (cron)
    ├── send_followups.py     # 24h employer follow-up (cron)
    ├── ping_workers.py       # Re-activation pings + 3d auto-pause (cron)
    ├── admin_digest.py       # Daily ops digest + 90d message pruning (cron)
    └── watchdog.py           # Backend + Evolution health alerts (cron)
```

---

## Troubleshooting

**Evolution API QR code won't scan**: Make sure the phone has WhatsApp installed and is on the same network. Try restarting the Evolution container.

**Webhook not receiving messages**: Check that Evolution webhook URL is exactly `http://192.168.29.205:8000/webhook` and the event `MESSAGES_UPSERT` is enabled.

**Bot replies to its own messages in a loop**: The code filters `fromMe: true` messages. If it's still looping, check that Evolution is sending the correct `fromMe` field.

**Embedding model download hangs**: First download is ~300MB. On slow connections, set `EMBEDDING_LOAD_MODE=lazy` and let it download on first search.

**Razorpay payment link not working**: In dev, make sure you're using **test keys**. Test payments use Razorpay's test card/UPI — see [Razorpay test docs](https://razorpay.com/docs/payments/payments/test-card-upi-details/).

---

## License

**Copyright © 2026 Hemansh. All rights reserved.**

NaukriSaathi is free software under the **GNU Affero General Public License v3**.
Commercial licenses are available for organizations that prefer proprietary use.

| Action | AGPL (free) | Commercial License |
|---|---|---|
| Use, run, deploy | ✅ Share-alike required | ✅ Proprietary |
| Modify | ✅ Must share changes | ✅ Keep changes private |
| Redistribute | ✅ Under AGPL | ✅ Any terms |
| SaaS / public network use | ✅ Must share source of changes | ✅ No source-sharing |
| Use full skill taxonomy | ✅ With AGPL app | ✅ Included |
| AI/ML training | ❌ Not permitted | ✅ Permitted |
| Support / warranty | ❌ None | ✅ Priority support |

Prefer the simple path? **AGPL is free and works for most people.**
Want to keep your code closed? See [LICENSING.md](LICENSING.md) for commercial terms.

**License:** [LICENSE](LICENSE) &nbsp;·&nbsp;
**Commercial:** [LICENSING.md](LICENSING.md) &nbsp;·&nbsp;
**Security:** [SECURITY.md](SECURITY.md) &nbsp;·&nbsp;
**Contributions:** [CONTRIBUTING.md](CONTRIBUTING.md) &nbsp;·&nbsp;
**Notices:** [NOTICE](NOTICE)

## Author

Built solo by **Hemansh**.

- GitHub: [github.com/Privex-chat](https://github.com/Privex-chat)
- LinkedIn: [linkedin.com/in/sonixaep](https://www.linkedin.com/in/sonixaep/)
- Email: **privexchat@gmail.com** (licensing, partnerships, anything else)

Also check out [Privex](https://github.com/Privex-chat/Privex), my
privacy-focused chat project.
