-- ============================================================
-- Migration 011 — Worker Inactivity Ping Tracking (Auto-Pause)
--
-- Adds workers.last_pinged_at so scripts/ping_workers.py:
--   1. Does not re-ping the same worker on every run.
--   2. Auto-pauses workers who were pinged 3+ days ago with no reply.
--
-- Safe to run on an existing database (idempotent).
-- Run AFTER 010 in the Supabase SQL Editor.
-- ============================================================

ALTER TABLE workers ADD COLUMN IF NOT EXISTS last_pinged_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_workers_last_pinged
  ON workers (last_pinged_at)
  WHERE is_active = true AND last_pinged_at IS NOT NULL;
