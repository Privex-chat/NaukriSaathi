-- ============================================================
-- Migration 012 — Switch Embedding Index from IVFFlat to HNSW
--
-- Fixes P5: ivfflat (lists=100) with default probes=1 suffers poor
-- recall on small/medium tables and can silently miss valid matches.
-- HNSW gives strong recall at every table size without tuning probes.
--
-- Safe to run on an existing database (idempotent).
-- Run AFTER 011 in the Supabase SQL Editor.
-- ============================================================

DROP INDEX IF EXISTS idx_workers_embedding;

CREATE INDEX IF NOT EXISTS idx_workers_embedding
  ON workers USING hnsw (embedding vector_cosine_ops);
