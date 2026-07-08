-- ============================================================
-- Migration 004 — Worker leads + employer 24h follow-up
-- ============================================================
--
-- Powers two Phase 3 features:
--
--   1. Worker Lead Daily Digest — each delivered search produces
--      one worker_leads row per worker delivered. A cron job
--      (scripts/notify_workers.py) groups these by worker phone
--      and sends a once-a-day WhatsApp digest.
--
--   2. Employer 24h Follow-Up — searches get a followup_sent
--      column tracking the 24-hour check-in state:
--        NULL            → not yet processed
--        'pending_notify'→ notify-me registration (no workers found)
--        'asked'         → 24h check-in sent, awaiting reply
--        'positive'      → employer reported finding a worker
--        'retry'         → employer asked for a re-search
--        'no_reply'      → no response after the reply window
--
-- Idempotent.
-- ============================================================


-- ─── worker_leads table ────────────────────────────────────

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


-- ─── searches: follow-up tracking ──────────────────────────

ALTER TABLE searches ADD COLUMN IF NOT EXISTS followup_sent    TEXT;
ALTER TABLE searches ADD COLUMN IF NOT EXISTS followup_sent_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_searches_followup
  ON searches (followup_sent, created_at);
