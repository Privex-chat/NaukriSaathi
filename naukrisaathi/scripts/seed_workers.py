"""
Seed workers from a CSV file into Supabase.
Reads ./data/workers.csv with columns:
  phone, name, skill, area, city, experience_years, languages

Usage: APP_ENV=development python -m scripts.seed_workers
"""

import asyncio
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load correct .env based on APP_ENV
from dotenv import load_dotenv
app_env = os.getenv("APP_ENV", "development")
env_file = f".env.{app_env}"
if Path(env_file).exists():
    load_dotenv(env_file)
elif Path(".env").exists():
    load_dotenv(".env")

from utils.phone import normalise_phone
from utils.logger import get_logger, log_info, log_error
from intelligence.skills_taxonomy import resolve_skill, get_canonical_display_name
from intelligence.embedding_service import embed_worker_profile, load_model
from integrations.supabase_client import init_supabase, create_worker, get_worker_by_phone

logger = get_logger("scripts.seed_workers")


async def seed():
    csv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "workers.csv")

    if not os.path.exists(csv_path):
        print(f"❌ CSV file not found at {csv_path}")
        print("   Create ./data/workers.csv with columns: phone, name, skill, area, city, experience_years, languages")
        return

    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    if not supabase_url or not supabase_key:
        print("❌ SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env")
        return

    init_supabase(supabase_url, supabase_key)

    print(f"[ENV: {app_env}]")
    print("Loading IndicBERT embedding model...")
    load_model()
    print("✅ Model loaded\n")

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    print(f"Found {len(rows)} workers in CSV\n")

    success = 0
    skipped = 0
    failed = 0

    for i, row in enumerate(rows, 1):
        phone_raw = row.get("phone", "").strip()
        name = row.get("name", "").strip()
        skill_raw = row.get("skill", "").strip()
        area = row.get("area", "").strip()
        city = row.get("city", "").strip()
        exp_str = row.get("experience_years", "").strip()
        languages_str = row.get("languages", "").strip()

        phone = normalise_phone(phone_raw)
        if not phone:
            print(f"  [{i}/{len(rows)}] ❌ SKIP — Invalid phone: {phone_raw}")
            failed += 1
            continue

        existing = await get_worker_by_phone(phone)
        if existing:
            if existing.get("name") == "[DELETED]":
                print(f"  [{i}/{len(rows)}] ⏭ SKIP — Tombstoned [DELETED] row (use /admin/workers/add to reinstate): {phone}")
            else:
                print(f"  [{i}/{len(rows)}] ⏭ SKIP — Already exists: {name} ({phone})")
            skipped += 1
            continue

        canonical = resolve_skill(skill_raw)
        if not canonical:
            print(f"  [{i}/{len(rows)}] ⚠️  WARN — Could not resolve skill '{skill_raw}' for {name}, using raw")
            canonical = skill_raw.lower().replace(" ", "_")

        experience = None
        if exp_str:
            try:
                experience = int(exp_str)
            except ValueError:
                pass

        languages = [l.strip() for l in languages_str.split(",") if l.strip()] if languages_str else []

        embedding = embed_worker_profile(name=name, skill=skill_raw, area=area, city=city)

        worker_data = {
            "phone": phone,
            "name": name,
            "canonical_skill": canonical,
            "skill_raw": skill_raw,
            "skills": [canonical],
            "area": area,
            "city": city,
            "experience_years": experience,
            "languages": languages,
            "is_active": True,
            "approval_status": "approved",  # ops-vetted at seed time
            "embedding": embedding,
        }

        result = await create_worker(worker_data)
        if result:
            display = get_canonical_display_name(canonical)
            print(f"  [{i}/{len(rows)}] ✅ Added: {name} — {display} in {area}, {city}")
            success += 1
        else:
            print(f"  [{i}/{len(rows)}] ❌ FAIL — Could not insert: {name} ({phone})")
            failed += 1

    print(f"\n{'='*50}")
    print("Seeding complete!")
    print(f"  ✅ Added:   {success}")
    print(f"  ⏭ Skipped: {skipped}")
    print(f"  ❌ Failed:  {failed}")
    print(f"  Total:      {len(rows)}")


if __name__ == "__main__":
    asyncio.run(seed())
