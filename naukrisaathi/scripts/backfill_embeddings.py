"""
Backfill missing worker embeddings (embedding IS NULL and name != '[DELETED]').

Useful when a worker's one-shot background embedding generation failed during
registration or manual admin add — because search_workers() enforces pgvector
similarity thresholds directly and never falls back on empty RPC results.

Usage: APP_ENV=production python -m scripts.backfill_embeddings
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
app_env = os.getenv("APP_ENV", "development")
env_file = f".env.{app_env}"
if Path(env_file).exists():
    load_dotenv(env_file)
elif Path(".env").exists():
    load_dotenv(".env")

from utils.logger import get_logger, log_info, log_error
from intelligence.embedding_service import load_model, embed_worker_profile
from integrations.supabase_client import (
    init_supabase, get_client, fetch_all_rows, update_worker_embedding,
)

logger = get_logger("scripts.backfill_embeddings")


async def backfill() -> None:
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    if not supabase_url or not supabase_key:
        print("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")
        return

    init_supabase(supabase_url, supabase_key)
    rows = await asyncio.to_thread(
        fetch_all_rows,
        lambda: get_client().table("workers").select(
            "phone, name, skill_raw, canonical_skill, area, city"
        ).is_("embedding", "null").neq("name", "[DELETED]"),
    )
    if not rows:
        print(f"[ENV: {app_env}] No workers missing embeddings.")
        return

    print(f"[ENV: {app_env}] Found {len(rows)} worker(s) missing embeddings. Loading model...")
    load_model()

    updated = 0
    failed = 0
    for row in rows:
        phone = row.get("phone") or ""
        if not phone:
            failed += 1
            continue
        try:
            embedding = await asyncio.to_thread(
                embed_worker_profile,
                name=row.get("name"),
                skill=row.get("skill_raw") or row.get("canonical_skill"),
                area=row.get("area"),
                city=row.get("city"),
            )
            ok = await update_worker_embedding(phone, embedding)
            if ok:
                updated += 1
                log_info(logger, "Backfilled worker embedding", phone=phone)
            else:
                failed += 1
                log_error(logger, "Failed to persist backfilled embedding", phone=phone)
        except Exception as e:
            failed += 1
            log_error(logger, "Embedding backfill failed", phone=phone, error=str(e))

    print(f"Done — updated: {updated} | failed: {failed} | total: {len(rows)}")


if __name__ == "__main__":
    asyncio.run(backfill())
