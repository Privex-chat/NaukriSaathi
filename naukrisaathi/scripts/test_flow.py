"""
Test script — simulates the complete worker registration flow locally.
Validates imports, DB connection, state machine, entity extraction, and profile storage.

Usage: APP_ENV=development python -m scripts.test_flow
"""

import asyncio
import json
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
app_env = os.getenv("APP_ENV", "development")
env_file = f".env.{app_env}"
if Path(env_file).exists():
    load_dotenv(env_file)
elif Path(".env").exists():
    load_dotenv(".env")


TEST_PHONE = "919999900000"
results: list[tuple[str, bool, str]] = []


def record(step: str, passed: bool, detail: str = ""):
    results.append((step, passed, detail))
    icon = "✅ PASS" if passed else "❌ FAIL"
    print(f"  {icon} — {step}" + (f" — {detail}" if detail else ""))


async def run_tests():
    print("=" * 60)
    print(f"NaukriSaathi — Integration Test Flow  [ENV: {app_env}]")
    print("=" * 60)

    # ── Step 1: Validate imports ──
    print("\n[Step 1] Validate imports...")
    try:
        from utils.logger import get_logger
        from utils.phone import normalise_phone
        from utils.text import clean_text, is_affirmative, extract_number
        from intelligence.skills_taxonomy import resolve_skill, get_all_canonical_keys
        from intelligence.entity_extractor import extract_entities, detect_intent
        from intelligence.embedding_service import load_model, embed
        from integrations.supabase_client import (
            init_supabase, get_conversation, upsert_conversation,
            update_conversation_state, create_worker, get_worker_by_phone,
            delete_worker_by_phone, delete_conversation,
        )
        from integrations.groq_client import init_groq
        from integrations.claude_client import init_claude
        from bot.router import route_message
        from bot.messages import get_message, WELCOME_LANGUAGE_SELECT
        record("Import all modules", True)
    except Exception as e:
        record("Import all modules", False, str(e))
        traceback.print_exc()
        return

    # ── Step 2: Connect to Supabase ──
    print("\n[Step 2] Connect to Supabase...")
    try:
        supabase_url = os.getenv("SUPABASE_URL", "")
        supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        if not supabase_url or not supabase_key:
            record("Supabase connection", False, "SUPABASE_URL or SUPABASE_SERVICE_KEY not set")
        else:
            init_supabase(supabase_url, supabase_key)
            await get_conversation("000000000000")  # smoke test
            record("Supabase connection", True, "Connected successfully")
    except Exception as e:
        record("Supabase connection", False, str(e))
        traceback.print_exc()
        return

    # ── Step 3: Init AI clients ──
    print("\n[Step 3] Init AI clients...")
    try:
        groq_key = os.getenv("GROQ_API_KEY", "")
        anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
        if groq_key:
            init_groq(groq_key)
            record("Groq client init", True)
        else:
            record("Groq client init", False, "GROQ_API_KEY not set")

        if anthropic_key:
            init_claude(anthropic_key)
            record("Claude client init", True)
        else:
            record("Claude client init", False, "ANTHROPIC_API_KEY not set (fallback won't work)")
    except Exception as e:
        record("AI client init", False, str(e))

    # ── Step 4: Clean up previous test data ──
    print("\n[Step 4] Clean up previous test data...")
    try:
        await delete_worker_by_phone(TEST_PHONE)
        await delete_conversation(TEST_PHONE)
        record("Cleanup previous test data", True)
    except Exception as e:
        record("Cleanup previous test data", False, str(e))

    # ── Step 5: State machine — IDLE → LANGUAGE_SELECTED ──
    print("\n[Step 5] Simulate new user: IDLE → LANGUAGE_SELECTED...")
    try:
        await upsert_conversation(TEST_PHONE, "IDLE", {}, user_type=None)
        convo = await get_conversation(TEST_PHONE)
        assert convo is not None, "Conversation should exist"
        assert convo["state"] == "IDLE", f"Expected IDLE, got {convo['state']}"

        from bot.messages import WELCOME_LANGUAGE_SELECT
        assert "NaukriSaathi" in WELCOME_LANGUAGE_SELECT
        await update_conversation_state(TEST_PHONE, "LANGUAGE_SELECTED", {})
        record("IDLE → LANGUAGE_SELECTED", True, "Welcome message verified")
    except Exception as e:
        record("IDLE → LANGUAGE_SELECTED", False, str(e))

    # ── Step 6: LANGUAGE_SELECTED → INTENT_SELECTED (Hindi) ──
    print("\n[Step 6] Language selection: '1' (Hindi) → INTENT_SELECTED...")
    try:
        temp_data = {"language": "hindi"}
        await update_conversation_state(TEST_PHONE, "INTENT_SELECTED", temp_data)
        convo = await get_conversation(TEST_PHONE)
        assert convo["state"] == "INTENT_SELECTED"
        raw_temp = convo.get("temp_data")
        td = json.loads(raw_temp) if isinstance(raw_temp, str) else raw_temp
        assert td.get("language") == "hindi"
        record("Language → Hindi, state=INTENT_SELECTED", True)
    except Exception as e:
        record("Language → Hindi, state=INTENT_SELECTED", False, str(e))

    # ── Step 7: INTENT_SELECTED → WORKER_INTRO ──
    print("\n[Step 7] Intent selection: '1' (Worker) → WORKER_INTRO...")
    try:
        temp_data["intent"] = "worker"
        await upsert_conversation(TEST_PHONE, "WORKER_INTRO", temp_data, user_type="worker")
        convo = await get_conversation(TEST_PHONE)
        assert convo["state"] == "WORKER_INTRO", f"Expected WORKER_INTRO, got {convo['state']}"
        assert convo["user_type"] == "worker"
        record("Intent → Worker, state=WORKER_INTRO", True)
    except Exception as e:
        record("Intent → Worker, state=WORKER_INTRO", False, str(e))

    # ── Step 8: WORKER_INTRO → WORKER_DETAILS (partial data) ──
    print("\n[Step 8] Worker intro with partial data → WORKER_DETAILS...")
    try:
        temp_data["name"] = "Ramesh"
        temp_data["canonical_skill"] = "plumber"
        # city still missing — should trigger WORKER_DETAILS
        await update_conversation_state(TEST_PHONE, "WORKER_DETAILS", temp_data)
        convo = await get_conversation(TEST_PHONE)
        assert convo["state"] == "WORKER_DETAILS", f"Expected WORKER_DETAILS, got {convo['state']}"
        record("WORKER_INTRO → WORKER_DETAILS", True)
    except Exception as e:
        record("WORKER_INTRO → WORKER_DETAILS", False, str(e))

    # ── Step 9: WORKER_DETAILS → WORKER_CONFIRM (all data) ──
    print("\n[Step 9] Fill remaining fields → WORKER_CONFIRM...")
    try:
        temp_data["city"] = "Chandigarh"
        temp_data["area"] = "Sector 17"
        temp_data["experience_years"] = 8
        temp_data["languages"] = ["Hindi", "Punjabi"]
        await update_conversation_state(TEST_PHONE, "WORKER_CONFIRM", temp_data)
        convo = await get_conversation(TEST_PHONE)
        assert convo["state"] == "WORKER_CONFIRM", f"Expected WORKER_CONFIRM, got {convo['state']}"
        record("WORKER_DETAILS → WORKER_CONFIRM", True)
    except Exception as e:
        record("WORKER_DETAILS → WORKER_CONFIRM", False, str(e))

    # ── Step 10: Entity extraction ──
    print("\n[Step 10] Entity extraction test...")
    test_message = "Mera naam Ramesh hai, main plumber hoon, Chandigarh mein rehta hoon, 8 saal ka experience hai"
    extracted = {"canonical_skill": "plumber", "city": "Chandigarh", "experience_years": 8}
    try:
        from intelligence.entity_extractor import extract_entities
        extracted = await extract_entities(test_message)
        record("Entity extraction", True,
               f"skill={extracted.get('canonical_skill')}, "
               f"city={extracted.get('city')}, "
               f"exp={extracted.get('experience_years')}, "
               f"confidence={extracted.get('confidence')}")

        skill = extracted.get("canonical_skill")
        if skill:
            from intelligence.skills_taxonomy import resolve_skill
            resolved = resolve_skill(skill)
            if resolved:
                skill = resolved
            record("Skill resolved", True, f"canonical={skill}")
        else:
            record("Skill resolved", False, "No skill extracted")
    except Exception as e:
        record("Entity extraction", False, str(e))
        traceback.print_exc()

    # ── Step 11: WORKER_CONFIRM → WORKER_COMPLETE (save profile) ──
    print("\n[Step 11] Save worker profile → WORKER_COMPLETE...")
    try:
        canonical = extracted.get("canonical_skill") or "plumber"
        from intelligence.skills_taxonomy import resolve_skill
        resolved = resolve_skill(canonical)
        if resolved:
            canonical = resolved

        temp_data["canonical_skill"] = canonical
        temp_data["skill_raw"] = extracted.get("skill_raw", "plumber")
        temp_data["area"] = extracted.get("area") or "Sector 17"
        temp_data["city"] = extracted.get("city") or "Chandigarh"
        temp_data["experience_years"] = extracted.get("experience_years") or 8
        temp_data["languages"] = extracted.get("languages") or ["Hindi", "English"]

        worker_data = {
            "phone": TEST_PHONE,
            "name": temp_data.get("name", "Ramesh"),
            "canonical_skill": temp_data.get("canonical_skill", "plumber"),
            "skill_raw": temp_data.get("skill_raw", "plumber"),
            "area": temp_data.get("area", "Sector 17"),
            "city": temp_data.get("city", "Chandigarh"),
            "experience_years": temp_data.get("experience_years", 8),
            "languages": temp_data.get("languages", ["Hindi"]),
            "is_active": True,
            "approval_status": "approved",
        }
        from integrations.supabase_client import create_worker
        result = await create_worker(worker_data)
        assert result is not None, "Worker creation returned None"

        await update_conversation_state(TEST_PHONE, "WORKER_COMPLETE", temp_data)
        convo = await get_conversation(TEST_PHONE)
        assert convo["state"] == "WORKER_COMPLETE"
        record("Worker saved, state=WORKER_COMPLETE", True, f"id={result.get('id')}")
    except Exception as e:
        record("Worker saved, state=WORKER_COMPLETE", False, str(e))

    # ── Step 12: Verify worker in DB ──
    print("\n[Step 12] Verify worker in DB...")
    try:
        from integrations.supabase_client import get_worker_by_phone
        worker = await get_worker_by_phone(TEST_PHONE)
        assert worker is not None, "Worker not found"
        assert worker["name"] == "Ramesh"
        assert worker["is_active"] is True
        record("Worker verified in DB", True,
               f"name={worker['name']}, skill={worker['canonical_skill']}, city={worker['city']}")
    except Exception as e:
        record("Worker verified in DB", False, str(e))

    # ── Step 13: Taxonomy resolution ──
    print("\n[Step 13] Taxonomy resolution...")
    try:
        from intelligence.skills_taxonomy import resolve_skill
        tests = [
            ("plumber", "plumber"),
            ("bijli wala", "electrician"),
            ("safai wali", "maid"),
            ("khana banata hoon", "cook"),
            ("AC repair karta hoon", "ac_repair"),
        ]
        all_passed = True
        for raw, expected in tests:
            got = resolve_skill(raw)
            ok = got == expected
            print(f"    {'✅' if ok else '❌'} '{raw}' → '{got}'" + (f" (expected '{expected}')" if not ok else ""))
            all_passed = all_passed and ok
        record("Taxonomy resolution", all_passed)
    except Exception as e:
        record("Taxonomy resolution", False, str(e))

    # ── Step 14: Phone normalisation ──
    print("\n[Step 14] Phone normalisation...")
    try:
        from utils.phone import normalise_phone
        tests = [
            ("+919876543210", "919876543210"),
            ("919876543210", "919876543210"),
            ("09876543210", "919876543210"),
            ("9876543210", "919876543210"),
            ("919876543210@s.whatsapp.net", "919876543210"),
        ]
        all_passed = True
        for raw, expected in tests:
            got = normalise_phone(raw)
            ok = got == expected
            print(f"    {'✅' if ok else '❌'} '{raw}' → '{got}'" + (f" (expected '{expected}')" if not ok else ""))
            all_passed = all_passed and ok
        record("Phone normalisation", all_passed)
    except Exception as e:
        record("Phone normalisation", False, str(e))

    # ── Step 15: Cleanup ──
    print("\n[Step 15] Cleanup...")
    try:
        from integrations.supabase_client import delete_worker_by_phone, delete_conversation, get_worker_by_phone
        await delete_worker_by_phone(TEST_PHONE)
        await delete_conversation(TEST_PHONE)
        worker = await get_worker_by_phone(TEST_PHONE)
        assert worker is None, "Worker should be deleted"
        record("Cleanup", True)
    except Exception as e:
        record("Cleanup", False, str(e))

    # ── Summary ──
    print("\n" + "=" * 60)
    total = len(results)
    passed = sum(1 for _, p, _ in results if p)
    failed = total - passed
    for step, p, detail in results:
        icon = "✅" if p else "❌"
        print(f"  {icon} {step}" + (f" — {detail}" if detail else ""))
    print(f"\n  Total: {total}  |  Passed: {passed}  |  Failed: {failed}")
    print(f"\n  {'🎉 ALL TESTS PASSED!' if failed == 0 else f'⚠️  {failed} test(s) failed'}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(run_tests())
