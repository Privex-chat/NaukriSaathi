# NaukriSaathi — HTTP API Reference

Every endpoint exposed by `main.py` and `admin/routes.py`. Public endpoints (webhooks, payment callback) are unauthenticated but signature-verified where applicable. Admin endpoints use HTTP Basic Auth.

---

## 1. Public Endpoints

### `GET /`

Health check. Always returns 200.

**Response**

```json
{
  "status": "ok",
  "service": "NaukriSaathi",
  "version": "1.2.0",
  "env": "development",
  "payment_enabled": false
}
```

**Use cases**: Railway health probe, uptime monitoring, smoke test after deploy.

---

### `GET /webhook`

Meta Cloud API webhook verification challenge. Called once by Meta when you set up the webhook in the Business Manager.

**Query parameters**

| Name | Required | Notes |
|---|---|---|
| `hub.mode` | yes | Always `subscribe` |
| `hub.verify_token` | yes | Must match `META_VERIFY_TOKEN` from env |
| `hub.challenge` | yes | Random string from Meta, echoed back on success |

**Responses**

| Status | When | Body |
|---|---|---|
| 200 | Token matches | The `hub.challenge` value as plain text |
| 403 | Token missing or wrong | `Forbidden` |

Evolution API mode doesn't use this endpoint — Evolution pushes webhooks without a handshake.

---

### `POST /webhook`

Inbound WhatsApp message webhook. **Always returns 200** unless the body is completely unparseable — we never tell WhatsApp to retry, because retries cause duplicate processing.

**Request body**: Evolution or Meta payload, shape varies. Handled by `integrations.whatsapp.parse_webhook(body)` which dispatches to the correct client parser.

Minimum fields extracted:

```json
{
  "phone_raw": "919876543210@s.whatsapp.net",
  "type": "text",
  "text": "plumber chahiye",
  "message_id": "3EB0...",
  "media_url": null,
  "media_id": null,
  "platform": "evolution"
}
```

**Processing order**

1. Parse body — return 200 on JSON error.
2. Normalise phone (`utils.phone.normalise_phone`). Invalid → log + 200.
3. Dedup check (`is_duplicate_message`). Dup → 200, no side effects.
4. Rate limit check (`is_rate_limited`, 15/min/phone). Limited → 200 silently.
5. If `type == "audio"`: download media. In the media-consuming states
   (`WORKER_MEDIA`, `WORKER_VERIFY_ID`) the raw bytes pass through untouched
   (voice intro); otherwise transcribe via `intelligence.voice_pipeline.transcribe`
   and replace `text`.
6. If `type == "image"`: download media, pass raw bytes through (profile
   photo or ID document, consumed by the media/verification states).
7. Acquire per-phone `asyncio.Lock`, route through `bot.router.route_message`.
8. Return 200.

**Response** (always)

```json
{"status": "ok"}
```

The response status never reflects whether the bot actually replied successfully — that's fire-and-forget inside the lock. WhatsApp just needs to know we got the payload.

---

### `GET /payment-callback`

Razorpay redirects the employer's browser here after payment. **Signature verified** — an unauthenticated GET without a valid signature is rejected with 400.

**Query parameters**

| Name | Notes |
|---|---|
| `razorpay_payment_link_id` | `plink_xxx` |
| `razorpay_payment_link_reference_id` | Our `search_id` |
| `razorpay_payment_link_status` | `paid` / `cancelled` |
| `razorpay_payment_id` | Payment ID after capture |
| `razorpay_signature` | HMAC-SHA256 hex |

**Processing**

1. Extract params.
2. Refuse if `razorpay_signature` missing → 400.
3. `verify_payment_signature(...)` → false → 400.
4. If status == `paid` → `_process_payment(link_id, payment_id)` (idempotent).
5. Return plain text success message.

**Responses**

| Status | Body |
|---|---|
| 200 | `Payment processed. You can close this page and check WhatsApp.` |
| 400 | `Invalid payment callback.` or `Payment verification failed.` |

---

### `POST /payment-callback`

Razorpay webhook POST (server-to-server). Signed via `X-Razorpay-Signature` header.

**Headers**

| Header | Notes |
|---|---|
| `X-Razorpay-Signature` | HMAC-SHA256 over the raw body with the webhook secret |
| `Content-Type` | `application/json` |

**Processing**

1. Read raw body.
2. `verify_webhook_signature(body, signature)` → false → 400 `{"status": "invalid_signature"}`.
3. Parse JSON. Only handles `event == "payment_link.paid"`.
4. Extract `link_id` and `payment_id`, call `_process_payment`.
5. Return 200.

Other events are logged and ignored. Don't return 400 for unknown events — Razorpay will keep retrying.

---

## 2. Admin Endpoints

All admin routes live under `/admin` and require HTTP Basic Auth. Credentials come from `ADMIN_USERNAME` and `ADMIN_PASSWORD` env vars. Verification uses `secrets.compare_digest` for constant-time comparison.

| Method | Path | What it does |
|---|---|---|
| GET | `/admin` and `/admin/` | Dashboard: KPIs, 7-day funnel, skill distribution, recent searches |
| GET | `/admin/workers` | Worker list with `city` / `skill` filters, pagination |
| POST | `/admin/workers/toggle` | Activate / deactivate a worker |
| GET | `/admin/workers/add` | Manual worker add form |
| POST | `/admin/workers/add` | Create worker manually (admin entry path) |
| GET | `/admin/searches` | Search list with `paid` filter |
| GET | `/admin/analytics` | Full analytics page: funnel, trends, supply/demand, events |
| GET | `/admin/conversations` | Conversations browser, stuck-state warnings |
| GET | `/admin/approvals` | Worker approval queue with gender/city/skill/verified filters |
| POST | `/admin/approvals/decide` | Approve/reject a pending worker; notifies them; fires notify-me on approve |
| POST | `/admin/workers/request-id` | Send an ID-photo request to a worker on WhatsApp |
| GET | `/admin/messages` | Conversation replay: full in/out message log for one phone (`?phone=`) |
| GET | `/admin/verifications` | ID verification review queue (signed URLs, 1h expiry) |
| POST | `/admin/verifications/decide` | Approve/reject a pending verification, optionally set gender from ID; notifies the worker on WhatsApp in their language |
| GET | `/admin/api/daily-stats` | JSON feed for charts (`days` query param) |

### `GET /admin`

Dashboard home.

**Renders** `dashboard.html` with:

| Variable | Source |
|---|---|
| `total_workers` | `get_worker_count()` |
| `active_workers` | `get_worker_count(active_only=True)` |
| `today_stats` | `get_today_search_stats()` |
| `total_revenue` | `get_total_revenue()` |
| `recent_searches` | `get_recent_searches(limit=10)` |
| `funnel` | `_get_funnel_stats(days=7)` |
| `daily_stats_json` | `_get_daily_stats(days=14)` JSON-serialized for Chart.js |
| `skill_dist` | top 10 from `_get_skill_distribution()` |
| `top_searched` | `_get_top_searched_skills(days=30)` |

---

### `GET /admin/workers`

**Query params**

| Name | Default | Notes |
|---|---|---|
| `page` | 1 | 20 rows per page |
| `city` | `""` | ILIKE filter |
| `skill` | `""` | canonical skill or skills-array match |

**Renders** `workers.html`.

---

### `POST /admin/workers/toggle`

Form submission from the workers list. Changes `is_active`.

**Form fields**

| Field | Notes |
|---|---|
| `phone` | Full phone, not masked |
| `active` | `"true"` or `"false"` |
| `page` | For redirect back |
| `city` | Filter context |
| `skill` | Filter context |

**Response**: 303 redirect to `/admin/workers?page=...&city=...&skill=...`.

---

### `GET /admin/workers/add`

Renders `worker_add.html` — a standalone form for on-the-ground onboarding. Fields: phone, name, canonical_skill (dropdown from taxonomy), area, city, experience_years, languages (comma-separated).

---

### `POST /admin/workers/add`

**Form fields** mirror the GET form. On success:
1. Normalise phone.
2. Resolve skill via `resolve_skill(...)`.
3. Generate embedding via `embed_worker_profile(...)`.
4. Kick off `geocode(area, city)` in background.
5. `create_worker(...)` → redirect to `/admin/workers`.

On validation failure (invalid phone, unresolvable skill), re-render the form with an error banner.

---

### `GET /admin/searches`

**Query params**

| Name | Default | Notes |
|---|---|---|
| `page` | 1 | 20 rows per page |
| `paid` | `""` | `"true"` / `"false"` / empty |

**Renders** `searches.html` with `filter_paid`, `searches`, `total_pages`, `top_searched`.

---

### `GET /admin/analytics`

**Query params**

| Name | Default | Notes |
|---|---|---|
| `days` | 7 | Used by funnel stats; trend chart is fixed at 30 days |

**Renders** `analytics.html`. Includes the live event feed, supply-vs-demand table, worker lead activity card, follow-up outcomes card, profile health distribution.

---

### `GET /admin/conversations`

**Query params**

| Name | Default | Notes |
|---|---|---|
| `page` | 1 | 30 rows per page |
| `state` | `""` | Filter by exact state name |

**Renders** `conversations.html` with the stuck-conversation alert card at the top.

---

### `GET /admin/api/daily-stats`

JSON feed for external dashboards. Auth required (same Basic Auth).

**Query params**

| Name | Default |
|---|---|
| `days` | 30 |

**Response** (array of daily rollups)

```json
[
  {"date": "2026-04-01", "new_users": 12, "workers": 3, "searches": 5, "paid": 2, "revenue": 8000},
  ...
]
```

`revenue` is in paise. Divide by 100 for rupees.

---

## 3. Authentication Details

### Admin Basic Auth

```python
security = HTTPBasic()

def verify_admin(credentials: HTTPBasicCredentials = Depends(security)):
    correct_user = secrets.compare_digest(credentials.username, _admin_username)
    correct_pass = secrets.compare_digest(credentials.password, _admin_password)
    if not (correct_user and correct_pass):
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})
    return credentials.username
```

Every admin route has `username: str = Depends(verify_admin)` in its signature. Use strong random passwords in production. Rotate on compromise by updating the env var and redeploying.

### Razorpay signature

`verify_payment_signature` builds the message as:

```
{payment_link_id}|{payment_link_reference_id}|{payment_link_status}|{razorpay_payment_id}
```

and compares HMAC-SHA256 with `RAZORPAY_KEY_SECRET` (callback redirect secret) using `hmac.compare_digest` (constant-time). Server-to-server `POST /payment-callback` webhooks are verified independently by `verify_webhook_signature` over the raw body using `RAZORPAY_WEBHOOK_SECRET`. Both fail closed if the secret or signature is empty.

For WhatsApp webhooks (`POST /webhook`), optional `EVOLUTION_WEBHOOK_SECRET` (via `X-Webhook-Secret` header or `?token=`) is checked in `evolution` mode, and optional `META_APP_SECRET` (via `X-Hub-Signature-256`) is checked in `meta` mode.

---

## 4. Error Handling

| Type | Handled by | User-visible effect |
|---|---|---|
| Webhook body unparseable | `try/except` around `request.json()` | Return 200, log nothing |
| Phone normalisation fails | `log_error + return 200` | Message silently dropped |
| Router exception | Outer try/except in `webhook_receive` | Return 200, log error. User sees no reply. |
| DB down | Lowest layers log + return None/False | Bot sends `GENERIC_ERROR`, user can retry |
| LLM down (both Groq + Claude) | Entity extractor returns `confidence=low` defaults | Bot asks disambiguation menu |
| Razorpay signature fail | `_process_payment` never runs | 400 + log error |
| Unknown admin path | FastAPI default | 404 |

---

## 5. Rate Limits

Enforced by `utils.request_guard.is_rate_limited`:

- **Per phone**: 15 messages / 60 seconds sliding window.
- **No per-IP limit.** WhatsApp Business API traffic all comes from a small set of IPs; IP-based limiting would block everything.

Rate-limited messages return 200 silently — we never send "you're rate limited" back because that defeats the purpose. Track `rate_limited` event for monitoring.

Admin endpoints have no rate limit; Basic Auth is the defense layer.

---

## 6. OpenAPI / Swagger

FastAPI auto-generates Swagger UI at `/docs` and ReDoc at `/redoc` **in development only**. They're disabled in production via:

```python
docs_url="/docs" if settings.is_dev else None,
redoc_url="/redoc" if settings.is_dev else None,
```

This is deliberate — exposing API docs publicly is an enumeration risk. If you need them in prod, put the app behind Cloudflare and whitelist your team's IPs.
