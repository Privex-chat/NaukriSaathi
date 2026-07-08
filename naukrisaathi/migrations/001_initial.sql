-- ============================================================
-- Migration 001 — Initial baseline
-- ============================================================
--
-- Fresh-install baseline: creates every table, index, and function
-- that the application needs to boot. Idempotent — safe to re-run
-- against an existing DB; no existing data is dropped.
--
-- If you're setting up a new Supabase project, run this file first
-- (or equivalently, run the full schema.sql — they contain the same
-- DDL). Then apply 002, 003, 004 in order for subsequent features.
-- ============================================================

-- ─── Extensions ───────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;


-- ─── Workers ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS workers (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone            TEXT NOT NULL UNIQUE,
  name             TEXT,
  canonical_skill  TEXT NOT NULL,
  skill_raw        TEXT,
  area             TEXT,
  city             TEXT NOT NULL,
  experience_years INTEGER,
  languages        TEXT[],
  photo_url        TEXT,
  is_active        BOOLEAN DEFAULT true,
  is_verified      BOOLEAN DEFAULT false,
  embedding        vector(384),
  created_at       TIMESTAMPTZ DEFAULT now(),
  updated_at       TIMESTAMPTZ DEFAULT now()
);


-- ─── Conversations ────────────────────────────────────────

CREATE TABLE IF NOT EXISTS conversations (
  phone       TEXT PRIMARY KEY,
  user_type   TEXT,
  state       TEXT NOT NULL DEFAULT 'IDLE',
  temp_data   JSONB DEFAULT '{}',
  updated_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Searches ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS searches (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employer_phone     TEXT NOT NULL,
  skill_query        TEXT,
  canonical_skill    TEXT,
  area               TEXT,
  city               TEXT,
  preferred_language TEXT,
  payment_id         TEXT,
  amount_paise       INTEGER DEFAULT 4000,
  paid               BOOLEAN DEFAULT false,
  waived             BOOLEAN DEFAULT false,
  created_at         TIMESTAMPTZ DEFAULT now()
);


-- ─── Payments ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS payments (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  razorpay_id    TEXT UNIQUE,
  search_id      UUID REFERENCES searches(id),
  employer_phone TEXT NOT NULL,
  amount_paise   INTEGER DEFAULT 4000,
  status         TEXT DEFAULT 'pending',
  created_at     TIMESTAMPTZ DEFAULT now()
);


-- ─── Events (Analytics) ──────────────────────────────────

CREATE TABLE IF NOT EXISTS events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone       TEXT NOT NULL,
  event_type  TEXT NOT NULL,
  event_data  JSONB DEFAULT '{}',
  created_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Processed Messages (Webhook Dedup) ──────────────────

CREATE TABLE IF NOT EXISTS processed_messages (
  message_id  TEXT PRIMARY KEY,
  phone       TEXT NOT NULL,
  created_at  TIMESTAMPTZ DEFAULT now()
);


-- ─── Indexes ──────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_workers_embedding
  ON workers USING ivfflat (embedding vector_cosine_ops)
  WITH (lists = 100);

CREATE INDEX IF NOT EXISTS idx_workers_city_skill_active
  ON workers (city, canonical_skill, is_active);

CREATE INDEX IF NOT EXISTS idx_conversations_phone
  ON conversations (phone);

CREATE INDEX IF NOT EXISTS idx_searches_employer_paid
  ON searches (employer_phone, paid);

CREATE INDEX IF NOT EXISTS idx_events_type_created
  ON events (event_type, created_at);

CREATE INDEX IF NOT EXISTS idx_events_phone_created
  ON events (phone, created_at);


-- ─── Functions ────────────────────────────────────────────
-- Note: match_workers RPC lives in 002 where it gets the
-- multi-skill + language-filter version. The baseline never
-- needed it since multi-skill predates pgvector matching.
