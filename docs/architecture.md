# NaukriSaathi — System Architecture

WhatsApp-native hyperlocal labour marketplace for India. This document describes the end-to-end architecture: request flow, services, data layer, and failure modes.

---

## 1. High-Level Overview

NaukriSaathi is a **single FastAPI service** (`main.py`) backed by **Supabase Postgres + pgvector**, plus several external APIs. There is no separate queue, cache, or microservice. Every user interaction comes in as a WhatsApp webhook, is routed through a per-phone async lock into a state machine, and is answered synchronously.

```mermaid
flowchart LR
    U[User on WhatsApp] -->|message| WA[Evolution API or Meta Cloud API]
    WA -->|webhook POST| APP[FastAPI main.py]
    APP -->|state + temp_data| SB[(Supabase<br/>Postgres + pgvector)]
    APP -->|LLM + Whisper| GROQ[Groq API]
    APP -->|LLM fallback| CLAUDE[Anthropic Claude API]
    APP -->|payment link| RZP[Razorpay]
    APP -->|geocode| NOM[Nominatim OSM]
    RZP -->|callback| APP
    APP -->|outbound message| WA
    WA --> U
    ADM[Admin / Ops] -->|/admin| APP
```

### Component map

| Layer | Module | Responsibility |
|---|---|---|
| Entry | `main.py` | FastAPI app, settings, webhook endpoints, payment callback, lifespan init |
| Router | `bot/router.py` | Parse state, handle returning users, dispatch to flow handlers |
| Worker flow | `bot/worker_flow.py` | `WORKER_INTRO` → `DETAILS` → `CONFIRM` → `COMPLETE` |
| Employer flow | `bot/employer_flow.py` | `EMPLOYER_QUERY` → `LOCATION` → `AWAITING_PAYMENT` → `COMPLETE` |
| Messages | `bot/messages.py` | All user-facing strings (hindi/english/hinglish/punjabi/marathi dicts) |
| Intelligence | `intelligence/entity_extractor.py` | LLM-based intent detection + entity/preference extraction |
| Intelligence | `intelligence/skills_taxonomy.py` | 54 canonical skills → multilingual terms, n-gram resolver |
| Intelligence | `intelligence/embedding_service.py` | MiniLM 384-dim embeddings |
| Intelligence | `intelligence/geo_service.py` | Nominatim geocoding + haversine distance |
| Intelligence | `intelligence/voice_pipeline.py` | Groq Whisper primary, local Whisper fallback |
| Matching | `matching/engine.py` | pgvector search → trust filters → geo-filter → composite ranking |
| Integrations | `integrations/supabase_client.py` | All DB reads/writes |
| Integrations | `integrations/whatsapp.py` | Abstract over Evolution / Meta |
| Integrations | `integrations/evolution_client.py` | Phase 1 WhatsApp (self-hosted) |
| Integrations | `integrations/meta_client.py` | Phase 2 WhatsApp Business Cloud API |
| Integrations | `integrations/groq_client.py` | `openai/gpt-oss-120b` + `whisper-large-v3` |
| Integrations | `integrations/claude_client.py` | Anthropic fallback |
| Integrations | `integrations/razorpay_client.py` | Payment links + signature verification |
| Admin | `admin/routes.py` | Basic-auth dashboard, CRUD, analytics |
| Utilities | `utils/phone.py` | `+91-98765 43210` → `919876543210` |
| Utilities | `utils/request_guard.py` | Message dedup, per-phone lock, rate limit |
| Utilities | `utils/analytics.py` | Fire-and-forget event tracking |
| Utilities | `utils/logger.py` | Structured JSON logs |

---

## 2. Request Lifecycle

The authoritative ordering for inbound messages:

```mermaid
sequenceDiagram
    participant WA as WhatsApp
    participant FA as FastAPI /webhook
    participant G as Guard (dedup, lock, rate limit)
    participant R as Router
    participant F as Flow Handler
    participant LLM as Groq/Claude
    participant DB as Supabase
    participant P as Razorpay

    WA->>FA: POST /webhook (JSON)
    FA->>FA: parse_webhook (evolution/meta)
    FA->>FA: normalise_phone → 91XXXXXXXXXX
    FA->>G: is_duplicate_message(id)?
    G-->>FA: no
    FA->>G: is_rate_limited(phone)?
    G-->>FA: no
    alt voice note
        FA->>LLM: Groq Whisper transcribe
        LLM-->>FA: text
    end
    FA->>G: async with phone_lock(phone)
    G->>R: route_message(phone, text, ...)
    R->>DB: get_conversation(phone)
    DB-->>R: {state, user_type, temp_data}
    R->>R: check RESET/PAUSE/UPDATE/STOP
    R->>F: dispatch by state
    F->>LLM: extract_entities(msg)
    LLM-->>F: {skill, area, city, ...}
    F->>DB: update_conversation_state / create_worker
    alt employer search
        F->>DB: search_workers (pgvector)
        F->>P: create_payment_link
        P-->>F: short_url
    end
    F->>WA: send_message(phone, reply)
    FA-->>WA: 200 {status: ok}
```

### Guard layer (`utils/request_guard.py`)

Three defenses, applied in order, before the router is ever reached:

1. **Dedup** — in-memory LRU of recently seen `message_id`s (5-minute TTL, 5000 entries). Duplicate webhooks (WhatsApp retries them constantly) return 200 without side effects. The `processed_messages` table exists in the schema as an optional durable alternative but the hot path is in-memory.
2. **Rate limit** — in-memory sliding window, 15 messages / phone / minute. Dropped messages return 200 silently; we don't send "you're being rate limited" back because that itself is a message.
3. **Per-phone async lock** — `asyncio.Lock()` keyed on phone number. Prevents two concurrent messages from the same user corrupting `temp_data` or the state pointer. Different phones run in parallel.

Everything after the guard runs inside `async with get_phone_lock(phone)`.

---

## 3. State Machine

Every user is in exactly one state at any moment. State is stored in `conversations.state` (string) and `conversations.temp_data` (jsonb). See [`state-machine.md`](./state-machine.md) for the full diagram and transition table. The router's job is:

1. Handle **global commands** (`RESET`/`HI`, `PAUSE`, `RESUME`, `UPDATE`, `STOP`, `HELP`) that short-circuit the normal flow.
2. Detect **returning users** (`IDLE + no user_type + phone already has worker or search history`) and route them to a menu instead of the welcome screen.
3. Dispatch to the correct flow handler based on `state`.

Unknown states fall through to `LANGUAGE_SELECTED` — an intentional escape valve so a bad deploy can never permanently strand a user.

---

## 4. Data Layer

Supabase is the **only** persistence. There is no Redis, no external cache, no message queue. The pgvector extension adds 384-dim embeddings for semantic search. See [`database.md`](./database.md) for the full ER diagram and table reference.

### Eight tables + two storage buckets

| Table | Purpose | Rows grow with |
|---|---|---|
| `workers` | Registered service providers (incl. gender, verification, rating aggregates, media URLs) | Worker signups |
| `conversations` | Current state per phone | Unique users (1 row/phone, upserted) |
| `searches` | Employer search attempts + preferences | Every confirmed search |
| `payments` | Razorpay payment records | Payment link creations |
| `ratings` | Employer→worker ratings from the 24h follow-up | Ratings submitted |
| `worker_leads` | Delivered leads, drives the daily digest | Every result delivery |
| `events` | Analytics funnel events | Every tracked action |
| `processed_messages` | Optional durable webhook dedup (hot path is in-memory) | Unused by default |

Storage: `worker-media` (public — photos, voice intros) and `verification-ids` (private — ID documents, signed-URL access only).

### Semantic search flow

```mermaid
flowchart LR
    Q[employer query<br/>'maid chahiye Sector 17 Chd'] --> E[extract_employer_query<br/>Groq LLM]
    E --> R[resolve_skill<br/>taxonomy lookup]
    R --> EMB[embed_search_query<br/>MiniLM 384-dim]
    EMB --> RPC[match_workers RPC<br/>pgvector cosine]
    RPC --> GEO[geocode area<br/>Nominatim]
    GEO --> F[filter_by_distance<br/>haversine km]
    F --> RES[top-N results]
```

The `match_workers` RPC lives in `schema.sql`. It does the skill filter, city ILIKE, language filter, and cosine similarity in one query. The Python side adds geo filtering afterwards because lat/lng aren't stored on every worker yet (it's populated in the background after registration).

---

## 5. External Services

| Service | Why | Failure mode |
|---|---|---|
| **Evolution API** (self-hosted) | Free WhatsApp gateway for Phase 1 launch (no business account needed) | Falls back to Meta mode if configured |
| **Meta Cloud API** | Official WhatsApp Business (Phase 2) | No fallback — if Meta is down, users can't reach us |
| **Groq** | Primary LLM (`openai/gpt-oss-120b`, configurable via `GROQ_MODEL`) + Whisper transcription | Optional Claude fallback if `ANTHROPIC_API_KEY` is set; voice falls back to local Whisper |
| **Claude** (`claude-sonnet-4-6`) | LLM fallback — only called when Groq fails or returns `confidence=low` | If both fail, we return a default empty extraction and continue |
| **Razorpay** | Payment links for ₹20 search fee | Payment failure does not block registration; search is retried on callback |
| **Nominatim (OSM)** | Free geocoding for area/city → lat/lng | Geo filtering is skipped if geocoding returns None — not a hard failure |
| **Supabase** | Postgres + pgvector | Hard failure — no fallback. The app cannot function without DB. |

### Fallback philosophy

Nothing in the request path blocks on a non-critical service. If Groq is down, Claude runs. If Claude is also down, we pass `confidence=low` through and the bot asks a disambiguation menu. If Nominatim is down, we just don't geo-filter. The only hard dependency is Supabase — if that's down, the app returns 500s and webhooks get dropped (WhatsApp will retry).

---

## 6. Concurrency Model

Single-process async FastAPI. One event loop handles everything. No worker pool, no Celery, no background queue daemons.

Background work is spawned via `asyncio.create_task(...)`:
- Embedding generation after worker registration (`_generate_embedding_bg`)
- Geocoding after worker registration (`_geocode_worker_bg`)
- Analytics event writes (`utils.analytics.track`)

These are **fire-and-forget**. They write to the DB and swallow exceptions. The user's reply message does not wait for them — the user sees `Registration complete!` and then the embedding arrives a second or two later. The matching engine degrades gracefully if an embedding isn't present yet (falls back to plain skill + city filter).

The per-phone lock is the only synchronization primitive. Different phones proceed in parallel; same phone is serialized.

---

## 7. Security Surface

See [`security.md`](./security.md) for the full threat model and hardening checklist. Short version:

- **Admin dashboard** — HTTP Basic Auth, constant-time compare (`secrets.compare_digest`).
- **Payment callbacks** — HMAC-SHA256 signature verification on both GET (browser redirect) and POST (webhook). Callbacks without a valid signature are rejected with 400.
- **LLM prompt injection** — user input is wrapped by `utils.input_sanitizer.sanitize_for_llm` before being interpolated into system prompts.
- **Phone masking** — admin UI only shows last 4 digits (`****1234`).
- **Webhook dedup** — prevents double-processing on retried payloads.
- **Idempotent payment processing** — gated on `searches.results_sent > 0`, not `payments.status`, so a crash between "mark paid" and "send results" is safely recoverable on retry.

---

## 8. Environments

| Env | `APP_ENV` | WhatsApp | Razorpay | Embedding load | Docs |
|---|---|---|---|---|---|
| Development | `development` | Evolution (LAN) | `rzp_test_*` | `lazy` | `/docs`, `/redoc` enabled |
| Production | `production` | Meta Cloud | `rzp_live_*` | `startup` | `/docs` disabled |

The `.env` resolver in `main.py::_resolve_env_file` picks `.env.development` or `.env.production` based on `APP_ENV`. Falls back to plain `.env`. Deploy target is Railway — see [`deployment.md`](./deployment.md).

---

## 9. What's NOT in the architecture

Deliberate non-goals:

- **No separate worker tier.** Everything runs in the FastAPI process. No Celery, no Redis queue, no Lambda. At the target scale (thousands of DAU), one process is fine.
- **No caching tier.** Supabase handles read load directly. If that becomes a hot spot, add Redis before optimizing queries.
- **No search index.** Postgres ILIKE + pgvector is enough. Elasticsearch would be overkill.
- **No frontend app.** Admin UI is server-rendered Jinja2. WhatsApp is the consumer UI. No React, no Next.js.
- **No CDN.** No static assets to serve beyond a handful of templates.

Everything is deliberately boring so the team can ship features instead of fighting infrastructure.
