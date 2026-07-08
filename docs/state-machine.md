# NaukriSaathi — Conversation State Machine

Every WhatsApp user lives in exactly one state at a time, stored in `conversations.state` with `conversations.temp_data` as the scratchpad. This document is the single source of truth for valid states, transitions, and escape hatches.

---

## 1. State Diagram

```mermaid
stateDiagram-v2
    [*] --> IDLE

    IDLE --> LANGUAGE_SELECTED: first message
    IDLE --> RETURNING_WORKER_MENU: phone exists in workers
    IDLE --> RETURNING_EMPLOYER_MENU: phone has search history

    LANGUAGE_SELECTED --> INTENT_SELECTED: reply 1-5 (new user)
    LANGUAGE_SELECTED --> RETURNING_WORKER_MENU: reply 1-5 (LANGUAGE switch, worker)
    LANGUAGE_SELECTED --> RETURNING_EMPLOYER_MENU: reply 1-5 (LANGUAGE switch, employer)

    INTENT_SELECTED --> WORKER_INTRO: reply 1 (Worker)
    INTENT_SELECTED --> WORKER_ALREADY_EXISTS: reply 1 + worker row exists
    INTENT_SELECTED --> EMPLOYER_QUERY: reply 2 (Employer)

    WORKER_ALREADY_EXISTS --> WORKER_INTRO: reply 1 (Update)
    WORKER_ALREADY_EXISTS --> RETURNING_WORKER_MENU: reply 2 (Keep)

    WORKER_INTRO --> WORKER_INTRO: awaiting disambiguation
    WORKER_INTRO --> WORKER_DETAILS: missing fields
    WORKER_INTRO --> WORKER_CONFIRM: complete profile

    WORKER_DETAILS --> WORKER_DETAILS: still missing
    WORKER_DETAILS --> WORKER_CONFIRM: complete

    WORKER_CONFIRM --> WORKER_MEDIA: HA (profile saved)
    WORKER_CONFIRM --> WORKER_INTRO: NAHI
    WORKER_CONFIRM --> WORKER_CONFIRM: correction

    WORKER_MEDIA --> WORKER_MEDIA: photo or voice intro received
    WORKER_MEDIA --> WORKER_COMPLETE: SKIP / any text

    WORKER_COMPLETE --> WORKER_VERIFY_ID: VERIFY command
    WORKER_VERIFY_ID --> WORKER_COMPLETE: ID photo received (pending) or NAHI

    WORKER_COMPLETE --> RETURNING_WORKER_MENU: any message

    EMPLOYER_QUERY --> EMPLOYER_LOCATION: skill known, location missing
    EMPLOYER_QUERY --> EMPLOYER_AWAITING_PAYMENT: all known, workers found
    EMPLOYER_QUERY --> EMPLOYER_NO_WORKERS_FOLLOWUP: all known, no workers
    EMPLOYER_QUERY --> EMPLOYER_SEARCH_AGAIN: replay via menu

    EMPLOYER_LOCATION --> EMPLOYER_AWAITING_PAYMENT: workers found
    EMPLOYER_LOCATION --> EMPLOYER_NO_WORKERS_FOLLOWUP: no workers
    EMPLOYER_LOCATION --> EMPLOYER_QUERY: extraction failed

    EMPLOYER_AWAITING_PAYMENT --> EMPLOYER_COMPLETE: payment callback
    EMPLOYER_AWAITING_PAYMENT --> EMPLOYER_QUERY: NAHI (cancel)
    EMPLOYER_AWAITING_PAYMENT --> EMPLOYER_AWAITING_PAYMENT: any other msg (resend link)

    EMPLOYER_NO_WORKERS_FOLLOWUP --> EMPLOYER_QUERY: new search
    EMPLOYER_NO_WORKERS_FOLLOWUP --> EMPLOYER_COMPLETE: notify-me opted in

    EMPLOYER_COMPLETE --> EMPLOYER_SEARCH_AGAIN: any message
    EMPLOYER_SEARCH_AGAIN --> EMPLOYER_QUERY: new search chosen
    EMPLOYER_SEARCH_AGAIN --> RETURNING_EMPLOYER_MENU: menu chosen

    EMPLOYER_FOLLOWUP_REPLY --> EMPLOYER_RATE_PICK: HA (found a worker)
    EMPLOYER_FOLLOWUP_REPLY --> EMPLOYER_QUERY: NAHI (free retry)
    EMPLOYER_RATE_PICK --> EMPLOYER_RATE_SCORE: worker number picked
    EMPLOYER_RATE_PICK --> EMPLOYER_COMPLETE: SKIP
    EMPLOYER_RATE_SCORE --> EMPLOYER_COMPLETE: 1-5 rating saved

    RETURNING_WORKER_MENU --> WORKER_INTRO: reply 1 (Update)
    RETURNING_WORKER_MENU --> WORKER_COMPLETE: reply 2 (Pause/Resume)
    RETURNING_WORKER_MENU --> EMPLOYER_QUERY: reply 3 (I want a worker)
    RETURNING_WORKER_MENU --> IDLE: reply 4 (Delete)

    RETURNING_EMPLOYER_MENU --> EMPLOYER_QUERY: reply 1 (replay) or 2 (new)
    RETURNING_EMPLOYER_MENU --> WORKER_INTRO: reply 3 (I'm a worker)

    WORKER_COMPLETE --> IDLE: STOP command
    RETURNING_WORKER_MENU --> IDLE: STOP command
    note right of IDLE: RESET/HI works<br/>from any state<br/>except IDLE itself
```

---

## 2. State Reference

| State | Who lives here | Exit on | `temp_data` expected |
|---|---|---|---|
| `IDLE` | Brand-new phones before first message, or STOP'd users | Any message | `{}` |
| `LANGUAGE_SELECTED` | Sent welcome, awaiting 1–5 (hindi/english/hinglish/punjabi/marathi). Also reached via the LANGUAGE command with `_lang_switch=true` — then a returning user bounces back to their menu in the new language. | Valid language choice | `{}` or `{..., _lang_switch}` |
| `INTENT_SELECTED` | Language chosen, awaiting worker/employer choice | `1` or `2` | `{language}` |
| `WORKER_INTRO` | Worker asked to describe themselves (name + skill + location) | Extraction complete | `{language, intent}` |
| `WORKER_DETAILS` | One or more required fields still missing | All must-haves filled | `{language, intent, ...partial profile}` |
| `WORKER_CONFIRM` | Summary shown, awaiting `HA` | Confirmation | Full profile |
| `WORKER_MEDIA` | Profile saved (new registrations enter as `approval_status='pending'` — searchable only after admin approval); optional photo / voice intro collection. Also entered via the PHOTO command. One stored object per kind; replacing asks HA/NAHI first (staged upload, old object deleted on commit); session upload cap stops spam | Both media on file (auto-done), cap hit, or any text | Full profile, `_staged_media?`, `_media_uploads` |
| `WORKER_ADD_SKILL` | Menu option 5; appending another canonical skill (max 3) | Skill resolved, maxed, or NAHI | `{language}` |
| `WORKER_REPORT_PICK` | REPORT command; picking which employer to report (list of recent lead recipients, or a pasted number) | Pick / number / NAHI | `{language, _report_options}` |
| `WORKER_REPORT_REASON` | Optional free-text reason for the report | Any text or SKIP | `{language, _report_target}` |
| `WORKER_VERIFY_ID` | VERIFY sent; waiting for an ID photo | Image (→ pending review) or NAHI | `{language}` |
| `WORKER_COMPLETE` | Worker saved. Next message bounces to returning menu. | Any message | Full profile |
| `WORKER_ALREADY_EXISTS` | User picked "I'm a worker" but already registered | Reply 1 or 2 | `{language, _existing_worker}` |
| `EMPLOYER_QUERY` | Employer asked what they need | Skill resolved | `{language, intent}` |
| `EMPLOYER_LOCATION` | Skill known, location missing | Location collected | `{language, intent, canonical_skill, skill_raw}` |
| `EMPLOYER_AWAITING_PAYMENT` | Payment link sent, waiting | Callback or cancel | `{..., search_id, payment_link_id, payment_link_url}` |
| `EMPLOYER_NO_WORKERS_FOLLOWUP` | Search returned zero workers | Notify opt-in or new search | `{..., notify_skill, notify_city}` |
| `EMPLOYER_FOLLOWUP_REPLY` | 24h check-in sent, awaiting HA/NAHI | Reply classified | `{..., _followup_search_id}` |
| `EMPLOYER_RATE_PICK` | Employer said HA; picking which worker they hired | Number or SKIP | `{..., _rate_workers, _rate_search_id}` |
| `EMPLOYER_RATE_SCORE` | Worker picked; awaiting 1–5 rating | Digit 1–5 | `{..., _rate_picked}` |
| `EMPLOYER_COMPLETE` | Results delivered (free by default; paid if `PAYMENT_ENABLED=true`) | Any message | Full search context |
| `EMPLOYER_SEARCH_AGAIN` | Just finished one search — offering another | `NEW` or menu choice | Full search context |
| `RETURNING_WORKER_MENU` | Identified returning worker | Menu choice 1–4 | `{language}` + merged with existing profile |
| `RETURNING_EMPLOYER_MENU` | Identified returning employer with history | Menu choice 1–3 | `{language, _last_search_id, _last_search_replayable}` |

---

## 3. Transition Table — Worker Flow

| From | Event | Guard | To | Side effects |
|---|---|---|---|---|
| `IDLE` | any message | phone has active worker | `RETURNING_WORKER_MENU` | `_handle_returning_worker` |
| `IDLE` | any message | no worker, no search history | `LANGUAGE_SELECTED` | Send welcome; track `first_message` |
| `LANGUAGE_SELECTED` | `1` / `2` / `3` | valid choice | `INTENT_SELECTED` | Persist `language`; track `language_selected` |
| `INTENT_SELECTED` | `1` | worker exists | `WORKER_ALREADY_EXISTS` | Offer update/keep |
| `INTENT_SELECTED` | `1` | no worker row | `WORKER_INTRO` | Track `worker_registration_started` |
| `INTENT_SELECTED` | `2` | always | `EMPLOYER_QUERY` | Track `employer_search_started` |
| `WORKER_INTRO` | free text | extraction ok, all must-haves | `WORKER_CONFIRM` | Show summary |
| `WORKER_INTRO` | free text | missing fields | `WORKER_DETAILS` | Ask for missing |
| `WORKER_INTRO` | free text | skill ambiguous | `WORKER_INTRO` (stay) | Show disambiguation menu |
| `WORKER_DETAILS` | free text | fields filled | `WORKER_CONFIRM` | Show summary |
| `WORKER_CONFIRM` | `HA` | — | `WORKER_COMPLETE` | `create_worker`; kick off embedding + geocode; send completion msg; track `worker_registration_completed` |
| `WORKER_CONFIRM` | `NAHI` | — | `WORKER_INTRO` | Restart with kept `temp_data` |
| `WORKER_CONFIRM` | free text | extractable correction | `WORKER_CONFIRM` | Re-show updated summary |
| `WORKER_COMPLETE` | any message | worker still active | `RETURNING_WORKER_MENU` | Show menu |

---

## 4. Transition Table — Employer Flow

| From | Event | Guard | To | Side effects |
|---|---|---|---|---|
| `EMPLOYER_QUERY` | free text | skill + location extracted, workers found | `EMPLOYER_AWAITING_PAYMENT` | Create search; create payment link |
| `EMPLOYER_QUERY` | free text | skill + location extracted, no workers | `EMPLOYER_NO_WORKERS_FOLLOWUP` | Offer notify-me; track `employer_no_workers_found` |
| `EMPLOYER_QUERY` | free text | skill only, no location | `EMPLOYER_LOCATION` | Ask area/city |
| `EMPLOYER_QUERY` | free text | can't resolve skill | `EMPLOYER_QUERY` (stay) | Re-ask |
| `EMPLOYER_LOCATION` | free text | extraction ok | `EMPLOYER_AWAITING_PAYMENT` or `EMPLOYER_NO_WORKERS_FOLLOWUP` | As above |
| `EMPLOYER_AWAITING_PAYMENT` | `NAHI` | — | `EMPLOYER_QUERY` | Cancel, re-ask |
| `EMPLOYER_AWAITING_PAYMENT` | any other | — | `EMPLOYER_AWAITING_PAYMENT` | Resend link |
| `EMPLOYER_AWAITING_PAYMENT` | Razorpay callback | `payment_link.paid` | `EMPLOYER_COMPLETE` | `_process_payment` → `handle_employer_payment_complete` → deliver results |
| `EMPLOYER_NO_WORKERS_FOLLOWUP` | `HA` (opt-in) | — | `EMPLOYER_COMPLETE` | `notify_when_available`; track `employer_notify_requested` |
| `EMPLOYER_NO_WORKERS_FOLLOWUP` | free text (new skill) | — | `EMPLOYER_QUERY` | Restart search |
| `EMPLOYER_COMPLETE` | any message | — | `EMPLOYER_SEARCH_AGAIN` | Offer new search or menu |
| `EMPLOYER_SEARCH_AGAIN` | `NEW` / free text | — | `EMPLOYER_QUERY` | Start new search with same session, excluding previously shown workers |

---

## 5. Global Commands

These short-circuit the normal dispatch logic. They're evaluated **before** the state-based routing in `bot/router.py::route_message`.

| Command | Where it works | What it does |
|---|---|---|
| `HI` / `HELLO` / `RESET` / `START` / `RESTART` / `SHURU` / `NAYA` | Any state except `IDLE` and `LANGUAGE_SELECTED` | Track `reset_triggered`, detect returning user, else send welcome. This is the universal escape hatch for stuck users. |
| `HELP` | Any state | Send `HELP_MESSAGE` (commands list) without changing state. |
| `PAUSE` / `रोको` / `ROK` | Any non-pre-flow state, if registered worker | `set_worker_active(false)`; track `worker_profile_paused` |
| `RESUME` / `CHALU` / `ACTIVE` | As above | `set_worker_active(true)`; track `worker_profile_resumed` |
| `UPDATE` / `BADLO` / `CHANGE` | As above | Prefill `temp_data` from the existing worker row and jump straight to `WORKER_CONFIRM` — the worker corrects only what changed. Falls back to fresh `WORKER_INTRO` if no profile exists. |
| `PHOTO` / `VOICE` / `AWAAZ` | As above | Re-open `WORKER_MEDIA` to replace the profile photo / voice intro. The replaced object is deleted from storage. |
| `REPORT` / `SHIKAYAT` / `शिकायत` | As above | Report an employer: pick from recent lead recipients (masked) or paste the caller's number, optional reason. 3+ distinct reporting workers in 90 days blocks that employer from searching. |
| `STOP` / `BAND` / `DELETE` | As above | `soft_delete_worker` (marks name `[DELETED]`, `is_active=false`); transition to `IDLE`; track `worker_profile_deleted` |
| `VERIFY` / `BADGE` / `ID` | As above | Start ID verification: transition to `WORKER_VERIFY_ID`, ask for ID photo. Already verified/pending users get a status message instead. |
| `LANGUAGE` / `BHASHA` / `भाषा` / `ਭਾਸ਼ਾ` | Any state, any user type | Mid-session language switch: sets `_lang_switch`, shows the picker, then returns the user to their menu in the new language. |

### Why `RESET` is excluded from `IDLE` and `LANGUAGE_SELECTED`

If a user's first message is `HI`, that IS the trigger for the new-user welcome flow — we don't want to detect it as a reset and loop. The router lets `IDLE` and `LANGUAGE_SELECTED` fall through to their regular handlers.

---

## 6. Returning User Detection

The rule: **on `IDLE` with `user_type=None`**, check:

1. `get_worker_by_phone(phone)` — if exists AND `name != "[DELETED]"` → `_handle_returning_worker`.
2. `get_recent_employer_searches(phone, limit=1)` — if any paid/waived search exists → `_handle_returning_employer`.
3. Otherwise → `LANGUAGE_SELECTED` (welcome screen).

The same check runs on `RESET` from a non-IDLE state, so a stuck user who types `HI` gets bounced to their returning menu instead of starting from scratch.

---

## 7. TTL & Stuck-State Recovery

### Conversation freshness (6h)

`get_conversation_if_fresh(phone, ttl_hours=6)` returns `None` if the last activity is older than 6 hours. The router treats `None` the same as "no conversation" — so a stale `WORKER_DETAILS` from yesterday becomes a clean `IDLE` today. This prevents users from getting stuck in a state they've forgotten about.

Why 6 hours? Long enough to handle lunch breaks and network drops mid-flow, short enough that "where was I?" never becomes confusing. Terminal states (`WORKER_COMPLETE`, `EMPLOYER_COMPLETE`, `IDLE`) are always considered fresh — the returning-user logic handles them.

### Stuck conversation monitoring

`admin/routes.py::_get_stuck_conversations` flags any `conversations` row older than 24h whose `state` is not in `{IDLE, WORKER_COMPLETE, EMPLOYER_COMPLETE}`. Surfaced on `/admin/conversations` as a warning card. Manual intervention point: reach out to the user or investigate why they abandoned mid-flow.

---

## 8. Error & Fallback States

There is no explicit `ERROR` state. Instead:

- LLM extraction failure → `confidence=low` → ask disambiguation (stay in same state)
- DB write failure → log + send `GENERIC_ERROR` + stay in same state so the user can retry
- Unknown state (bad deploy, schema drift) → log + force transition to `LANGUAGE_SELECTED`

The principle: **we never drop a user**. The worst outcome is the welcome screen, which is also the universal entry point.

---

## 9. Invariants

These must hold across all transitions. Violations are bugs:

1. Every `UPDATE` on `conversations` sets `updated_at = now()` so stuck-state detection works.
2. `temp_data` is serialized as `json.dumps(...)` on write and parsed via `_parse_temp_data` on read. Raw dict writes break the Supabase client.
3. Any state in `{WORKER_INTRO, WORKER_DETAILS, WORKER_CONFIRM}` must have `user_type='worker'`. The employer equivalents must have `user_type='employer'`.
4. Reaching `WORKER_COMPLETE` means a row exists in `workers` for that phone (or update succeeded).
5. Reaching `EMPLOYER_COMPLETE` means `searches.results_sent > 0` — this is the idempotency gate for payment retries.
6. `_process_payment` is safe to call twice. The gate is `results_sent > 0`, not `payments.status = 'paid'`.
