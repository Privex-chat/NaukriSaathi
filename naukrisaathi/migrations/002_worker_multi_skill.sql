-- ============================================================
-- Migration 002 — Multi-skill workers + geo columns + match_workers
-- ============================================================
--
-- Adds:
--   - workers.skills     (TEXT[])    — array of all skill keys a worker does
--   - workers.skill_tags (TEXT[])    — sub-tags like ["veg", "tiffin"]
--   - workers.latitude, workers.longitude (DOUBLE PRECISION) — geo coords
--   - workers.service_radius (TEXT)  — 'local' | 'nearby' | 'city'
--   - match_workers() RPC with multi-skill and language filtering
--
-- Idempotent — re-running this file is safe.
-- ============================================================


-- ─── Multi-skill + sub-tags ─────────────────────────────────
--
-- Semantic contract for workers.skills:
--   * ALWAYS contains canonical_skill as one of its elements (backfill
--     below enforces this on existing rows; application code enforces
--     it on insert/update via worker_flow._save_worker_profile).
--   * The shape is [primary + additional] — the primary skill is
--     duplicated into the array so that queries filtering on the array
--     don't need to also OR against canonical_skill.
--   * canonical_skill is NOT deprecated — it's still the label the bot
--     uses for single-skill display ("You are registered as a PLUMBER").
--     We keep both to preserve cheap single-value reads while enabling
--     multi-skill matching.
--   * skill_tags holds free-form sub-tags like ["veg", "tiffin"] and is
--     used for finer filtering inside a single skill bucket. It is NOT
--     used by match_workers() below — only by downstream re-ranking.

ALTER TABLE workers ADD COLUMN IF NOT EXISTS skills     TEXT[] DEFAULT '{}';
ALTER TABLE workers ADD COLUMN IF NOT EXISTS skill_tags TEXT[] DEFAULT '{}';

-- Backfill: any worker without a skills array gets their canonical
-- skill dropped into it so queries that filter on skills still hit.
-- This preserves the [primary + additional] invariant above — pre-002
-- rows only have one skill, so the array ends up as [canonical_skill].
UPDATE workers
   SET skills = ARRAY[canonical_skill]
 WHERE (skills IS NULL OR array_length(skills, 1) IS NULL)
   AND canonical_skill IS NOT NULL;


-- ─── Geo columns ────────────────────────────────────────────

ALTER TABLE workers ADD COLUMN IF NOT EXISTS latitude       DOUBLE PRECISION;
ALTER TABLE workers ADD COLUMN IF NOT EXISTS longitude      DOUBLE PRECISION;
ALTER TABLE workers ADD COLUMN IF NOT EXISTS service_radius TEXT DEFAULT 'nearby';


-- ─── match_workers RPC (multi-skill + language filter) ─────

CREATE OR REPLACE FUNCTION match_workers(
  query_embedding vector(384),
  match_skill text,
  match_city text,
  match_limit int DEFAULT 5,
  match_threshold float DEFAULT 0.65,
  match_language text DEFAULT NULL
)
RETURNS TABLE (
  id               uuid,
  phone            text,
  name             text,
  canonical_skill  text,
  skill_raw        text,
  skills           text[],
  area             text,
  city             text,
  experience_years int,
  languages        text[],
  latitude         double precision,
  longitude        double precision,
  service_radius   text,
  is_active        boolean,
  similarity       float
)
LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY
  SELECT
    w.id, w.phone, w.name, w.canonical_skill, w.skill_raw,
    w.skills, w.area, w.city, w.experience_years, w.languages,
    w.latitude, w.longitude, w.service_radius, w.is_active,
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
