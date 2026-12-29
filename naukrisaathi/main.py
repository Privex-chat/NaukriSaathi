"""
NaukriSaathi — FastAPI application entry point.
WhatsApp-native hyperlocal labour marketplace for India.
"""

import os
import hmac
import json
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic_settings import BaseSettings

from utils.logger import get_logger, log_info, log_warning, log_error
from utils.phone import normalise_phone
from utils.request_guard import (
    is_duplicate_message, get_phone_lock, is_rate_limited, consume_llm_budget,
    is_llm_budget_exceeded,
    set_current_llm_phone, reset_current_llm_phone, LLMBudgetExceededError,
)


def _resolve_env_file() -> str:
    app_env = os.getenv("APP_ENV", "development").lower().strip()
    env_file = f".env.{app_env}"
    if Path(env_file).exists():
        return env_file
    if Path(".env").exists():
        return ".env"
    return ".env"


class Settings(BaseSettings):
    # App
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_base_url: str = "http://192.168.29.205:8000"
    log_level: str = "DEBUG"

    # WhatsApp
    whatsapp_mode: str = "evolution"
    evolution_api_url: str = ""
    evolution_api_key: str = ""
    evolution_instance: str = "naukrisaathi"
    evolution_webhook_secret: str = ""
    meta_access_token: str = ""
    meta_phone_number_id: str = ""
    meta_verify_token: str = ""
    meta_app_secret: str = ""

    # Supabase
    supabase_url: str = ""
    supabase_service_key: str = ""

    # Razorpay
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # AI
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_whisper_model: str = "whisper-large-v3"
    groq_reasoning_effort: str = "medium"
    anthropic_api_key: str = ""

    # Admin
    admin_username: str = "admin"
    admin_password: str = "change_this_strong_password"

    # Ops — startup alert recipient (also read directly by scripts/watchdog.py)
    admin_alert_phone: str = ""

    # Config
    search_price_paise: int = 2000  # 2000 paise = ₹20
    max_results_per_search: int = 5
    similarity_threshold: float = 0.65
    embedding_load_mode: str = "lazy"

    # Payment toggle — free by default; flip via PAYMENT_ENABLED=true
    # when monetisation returns. The Razorpay path stays fully wired.
    payment_enabled: bool = False

    # Geo
    geo_max_radius_km: float = 15.0

    class Config:
        env_file = _resolve_env_file()
        env_file_encoding = "utf-8"
        extra = "ignore"  # ponytail: .env also carries watchdog-only vars (scripts/watchdog.py reads them via os.getenv)

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() == "development"

    @property
    def is_prod(self) -> bool:
        return self.app_env.lower() == "production"


settings = Settings()
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from utils.logger import set_log_level
    set_log_level(settings.log_level)

    log_info(logger, "Starting NaukriSaathi...",
             env=settings.app_env,
             base_url=settings.app_base_url,
             whatsapp_mode=settings.whatsapp_mode,
             payment_enabled=settings.payment_enabled)

    if settings.is_dev:
        log_info(logger, "DEVELOPMENT MODE — Razorpay test keys, lazy embedding, debug logging")

    if not settings.payment_enabled:
        log_info(logger, "PAYMENT DISABLED — all searches will be free")

    # Init Supabase
    from integrations.supabase_client import init_supabase
    init_supabase(settings.supabase_url, settings.supabase_service_key)

    # Init WhatsApp
    from integrations.whatsapp import init_whatsapp
    init_whatsapp(settings.whatsapp_mode)

    if settings.whatsapp_mode == "evolution":
        from integrations.evolution_client import init_evolution
        init_evolution(settings.evolution_api_url, settings.evolution_api_key,
                       settings.evolution_instance)
        if settings.is_prod and not settings.evolution_webhook_secret:
            log_warning(logger, "EVOLUTION_WEBHOOK_SECRET is empty — POST /webhook accepts unauthenticated requests")
    else:
        from integrations.meta_client import init_meta
        init_meta(settings.meta_access_token, settings.meta_phone_number_id,
                  settings.meta_verify_token)
        if settings.is_prod and not settings.meta_app_secret:
            log_warning(logger, "META_APP_SECRET is empty — Meta POST /webhook accepts unsigned requests")

    # Init Razorpay
    from integrations.razorpay_client import init_razorpay
    init_razorpay(settings.razorpay_key_id, settings.razorpay_key_secret,
                  settings.razorpay_webhook_secret, settings.app_base_url)

    # Init AI clients
    from integrations.groq_client import init_groq
    from integrations.claude_client import init_claude
    init_groq(
        settings.groq_api_key,
        model=settings.groq_model,
        whisper_model=settings.groq_whisper_model,
        reasoning_effort=settings.groq_reasoning_effort,
    )
    init_claude(settings.anthropic_api_key)

    # Init Admin — pass app_env so the badge renders correctly in every environment
    from admin.routes import init_admin
    init_admin(settings.admin_username, settings.admin_password, settings.app_env)

    # Init Geo cache
    from intelligence.geo_service import init_geo
    init_geo()

    # Load embedding model
    if settings.embedding_load_mode == "startup":
        log_info(logger, "Loading embedding model at startup...")
        from intelligence.embedding_service import load_model
        load_model()
        log_info(logger, "Embedding model loaded")
    else:
        log_info(logger, "Embedding model set to lazy-load on first use")

    log_info(logger, "NaukriSaathi ready!",
             env=settings.app_env,
             whatsapp_mode=settings.whatsapp_mode,
             embedding_mode=settings.embedding_load_mode,
             payment_enabled=settings.payment_enabled,
             geo_max_radius_km=settings.geo_max_radius_km)

    await _send_startup_alert()
    yield
    log_info(logger, "Shutting down NaukriSaathi...")
    if settings.whatsapp_mode == "evolution":
        from integrations.evolution_client import close_evolution
        await close_evolution()
    from intelligence.geo_service import close_geo
    await close_geo()


async def _send_startup_alert() -> None:
    """Best-effort 'I'm alive' WhatsApp ping to ADMIN_ALERT_PHONE on boot."""
    admin_raw = settings.admin_alert_phone.strip()
    admin = normalise_phone(admin_raw) if admin_raw else None
    if not admin:
        return
    try:
        wa_state = ""
        if settings.whatsapp_mode == "evolution":
            from integrations.evolution_client import get_connection_state
            state = await get_connection_state()
            wa_state = f" ({state or 'unreachable'})"
        from integrations.whatsapp import send_message
        sent = await send_message(
            admin,
            "🟢 NaukriSaathi started\n"
            f"env: {settings.app_env}\n"
            f"version: {app.version}\n"
            f"whatsapp: {settings.whatsapp_mode}{wa_state}\n"
            f"payment: {'on' if settings.payment_enabled else 'off'}\n"
            f"embedding: {settings.embedding_load_mode}",
        )
        if not sent:
            log_error(logger, "Startup alert send_message returned falsy")
    except Exception as e:
        log_error(logger, "Failed to send startup alert", error=str(e))


app = FastAPI(
    title="NaukriSaathi",
    version="1.2.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.is_dev else None,
    redoc_url="/redoc" if settings.is_dev else None,
)

from admin.routes import router as admin_router
app.include_router(admin_router)


@app.get("/")
async def health():
    return {
        "status": "ok",
        "service": "NaukriSaathi",
        "version": "1.2.0",
        "env": settings.app_env,
        "payment_enabled": settings.payment_enabled,
    }


@app.get("/webhook")
async def webhook_verify(request: Request):
    mode = request.query_params.get("hub.mode", "")
    token = request.query_params.get("hub.verify_token", "")
    challenge = request.query_params.get("hub.challenge", "")

    if mode and token:
        from integrations.meta_client import verify_webhook
        result = verify_webhook(mode, token, challenge)
        if result:
            return PlainTextResponse(content=result)
    return PlainTextResponse(content="Forbidden", status_code=403)


async def _send_budget_notice(phone: str, lang: str | None = None) -> None:
    """Tell an over-budget phone to come back tomorrow, in their language."""
    from utils.analytics import track
    import utils.analytics as analytics
    from integrations.whatsapp import send_message
    from bot.messages import get_message, LLM_BUDGET_EXCEEDED

    if lang is None:
        # Best-effort language lookup; default hinglish on any miss.
        try:
            from integrations.supabase_client import get_user_language
            lang = await get_user_language(phone)
        except Exception:
            lang = "hinglish"

    track(phone, analytics.LLM_BUDGET_EXCEEDED)
    try:
        await send_message(phone, get_message(LLM_BUDGET_EXCEEDED, lang))
    except Exception as e:
        log_error(logger, "Failed to send budget notice", phone=phone, error=str(e))


@app.post("/webhook")
async def webhook_receive(request: Request):
    raw_body = await request.body()

    if settings.whatsapp_mode == "evolution" and settings.evolution_webhook_secret:
        provided = (
            request.headers.get("x-webhook-secret", "")
            or request.query_params.get("token", "")
        )
        if not provided or not hmac.compare_digest(provided, settings.evolution_webhook_secret):
            log_warning(logger, "Rejected unauthorised /webhook request")
            return JSONResponse({"status": "forbidden"}, status_code=403)
    elif settings.whatsapp_mode == "meta" and settings.meta_app_secret:
        from integrations.meta_client import verify_webhook_signature
        sig = request.headers.get("x-hub-signature-256", "")
        if not verify_webhook_signature(raw_body, sig, settings.meta_app_secret):
            log_warning(logger, "Rejected unauthorised Meta /webhook request")
            return JSONResponse({"status": "forbidden"}, status_code=403)

    try:
        body = json.loads(raw_body)
    except Exception:
        return JSONResponse({"status": "ok"})

    try:
        from integrations.whatsapp import parse_webhook_all
        parsed_items = parse_webhook_all(body)

        if not parsed_items:
            return JSONResponse({"status": "ok"})

        for parsed in parsed_items:
            try:
                await _handle_parsed_message(parsed)
            except Exception as item_err:
                log_error(logger, "Webhook message item error",
                          message_id=parsed.get("message_id", ""),
                          error=str(item_err))

    except Exception as e:
        log_error(logger, "Webhook processing error", error=str(e))

    return JSONResponse({"status": "ok"})


async def _handle_parsed_message(parsed: dict) -> None:
    phone_raw = parsed.get("phone_raw", "")
    phone = normalise_phone(phone_raw)
    if not phone:
        log_error(logger, "Could not normalise phone", raw=phone_raw)
        return

    message_id = parsed.get("message_id", "")
    message_key = parsed.get("message_key")
    live_lid = parsed.get("lid")

    # ── DEDUP: Skip if we already processed this message ──
    if is_duplicate_message(message_id):
        return

    # ── RATE LIMIT: Throttle spammy users ──
    if is_rate_limited(phone):
        from utils.analytics import track
        import utils.analytics as analytics
        track(phone, analytics.RATE_LIMITED)
        return

    msg_type = parsed.get("type", "text")
    text = parsed.get("text", "")
    media_url = parsed.get("media_url")
    media_id = parsed.get("media_id")

    if msg_type == "text" and not text.strip():
        return

    log_info(logger, "Incoming message",
             phone=phone, type=msg_type,
             text_preview=text[:80] if text else "",
             platform=parsed.get("platform"))

    # Actual LLM budget consumption happens right before Groq/Claude/Whisper calls
    # so free commands ("hi", "1", "HA", "PAUSE", "STOP", "HELP") keep working even
    # if a user exhausts their daily LLM cap.
    if msg_type == "text" and text:
        # Non-blocking native "typing…" indicator (never stalls /webhook).
        from integrations.whatsapp import send_typing_bg
        send_typing_bg(phone, 12000, live_lid=live_lid)

    # States where raw media bytes are consumed directly (photo / voice
    # intro / ID document) instead of being transcribed.
    _MEDIA_STATES = ("WORKER_MEDIA", "WORKER_VERIFY_ID")

    media_bytes = None

    # Handle media messages (voice notes + images)
    if msg_type in ("audio", "image"):
        from integrations.supabase_client import get_conversation_if_fresh as _gc
        _cv = await _gc(phone, ttl_hours=6)
        _state = (_cv or {}).get("state", "IDLE")
        _td = (_cv or {}).get("temp_data", {})
        if isinstance(_td, str):
            try:
                _td = json.loads(_td)
            except Exception:
                _td = {}
        _lang = (_td or {}).get("language", "hinglish") if isinstance(_td, dict) else "hinglish"

        from integrations.whatsapp import download_media, send_typing_bg

        if msg_type == "audio":
            from utils.analytics import track
            import utils.analytics as analytics
            track(phone, analytics.VOICE_NOTE_RECEIVED)

            if _state in _MEDIA_STATES:
                send_typing_bg(phone, 12000, live_lid=live_lid)
                # Voice intro — raw bytes, no transcription needed.
                media_bytes = await download_media(
                    media_url=media_url, media_id=media_id,
                    message_id=message_id, message_key=message_key,
                )
            else:
                # Check budget BEFORE downloading audio (avoids abuse downloads
                # while only consuming a budget unit if download succeeds).
                if is_llm_budget_exceeded(phone):
                    await _send_budget_notice(phone, _lang)
                    return

                # Non-blocking typing indicator while downloading + transcribing.
                send_typing_bg(phone, 20000, live_lid=live_lid)

                audio_bytes = await download_media(
                    media_url=media_url, media_id=media_id,
                    message_id=message_id, message_key=message_key,
                )
                if audio_bytes:
                    if not consume_llm_budget(phone):
                        await _send_budget_notice(phone, _lang)
                        return
                    from intelligence.voice_pipeline import transcribe
                    text = await transcribe(audio_bytes)
                    log_info(logger, "Voice transcribed", phone=phone,
                             text=text[:80] if text else "")
                if not text:
                    from integrations.supabase_client import log_message_bg as _lmb
                    from integrations.whatsapp import send_message as _sm
                    from bot.messages import get_message as _gm, VOICE_TRANSCRIPTION_FAILED as _VTF
                    _lmb(phone, "in", "[voice: transcription failed]", "audio")
                    await _sm(phone, _gm(_VTF, _lang))
                    return

        elif _state in _MEDIA_STATES:  # image — only download in media states
            send_typing_bg(phone, 12000, live_lid=live_lid)
            media_bytes = await download_media(
                media_url=media_url, media_id=media_id,
                message_id=message_id, message_key=message_key,
            )

    # ── MESSAGE LOG: record the inbound turn (fire-and-forget) ──
    # Voice notes log their transcript; raw media logs a marker.
    from integrations.supabase_client import log_message_bg
    if msg_type == "audio":
        log_message_bg(phone, "in", f"[voice] {text}".strip(), "audio")
    elif msg_type == "image":
        log_message_bg(phone, "in", "[image]", "image")
    else:
        log_message_bg(phone, "in", text, "text")

    # ── PER-PHONE LOCK: Prevent concurrent state machine corruption ──
    async with get_phone_lock(phone):
        token = set_current_llm_phone(phone)
        try:
            from bot.router import route_message
            await route_message(
                phone=phone,
                text=text,
                msg_type=msg_type,
                media_bytes=media_bytes,
                search_price_paise=settings.search_price_paise,
                max_results=settings.max_results_per_search,
                app_base_url=settings.app_base_url,
                similarity_threshold=settings.similarity_threshold,
                payment_enabled=settings.payment_enabled,
                geo_max_radius_km=settings.geo_max_radius_km,
            )
        except LLMBudgetExceededError:
            await _send_budget_notice(phone)
        finally:
            reset_current_llm_phone(token)


@app.get("/payment-callback")
async def payment_callback_get(request: Request):
    """
    Razorpay redirects the user's browser here after payment.
    We MUST verify the signature before processing — without this anyone
    could craft a GET request and receive paid results for free.
    """
    try:
        params = request.query_params
        razorpay_payment_link_id = params.get("razorpay_payment_link_id", "")
        razorpay_payment_link_reference_id = params.get("razorpay_payment_link_reference_id", "")
        razorpay_payment_link_status = params.get("razorpay_payment_link_status", "")
        razorpay_payment_id = params.get("razorpay_payment_id", "")
        razorpay_signature = params.get("razorpay_signature", "")

        log_info(logger, "Payment callback GET",
                 link_id=razorpay_payment_link_id,
                 payment_id=razorpay_payment_id,
                 status=razorpay_payment_link_status)

        # Verify Razorpay signature before doing anything
        if not razorpay_signature:
            log_error(logger, "Payment callback missing signature")
            return PlainTextResponse("Invalid payment callback. Please contact support.",
                                     status_code=400)

        from integrations.razorpay_client import verify_payment_signature
        if not verify_payment_signature(
            payment_link_id=razorpay_payment_link_id,
            payment_link_reference_id=razorpay_payment_link_reference_id,
            payment_link_status=razorpay_payment_link_status,
            razorpay_payment_id=razorpay_payment_id,
            signature=razorpay_signature,
        ):
            log_error(logger, "Payment callback signature verification failed",
                      link_id=razorpay_payment_link_id)
            return PlainTextResponse("Payment verification failed. Please contact support.",
                                     status_code=400)

        if razorpay_payment_link_status == "paid":
            await _process_payment(razorpay_payment_link_id, razorpay_payment_id)

        return PlainTextResponse("Payment processed. You can close this page and check WhatsApp.")
    except Exception as e:
        log_error(logger, "Payment callback error", error=str(e))
        return PlainTextResponse("Payment processing error. Please contact support.",
                                 status_code=500)


@app.post("/payment-callback")
async def payment_callback_post(request: Request):
    try:
        body = await request.body()
        signature = request.headers.get("x-razorpay-signature", "")

        if not signature:
            log_error(logger, "Razorpay webhook missing signature header")
            return JSONResponse({"status": "missing_signature"}, status_code=400)

        from integrations.razorpay_client import verify_webhook_signature
        if not verify_webhook_signature(body, signature):
            log_error(logger, "Invalid Razorpay webhook signature")
            return JSONResponse({"status": "invalid_signature"}, status_code=400)

        payload = json.loads(body)
        event = payload.get("event", "")

        if event == "payment_link.paid":
            link_entity = payload.get("payload", {}).get("payment_link", {}).get("entity", {})
            link_id = link_entity.get("id", "")
            payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
            payment_id = payment_entity.get("id", "")

            log_info(logger, "Payment webhook: link paid", link_id=link_id, payment_id=payment_id)
            await _process_payment(link_id, payment_id)

    except Exception as e:
        log_error(logger, "Payment webhook error", error=str(e))
        return JSONResponse({"status": "error"}, status_code=500)

    return JSONResponse({"status": "ok"})


async def _process_payment(payment_link_id: str, payment_id: str):
    """
    Process payment completion — idempotent.

    Idempotency gate: we check search.results_sent > 0, NOT payment.status.
    Reason: if the server crashes after marking the payment paid but before
    sending results, using payment.status as the gate would silently drop
    the delivery on the next retry. results_sent == 0 means we must still
    attempt delivery regardless of payment record status.
    """
    from integrations.supabase_client import (
        get_payment_by_razorpay_id, update_payment_status,
        get_search, update_search, get_conversation,
    )

    payment = await get_payment_by_razorpay_id(payment_link_id)
    if not payment:
        log_error(logger, "Payment record not found", link_id=payment_link_id)
        return

    search_id = payment.get("search_id")
    employer_phone = payment.get("employer_phone")

    if not search_id or not employer_phone:
        log_error(logger, "Missing search_id or phone in payment", payment=payment)
        return

    # Serialise with inbound messages from the same employer to prevent state races.
    async with get_phone_lock(employer_phone):
        search = await get_search(search_id)
        if not search:
            log_error(logger, "Search record not found for payment",
                      search_id=search_id, link_id=payment_link_id)
            return

        # Primary idempotency gate: results_sent > 0 OR results_data already written
        # (handles both delivered lists and empty-result notices without retrying forever,
        # while still retrying when send_message() failed transiently).
        if (search.get("results_sent") or 0) > 0 or search.get("results_data") is not None:
            log_info(logger, "Results already sent, skipping", search_id=search_id)
            return

        # Mark payment and search as paid (safe to repeat on retry)
        if not await update_payment_status(payment_link_id, "paid"):
            log_error(logger, "Failed to update payment status", link_id=payment_link_id)
        if not await update_search(search_id, {"paid": True, "payment_id": payment_id}):
            log_error(logger, "Failed to mark search paid", search_id=search_id)

        convo = await get_conversation(employer_phone)
        convo_state = (convo or {}).get("state", "IDLE")
        if convo:
            convo_temp = convo.get("temp_data")
            if isinstance(convo_temp, str):
                try:
                    convo_temp = json.loads(convo_temp)
                except (json.JSONDecodeError, TypeError):
                    convo_temp = {}
            elif not isinstance(convo_temp, dict):
                convo_temp = {}
        else:
            convo_temp = {}

        # Always source query parameters from the paid `searches` row (not mutable
        # conversation temp_data), while preserving language and shown worker IDs.
        temp_data = {
            "language": convo_temp.get("language", "hinglish"),
            "_shown_worker_ids": convo_temp.get("_shown_worker_ids") or [],
            "search_id": search_id,
            "canonical_skill": search.get("canonical_skill") or "",
            "skill_raw": search.get("skill_query") or search.get("canonical_skill") or "",
            "area": search.get("area") or "",
            "city": search.get("city") or "",
            "preferred_language": search.get("preferred_language"),
            "preferred_gender": search.get("preferred_gender"),
            "verified_only": bool(search.get("verified_only")),
            "job_type": search.get("job_type"),
        }
        if convo_temp.get("_is_worker") or (convo and convo.get("user_type") == "worker"):
            temp_data["_is_worker"] = True

        # Track payment completion
        from utils.analytics import track
        import utils.analytics as analytics
        track(employer_phone, analytics.EMPLOYER_PAYMENT_COMPLETED, {
            "search_id": search_id, "amount_paise": payment.get("amount_paise", 2000)
        })

        convo_search_id = convo_temp.get("search_id")
        update_state = (
            (convo_state == "EMPLOYER_AWAITING_PAYMENT" and convo_search_id == search_id)
            or convo_state in ("IDLE", "EMPLOYER_COMPLETE")
        )

        from bot.employer_flow import handle_employer_payment_complete
        delivered = await handle_employer_payment_complete(
            phone=employer_phone,
            temp_data=temp_data,
            max_results=settings.max_results_per_search,
            similarity_threshold=settings.similarity_threshold,
            geo_max_radius_km=settings.geo_max_radius_km,
            update_convo_state=update_state,
            convo_temp_data=convo_temp if not update_state else None,
        )
        if not delivered:
            raise RuntimeError(f"Failed to deliver paid search results for {search_id}")
