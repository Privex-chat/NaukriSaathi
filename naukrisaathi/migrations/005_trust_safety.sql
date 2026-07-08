-- ============================================================
-- Migration 005 — Trust & Safety, Ratings, Preferences, Media
--
-- Adds:
--   workers   : gender, verification fields, rating aggregates,
--               voice_intro_url
--   searches  : preferred_gender, verified_only, job_type
--   ratings   : new table — one row per employer→worker rating
--   storage   : worker-media (public) + verification-ids (private) buckets
--   RPC       : match_workers updated to return new columns
--
-- Run in Supabase SQL Editor on an existing database.
-- ============================================================


-- ─── Workers: trust & safety ─────────────────────────────────

ALTER TABLE workers ADD COLUMN IF NOT EXISTS gender TEXT;
  -- 'male' | 'female' | NULL (unknown)

ALTER TABLE workers ADD COLUMN IF NOT EXISTS verification_status TEXT DEFAULT 'none';
  -- 'none' | 'pending' | 'verified' | 'rejected'

ALTER TABLE workers ADD COLUMN IF NOT EXISTS verification_id_url TEXT;
  -- storage path of the ID document in the PRIVATE verification-ids bucket

ALTER TABLE workers ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ;

ALTER TABLE workers ADD COLUMN IF NOT EXISTS rating_sum INTEGER DEFAULT 0;
ALTER TABLE workers ADD COLUMN IF NOT EXISTS rating_count INTEGER DEFAULT 0;

ALTER TABLE workers ADD COLUMN IF NOT EXISTS voice_intro_url TEXT;
  -- public URL of the worker's short voice introduction


-- ─── Searches: employer preferences ──────────────────────────

ALTER TABLE searches ADD COLUMN IF NOT EXISTS preferred_gender TEXT;
  -- 'female' | 'male' | NULL
ALTER TABLE searches ADD COLUMN IF NOT EXISTS verified_only BOOLEAN DEFAULT false;
ALTER TABLE searches ADD COLUMN IF NOT EXISTS job_type TEXT;
  -- 'one_time' | 'part_time' | 'full_time' | NULL


-- ─── Ratings ──────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ratings (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id      UUID REFERENCES searches(id) ON DELETE SET NULL,
  employer_phone TEXT NOT NULL,
  worker_id      UUID REFERENCES workers(id) ON DELETE CASCADE,
  worker_phone   TEXT NOT NULL,
  rating         INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  created_at     TIMESTAMPTZ DEFAULT now(),
  -- one rating per employer per search per worker
  UNIQUE (search_id, employer_phone, worker_phone)
);

CREATE INDEX IF NOT EXISTS idx_ratings_worker ON ratings (worker_phone);


-- ─── Atomic rating aggregate ─────────────────────────────────
-- Single UPDATE = atomic. Called by create_rating after the ratings
-- insert succeeds; safe under concurrent raters.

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


-- ─── Verification queue index ────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_workers_verification
  ON workers (verification_status)
  WHERE verification_status = 'pending';


-- ─── Storage buckets ──────────────────────────────────────────
-- worker-media: public — photos + voice intros forwarded to employers.
-- verification-ids: PRIVATE — ID documents, admin-only via signed URLs.

INSERT INTO storage.buckets (id, name, public)
VALUES ('worker-media', 'worker-media', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO storage.buckets (id, name, public)
VALUES ('verification-ids', 'verification-ids', false)
ON CONFLICT (id) DO NOTHING;


-- ─── match_workers RPC v2 ─────────────────────────────────────
-- Same filters as before + returns trust/rating/media columns so the
-- Python ranking layer can filter (gender, verified) and score without
-- extra round-trips.

DROP FUNCTION IF EXISTS match_workers(vector, text, text, int, float, text);

CREATE OR REPLACE FUNCTION match_workers(
  query_embedding vector(384),
  match_skill text,
  match_city text,
  match_limit int DEFAULT 5,
  match_threshold float DEFAULT 0.65,
  match_language text DEFAULT NULL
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
    AND (
      w.canonical_skill = match_skill
      OR match_skill = ANY(w.skills)
    )
    AND w.city ILIKE '%' || match_city || '%'
    AND 1 - (w.embedding <=> query_embedding) > match_threshold
    AND (
      match_language IS NULL
      OR match_language = ANY(w.languages)
    )
  ORDER BY w.embedding <=> query_embedding
  LIMIT match_limit;
END;
$$;
