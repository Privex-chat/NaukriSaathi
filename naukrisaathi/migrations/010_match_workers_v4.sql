-- ============================================================
-- Migration 010 — match_workers RPC v4 (SQL-level Trust & Exclusion Filters)
--
-- Fixes B3: preferred_gender, verified_only, and exclude_worker_ids
-- previously ran in Python AFTER SQL LIMIT, which could return 0 results
-- when 15+ higher-similarity non-matching workers crowded out matches.
-- Also makes match_language case-insensitive.
--
-- Safe to run on an existing database (idempotent).
-- Run AFTER 009 in the Supabase SQL Editor.
-- ============================================================

DROP FUNCTION IF EXISTS match_workers(vector, text, text, int, float, text);
DROP FUNCTION IF EXISTS match_workers(vector, text, text, int, float, text, text, boolean, uuid[]);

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
