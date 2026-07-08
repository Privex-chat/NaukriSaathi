-- ============================================================
-- Migration 007 — Employer Reports + Message Log
--
--   employer_reports : worker-side REPORT command. Strikes against
--                      employer phone numbers; >= 3 reports in 90 days
--                      blocks the employer from searching.
--   messages         : full inbound/outbound message log. Debugging,
--                      moderation, dispute resolution, and the future
--                      app's history tab. 90-day retention enforced by
--                      scripts/admin_digest.py.
--
-- Run AFTER 006 in the Supabase SQL Editor.
-- ============================================================

CREATE TABLE IF NOT EXISTS employer_reports (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  worker_phone   TEXT NOT NULL,             -- who reported
  employer_phone TEXT NOT NULL,             -- who is being reported
  skill          TEXT,                      -- context from the lead, if known
  reason         TEXT,                      -- optional free text
  report_date    DATE DEFAULT CURRENT_DATE, -- dedup granularity
  created_at     TIMESTAMPTZ DEFAULT now(),
  -- one strike per worker per employer per day — stops report-spamming
  UNIQUE (worker_phone, employer_phone, report_date)
);

CREATE INDEX IF NOT EXISTS idx_employer_reports_employer
  ON employer_reports (employer_phone, created_at);


CREATE TABLE IF NOT EXISTS messages (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  phone       TEXT NOT NULL,
  direction   TEXT NOT NULL,                -- 'in' | 'out'
  msg_type    TEXT DEFAULT 'text',          -- 'text' | 'audio' | 'image'
  content     TEXT,                         -- text or a media marker like [image]
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_messages_phone_created
  ON messages (phone, created_at);

CREATE INDEX IF NOT EXISTS idx_messages_created
  ON messages (created_at);   -- for the 90-day retention prune

-- RLS posture (if you've enabled it on the other tables, match it):
--   ALTER TABLE employer_reports ENABLE ROW LEVEL SECURITY;
--   ALTER TABLE messages         ENABLE ROW LEVEL SECURITY;
