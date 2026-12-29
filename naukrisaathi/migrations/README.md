# NaukriSaathi Database Migrations

This folder contains incremental, idempotent SQL migrations applied in
numeric order to the Supabase Postgres instance. Each file represents
one logical change — do **not** edit a migration after it has been
applied to production; create a new file instead.

## File Index

| #   | File                                    | Summary                                                   |
| --- | --------------------------------------- | --------------------------------------------------------- |
| 001 | `001_initial.sql`                       | Baseline tables, indexes, extensions                      |
| 002 | `002_worker_multi_skill.sql`            | `skills[]`, `skill_tags[]`, geo columns, `match_workers()` |
| 003 | `003_search_results_storage.sql`        | `results_sent`, `results_data` on searches                |
| 004 | `004_worker_leads_and_followups.sql`    | `worker_leads` table, `followup_sent` on searches         |
| 005 | `005_trust_safety.sql`                  | Gender/verification/rating columns, search preferences, `ratings` table, `increment_worker_rating()`, storage buckets, `match_workers()` v2 |
| 006 | `006_worker_approval.sql`               | `approval_status` gate (existing workers grandfathered as approved), `match_workers()` v3 filters approved only |
| 007 | `007_reports_and_message_log.sql`       | `employer_reports` table (worker REPORT command, 3-strike block) + `messages` table (full in/out message log, 90-day retention) |
| 008 | `008_whatsapp_lids.sql`                 | `whatsapp_lids` table (`phone → @lid` fallback cache for Evolution API typing presence) with RLS enabled |
| 009 | `009_enable_rls.sql`                    | Enables Row Level Security on all 11 tables (blocks anon/public PostgREST access) |
| 010 | `010_match_workers_v4.sql`              | `match_workers()` v4 — SQL-level `match_gender`, `match_verified_only`, `exclude_ids`, case-insensitive `match_language` before `LIMIT` |
| 011 | `011_worker_last_pinged_at.sql`         | Adds `workers.last_pinged_at` + partial index for `scripts/ping_workers.py` 3-day auto-pause |
| 012 | `012_hnsw_embedding_index.sql`          | Replaces `ivfflat (lists=100)` with `hnsw (embedding vector_cosine_ops)` for strong recall at all table sizes |

`schema.sql` at the repo root is the hydrated-HEAD snapshot — running
it on a fresh database yields the same state as applying 001 → 012 in
order. Use it only for fresh installs; never run it against an
existing production DB.

## Idempotency

Every statement in these files uses `IF NOT EXISTS` (tables, columns,
indexes) or `CREATE OR REPLACE` (functions). Re-running a migration
has no effect and is safe. This matters because Supabase does not
track migration history by default — we rely on the DDL itself being
no-op on second run.

**Never** use `DROP` or `ALTER COLUMN ... TYPE` in a migration without
a manual rollback plan attached. If a column needs to be retyped or a
table restructured, write the new column alongside the old one,
backfill in a separate migration, and drop the legacy column in a
third migration once all deploy rings are on the new code.

## Applying migrations

### Supabase dashboard

1. Open the project → SQL Editor → New query.
2. Paste the contents of the migration file.
3. Click **Run**. Any `IF NOT EXISTS` clauses mean you can click Run
   again without consequences if you're not sure it finished.
4. Repeat for each subsequent migration in order.

### psql

```bash
export PGURL="postgresql://postgres:$SUPABASE_DB_PASSWORD@db.YOUR_PROJECT.supabase.co:5432/postgres"

psql "$PGURL" -f migrations/001_initial.sql
psql "$PGURL" -f migrations/002_worker_multi_skill.sql
psql "$PGURL" -f migrations/003_search_results_storage.sql
psql "$PGURL" -f migrations/004_worker_leads_and_followups.sql
psql "$PGURL" -f migrations/005_trust_safety.sql
```

### supabase CLI

```bash
supabase db push --include-all migrations/
```

## Verifying a migration landed

After applying a migration, spot-check with a small query:

```sql
-- 002 verification
SELECT column_name FROM information_schema.columns
 WHERE table_name = 'workers'
   AND column_name IN ('skills', 'skill_tags', 'latitude', 'longitude', 'service_radius');
-- expect 5 rows

-- 003 verification
SELECT column_name FROM information_schema.columns
 WHERE table_name = 'searches'
   AND column_name IN ('results_sent', 'results_data');
-- expect 2 rows

-- 004 verification
SELECT to_regclass('public.worker_leads') IS NOT NULL AS worker_leads_exists;
-- expect 1 row, column value = t

-- 005 verification
SELECT column_name FROM information_schema.columns
 WHERE table_name = 'workers'
   AND column_name IN ('gender', 'verification_status', 'rating_sum', 'voice_intro_url');
-- expect 4 rows
SELECT to_regclass('public.ratings') IS NOT NULL AS ratings_exists;
-- expect t
SELECT id FROM storage.buckets WHERE id IN ('worker-media', 'verification-ids');
-- expect 2 rows

-- 006 verification
SELECT count(*) FROM workers WHERE approval_status IS NULL;
-- expect 0 (all rows grandfathered to 'approved')

-- 007 verification
SELECT to_regclass('public.employer_reports') IS NOT NULL AS reports_exists,
       to_regclass('public.messages') IS NOT NULL AS messages_exists;
-- expect t, t

-- 008 verification
SELECT to_regclass('public.whatsapp_lids') IS NOT NULL AS lids_exists;
-- expect t

-- 009 verification
SELECT tablename, rowsecurity FROM pg_tables
 WHERE schemaname = 'public'
 ORDER BY tablename;
-- expect rowsecurity = t for all 11 app tables

-- 010 verification
SELECT pg_get_function_identity_arguments(oid)
  FROM pg_proc
 WHERE proname = 'match_workers';
-- expect 9 arguments (includes match_gender, match_verified_only, exclude_ids)

-- 011 verification
SELECT column_name FROM information_schema.columns
 WHERE table_name = 'workers' AND column_name = 'last_pinged_at';
-- expect 1 row

-- 012 verification
SELECT indexdef FROM pg_indexes
 WHERE tablename = 'workers' AND indexname = 'idx_workers_embedding';
-- expect USING hnsw (...)
```

## Rollback strategy

**Forward-only.** These migrations are designed so reverting is done
by shipping a compensating migration, not by running a down-script.
If a migration breaks something:

1. Write a new migration (e.g. `005_revert_followup.sql`) that
   uses `DROP COLUMN IF EXISTS` / `DROP TABLE IF EXISTS` to undo the
   specific damage.
2. Deploy the new migration alongside the code revert.
3. Do **not** try to "unapply" an old file — it has no rollback
   section by design.

For irreversible bugs (e.g. data loss from a bad `UPDATE`), restore
from the nightly Supabase backup rather than a SQL rollback.

## Adding a new migration

1. Next sequential number: `00N_short_name.sql` (leading zeros).
2. Top-of-file comment block explaining **why** and **what**, matching
   the format used in 002–004.
3. Every DDL statement must be idempotent.
4. Include a verification query in this README's "Verifying" section.
5. Update `schema.sql` at the repo root with the same changes so
   fresh installs reach the same state.
6. Never edit an older migration file after it ships.
