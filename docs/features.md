# NaukriSaathi — Product Features

A catalogue of every user-facing feature, organised by actor (worker, employer, ops). Each entry says what it does, when it fires, what the user sees, and what can go wrong. This is the product-level counterpart to [`state-machine.md`](./state-machine.md).

---

## 1. Actors

| Actor | Touchpoint | Identified by |
|---|---|---|
| **Worker** | WhatsApp | Phone number, row in `workers` |
| **Employer** | WhatsApp | Phone number, row history in `searches` |
| **Ops / Admin** | Web (`/admin`) | HTTP Basic Auth |

A single phone can be both a worker and an employer over time. The state machine picks the right flow at each message based on explicit user choice and historical context.

---

## 2. First-contact experience

### 2.1 Welcome & language selection

**Trigger**: any message from a phone number that has no worker row and no search history.

**What happens**:
1. Bot replies with a short multilingual welcome.
2. Offers five language options: `1 = Hindi`, `2 = English`, `3 = Hinglish`, `4 = Punjabi`, `5 = Marathi`.
3. State moves to `LANGUAGE_SELECTED`.

**Language note**: All subsequent messages from the bot are rendered through `bot/messages.py::get_message(template, language, **kwargs)` which returns the string for the chosen language, defaulting to Hinglish if the template is missing a language. Hinglish is not a separate locale — it's Hindi-in-Latin-script, because most target users' keyboards don't have Devanagari.

### 2.2 Intent selection

**Trigger**: user replies to the language prompt.

**What happens**:
1. Bot asks: are you a worker looking for jobs, or an employer looking for workers?
2. `1` → worker flow, `2` → employer flow.
3. Tracks `intent_selected` event with the choice.

There is no third option ("I'm just curious") — the bot is built for transactional use.

---

## 3. Worker features

### 3.1 Registration

**Trigger**: user chooses `1` at intent selection, and has no existing worker row.

**Flow**:
```mermaid
flowchart TD
    A[WORKER_INTRO<br/>'Tell me your name, skill, area'] -->|free text| B{Entity extractor}
    B -->|all fields| C[WORKER_CONFIRM]
    B -->|missing fields| D[WORKER_DETAILS<br/>'Ask for missing']
    B -->|ambiguous skill| E[Disambiguation menu]
    E --> A
    D --> C
    C -->|HA| F[WORKER_COMPLETE<br/>Save to DB]
    C -->|NAHI| A
    C -->|correction| C
```

**Fields collected**:
- Name (required)
- Canonical skill (required, resolved from taxonomy)
- Area (required)
- City (required)
- Experience years (optional)
- Languages spoken (optional, defaults to the chosen UI language)
- Gender (optional — LLM infers from gendered verb forms like "karta/karti hoon"; asked as M/F if missing; never guessed from name)
- Photo + 20-second voice intro (optional, collected in `WORKER_MEDIA` right after save; stored in the public `worker-media` bucket and forwarded with search results)
- Sub-tags for cooks (e.g. `veg`, `tiffin`) — optional
- Service radius preference (`local` / `nearby` / `city`) — optional, defaults to `nearby`

**What the user sees at completion**:
> Mubarak ho Ramesh! Aapki profile ab active hai. Jab koi aapke ilake mein plumber dhundhega, hum aapko bataenge.

**Side effects on completion**:
1. Row created in `workers` with `approval_status='pending'` — the worker is told their profile is under review and is **not searchable** until the admin approves it at `/admin/approvals` (approve/reject both notify the worker in their language).
2. Embedding generated in the background (fire-and-forget).
3. Geocoding kicked off in the background.
4. **Notify-me fulfillment** fires at **approval time** (not registration): employers who asked "tell me when a {skill} joins in {city}" get a WhatsApp message in their own language; their search rows flip to `followup_sent='notified'`.
5. Event tracked: `worker_registration_completed`.
6. **Profile completeness nudge**: if the score is below 80%, bot suggests which missing field would help get more leads.
7. Bot asks for the optional photo / voice intro (`WORKER_MEDIA` state). One stored object per kind (always the latest); replacing an existing photo/voice asks for HA/NAHI confirmation first, and a per-session upload cap stops media spam.

### 3.2 Profile management commands

Global commands, work from any state (if registered as a worker):

| Command (any language variant) | Effect | Event |
|---|---|---|
| `PAUSE` / `रोको` / `ROK` | `is_active=false`. Stops being matched in searches. | `worker_profile_paused` |
| `RESUME` / `CHALU` / `ACTIVE` | `is_active=true`. | `worker_profile_resumed` |
| `UPDATE` / `BADLO` / `CHANGE` | Prefills `temp_data` from the existing row and shows the confirmation summary — correct only what changed, `HA` to keep the rest. Secondary skills, media, verification, ratings, tags, and radius are preserved. | `worker_profile_updated` |
| `PHOTO` / `VOICE` | Re-opens the media step to replace the profile photo / voice intro (old object is deleted from storage). | `worker_photo_added` / `worker_voice_intro_added` |
| `STOP` / `BAND` / `DELETE` | Soft-delete: name set to `[DELETED]`, `is_active=false`. State → `IDLE`. | `worker_profile_deleted` |
| `VERIFY` / `BADGE` / `ID` | Starts ID verification (see §3.5). | `worker_verification_started` |
| `LANGUAGE` / `BHASHA` | Any user, any state: re-shows the language picker, then returns to the user's menu in the new language. | `language_selected` |
| `HELP` | Shows the commands list, no state change. | — |

Soft-delete is reversible — if the worker comes back, a new registration creates a new row and the old one sits there for analytics. Hard delete only exists in the test flow script.

### 3.3 Returning worker menu

**Trigger**: message arrives from a phone that already has a worker row (and not `[DELETED]`).

**What happens**: bot greets by name and shows a 5-option menu:
1. Update my profile → prefilled `WORKER_CONFIRM` (edit only what changed)
2. Pause / resume (depending on current state)
3. I want to hire a worker → `EMPLOYER_QUERY`
4. Delete my profile → soft delete + `IDLE`
5. Add another skill → `WORKER_ADD_SKILL` (appends to the skills array, max 3 — a maid who also cooks then matches both searches)

Choice 3 is deliberate: workers are often employers too (a plumber needs a babysitter for his kid), and we want one phone number to support both flows.

**Event**: `returning_worker_kept_profile` fires when the worker explicitly picks "keep" via the `WORKER_ALREADY_EXISTS` state. Added in Phase 6.

### 3.4 Worker Lead Daily Digest (Phase 3)

**Trigger**: cron job (`scripts/notify_workers.py`) runs once per day at 9am IST.

**What happens**:
1. Scan `worker_leads` for rows where `status='delivered'` and `created_at > now() - 24h`.
2. Group by `worker_phone`.
3. Send each worker a short summary:
   > Kal 2 employers ne aapka number liya — Sector 22 Chandigarh mein plumber dhundh rahe the. Unke call ka intezaar karein.
4. Update `status='notified'`, set `notified_at`.
5. Track `worker_lead_notification_sent`.

**Why it matters**: The biggest friction point for workers is "I paid to register but no one called me". Even a single "someone asked about you" message changes the perceived value of being on the platform.

**Failure mode**: if the WhatsApp send fails, the row stays at `delivered` and the next day's run retries. No permanent drop.

**Language**: the digest is sent in the worker's chosen UI language, read from their conversation row via `get_user_language()` — the same helper every outbound notification uses.

### 3.5 ID Verification / Trusted badge

**Trigger**: worker sends `VERIFY` (or `BADGE` / `ID`).

**Flow**:
1. Bot explains the badge and asks for a clear photo of one ID (Aadhaar / Voter ID / Driving licence). State → `WORKER_VERIFY_ID`.
2. Worker sends the image → uploaded to the **private** `verification-ids` bucket (never public, never shown to employers) → `verification_status='pending'`.
3. Ops reviews at `/admin/verifications` (signed URLs, 1h expiry) → Approve / Reject, optionally setting gender from the ID.
4. Worker is notified of the result on WhatsApp in their own language. Approval sets `verification_status='verified'`, `is_verified=true`, `verified_at`.

**What the badge does**: `✅ Verified` shown next to the name in results, a 0.15 boost in the ranking score, and eligibility for "verified only" (safe-mode) searches.

**Already verified / already pending**: `VERIFY` short-circuits with a status message instead of restarting the flow.

---

## 4. Employer features

### 4.1 Search query entry

**Trigger**: user picks "employer" at intent selection or selects "new search" from the returning menu.

**Flow**:
```mermaid
flowchart TD
    A[EMPLOYER_QUERY<br/>'Kya chahiye?'] -->|free text| B[Entity extractor]
    B -->|skill + location extracted| C{Workers found?}
    B -->|skill only| D[EMPLOYER_LOCATION]
    B -->|can't resolve| A
    D -->|area + city| B
    C -->|yes| E[EMPLOYER_AWAITING_PAYMENT<br/>Create payment link]
    C -->|no| F[EMPLOYER_NO_WORKERS_FOLLOWUP]
```

**Extraction**: `intelligence.entity_extractor.extract_employer_query(text)` runs Groq first, falls back to Claude, falls back to a low-confidence default. The extractor outputs `skill`, `area`, `city`, plus confidence scores. Confidence below 0.6 triggers re-asking.

**Multi-skill search**: the extractor can return multiple candidate skills. The matching engine queries all of them via `match_workers` RPC, which is why `workers.skills` is an array, not a single column.

### 4.2 Payment (₹20 / search — OFF by default)

**Searches are free by default** (`PAYMENT_ENABLED=false`): results are delivered immediately with `searches.waived=true`. The paywall below stays fully wired and activates with `PAYMENT_ENABLED=true`.

**Trigger** (paywall on): search resolved, workers found, state is `EMPLOYER_AWAITING_PAYMENT`.

**What happens**:
1. `searches` row created with `paid=false`, `waived=false`.
2. Razorpay payment link created (`plink_xxx`), amount `SEARCH_PRICE_PAISE` (default 2000 paise = ₹20).
3. Bot sends the link with a short message:
   > 5 plumbers mile hain Sector 17 mein. ₹20 pay karke unke numbers dekho: [link]
4. User clicks, pays, Razorpay redirects back to `/payment-callback` (GET) and also posts to `/payment-callback` (POST webhook).
5. Both handlers verify signatures and call `_process_payment(link_id, payment_id)`.
6. `_process_payment` is idempotent — gated on `searches.results_sent > 0`. If results were already delivered, it no-ops.
7. Otherwise: update `searches.paid=true`, call `handle_employer_payment_complete`, deliver results, set `results_sent=N`, track `employer_payment_completed` and `employer_results_sent`.

**Cancel path**: user types `NAHI` → state back to `EMPLOYER_QUERY`, no charge.

**Resend path**: any other message in `EMPLOYER_AWAITING_PAYMENT` re-sends the same payment link. This is because users often lose the message in WhatsApp chat history.

**Promo / free mode**: `PAYMENT_ENABLED=false` in env skips the payment step entirely — `searches.waived=true` and results are delivered immediately. Used for demo weeks and early-adopter promos.

### 4.3 Result delivery

**What the employer sees** (for each worker, up to `MAX_RESULTS_PER_SEARCH = 5`):

```
1. Ramesh Kumar ✅ Verified
919876543210
Plumber · 8 saal exp · ⭐ 4.5 (12)
Sector 22, Chandigarh (~2 km)
Hindi, Punjabi
```

Results are ordered by the composite ranking score (`matching/engine.py::rank_workers`): similarity 0.25, geo closeness 0.25, rating 0.20 (Bayesian, 3.5★ prior), verified 0.15, profile completeness 0.10, recency 0.05. After the text list, photos and voice intros of the top 3 workers who have them are forwarded as media messages.

Results are **stored** in `searches.results_data` as JSONB so they can be replayed from the returning employer menu without re-searching and without re-charging. The replay UX is:
> Aapne kal plumber dhunde the — wahi 5 numbers dobara bhejun?

Replay does not regenerate results. If the employer wants fresh workers, they pick "new search" and the `EMPLOYER_SEARCH_AGAIN` state starts a new session that passes `exclude_worker_ids` to the matching engine to avoid showing the same people.

### 4.4 No workers found → follow-up opt-in (Phase 2)

**Trigger**: search resolves but `match_workers` returns zero after all three widening passes.

**State**: `EMPLOYER_NO_WORKERS_FOLLOWUP`.

**Bot says**:
> Abhi Sector 62 Noida mein koi plumber nahi hai humare paas. Kya hum aapko bata dein jab koi join kare? Reply HA ya NAHI.

**On `HA`**: notify-me request saved on the `searches` row (`followup_sent='pending_notify'`), state → `EMPLOYER_COMPLETE`. When a matching worker registers (same skill, same city, request under 30 days old), a background task fires from `_save_worker_profile` and messages every waiting employer in their own language, flipping the row to `followup_sent='notified'`.

**On `NAHI` or free text**: state → `EMPLOYER_QUERY`, user can try a different skill or city.

**Event**: `employer_no_workers_found` always fires; `employer_notify_requested` only if they opt in.

### 4.5 Multi-search session (Phase 2)

After `EMPLOYER_COMPLETE`, the next message transitions to `EMPLOYER_SEARCH_AGAIN` and the bot asks:
> Aur kuch chahiye? Reply NEW for new search, ya menu ke liye MENU.

Typing anything else (e.g. "carpenter") is treated as an implicit new-search intent. The next search within the same session passes `exclude_worker_ids = previously_shown` to `find_workers`, so the second page is different from the first. Payment is required again — results are not free once delivered.

### 4.6 Employer 24-hour Follow-Up (Phase 3)

**Trigger**: cron job (`scripts/send_followups.py`) runs once per day.

**What happens**:
1. Find `searches` where `created_at` is between 22h and 26h ago, `paid=true`, `followup_sent IS NULL`.
2. Send each employer a short check-in:
   > Kal aapne 5 plumbers ke numbers liye the. Koi kaam aaya? Reply HA / RETRY / NAHI.
3. Set `followup_sent='asked'`, `followup_sent_at=now()`.
4. The reply is classified when it arrives: `HA` → positive, `NAHI` / free text → retry.
5. **Rating loop on `HA`**: the bot lists the delivered workers by number (`EMPLOYER_RATE_PICK`), the employer picks who they hired, then rates 1–5 (`EMPLOYER_RATE_SCORE`). The rating lands in the `ratings` table and bumps the worker's aggregates atomically via the `increment_worker_rating` SQL function. Every step is skippable.
6. Retry → treated as a free second search for the same skill/city, excluding already-shown workers.

**Why this matters**: it's the only signal we have that the lead was useful. Without it, we can't tell whether the ₹20 was well-spent. The retry gesture also softens the "pay again" ask for power users.

---

## 5. Voice notes

**Trigger**: any inbound message where `type == "audio"`.

**Flow**:
1. Download the media via the WhatsApp client (`integrations/whatsapp.py::download_media`).
2. `intelligence.voice_pipeline.transcribe(audio_bytes, language)` runs:
   - Primary: Groq Whisper Large V3 (fast, multilingual).
   - Fallback: local `openai-whisper` (if Groq fails or returns empty).
3. Transcribed text replaces `text` in the webhook payload, router continues as if it were a text message.
4. Track `voice_note_received`.

**Empty transcription**: if both primary and fallback return `""`, the bot sends a polite fallback message:
> Aapki voice note samajh nahi aayi. Kya aap likh ke bhej sakte hain?

(Phase 6 improvement — previously the empty string silently fell through to the entity extractor which then returned `confidence=low`.)

**Languages supported**: Whisper auto-detects Hindi, Punjabi, Bhojpuri, Tamil, Telugu, Marathi, Bengali, English, and code-mixed Hinglish. Accuracy drops on very short clips (< 2 seconds).

---

## 6. Admin dashboard features

Every admin route lives under `/admin` with HTTP Basic Auth. See [`api.md`](./api.md) for the endpoint reference.

### 6.1 Dashboard home

KPIs at the top: total workers, active workers, today's searches, today's revenue, total lifetime revenue. Below that:
- **7-day funnel** — counts for each lifecycle event, with drop-off percentages
- **14-day activity chart** — stacked daily breakdown of new users, workers, searches, paid
- **Top skills** — distribution across the `workers` table
- **Top searched skills** — what employers actually want (30-day window)
- **Recent searches** — last 10 with status badges

### 6.2 Workers list

Filterable table with pagination. Columns: phone (masked), name, skill, area/city, experience, languages, status (active / paused / deleted), created at. Each row has a toggle button to activate/deactivate.

**Phase 3 additions**:
- **Profile completeness score** column — a 0–100 percentage based on how many optional fields are filled. Low scores are flagged so ops can ping the worker.
- **Manual worker add** button — links to `/admin/workers/add`. Lets field agents register workers who are on the ground but can't use WhatsApp yet.

### 6.3 Manual worker add form (Phase 3)

A plain HTML form at `/admin/workers/add` with: phone, name, canonical skill (dropdown from taxonomy), area, city, experience, languages. On submit:
1. Normalise phone.
2. Resolve skill.
3. Generate embedding (background).
4. Kick off geocoding (background).
5. Insert row, redirect to `/admin/workers` with a success banner.

Validation errors re-render the form with an error banner. No JavaScript required.

### 6.4 Searches list

Filterable by `paid` (true / false / any). Shows skill, city, employer phone (masked), paid status, results sent, created at. Click a row to see the full `results_data` payload and follow-up response.

### 6.5 Analytics

Dedicated page with:
- Funnel card (configurable `days` query param)
- 30-day activity trend (Chart.js line)
- Revenue bar chart (paise → rupees)
- Skill and city doughnut charts
- **Supply vs demand table** — for each skill, workers available vs searches in the last 30 days. Gaps flag where to recruit.
- Live event feed (last 100 events)
- **Worker lead activity** (Phase 3) — how many leads delivered / notified / contacted in the last 7 days
- **Follow-up outcomes** (Phase 3) — positive / retry / ignored percentages from the 24h follow-up
- **Profile health distribution** (Phase 3) — histogram of completeness scores across active workers

### 6.6 Conversations browser

All `conversations` rows, filterable by state. Pagination, 30 per page. Each row shows phone (masked), state, user_type, last_activity, and a preview of `temp_data`.

At the top: a **stuck conversations alert card** listing any row older than 24h whose state is not terminal. Ops can reach out to these users or flag them as dropped.

### 6.7 Daily stats JSON feed

`/admin/api/daily-stats?days=30` returns an array of daily rollups as JSON. Used by Chart.js on the dashboard but also available for external consumers (e.g. a weekly email script).

---

## 7. Global commands cheatsheet

Printed from `HELP` in the bot. Works from any state (except the ones noted).

| Command | Effect |
|---|---|
| `HI` / `HELLO` / `START` / `RESET` | Go to welcome (or returning menu if recognised). Skipped in IDLE / LANGUAGE_SELECTED so first-message `HI` doesn't loop. |
| `HELP` | Show this list, no state change. |
| `PAUSE` / `ROK` | Worker only. Stop being matched. |
| `RESUME` / `CHALU` | Worker only. Start being matched again. |
| `UPDATE` / `BADLO` | Worker only. Restart profile setup. |
| `STOP` / `BAND` / `DELETE` | Worker only. Soft delete. |
| `NAHI` | Context-sensitive cancel — works in confirmation and payment states. |
| `NEW` | In `EMPLOYER_SEARCH_AGAIN`, start a new search. |

---

## 8. Language support

Every user-visible string is keyed by language in `bot/messages.py`. Supported locales:

- **hindi** — Devanagari script
- **english** — plain English
- **hinglish** — Hindi in Latin script, the default / fallback
- **punjabi** — Roman Punjabi (as typed on WhatsApp by most Punjabi users)
- **marathi** — Devanagari Marathi

There is no per-message language detection — the chosen language sticks until changed. Switching is a first-class command: send `LANGUAGE` / `BHASHA` from any state to re-open the picker; returning users land back on their menu in the new language.

**Every outbound notification honours this choice.** Cron digests, 24h follow-ups, notify-me fulfillment, and verification results all resolve the recipient's language through `get_user_language(phone)` (reads `conversations.temp_data.language`, falls back to hinglish).

---

## 9. Error & edge-case handling

Covered in depth in [`state-machine.md`](./state-machine.md) §8 and [`api.md`](./api.md) §4. Summary:

- **LLM down (both Groq + Claude)** → confidence=low default, bot asks a disambiguation menu.
- **DB write fails** → log + generic error, state unchanged, user can retry.
- **Payment callback signature invalid** → 400, no side effects, Razorpay retries.
- **Webhook body unparseable** → 200 (don't make WhatsApp retry junk).
- **Voice transcription empty** → explicit fallback message (Phase 6).
- **User stuck in a state for 6+ hours** → `get_conversation_if_fresh` returns None, next message starts fresh.
- **Unknown state (schema drift)** → force `LANGUAGE_SELECTED`, never drop the user.

The principle: **we never permanently strand a user**. The worst-case path always leads back to the welcome screen or a returning-user menu.

---

## 10. Related documents

- [`state-machine.md`](./state-machine.md) — state transitions and global commands
- [`database.md`](./database.md) — tables backing each feature
- [`api.md`](./api.md) — admin endpoints
- [`gtm.md`](./gtm.md) — how these features map to launch strategy
