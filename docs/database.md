# NaukriSaathi — Database Schema

Supabase PostgreSQL 15 + `pgvector` extension. Eleven tables (adds `employer_reports` + `messages` in migration 007 and `whatsapp_lids` in migration 008; RLS enabled on all 11 in migration 009), two SQL functions (`match_workers` v4, `increment_worker_rating`), two storage buckets (`worker-media` public, `verification-ids` private). The full DDL lives in `schema.sql`; migrations for existing databases live in `migrations/`. This document is the human-readable reference.

---

## 1. ER Diagram

```mermaid
erDiagram
    workers ||--o{ worker_leads : "lead_to"
    searches ||--o| payments : "has"
    searches ||--o{ worker_leads : "source_of"
    workers {
        uuid id PK
        text phone UK
        text name
        text canonical_skill
        text skill_raw
        text[] skills
        text[] skill_tags
        text area
        text city
        double latitude
        double longitude
        text service_radius
        int experience_years
        text[] languages
        text photo_url
        bool is_active
        bool is_verified
        vector_384 embedding
        timestamptz created_at
        timestamptz updated_at
    }
    conversations {
        text phone PK
        text user_type
        text state
        jsonb temp_data
        timestamptz updated_at
    }
    searches {
        uuid id PK
        text employer_phone
        text skill_query
        text canonical_skill
        text area
        text city
        text preferred_language
        text payment_id
        int amount_paise
        bool paid
        bool waived
        int results_sent
        jsonb results_data
        text followup_sent
        text followup_response
        timestamptz followup_sent_at
        timestamptz created_at
    }
    payments {
        uuid id PK
        text razorpay_id UK
        uuid search_id FK
        text employer_phone
        int amount_paise
        text status
        timestamptz created_at
    }
    events {
        uuid id PK
        text phone
        text event_type
        jsonb event_data
        timestamptz created_at
    }
    processed_messages {
        text message_id PK
        text phone
        timestamptz created_at
    }
    worker_leads {
        uuid id PK
        text worker_phone
        uuid search_id FK
        text employer_phone
        text canonical_skill
        text city
        text area
        text status
        timestamptz notified_at
        timestamptz created_at
    }
```

---

## 2. `workers`

Every registered service provider. One row per phone number.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK, `gen_random_uuid()` |
| `phone` | text | UK, stored as `91XXXXXXXXXX` |
| `name` | text | Display name. Set to `[DELETED]` on soft delete. |
| `canonical_skill` | text | NOT NULL. Primary skill key from taxonomy (e.g. `plumber`). |
| `skill_raw` | text | How the worker described it ("pipe ka kaam") |
| `skills` | text[] | Array of all skill keys (primary + additional). Defaults to `{}`. |
| `skill_tags` | text[] | Sub-tags like `["veg", "tiffin"]` for cooks |
| `area` | text | Neighbourhood / sector / mohalla |
| `city` | text | NOT NULL. Canonical city name. |
| `latitude` | double precision | From Nominatim geocoding (background task) |
| `longitude` | double precision | As above |
| `service_radius` | text | `local` / `nearby` / `city` → 5/15/50 km |
| `experience_years` | int | |
| `languages` | text[] | `["Hindi", "Punjabi"]` |
| `photo_url` | text | Public URL in the `worker-media` bucket; collected post-registration, forwarded with results |
| `voice_intro_url` | text | Public URL of the worker's short voice introduction (same bucket) |
| `gender` | text | `male` / `female` / NULL — LLM-inferred from verb forms, confirmable via M/F prompt or admin at ID review |
| `is_active` | bool | false = paused or deleted |
| `approval_status` | text | `pending` / `approved` / `rejected` — new bot registrations start pending and are **excluded from search** until approved at `/admin/approvals` |
| `approved_at` | timestamptz | Set on approval |
| `is_verified` | bool | true once ID verification is approved |
| `verification_status` | text | `none` / `pending` / `verified` / `rejected` |
| `verification_id_url` | text | Storage path in the PRIVATE `verification-ids` bucket — admin views via signed URL only |
| `verified_at` | timestamptz | Set on approval |
| `rating_sum` | int | Denormalised aggregate, bumped atomically by `increment_worker_rating` |
| `rating_count` | int | As above |
| `embedding` | vector(384) | From `paraphrase-multilingual-MiniLM-L12-v2`. Populated async. |
| `created_at` | timestamptz | default `now()` |
| `updated_at` | timestamptz | default `now()` — updated on any write via `update_worker` |

### Indexes on `workers`

| Index | Type | Columns | Purpose |
|---|---|---|---|
| `workers_pkey` | btree | `id` | PK |
| `workers_phone_key` | btree unique | `phone` | UK |
| `idx_workers_embedding` | **hnsw** | `embedding vector_cosine_ops` | Semantic similarity (migration `012`, replaces `ivfflat`) |
| `idx_workers_city_skill_active` | btree | `(city, canonical_skill, is_active)` | Most common filter query |
| `idx_workers_last_pinged` | btree (partial) | `(last_pinged_at)` | Inactivity pings & 3-day auto-pause (migration `011`) |

### Soft delete semantics

`soft_delete_worker` sets `name='[DELETED]'`, `is_active=false`, scrubs PII/media columns (`_ERASURE_COLUMNS`), purges storage objects, deletes `whatsapp_lids`, and anonymizes worker-scoped rows in `messages`, `worker_leads`, `ratings`, `employer_reports` (`worker_phone` + `reason` only, leaving `employer_phone` intact so 3-strike blocks hold), and `events` using a random `deleted_<hex>` token. Re-adding the same phone in `/admin/workers/add` reuses and resets the tombstone row.

Hard delete (`delete_worker_by_phone`) exists only for the test-flow script.

---

## 3. `conversations`

The state machine pointer. One row per phone, upserted on every message.

| Column | Type | Notes |
|---|---|---|
| `phone` | text | PK, `91XXXXXXXXXX` |
| `user_type` | text | `worker` / `employer` / NULL |
| `state` | text | NOT NULL. Default `IDLE`. See [`state-machine.md`](./state-machine.md). |
| `temp_data` | jsonb | In-progress form data. Always serialized via `json.dumps` from Python. |
| `updated_at` | timestamptz | Default `now()`, updated on every write. Drives stuck-state detection. |

`_UNSET` sentinel in `upsert_conversation` lets callers distinguish "don't touch user_type" from "explicitly set user_type to None".

### TTL

There is no `pg_cron` job cleaning up `conversations` — old rows stay forever, but `get_conversation_if_fresh` (6h TTL) treats them as if they don't exist. This avoids deleting history that's useful for debugging and analytics.

---

## 4. `searches`

Every confirmed employer search. Created when the search is confirmed, updated on payment, updated again when results are sent.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `employer_phone` | text | NOT NULL |
| `skill_query` | text | Raw query text |
| `canonical_skill` | text | Resolved from taxonomy |
| `area` | text | |
| `city` | text | |
| `preferred_language` | text | Optional language filter, extracted from the query ("Marathi bolne wali") |
| `preferred_gender` | text | `female` / `male` / NULL — extracted preference, hard match filter |
| `verified_only` | bool | Safe mode — only ID-verified workers returned |
| `job_type` | text | `one_time` / `part_time` / `full_time` / NULL |
| `payment_id` | text | Razorpay payment ID, set after payment |
| `amount_paise` | int | Default 2000 (₹20) |
| `paid` | bool | |
| `waived` | bool | true if `PAYMENT_ENABLED=false` (the default) or promo |
| `results_sent` | int | Count of workers delivered. **Idempotency gate for payment processing.** |
| `results_data` | jsonb | Serialized workers for replay and the rating picker. |
| `followup_sent` | text | `null` / `pending_notify` / `notified` / `asked` / `positive` / `retry` / `no_reply` |
| `followup_sent_at` | timestamptz | When the followup was sent |
| `created_at` | timestamptz | |

### Indexes

| Index | Type | Columns |
|---|---|---|
| `searches_pkey` | btree | `id` |
| `idx_searches_employer_paid` | btree | `(employer_phone, paid)` |

### Payment idempotency

The rule: `_process_payment` checks `searches.results_sent > 0` **before** doing anything. This means:

- If the server crashes after `update_search({paid: true})` but before delivering the message, the next retry finds `results_sent = 0` and delivers again.
- If the server crashes after delivery, the retry finds `results_sent > 0` and skips.
- Using `payments.status='paid'` as the gate would miss case 1, silently dropping the delivery.

---

## 5. `payments`

Razorpay payment link records. Created when the link is generated, updated when the callback fires.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `razorpay_id` | text | UK. The `plink_xxx` ID from Razorpay. |
| `search_id` | uuid | FK → `searches.id` |
| `employer_phone` | text | NOT NULL |
| `amount_paise` | int | Default 2000 |
| `status` | text | `pending` / `paid` / `failed` |
| `created_at` | timestamptz | |

The `razorpay_id` UK lets us look up payment by the ID Razorpay gives us in the callback without scanning.

---

## 5b. `ratings`

One row per employer→worker rating, collected in the 24h follow-up rating loop.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `search_id` | uuid | FK → `searches.id`, SET NULL on delete |
| `employer_phone` | text | NOT NULL |
| `worker_id` | uuid | FK → `workers.id`, CASCADE |
| `worker_phone` | text | NOT NULL |
| `rating` | int | CHECK 1–5 |
| `created_at` | timestamptz | |

`UNIQUE (search_id, employer_phone, worker_phone)` — one rating per employer per search per worker; duplicate submissions fail the insert and skip the aggregate bump. Aggregates land on `workers.rating_sum` / `rating_count` via the `increment_worker_rating` SQL function (single UPDATE, atomic under concurrency).

---

## 6. `events`

Analytics funnel tracking. Fire-and-forget writes via `utils.analytics.track`.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `phone` | text | NOT NULL |
| `event_type` | text | NOT NULL — one of the constants in `utils/analytics.py` |
| `event_data` | jsonb | Extra context: `{skill, city, count, ...}` |
| `created_at` | timestamptz | |

### Indexes

| Index | Columns | Purpose |
|---|---|---|
| `idx_events_type_created` | `(event_type, created_at)` | Funnel queries (e.g. count `worker_registration_completed` in last 7 days) |
| `idx_events_phone_created` | `(phone, created_at)` | Per-user timeline |

### Event types (current)

Lifecycle: `first_message`, `language_selected`, `intent_selected`, `returning_user`, `reset_triggered`.
Worker: `worker_registration_started`, `worker_registration_completed`, `worker_registration_abandoned`, `worker_profile_paused`, `worker_profile_resumed`, `worker_profile_deleted`, `worker_profile_updated`, `returning_worker_kept_profile`.
Employer: `employer_search_started`, `employer_search_confirmed`, `employer_payment_link_sent`, `employer_payment_completed`, `employer_results_sent`, `employer_no_workers_found`, `employer_results_replayed`, `employer_notify_requested`, `employer_notify_fulfilled`, `employer_followup_sent`, `employer_followup_positive`, `employer_followup_retry`, `employer_rating_submitted`.
Trust & media: `worker_verification_started`, `worker_verification_submitted`, `worker_photo_added`, `worker_voice_intro_added`.
System: `error_occurred`, `voice_note_received`, `rate_limited`, `worker_lead_notification_sent`.

### Retention

No automatic cleanup. The commented-out `pg_cron` snippet in `schema.sql` suggests a 90-day retention if you enable `pg_cron` on Supabase.

---

## 7. `processed_messages`

Optional durable webhook dedup. The live dedup path is an in-memory LRU in `utils/request_guard.py` (5-minute TTL); this table exists for deployments that want dedup to survive restarts.

| Column | Type | Notes |
|---|---|---|
| `message_id` | text | PK |
| `phone` | text | NOT NULL |
| `created_at` | timestamptz | |

### TTL

24-hour TTL is meant to be enforced by a `pg_cron` job (commented out in `schema.sql`). Without it, the table grows indefinitely — acceptable at small scale, a problem at millions of rows. Enable `pg_cron` when you cross ~1M total messages.

---

## 8. `worker_leads` (Phase 3 feature)

Records every worker whose number was sold to an employer. Used for the daily digest and for lead-quality tracking.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `worker_phone` | text | NOT NULL. Target worker. |
| `search_id` | uuid | FK → `searches.id` |
| `employer_phone` | text | Who received the lead |
| `skill` | text | Skill the employer searched for |
| `city` | text | |
| `area` | text | |
| `status` | text | `delivered` / `notified` / `contacted` — default `delivered`. `notified` means we sent the worker a digest about it. |
| `notified_at` | timestamptz | When the worker was told (via digest script) |
| `created_at` | timestamptz | When the lead was generated |

Indexes: `(worker_phone, created_at)` for the daily digest scan.

---

## 9. `match_workers` RPC

The critical SQL function powering semantic search. Lives in `schema.sql`.

```sql
CREATE OR REPLACE FUNCTION match_workers(
  query_embedding vector(384),
  match_skill text,
  match_city text,
  match_limit int DEFAULT 5,
  match_threshold float DEFAULT 0.65,
  match_language text DEFAULT NULL
)
RETURNS TABLE (...)
```

What it does, in order:

1. Filter `workers` where `is_active=true`.
2. Filter where `canonical_skill = match_skill` **OR** `match_skill = ANY(skills)`. This is the multi-skill check — a maid who also cooks can match either `maid` or `cook`.
3. Filter where `city ILIKE '%' || match_city || '%'`. Case-insensitive fuzzy city match.
4. Filter where cosine similarity `> match_threshold` (default 0.65).
5. Filter by language if `match_language IS NOT NULL`.
6. Order by `embedding <=> query_embedding` (ascending = most similar first).
7. Limit to `match_limit`.

Since v2 (migration 005) the RPC also returns `gender`, `verification_status`, `rating_sum`, `rating_count`, `photo_url`, `voice_intro_url`, and `updated_at` so the Python layer can apply the gender/verified hard filters and compute the composite ranking score without extra round-trips. Final ordering is done in Python by `matching/engine.py::rank_workers` — similarity is one input, not the whole answer.

Similarity = `1 - (embedding <=> query_embedding)` where `<=>` is pgvector's cosine distance. The threshold of 0.65 was picked empirically — loose enough to allow multilingual noise, strict enough to avoid obviously wrong results.

### Degradation path

If `search_workers` in Python can't get pgvector results (no embedding, RPC error), it falls back to a standard skill + city filter query. The matching engine then broadens the threshold in two passes (area relaxation, then a 0.4 threshold with 2× radius). By the time we return "no workers", we've tried three widening passes.

---

## 10. Migrations

- `schema.sql` — full DDL for a fresh database. Safe to run: every statement uses `IF NOT EXISTS`.
- `migrations/001_initial.sql` — baseline snapshot matching `schema.sql` at v1.1. Use this for old instances.
- `migrations/002_worker_multi_skill.sql` — adds `skills`, `skill_tags`, `service_radius` columns + geo columns if missing.
- `migrations/003_search_results_storage.sql` — adds `results_data`, `results_sent` for replay.
- `migrations/004_worker_leads_and_followups.sql` — adds `worker_leads` table + followup columns on `searches`.
- `migrations/005_trust_safety.sql` — adds gender/verification/rating columns, search preference columns, the `ratings` table, `increment_worker_rating`, the storage buckets, and the v2 `match_workers` RPC.
- `migrations/006_worker_approval.sql` — adds the `approval_status` gate; existing workers grandfathered as approved, `match_workers` v3 returns approved only.
- `migrations/007_reports_and_message_log.sql` — adds `employer_reports` (worker REPORT command; UNIQUE per worker/employer/day; 3+ distinct reporting workers in 90 days = employer blocked from searching) and `messages` (full inbound/outbound log with `[voice]`/`[image]` markers, 90-day retention pruned by `scripts/admin_digest.py`).
- `migrations/008_whatsapp_lids.sql` — adds `whatsapp_lids` (`phone → @lid` fallback cache for Evolution API v2.4.0 typing indicators) with RLS enabled.
- `migrations/009_enable_rls.sql` — enables Row Level Security on all 11 tables (blocks anon/public PostgREST access).
- `migrations/010_match_workers_v4.sql` — `match_workers` v4 with SQL-level `match_gender`, `match_verified_only`, `exclude_ids`, and case-insensitive `match_language` before `LIMIT`.
- `migrations/011_worker_last_pinged_at.sql` — adds `workers.last_pinged_at` + partial index for `scripts/ping_workers.py` 3-day auto-pause.
- `migrations/012_hnsw_embedding_index.sql` — replaces `ivfflat (lists=100)` with `hnsw (embedding vector_cosine_ops)`.

Run order: 001 → 002 → 003 → 004 → 005 → 006 → 007 → 008 → 009 → 010 → 011 → 012. Each file is idempotent (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`). See `migrations/README.md` for the full checklist.

---

## 11. Backup & Recovery

Supabase takes daily base backups automatically on the Pro tier. PITR (point-in-time recovery) is available for up to 7 days on Pro, 14 days on Enterprise. Critical recovery path:

1. **Accidentally dropped a worker** → PITR rollback of the `workers` table (Supabase Studio → Database → Backups).
2. **Bad migration corrupted schema** → PITR to before the migration; re-run a corrected version.
3. **Payment webhook lost** → Razorpay dashboard → Payments → find payment → trigger webhook manually.

Nothing in the app relies on write-ahead log access directly. Supabase handles it.
