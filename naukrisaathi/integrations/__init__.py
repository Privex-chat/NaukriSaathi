"""Integrations package — WhatsApp, Supabase, Razorpay, Groq, Claude clients."""

from integrations.supabase_client import (
    init_supabase, get_client as get_supabase_client,
    get_conversation, upsert_conversation, update_conversation_state,
    create_worker, get_worker_by_phone, update_worker, update_worker_embedding,
    update_worker_geo,
    set_worker_active, soft_delete_worker, search_workers, delete_worker_by_phone,
    create_search, get_search, update_search, get_searches,
    get_recent_employer_searches,
    create_payment, update_payment_status, get_payment_by_razorpay_id,
    delete_conversation,
)
from integrations.whatsapp import init_whatsapp, send_message, download_media, parse_webhook
from integrations.razorpay_client import init_razorpay, create_payment_link
from integrations.groq_client import init_groq
from integrations.claude_client import init_claude

__all__ = [
    "init_supabase", "get_supabase_client",
    "get_conversation", "upsert_conversation", "update_conversation_state",
    "create_worker", "get_worker_by_phone", "update_worker", "update_worker_embedding",
    "update_worker_geo",
    "set_worker_active", "soft_delete_worker", "search_workers", "delete_worker_by_phone",
    "create_search", "get_search", "update_search", "get_searches",
    "get_recent_employer_searches",
    "create_payment", "update_payment_status", "get_payment_by_razorpay_id",
    "delete_conversation",
    "init_whatsapp", "send_message", "download_media", "parse_webhook",
    "init_razorpay", "create_payment_link",
    "init_groq", "init_claude",
]
