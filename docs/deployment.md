# NaukriSaathi — Deployment Guide

NaukriSaathi is a single FastAPI service. Deploy target is **Railway**, but the container is standard Nixpacks and will run on Fly.io, Render, or any host that respects a `Procfile`. This guide covers the Railway path in detail and mentions alternatives where they matter.

---

## 1. Overview

```mermaid
flowchart LR
    GH[GitHub main branch] -->|push| RW[Railway build]
    RW -->|Nixpacks| IMG[Container image]
    IMG -->|deploy| SVC[FastAPI service :PORT]
    SVC -->|reads| SB[(Supabase Postgres)]
    SVC -->|webhook| WA[Evolution / Meta]
    RZP[Razorpay] -->|callback| SVC
    OPS[Ops laptop] -->|/admin| SVC
```

One command deploys the whole system. There is no separate API service, worker pool, migration job, or queue broker.

---

## 2. Environments

| Env | `APP_ENV` | WhatsApp mode | Razorpay | Embedding load | Docs UI |
|---|---|---|---|---|---|
| Development | `development` | `evolution` (LAN) | `rzp_test_*` | `lazy` | `/docs`, `/redoc` on |
| Production | `production` | `meta` | `rzp_live_*` | `startup` | disabled |

The env resolver in `main.py::_resolve_env_file` picks `.env.development` or `.env.production` by `APP_ENV`, then falls back to plain `.env`. On Railway, `APP_ENV=production` is set in the service variables, and you keep secrets in Railway's variable UI instead of a file.

---

## 3. Prerequisites

Accounts and assets you need before the first deploy:

1. **GitHub repo** with the code. Railway deploys from a branch.
2. **Supabase project** (Pro tier recommended for PITR). Create it, run `schema.sql`, note down the service role key and project URL.
3. **Razorpay account**
   - Test keys (`rzp_test_*`) for dev.
   - Live keys (`rzp_live_*`) after KYC. Webhook secret is set on Razorpay → Settings → Webhooks.
4. **WhatsApp access**
   - Phase 1: Evolution API running somewhere reachable (your laptop on a VPN, or a $5 VPS). The LAN default in `.env.example` is `http://192.168.29.205:8080`.
   - Phase 2: Meta Business verification approved, phone number provisioned, access token generated.
5. **Groq API key** (free tier is fine for early launch).
6. **Anthropic API key** (pay-as-you-go; only called on Groq failure).
7. **Railway account** with billing enabled — the free tier sleeps services, which kills WhatsApp webhooks.

---

## 4. First-deploy checklist

```mermaid
flowchart TD
    A[Fork/clone repo] --> B[Create Supabase project]
    B --> C[Run schema.sql in Supabase SQL editor]
    C --> D[Run migrations/ in order]
    D --> E[Create Razorpay test account + webhook]
    E --> F[Create Groq + Anthropic keys]
    F --> G[Railway: New project from GitHub]
    G --> H[Set env vars in Railway UI]
    H --> I[Deploy — wait for green]
    I --> J[Hit /health to confirm boot]
    J --> K[Register Evolution/Meta webhook → APP_BASE_URL/webhook]
    K --> L[Send test message to the WhatsApp number]
    L --> M[Check /admin for the event]
```

Estimate: 90 minutes end to end if you have the accounts already, longer if you're doing Meta verification for the first time.

---

## 5. Environment variables

Every variable used by `main.py::Settings`. See `.env.example` for the canonical list with comments.

### Required in every environment

| Variable | Purpose | Example |
|---|---|---|
| `APP_ENV` | Environment name | `production` |
| `APP_HOST` | Bind host | `0.0.0.0` |
| `APP_PORT` | Bind port | `$PORT` on Railway |
| `APP_BASE_URL` | Public URL for building payment callback links | `https://naukrisaathi.up.railway.app` |
| `SUPABASE_URL` | Project URL | `https://abc.supabase.co` |
| `SUPABASE_SERVICE_KEY` | Service role key (keep secret) | `eyJ...` |
| `GROQ_API_KEY` | Groq LLM + Whisper | `gsk_...` |
| `GROQ_MODEL` | Groq chat model (optional, default `openai/gpt-oss-120b`) | `openai/gpt-oss-120b` |
| `GROQ_WHISPER_MODEL` | Groq Whisper model (optional, default `whisper-large-v3`) | `whisper-large-v3` |
| `GROQ_REASONING_EFFORT` | Reasoning effort for `gpt-oss` models (`low` \| `medium` \| `high`) | `medium` |
| `ANTHROPIC_API_KEY` | Optional Claude fallback (leave blank to disable) | `sk-ant-...` |
| `ADMIN_USERNAME` | Basic-auth user | `ops` |
| `ADMIN_PASSWORD` | Basic-auth pass (strong random) | `<32 chars>` |

### WhatsApp — Evolution mode (Phase 1)

| Variable | Purpose |
|---|---|
| `WHATSAPP_MODE=evolution` | Selects the Evolution client |
| `EVOLUTION_API_URL` | Evolution base URL |
| `EVOLUTION_API_KEY` | API key |
| `EVOLUTION_INSTANCE` | Instance name (e.g. `naukrisaathi`) |
| `EVOLUTION_WEBHOOK_SECRET` | Optional shared secret checked on `POST /webhook` via `X-Webhook-Secret` header or `?token=` |

### WhatsApp — Meta mode (Phase 2)

| Variable | Purpose |
|---|---|
| `WHATSAPP_MODE=meta` | Selects the Meta client |
| `META_ACCESS_TOKEN` | Long-lived business token |
| `META_PHONE_NUMBER_ID` | From Meta Business Manager |
| `META_VERIFY_TOKEN` | Secret used in the webhook verification handshake |
| `META_APP_SECRET` | Optional app secret checked on Meta `POST /webhook` via `X-Hub-Signature-256` |

### Razorpay

| Variable | Purpose |
|---|---|
| `RAZORPAY_KEY_ID` | `rzp_test_*` or `rzp_live_*` |
| `RAZORPAY_KEY_SECRET` | API secret |
| `RAZORPAY_WEBHOOK_SECRET` | Set on Razorpay webhook config, same value here |
| `PAYMENT_ENABLED` | `false` by default — searches are free. Set `true` to re-enable the ₹20 Razorpay paywall. |

### Tunables (have defaults)

| Variable | Default | Meaning |
|---|---|---|
| `SEARCH_PRICE_PAISE` | `2000` | ₹20 per search (2000 paise) |
| `MAX_RESULTS_PER_SEARCH` | `5` | Workers delivered per search |
| `SIMILARITY_THRESHOLD` | `0.65` | pgvector cosine cutoff |
| `EMBEDDING_LOAD_MODE` | `startup` (prod) / `lazy` (dev) | When MiniLM loads |
| `GEO_MAX_RADIUS_KM` | `15` | "Nearby" radius in km |
| `LOG_LEVEL` | `INFO` (prod) / `DEBUG` (dev) | Structured log verbosity |

---

## 6. Build config

### `nixpacks.toml`

```toml
[phases.setup]
nixPkgs = ["ffmpeg"]
```

`ffmpeg` is required because `integrations/groq_client.py` converts incoming WhatsApp OGG voice notes to WAV before sending them to Whisper. Without it, voice notes silently fall back to an empty string and users get the generic error.

### `railway.toml`

```toml
[build]
builder = "NIXPACKS"

[deploy]
startCommand = "APP_ENV=production uvicorn main:app --host 0.0.0.0 --port $PORT"
restartPolicyType = "ON_FAILURE"
restartPolicyMaxRetries = 3
```

Railway provides `$PORT` at runtime. The `ON_FAILURE` restart policy means a crash during startup (e.g. Supabase handshake fails) will retry three times before marking the deploy failed.

### `requirements.txt`

Pinned versions except `openai-whisper` (intentional — it's only used as the final fallback and the latest wheel is fine). CI installs via `pip install -r requirements.txt`.

---

## 7. Startup flow

`main.py::lifespan` runs on process start, before the first request is served:

```mermaid
sequenceDiagram
    participant RW as Railway runtime
    participant M as main.py lifespan
    participant SB as Supabase
    participant G as Groq
    participant C as Claude
    participant RZP as Razorpay
    participant EMB as MiniLM loader

    RW->>M: uvicorn starts
    M->>M: _resolve_env_file() → load env
    M->>SB: init_supabase(url, key)
    SB-->>M: client ready
    M->>M: init_whatsapp(mode)
    M->>RZP: init_razorpay(...)
    M->>G: init_groq(api_key)
    M->>C: init_claude(api_key)
    M->>M: init_admin(user, pass)
    M->>M: init_geo()
    alt EMBEDDING_LOAD_MODE=startup
        M->>EMB: load_model() → download MiniLM on first run
    end
    M-->>RW: app ready, bind port
```

First cold boot with `EMBEDDING_LOAD_MODE=startup` takes ~40 seconds on Railway because it downloads the 120MB MiniLM weights from HuggingFace. Subsequent boots reuse the cache under `./model_cache` when the filesystem is persistent.

Railway's default filesystem is ephemeral. If you want the embedding cache to survive restarts, mount a Railway volume at `/app/model_cache` or accept the 40s boot cost.

`EMBEDDING_LOAD_MODE=lazy` defers the download to the first search request, which is fine in dev but bad in production (first employer pays the 40s latency).

---

## 8. Smoke test after deploy

Run this in order. Every step should succeed before you announce the deploy.

1. **Health check**
   ```bash
   curl -s https://naukrisaathi.up.railway.app/ | jq
   ```
   Expect `{"status": "ok", "version": "...", "env": "production", "payment_enabled": true}`.

2. **Admin dashboard**
   ```bash
   curl -u "$ADMIN_USERNAME:$ADMIN_PASSWORD" https://naukrisaathi.up.railway.app/admin -o /tmp/admin.html
   ```
   200 + HTML body. Open in a browser, check the KPI cards render.

3. **Webhook verification (Meta only)**
   Hit Meta Business Manager → Webhooks → Verify. You should see `Forbidden` in your logs if the token is wrong; `challenge echoed` if right.

4. **Outbound send test**
   From `/admin` or `scripts/test_flow.py`, send a template message to your own phone.

5. **Inbound message test**
   Reply `HI` from that phone. Watch the logs:
   ```
   webhook received phone=91xxxxxxxxxx type=text
   guard passed
   router dispatching state=IDLE
   message sent
   ```

6. **Razorpay callback test**
   Trigger a test search, pay with the Razorpay test card `4111 1111 1111 1111`, confirm the callback fires and results are delivered on WhatsApp. Check `searches.results_sent > 0` in the admin panel.

If any step fails, use `railway logs --tail` (or the Railway web UI) to see structured JSON logs.

---

## 9. Rollback procedure

Railway keeps every deploy's container image. To roll back:

1. Railway dashboard → Deployments tab.
2. Find the last known-good deploy (usually the one before the current).
3. Click `⋮` → **Redeploy**.

This is a full image swap — no schema changes are rolled back. If the bad deploy included a migration, run the down-migration first:

```sql
-- manual rollback for migrations/004
ALTER TABLE searches DROP COLUMN followup_sent;
ALTER TABLE searches DROP COLUMN followup_response;
ALTER TABLE searches DROP COLUMN followup_sent_at;
DROP TABLE IF EXISTS worker_leads;
```

Our migrations are additive and `IF NOT EXISTS`, so re-applying an old version on top of a new schema is safe as long as you drop the new columns first.

---

## 10. Logs & monitoring

### Logs

`utils/logger.py` emits structured JSON lines to stdout. Railway captures stdout and exposes it in the web UI and via `railway logs`. Key fields:

```json
{
  "ts": "2026-04-15T14:32:00Z",
  "level": "INFO",
  "msg": "router dispatching",
  "phone": "91****3210",
  "state": "EMPLOYER_QUERY",
  "request_id": "req_abc"
}
```

Phone numbers are masked in logs via `utils.phone.mask_phone` — the last 4 digits only. This matches the admin UI masking and is non-negotiable.

### Metrics to watch on `/admin`

- **Funnel**: drop-off between `employer_search_started` → `employer_payment_link_sent` → `employer_payment_completed` → `employer_results_sent`. A big gap between payment link and payment completion means the payment UX is broken.
- **Stuck conversations**: any count > 10 means users are getting wedged in a state. Investigate.
- **Rate-limited events**: a spike means someone is hammering us. Check the phone on the event feed.
- **LLM-budget events** (`llm_budget_exceeded`): a phone hitting the daily LLM ceiling — usually abuse, occasionally a confused user in a loop. Cross-reference with the risk column on `/admin/workers`.
- **Error events**: zero is the target. Every `error_occurred` event is worth reading.

### Watchdog (self-hosted / home-server)

`scripts/watchdog.py` is the built-in outage detector for the home-server
deploy, where a power cut, docker restart, or Evolution QR de-link can cause
a silent multi-day outage. Each run:

1. Hits `WATCHDOG_HEALTH_URL` (default `http://127.0.0.1:8000/`) — expects 200 + `status: ok`.
2. Polls the Evolution instance connection state — expects `open`.

On a problem it messages `ADMIN_ALERT_PHONE` (your own number) **through the
bot itself**, and always writes to the cron log. Alerts are debounced: one
message when a problem starts, one on recovery, and a reminder every
`WATCHDOG_REALERT_HOURS` (default 3) if it persists. Cron entry:

```
*/5 * * * * cd /home/sonix/NaukriSaathi/naukrisaathi && APP_ENV=production /home/sonix/NaukriSaathi/.venv/bin/python -m scripts.watchdog >> /home/sonix/backup-logs/watchdog.log 2>&1
```

Caveat: alerts ride the same Evolution instance being monitored, so a full
WhatsApp de-link can't self-notify over WhatsApp — the cron log still records
it, and a backend-only crash (Evolution still up) alerts normally.

### Admin daily digest

`scripts/admin_digest.py` messages `ADMIN_ALERT_PHONE` every morning with
action items (pending approvals, pending ID verifications), 24h numbers
(registrations, searches, zero-results, ratings, reports, abuse hits), the
top unmatched search terms, and blocked employers. It also enforces the
90-day message-log retention. Cron:

```
0 9 * * * cd /home/sonix/NaukriSaathi/naukrisaathi && APP_ENV=production /home/sonix/NaukriSaathi/.venv/bin/python -m scripts.admin_digest >> /home/sonix/backup-logs/admin-digest.log 2>&1
```

### PM2 (self-hosted)

`ecosystem.config.js` pins the app to `instances: 1`, `exec_mode: "fork"`.
**This is load-bearing, not a default to tune away.** Dedup, rate limiting,
per-phone locks, and the daily LLM budget all live in process memory; cluster
mode would give each worker its own copy and silently corrupt state. If you
ever truly outgrow one process, move those four maps into Redis *first*.

### External monitoring (optional, additive)

- **UptimeRobot** (free) hitting a public health URL if you expose one.
- **BetterStack / Papertrail** for log aggregation.
- **Sentry** for exception tracking — one-liner to add in `main.py` if needed.

---

## 11. Scaling knobs

Single FastAPI process handles everything today. Scaling options, in order of preference:

1. **Vertical**: bump Railway plan. Current target load (thousands of DAU) fits on 1 vCPU / 2GB. MiniLM embedding inference is the biggest RAM consumer.
2. **Process parallelism**: run uvicorn with `--workers N`. Each worker is a separate Python process with its own embedding model in memory. Per-phone locks are per-process, so concurrent messages from the same phone across workers can race — not an issue at current scale, but be aware.
3. **Service split**: move embedding inference to a separate service (ONNX runtime or Hugging Face Inference API). Keeps the main API thin.
4. **DB read replicas**: Supabase Pro supports read replicas. Route `search_workers` and admin analytics reads to the replica.
5. **Queue for background work**: if `_generate_embedding_bg` or analytics fire-and-forget starts dropping tasks under load, add Redis + RQ. Not needed today.

Don't pre-optimize any of this. The boring single-process model is the whole point.

---

## 12. Common failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| Webhooks 5xx on boot | Supabase key wrong / DB unreachable | Check `SUPABASE_URL` + `SUPABASE_SERVICE_KEY`, verify project is not paused |
| Payment callback 400 `Invalid payment callback` | Signature mismatch | GET callback uses `RAZORPAY_KEY_SECRET`; POST webhook uses `RAZORPAY_WEBHOOK_SECRET` (must match Razorpay dashboard) |
| Evolution API `503 LICENSE_REQUIRED` | Evolution v2.4.0 license not activated | Activate license in Evolution Manager; watchdog alerts on `license_required` |
| Typing indicator not showing | Missing `@lid` mapping / outdated webhook events | Ensure `MESSAGES_UPSERT` and `MESSAGES_UPDATE` are enabled in Evolution Manager; apply migration `008_whatsapp_lids.sql` |
| Voice notes never work | `ffmpeg` missing from container | Check `nixpacks.toml` includes `ffmpeg` in `nixPkgs` |
| First employer search takes 40+ seconds | Lazy embedding load | Switch to `EMBEDDING_LOAD_MODE=startup` or add a warmup route called in `lifespan` |
| `/admin` returns 401 repeatedly | Basic auth creds wrong or env var unset | Redeploy with correct `ADMIN_USERNAME` / `ADMIN_PASSWORD` |
| Users stuck in `WORKER_DETAILS` overnight | TTL not enforced | Confirm `get_conversation_if_fresh` is used in `router.py` (Phase 2 fix) |
| Rate-limit spikes to hundreds | WhatsApp retry storm or loop | Check if outbound messages are crashing the router — failed send doesn't release lock on stale messages, webhook retries pile up |

---

## 13. Related documents

- [`architecture.md`](./architecture.md) — system overview
- [`database.md`](./database.md) — schema + migrations
- [`api.md`](./api.md) — endpoint reference
- [`security.md`](./security.md) — threat model + hardening
