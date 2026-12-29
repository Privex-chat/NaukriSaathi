-- ============================================================
-- NaukriSaathi — Complete Database Schema
-- Single source of truth. Version: 1.2.0
-- 
-- Database: Supabase (PostgreSQL 15 + pgvector)
-- Embedding model: paraphrase-multilingual-MiniLM-L12-v2 (384-dim)
--
-- To set up a FRESH database, run this entire file.
-- For an EXISTING database, run the latest migration instead.
-- ============================================================


-- ─── Extensions ───────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;


-- ─── Workers ──────────────────────────────────────────────
-- Every registered worker. One row per phone number.
-- Supports multiple skills (skills array), geo coordinates,
-- and 384-dim semantic embeddings for similarity search.

CREATE TABLE IF NOT EXISTS workers (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone            TEXT NOT NULL UNIQUE,
  name             TEXT,

  -- Skills
  --   canonical_skill : the single "primary" skill key, kept for legacy
  --                     reads and the default display label
  --   skill_raw       : verbatim free text from the worker ("pipe ka kaam")
  --   skills          : FULL set of canonical skill keys this worker offers.
  --                     ALWAYS contains canonical_skill as the first element
  --                     plus any additional skills. Queries should filter on
  --                     this array (via match_workers RPC) — NOT on
  --                     canonical_skill alone, or multi-skill workers get
  --                     hidden from searches for their secondary skills.
  --   skill_tags      : free-form sub-tags like ["veg", "tiffin"] used for
  --                     finer filtering inside a single skill bucket.
  canonical_skill  TEXT NOT NULL,           -- primary skill key (e.g. "plumber")
  skill_raw        TEXT,                    -- verbatim free text ("pipe ka kaam")
  skills           TEXT[] DEFAULT '{}',     -- [primary + additional] canonical keys
  skill_tags       TEXT[] DEFAULT '{}',     -- sub-tags like ["veg", "tiffin"]

  -- Location
  area             TEXT,                    -- neighbourhood / sector / mohalla
  city             TEXT NOT NULL,           -- city name
  latitude         DOUBLE PRECISION,       -- geocoded lat (from Nominatim)
  longitude        DOUBLE PRECISION,       -- geocoded lng
  service_radius   TEXT DEFAULT 'nearby',   -- "local" (5km) | "nearby" (15km) | "city" (50km)

  -- Profile
  experience_years INTEGER,
  languages        TEXT[],                  -- ["Hindi", "English", "Punjabi"]
  photo_url        TEXT,
  voice_intro_url  TEXT,                    -- public URL of short voice introduction
  gender           TEXT,                    -- 'male' | 'female' | NULL (unknown)

  -- Status
  is_active        BOOLEAN DEFAULT true,
  is_verified      BOOLEAN DEFAULT false,

  -- Admin approval gate — new bot registrations start 'pending' and are
  -- excluded from search until approved via /admin/approvals.
  approval_status  TEXT DEFAULT 'pending',  -- 'pending' | 'approved' | 'rejected'
  approved_at      TIMESTAMPTZ,

  -- Trust & safety (manual admin verification of photo ID)
  verification_status TEXT DEFAULT 'none',  -- 'none' | 'pending' | 'verified' | 'rejected'
  verification_id_url TEXT,                 -- storage path in PRIVATE verification-ids bucket
  verified_at         TIMESTAMPTZ,

  -- Rating aggregates (updated when an employer rates a worker)
  rating_sum       INTEGER DEFAULT 0,
  rating_count     INTEGER DEFAULT 0,

  -- Inactivity ping tracking (set by scripts/ping_workers.py, cleared on reply/resume)
  last_pinged_at   TIMESTAMPTZ,

  -- Semantic search
  embedding        vector(384),             -- from paraphrase-multilingual-MiniLM-L12-v2

  -- Timestamps
  created_at       TIMESTAMPTZ DEFAULT now(),
  updated_at       TIMESTAMPTZ DEFAULT now()
);


-- ─── Conversations ────────────────────────────────────────
-- Tracks where each user (phone number) is in the bot flow.
-- One row per phone. Upserted on every message.

CREATE TABLE IF NOT EXISTS conversations (
  phone       TEXT PRIMARY KEY,
  user_type   TEXT,                         -- 'worker' | 'employer' | null
  state       TEXT NOT NULL DEFAULT 'IDLE', -- current state machine state
  temp_data   JSONB DEFAULT '{}',           -- in-progress form data
  updated_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Searches ─────────────────────────────────────────────
-- Every employer search attempt. Created when search is confirmed,
-- updated when payment completes and results are sent.

CREATE TABLE IF NOT EXISTS searches (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employer_phone     TEXT NOT NULL,
  skill_query        TEXT,                  -- raw query text
  canonical_skill    TEXT,                  -- resolved skill key
  area               TEXT,
  city               TEXT,
  preferred_language TEXT,                  -- optional language filter
  preferred_gender   TEXT,                  -- 'female' | 'male' | NULL
  verified_only      BOOLEAN DEFAULT false, -- safe mode: only verified workers
  job_type           TEXT,                  -- 'one_time' | 'part_time' | 'full_time' | NULL

  -- Payment
  payment_id         TEXT,                  -- Razorpay payment ID (after payment)
  amount_paise       INTEGER DEFAULT 2000,  -- price charged (2000 paise = ₹20)
  paid               BOOLEAN DEFAULT false,
  waived             BOOLEAN DEFAULT false, -- true if free/promo search

  -- Results
  results_sent       INTEGER,              -- number of workers sent
  results_data       JSONB,                -- serialized worker results for replay

  created_at         TIMESTAMPTZ DEFAULT now()
);


-- ─── Payments ─────────────────────────────────────────────
-- Razorpay payment link records. Created when link is generated,
-- updated when payment callback fires.

CREATE TABLE IF NOT EXISTS payments (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  razorpay_id    TEXT UNIQUE,               -- Razorpay payment link ID
  search_id      UUID REFERENCES searches(id),
  employer_phone TEXT NOT NULL,
  amount_paise   INTEGER DEFAULT 2000,
  status         TEXT DEFAULT 'pending',    -- 'pending' | 'paid' | 'failed'
  created_at     TIMESTAMPTZ DEFAULT now()
);


-- ─── Events (Analytics) ──────────────────────────────────
-- Funnel tracking. Every meaningful user action is logged here.
-- Fire-and-forget writes — never blocks the main bot flow.

CREATE TABLE IF NOT EXISTS events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone       TEXT NOT NULL,
  event_type  TEXT NOT NULL,                -- e.g. "worker_registration_completed"
  event_data  JSONB DEFAULT '{}',           -- extra context
  created_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Processed Messages (Webhook Dedup) ──────────────────
-- Prevents double-processing when WhatsApp sends the same
-- webhook payload multiple times (which it does regularly).

CREATE TABLE IF NOT EXISTS processed_messages (
  message_id  TEXT PRIMARY KEY,
  phone       TEXT NOT NULL,
  created_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Worker Leads ────────────────────────────────────────
-- One row per (worker, search) pair delivered to an employer.
-- Drives the daily digest job (scripts/notify_workers.py) that
-- pings workers with "X employers in Chandigarh contacted you".
-- Status progression: 'delivered' → 'notified' (or 'failed').

CREATE TABLE IF NOT EXISTS worker_leads (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  worker_id       UUID REFERENCES workers(id) ON DELETE CASCADE,
  worker_phone    TEXT NOT NULL,
  search_id       UUID REFERENCES searches(id) ON DELETE SET NULL,
  employer_phone  TEXT NOT NULL,
  skill           TEXT,
  area            TEXT,
  city            TEXT,
  status          TEXT DEFAULT 'delivered',
  notified_at     TIMESTAMPTZ,
  created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_worker_leads_phone_status
  ON worker_leads (worker_phone, status);

CREATE INDEX IF NOT EXISTS idx_worker_leads_created
  ON worker_leads (created_at);


-- ─── Searches (extensions for follow-up) ─────────────────
-- followup_sent tracks the 24h follow-up cron:
--   NULL            → not yet processed
--   'pending_notify'→ notify-me request (no workers were available)
--   'asked'         → 24h check-in message sent, awaiting reply
--   'positive'      → employer reported finding a worker
--   'retry'         → employer wants a re-search / refund
--   'no_reply'      → no response after 48h
--   'notified'      → notify-me request fulfilled when matching worker joined

ALTER TABLE searches ADD COLUMN IF NOT EXISTS followup_sent TEXT;
ALTER TABLE searches ADD COLUMN IF NOT EXISTS followup_sent_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_searches_followup
  ON searches (followup_sent, created_at);


-- ─── Ratings ──────────────────────────────────────────────
-- One row per employer→worker rating, collected in the 24h follow-up.
-- Aggregates denormalised onto workers.rating_sum / rating_count.

CREATE TABLE IF NOT EXISTS ratings (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id      UUID REFERENCES searches(id) ON DELETE SET NULL,
  employer_phone TEXT NOT NULL,
  worker_id      UUID REFERENCES workers(id) ON DELETE CASCADE,
  worker_phone   TEXT NOT NULL,
  rating         INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  created_at     TIMESTAMPTZ DEFAULT now(),
  UNIQUE (search_id, employer_phone, worker_phone)
);

CREATE INDEX IF NOT EXISTS idx_ratings_worker ON ratings (worker_phone);

-- Atomic rating aggregate bump — single UPDATE, safe under concurrency.
CREATE OR REPLACE FUNCTION increment_worker_rating(
  p_worker_phone text,
  p_rating int
)
RETURNS void
LANGUAGE sql AS $$
  UPDATE workers
  SET rating_sum   = COALESCE(rating_sum, 0) + p_rating,
      rating_count = COALESCE(rating_count, 0) + 1,
      updated_at   = now()
  WHERE phone = p_worker_phone;
$$;

CREATE INDEX IF NOT EXISTS idx_workers_verification
  ON workers (verification_status)
  WHERE verification_status = 'pending';

CREATE INDEX IF NOT EXISTS idx_workers_approval
  ON workers (approval_status)
  WHERE approval_status = 'pending';

CREATE INDEX IF NOT EXISTS idx_workers_last_pinged
  ON workers (last_pinged_at)
  WHERE is_active = true AND last_pinged_at IS NOT NULL;


-- ─── Employer Reports (worker-side REPORT command) ────────
-- Strikes against employer numbers; >= 3 in 90 days blocks searching.

CREATE TABLE IF NOT EXISTS employer_reports (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  worker_phone   TEXT NOT NULL,
  employer_phone TEXT NOT NULL,
  skill          TEXT,
  reason         TEXT,
  report_date    DATE DEFAULT CURRENT_DATE,
  created_at     TIMESTAMPTZ DEFAULT now(),
  UNIQUE (worker_phone, employer_phone, report_date)
);

CREATE INDEX IF NOT EXISTS idx_employer_reports_employer
  ON employer_reports (employer_phone, created_at);


-- ─── Message Log ──────────────────────────────────────────
-- Every inbound/outbound message. Debugging, moderation, disputes,
-- future app history. 90-day retention via scripts/admin_digest.py.

CREATE TABLE IF NOT EXISTS messages (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone       TEXT NOT NULL,
  direction   TEXT NOT NULL,                -- 'in' | 'out'
  msg_type    TEXT DEFAULT 'text',
  content     TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_messages_phone_created
  ON messages (phone, created_at);

CREATE INDEX IF NOT EXISTS idx_messages_created
  ON messages (created_at);


-- ─── WhatsApp LID Mapping Cache ───────────────────────────
-- Persists phone -> @lid mappings observed live from Evolution API
-- as a restart-safe fallback for /chat/sendPresence typing indicators.

CREATE TABLE IF NOT EXISTS whatsapp_lids (
  phone       TEXT PRIMARY KEY,
  lid         TEXT NOT NULL,
  updated_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_whatsapp_lids_lid
  ON whatsapp_lids (lid);

ALTER TABLE whatsapp_lids ENABLE ROW LEVEL SECURITY;


-- ─── Storage buckets ──────────────────────────────────────
-- worker-media: public — photos + voice intros forwarded to employers.
-- verification-ids: PRIVATE — ID documents, admin-only via signed URLs.

INSERT INTO storage.buckets (id, name, public)
VALUES ('worker-media', 'worker-media', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO storage.buckets (id, name, public)
VALUES ('verification-ids', 'verification-ids', false)
ON CONFLICT (id) DO NOTHING;


-- ─── Indexes ──────────────────────────────────────────────

-- Workers: semantic similarity search (pgvector HNSW — good recall at any table size)
CREATE INDEX IF NOT EXISTS idx_workers_embedding
  ON workers USING hnsw (embedding vector_cosine_ops);

-- Workers: skill + city + active filter (most common query pattern)
CREATE INDEX IF NOT EXISTS idx_workers_city_skill_active
  ON workers (city, canonical_skill, is_active);

-- Conversations: phone lookup
CREATE INDEX IF NOT EXISTS idx_conversations_phone
  ON conversations (phone);

-- Searches: employer history lookup
CREATE INDEX IF NOT EXISTS idx_searches_employer_paid
  ON searches (employer_phone, paid);

-- Events: analytics queries
CREATE INDEX IF NOT EXISTS idx_events_type_created
  ON events (event_type, created_at);

CREATE INDEX IF NOT EXISTS idx_events_phone_created
  ON events (phone, created_at);


-- ─── Functions ────────────────────────────────────────────

-- match_workers: pgvector similarity search with filters
-- Used by the matching engine to find relevant workers.
-- Supports: multi-skill matching, language filter, similarity threshold.

CREATE OR REPLACE FUNCTION match_workers(
  query_embedding vector(384),
  match_skill text,
  match_city text,
  match_limit int DEFAULT 5,
  match_threshold float DEFAULT 0.65,
  match_language text DEFAULT NULL,
  match_gender text DEFAULT NULL,
  match_verified_only boolean DEFAULT false,
  exclude_ids uuid[] DEFAULT NULL
)
RETURNS TABLE (
  id                  uuid,
  phone               text,
  name                text,
  canonical_skill     text,
  skill_raw           text,
  skills              text[],
  area                text,
  city                text,
  experience_years    int,
  languages           text[],
  latitude            double precision,
  longitude           double precision,
  service_radius      text,
  is_active           boolean,
  gender              text,
  verification_status text,
  rating_sum          int,
  rating_count        int,
  photo_url           text,
  voice_intro_url     text,
  updated_at          timestamptz,
  similarity          float
)
LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY
  SELECT
    w.id, w.phone, w.name, w.canonical_skill, w.skill_raw,
    w.skills, w.area, w.city, w.experience_years, w.languages,
    w.latitude, w.longitude, w.service_radius, w.is_active,
    w.gender, w.verification_status, w.rating_sum, w.rating_count,
    w.photo_url, w.voice_intro_url, w.updated_at,
    1 - (w.embedding <=> query_embedding) AS similarity
  FROM workers w
  WHERE w.is_active = true
    AND w.approval_status = 'approved'
    AND (
      w.canonical_skill = match_skill
      OR match_skill = ANY(w.skills)
    )
    AND w.city ILIKE '%' || match_city || '%'
    AND 1 - (w.embedding <=> query_embedding) > match_threshold
    AND (
      match_language IS NULL
      OR EXISTS (
        SELECT 1 FROM unnest(w.languages) AS l
        WHERE lower(l) = lower(match_language)
      )
    )
    AND (
      match_gender IS NULL
      OR lower(COALESCE(w.gender, '')) = lower(match_gender)
    )
    AND (
      NOT COALESCE(match_verified_only, false)
      OR w.verification_status = 'verified'
    )
    AND (
      exclude_ids IS NULL
      OR NOT (w.id = ANY(exclude_ids))
    )
  ORDER BY w.embedding <=> query_embedding
  LIMIT match_limit;
END;
$$;


-- ─── Row Level Security ───────────────────────────────────
-- Backend uses SUPABASE_SERVICE_KEY (bypasses RLS); lock down anon access.

ALTER TABLE workers            ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations      ENABLE ROW LEVEL SECURITY;
ALTER TABLE searches           ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments           ENABLE ROW LEVEL SECURITY;
ALTER TABLE events             ENABLE ROW LEVEL SECURITY;
ALTER TABLE processed_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE worker_leads       ENABLE ROW LEVEL SECURITY;
ALTER TABLE ratings            ENABLE ROW LEVEL SECURITY;
ALTER TABLE employer_reports   ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages           ENABLE ROW LEVEL SECURITY;


-- ─── Maintenance ──────────────────────────────────────────

-- Optional: auto-cleanup old dedup entries (run as pg_cron job)
-- Uncomment if you have pg_cron enabled in Supabase:
--
-- SELECT cron.schedule(
--   'cleanup-processed-messages',
--   '0 */6 * * *',
--   $$DELETE FROM processed_messages WHERE created_at < now() - interval '24 hours'$$
-- );
--
-- SELECT cron.schedule(
--   'cleanup-old-events',
--   '0 3 * * 0',
--   $$DELETE FROM events WHERE created_at < now() - interval '90 days'$$
-- );