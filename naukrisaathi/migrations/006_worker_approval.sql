-- ============================================================
-- Migration 006 — Worker Approval Gate
--
-- New bot registrations require admin approval before appearing in
-- search results. Existing workers are grandfathered in as approved.
--
--   workers.approval_status : 'pending' | 'approved' | 'rejected'
--   match_workers RPC v3    : filters approval_status = 'approved'
--
-- Run AFTER 005 in the Supabase SQL Editor.
-- ============================================================

ALTER TABLE workers ADD COLUMN IF NOT EXISTS approval_status TEXT DEFAULT 'pending';
ALTER TABLE workers ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ;

-- Grandfather: everyone registered before this migration is approved.
UPDATE workers SET approval_status = 'approved', approved_at = now()
 WHERE approval_status IS NULL OR approval_status = 'pending';

CREATE INDEX IF NOT EXISTS idx_workers_approval
  ON workers (approval_status)
  WHERE approval_status = 'pending';


-- ─── match_workers RPC v3 — approval filter ──────────────────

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
    AND w.approval_status = 'approved'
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
