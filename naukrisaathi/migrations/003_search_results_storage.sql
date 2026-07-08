-- ============================================================
-- Migration 003 — Search result storage
-- ============================================================
--
-- Enables the "replay results" feature for returning employers
-- and the idempotency guard for payment webhooks. Without these
-- columns, a double-fired Razorpay callback can send results
-- twice, and a returning employer can't see what they paid for.
--
-- Adds:
--   - searches.results_sent (INTEGER)  — count of workers delivered
--   - searches.results_data (JSONB)    — frozen worker list for replay
--
-- Idempotent.
-- ============================================================


ALTER TABLE searches ADD COLUMN IF NOT EXISTS results_sent INTEGER;
ALTER TABLE searches ADD COLUMN IF NOT EXISTS results_data JSONB;

-- Helpful index for the replay lookup: fetch the most recent
-- paid/waived search for a given employer.
CREATE INDEX IF NOT EXISTS idx_searches_employer_created
  ON searches (employer_phone, created_at DESC);
