# NaukriSaathi — Product Roadmap

Where this goes after the WhatsApp bot. The thesis doesn't change: **workers
live on WhatsApp forever**. What changes is the employer side — employers are
smartphone-comfortable, want to browse and compare, and chat is a poor
interface for that. The roadmap builds the employer experience on top of the
existing backend without forking the product.

Guiding rule for every phase: the binding constraint is **supply density**
(registered workers per city), not features. Nothing below launches ahead of
liquidity in at least one city.

---

## Phase 0 — Liquidity first (current)

WhatsApp-only, searches free (`PAYMENT_ENABLED=false`). Everything in this
phase is distribution, not code.

**Goals**
- One city with real depth: enough active workers that a typical search
  returns 5 results inside 15 km.
- Field onboarding through the admin manual-add form + `VERIFY` drives for
  the trusted-badge supply (the safe-mode feature is only as good as the
  number of verified workers behind it).

**Exit criteria**
- ≥ 500 active workers in the launch city across the top 10 searched skills
- ≥ 30% of searches end in a positive 24h follow-up
- Notify-me fulfillment rate trending down (means supply is catching demand)

---

## Phase 1 — Employer PWA (mobile web app)

A browsable, installable web app for employers. **Not a native app** — no
app-store friction, instant updates, and one tap from the bot to the browser.
Wrapping it for the Play Store is Phase 2 *if retention data asks for it*.

### Why web first

- The bot is the distribution channel: after delivering results, it appends
  a link — *"Photos aur ratings ke saath dekho: naukrisaathi.in/s/<id>"*.
  One tap converts a chatbot user into an app user. No install wall.
- Result cards with a photo, a tappable voice-intro player, ⭐ rating,
  ✅ badge, and distance beat five text blobs in a chat.
- The safety filters (verified-only, female worker) become **toggles**,
  which is better UX than phrasing preferences in natural language.

### Auth — "Login with WhatsApp" (zero-cost OTP)

Phone number is already the primary key across the entire database, so an
employer who logs in with the same number instantly has their search
history, ratings, and preferences. No account linking, no migration.

Flow:
1. App asks for the phone number, generates a short-lived code, and opens a
   `wa.me/<bot-number>?text=LOGIN 4821` deep link (message prefilled).
2. User taps send. The bot router gets a new `LOGIN <code>` global command,
   validates the code against the pending session, and marks it verified.
3. The app (polling or via a lightweight wait endpoint) receives a JWT.

Proves phone ownership through the channel we already operate. No SMS
gateway, no cost, and it works for users who have never messaged the bot
before (the LOGIN message doubles as first contact).

### API sketch

New `/api/v1/*` routes on the **existing FastAPI service**. The app never
talks to Supabase directly — the deny-all RLS posture stays intact, and the
API layer reuses the exact same engine the bot uses (`find_workers`,
taxonomy, ranking, analytics).

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/v1/auth/request` | Start login: phone → pending code + `wa.me` link |
| GET  | `/api/v1/auth/poll` | Exchange verified code for JWT |
| POST | `/api/v1/search` | Free-text or structured search (skill, area, filters) |
| GET  | `/api/v1/search/{id}` | A past search's results (also the bot share-link target) |
| GET  | `/api/v1/searches` | The employer's history |
| POST | `/api/v1/ratings` | Rate a worker from a delivered search |
| GET  | `/api/v1/worker/{id}` | Result-card detail (masked until the search "unlocks" it) |

### MVP scope — and nothing more

Login → search (text + toggle filters) → ranked result cards (photo, voice
player, rating, badge, distance, tap-to-call) → history tab → rate worker.

**Explicitly out of scope:**
- **In-app chat mirroring WhatsApp.** Meta's API doesn't expose a user's
  chat history (only messages to/from the business number), and rebuilding
  a chat client inside the app duplicates a channel users already have.
  History = search history. Want to chat? One button: *Open WhatsApp*.
- Worker-side app features beyond a read-only profile view. Workers stay
  WhatsApp-first; their registration, updates, verification, and digests
  already work where they are.
- iOS. TWA/Android covers the target demographic; revisit iOS never-ish.

---

## Phase 2 — Distribution & monetisation

- **Play Store presence**: wrap the PWA as a TWA when repeat-usage data
  justifies a home-screen icon. Same codebase.
- **Notifications stay on WhatsApp** — the bot is the notification channel
  for both sides (digests, follow-ups, notify-me). No FCM complexity until
  WhatsApp template pricing forces the issue.
- **Ads surface**: the results feed and history pages are the natural ad
  inventory (WhatsApp offers none). Keep ads out of the top-3 results —
  ranked results must stay honest or trust dies.
- **Paywall option**: the ₹20 Razorpay flow stays wired. If monetisation
  returns, the likely shape is free-on-WhatsApp + premium app features
  (more results, saved workers, priority verification), not paywalling the
  basic search.

---

## Phase 3 — Platform hardening & expansion

- **Meta Cloud API migration** — the single biggest platform risk today is
  running on an unofficial gateway (Evolution); a number ban would take the
  service down. Migration is config-level (`WHATSAPP_MODE=meta`) once the
  business account is approved. Interactive buttons/lists ship with it.
- **Reverse flow**: employer broadcasts a job → matching nearby workers get
  pinged → first responders' contacts go to the employer. Turns the
  contact book into a dispatch system. Needs supply density first.
- **More languages** (Bengali, Tamil, Telugu, Gujarati) — the message-
  template and taxonomy structures already support adding locales.
- **City playbook**: repeat the Phase 0 liquidity recipe per city; the
  admin supply/demand analytics say where demand is leaking.

---

## Standing non-goals

- Native worker app. Workers use WhatsApp; that is the product's moat.
- In-app chat clone of the bot.
- Microservices, queues, Kubernetes. One FastAPI service scales past any
  near-term load; the architecture stays boring on purpose.

---

## Sequencing summary

```
Phase 0  liquidity (city #1)      ── now, distribution work
Phase 1  employer PWA             ── build once Phase 0 trends right
Phase 2  TWA + ads + monetisation ── data-driven, not calendar-driven
Phase 3  Meta migration, reverse flow, languages, city #2+
```

Each phase reuses the same backend, database, and matching engine. The bot
was never the product — the matching engine is. Channels multiply around it.
