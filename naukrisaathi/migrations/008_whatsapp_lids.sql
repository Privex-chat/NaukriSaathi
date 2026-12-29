-- ============================================================
-- Migration 008 — WhatsApp LID Mapping Cache
--
-- Stores phone -> @lid mappings observed from Evolution API
-- (live webhooks / messages.update keyId correlation) so outbound
-- typing indicators (/chat/sendPresence) can fall back to a
-- previously seen @lid across backend restarts.
--
-- Safe to run on an existing database (idempotent).
-- Run AFTER 007 in the Supabase SQL Editor.
-- ============================================================

CREATE TABLE IF NOT EXISTS whatsapp_lids (
  phone       TEXT PRIMARY KEY,
  lid         TEXT NOT NULL,
  updated_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_whatsapp_lids_lid
  ON whatsapp_lids (lid);

-- Backend uses SUPABASE_SERVICE_KEY (bypasses RLS); lock down anon access.
ALTER TABLE whatsapp_lids ENABLE ROW LEVEL SECURITY;
