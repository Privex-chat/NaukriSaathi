-- ============================================================
-- Migration 009 — Enable Row Level Security (RLS) on All Tables
--
-- NaukriSaathi's FastAPI backend and cron scripts connect using
-- SUPABASE_SERVICE_KEY (service_role), which bypasses RLS.
-- Enabling RLS with no anon/authenticated policies blocks direct
-- public PostgREST access if the anon key is ever exposed.
--
-- Safe to run on an existing database (idempotent).
-- Run AFTER 008 in the Supabase SQL Editor.
-- ============================================================

ALTER TABLE workers            ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations      ENABLE ROW LEVEL SECURITY;
ALTER TABLE searches           ENABLE ROW LEVEL SECURITY;
ALTER TABLE payments           ENABLE ROW LEVEL SECURITY;
ALTER TABLE events             ENABLE ROW LEVEL SECURITY;
ALTER TABLE processed_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE worker_leads       ENABLE ROW LEVEL SECURITY;
ALTER TABLE ratings            ENABLE ROW LEVEL SECURITY;
ALTER TABLE employer_reports   ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages           ENABLE ROW LEVEL SECURITY;
ALTER TABLE whatsapp_lids      ENABLE ROW LEVEL SECURITY;
