# NaukriSaathi — Go-to-Market Strategy

How we get the first 1,000 workers, the first 100 paying employers, and the first ₹1 lakh in revenue. This is the commercial counterpart to the technical docs — what we build, why it matters, and how we get it in front of real users.

---

## 1. Market thesis

India's informal services economy — plumbers, electricians, maids, cooks, drivers, carpenters — is worth an estimated ₹8 lakh crore annually and is **routed almost entirely through WhatsApp forwards and word-of-mouth RWA groups**. The dominant discovery mechanism today is:

> "Bhai, koi acha plumber jaanta hai Sector 22 mein?" posted in a society WhatsApp group.

Existing marketplaces (UrbanCompany, Justdial, Sulekha) serve a different segment:
- They are **app-based**, requiring smartphone literacy and app installs.
- They are **urban-premium**, targeting households that want a branded service with insurance and SLAs.
- They **take 20–30% commission** from workers, which prices out the bottom two-thirds of the market.
- They **require workers to own a smartphone, speak English, and have a bank account** for KYC.

We serve the opposite end: users whose only digital surface is WhatsApp, workers who want leads without app installs, and employers who want a cheap, instant answer to "who is available right now".

### Why WhatsApp is the right surface

- **470M+ Indian WhatsApp users** — every smartphone in India has it.
- **Zero install cost** — just send a message to our number.
- **Multilingual and voice-friendly** — Whisper handles Hindi/Punjabi/Bhojpuri voice notes that a form-based app cannot.
- **Already the default for job forwards** — we meet users where they already are, not where we wish they'd be.

### Why now

- **Groq + open LLMs** made real-time multilingual entity extraction cheap enough to run per-message without blowing the budget.
- **Evolution API** made the WhatsApp gateway problem solvable without a full Meta Business account, so we can launch Phase 1 before KYC approval.
- **UPI + Razorpay payment links** made ₹20 micro-payments possible with zero friction.
- **Supabase + pgvector** made semantic search over unstructured skill descriptions viable in a single query, no Elasticsearch cluster needed.

Five years ago any one of these would have been a blocker. Today none of them are.

---

## 2. Target personas

### 2.1 Worker persona — Ramesh, 34, plumber in Chandigarh

- Owns a feature-phone-grade Android, installed WhatsApp himself.
- Speaks Hindi and Punjabi, reads Hindi slowly, cannot read English.
- Earns ₹500–800 per job, 8–15 jobs a week.
- Current customer acquisition: walks between societies with a laminated card, asks RWA guards to pass on his number. Net customer acquisition cost: 2–3 hours per new customer.
- Pain: dry weeks where no one calls. Can't tell which neighborhoods have demand.
- Will pay for leads but doesn't trust apps that ask for an upfront fee.

**What we offer Ramesh**: free registration, free visibility in searches, an SMS-style digest once a day saying "2 people asked about plumbers in Sector 22 yesterday". Zero friction, zero upfront cost, and the digest creates a retention hook that costs us nothing.

### 2.2 Employer persona — Preeti, 38, works from home, needs a maid

- Lives in a DLF society, iPhone user, speaks Hinglish.
- Would normally post in her society WhatsApp group and wait 4–12 hours for replies from people she doesn't know.
- Would pay ₹20 to get 5 verified phone numbers in 30 seconds instead.
- Has tried UrbanCompany once for plumbing and found it expensive (₹800 for a tap fix).
- Trust signal that matters most: "are these people from near me and did someone vouch for them".

**What we offer Preeti**: instant, local, cheap. Five phone numbers for ₹20, delivered on WhatsApp, no app install, no account. If it works she'll send it to three friends in the next week.

### 2.3 Non-target: the urban premium segment

We explicitly do not target users who want:
- A verified, insured, SLA-backed service call.
- App-based booking with calendar integration.
- Payment-on-completion with escrow.

That's UrbanCompany's market. Competing there means building KYC, insurance, rating, dispute resolution, and a full ops team. We'd lose on every dimension. Our moat is that we don't try.

---

## 3. Launch geography

### 3.1 Phase 1 — Chandigarh tri-city (Chandigarh + Mohali + Panchkula)

**Why here first**:
- Dense, walkable, well-organised into numbered sectors — makes location extraction trivial (`"Sector 22 Chandigarh"` is unambiguous).
- High Hindi / Punjabi bilingual mix — stresses the language pipeline realistically.
- ~1.2M population, ~300K households, ~20K informal service workers.
- Small enough to saturate with ground distribution (RWA partnerships, leaflet drops, kirana-store QR codes).
- Team already has local contacts from pilot testing.

**Phase 1 launch success metric**: 500 registered workers, 100 paying employers, 70% employer follow-up positive rate, within 60 days of launch.

### 3.2 Phase 2 — NCR (Gurgaon → Noida → Faridabad → Ghaziabad)

**Why next**:
- Highest-value employer market in India — DLF, Sohna Road, Sector 62 Noida all have concentrations of WFH professionals.
- Workers already migrate from Bihar / UP / Jharkhand to these cities, so the multilingual pipeline matters.
- RWA WhatsApp groups are the dominant discovery channel — we directly displace a free incumbent.

**Phase 2 entry gate**: Phase 1 metrics hit, Meta Business verification approved, payment processing scaled beyond Razorpay test limits.

### 3.3 Phase 3 — Tier-2 cities

- Lucknow, Indore, Jaipur, Chandigarh (already covered), Coimbatore, Pune.
- Entry requires a local ground partner for worker sourcing.
- Unit economics should be proven in NCR first.

### 3.4 What we don't do in Phase 1

- No multi-state expansion.
- No village / rural (no density).
- No B2B (construction contractors buying leads in bulk).
- No vertical specialisation (only-plumbers app).

---

## 4. Pricing & unit economics

> **Current status**: searches are **free** (`PAYMENT_ENABLED=false`) while
> the network grows — supply density beats early revenue. The ₹20 paywall
> below is fully built and can be switched on with one env var. The
> analysis stands as the monetisation plan.

### 4.1 Pricing

**Employer side**:
- **₹20 per search**, paid once, delivers up to 5 worker numbers.
- **Free replay** of past results from the same search (stored in `searches.results_data`).
- **Re-search** within a session starts a new paid search but excludes previously shown workers (Phase 2 multi-search feature).

**Worker side**:
- **Free to register.**
- **Free to receive leads.**
- **Free to receive the daily digest** (Phase 3 feature).
- No revenue share, no commission, no subscription.

### 4.2 Why ₹20

- Below the psychological threshold where users pause to think. For context, a chai is ₹15, an auto ride is ₹60, a Zomato delivery fee is ₹45.
- High enough to filter out pranksters and test searches.
- Low enough to be a trivial trial commitment — the first search is essentially free to the user's wallet.
- Matches what local classifieds (a notice in the society newsletter) cost in 2015, which is the comparison users will make.

### 4.3 Unit economics — per successful search

| Line item | Cost / Revenue |
|---|---|
| **Revenue** | ₹20.00 |
| Razorpay fee (2% + GST) | −₹0.94 |
| Groq LLM (avg 2K tokens) | −₹0.05 |
| Claude fallback (10% of calls) | −₹0.08 |
| Whisper transcription (30% of messages, 10s avg) | −₹0.15 |
| WhatsApp send cost (free on Evolution, ₹0.20 on Meta) | −₹0.20 |
| Supabase DB amortised | −₹0.10 |
| Hosting amortised (Railway) | −₹0.05 |
| **Gross margin per search** | **~₹38.43** |
| **Gross margin %** | **~96%** |

These are back-of-envelope and depend heavily on Groq staying free-tier. Even if LLM costs 10x, the margin is still >80%.

### 4.4 Customer acquisition

Acquisition is the whole game. We break it down by side:

**Employer CAC targets**:
- Word-of-mouth referral (society WhatsApp groups): ₹0, but slow — depends on first cohort being delighted.
- RWA partnership (free paid-newsletter mentions in exchange for first 30-day analytics): ₹0 direct cost.
- Google Ads on "plumber near me Chandigarh": ₹15–25 per click, expect 20% conversion → ₹75–125 per paying employer. Not economic at ₹20 price — used only for bootstrap brand signal.
- Instagram reels of actual user interactions: ₹0 production cost, variable reach.

**Target blended CAC**: ₹30 per paying employer. Lifetime value at 4 searches/year / 2 years = ₹320. 10x LTV:CAC ratio, acceptable.

**Worker CAC targets**:
- RWA partnerships with guards / society staff (who already know local workers): ₹100 referral bonus per activated worker — but only after the worker has received their first lead.
- Kirana store QR code drops in areas we're targeting: ₹500 per kirana for a month-long poster, expect 5–10 activations per poster.
- Worker-brings-worker referral: ₹50 credit for any worker who refers another who completes registration.

**Target blended CAC**: ₹80 per activated worker. Break-even at 2 searches generated by that worker in their first 6 months.

### 4.5 Unit economics — full funnel

```mermaid
flowchart TD
    A[1000 ad clicks / RWA touches] -->|50% message| B[500 first messages]
    B -->|60% language select| C[300 language complete]
    C -->|40% intent select as employer| D[120 employer intents]
    D -->|70% query enters| E[84 queries]
    E -->|70% workers found| F[59 reaching payment]
    F -->|30% pay| G[18 paying employers]
    G -->|40 per payment| H[₹720 revenue]
```

CAC of ₹30/payer × 18 payers = ₹540 spend. Revenue ₹720. Gross profit ~₹690. Net after CAC ~₹150. Thin but positive in the first month per cohort, improves dramatically with word-of-mouth.

---

## 5. Launch playbook

### Day -30 to Day -15: preparation

- [ ] Ground partner signed in Chandigarh (one person to do RWA outreach).
- [ ] 30 workers pre-registered via `/admin/workers/add` manual form so the first search never returns empty.
- [ ] Demo video recorded in Hinglish + Hindi + Punjabi.
- [ ] Landing page with one-tap WhatsApp link.
- [ ] Payment flow tested end-to-end in Razorpay live mode with one real ₹20 transaction.
- [ ] Supabase Pro plan active, daily backups confirmed.
- [ ] Admin credentials rotated off the sentinel password.

### Day -15 to Day -1: soft launch

- [ ] 10 hand-picked employers (friends and family) run the full flow and report bugs.
- [ ] 30 workers activated, each receives a test lead.
- [ ] Error rate < 5%, stuck-conversation rate < 2%.
- [ ] Follow-up script tested: send a test follow-up after 24h and confirm the reply classification works.

### Day 0: launch

- [ ] Announce in 3 pre-arranged society WhatsApp groups with a short video.
- [ ] Kirana store QR posters up in 10 locations.
- [ ] First paid Google Ads campaign goes live with ₹2,000 daily budget.
- [ ] Ops on standby for the first 48 hours watching `/admin` for stuck conversations.

### Day 1 to Day 30: iterate

Watch these numbers on `/admin` every morning:

1. **Completion rate** — `employer_results_sent / employer_search_started`. Target > 25%. Below that means the funnel is broken somewhere.
2. **Follow-up positive rate** — Phase 3 follow-up answers. Target > 40% "yes, it worked". Below means the leads aren't converting to actual jobs.
3. **Stuck conversation count** — should be < 10 at any time. Spike means a deploy regressed the state machine.
4. **Daily new workers** — target 20/day. Below means the kirana / RWA channel is weak.
5. **Revenue run rate** — should cross ₹500/day by day 14.

---

## 6. Retention levers

Acquisition gets users in. These keep them coming back.

### 6.1 Worker retention

| Lever | Frequency | Expected uplift |
|---|---|---|
| **Daily lead digest** (Phase 3) — "2 people asked about plumbers in Sector 22" | Daily at 9am IST | Re-engages ~20% of dormant workers per week |
| **PAUSE command** — worker can pause instead of delete | On demand | Reduces churn by ~30% because leaving is easy and reversible |
| **Profile completeness nudge** (Phase 3) | Once, after registration | +15% profile fill rate, which means better matching |
| **Worker-brings-worker referral** (Phase 4) | On referral complete | Compounding growth — each activated worker brings ~0.3 others on average |

### 6.2 Employer retention

| Lever | Frequency | Expected uplift |
|---|---|---|
| **24h follow-up** (Phase 3) — "did the plumber work out?" | Once per search, 24h after delivery | Conversational hook + retry gesture builds goodwill |
| **Returning-user menu** — one-tap to replay past results for free | On any new message from a returning employer | ~40% of returning employers replay rather than search new |
| **Free replay** — same results infinitely | Always | Makes the ₹20 feel like a permanent asset, not a one-off |
| **Multi-search session** (Phase 2) — "anything else you need?" | After every successful payment | +15% second-searches within the same session |

### 6.3 The retention flywheel

```mermaid
flowchart LR
    W[Worker registers] -->|gets digest| W
    W -->|appears in search| E[Employer searches]
    E -->|pays| S[₹20 revenue]
    S -->|reinvest in CAC| N[New worker]
    N --> W
    E -->|follow-up 'it worked'| R[Referral to friend]
    R -->|new employer| E
```

Neither side sustains on their own. The digest keeps workers active, which keeps search quality high, which keeps employers paying, which funds worker acquisition.

---

## 7. Metrics & KPIs

### 7.1 Leading indicators (watched daily)

| KPI | Target |
|---|---|
| New first-messages / day | 50 |
| Worker registrations / day | 20 |
| Employer searches started / day | 30 |
| Search → payment conversion | 25% |
| Payment → delivery success | 99%+ |
| Stuck conversations | < 10 |
| Error events | < 5 / day |

### 7.2 Lagging indicators (watched weekly)

| KPI | Target |
|---|---|
| Weekly active workers (received a lead) | 30% of registered |
| Weekly active employers (any message) | 15% of registered |
| 7-day retention of new users | 25% |
| 30-day revenue | ₹15,000 at launch, growing 20% WoW |
| Follow-up positive rate | 40%+ |
| Referral coefficient (organic new users / existing user / week) | > 0.05 |

### 7.3 North-star metric

**Weekly paid searches with positive follow-up outcome.** This combines acquisition (new employers), conversion (they actually paid), quality (they got real phone numbers), and the quality floor that matters most (the lead actually led to a job).

Everything else is in service of this number.

---

## 8. Defensibility / moat

We do not have a network-effect moat in the classic sense — any competitor could spin up a WhatsApp bot tomorrow. What we do have:

1. **Data moat** — every search and every worker registration improves the embedding quality, the skill taxonomy, and the geo cache. A competitor starting fresh has to rebuild all of that.
2. **Follow-up loop** — only we know whether a specific lead actually converted, which lets us improve ranking in a way a competitor can't match.
3. **Worker-side trust** — the daily digest creates an active engagement hook that's very sticky once established. Competitors would have to undercut by paying workers directly, which breaks their unit economics.
4. **Cost floor** — at ₹20/search with our architecture, we're profitable. A competitor with a bigger stack (Redis, queues, Kubernetes, a React frontend) has a higher cost floor and can't match our price without losing money.
5. **Operator speed** — one FastAPI process and a small team means we ship features in hours that a larger competitor ships in weeks.

The moat is narrow but real. It widens as the data set grows.

---

## 9. Competitive landscape

| Competitor | Why they don't win our segment |
|---|---|
| **UrbanCompany** | App install required, premium pricing, employee-model workers. Targets the top 10% of households. |
| **Justdial** | Web-first, stale data, no instant matching. Feels like 2010. |
| **Sulekha** | Paid lead subscriptions for workers, no free tier. Workers won't pay upfront. |
| **Society WhatsApp groups** | Our actual competition. Free, familiar, but slow (hours) and depends on whether anyone replies. We replace "slow + random" with "fast + semi-vetted". |
| **Housejoy / TaskBob / etc** | Most have shut down or pivoted. Same model as UrbanCompany without the scale. |
| **Facebook Marketplace** | No local worker density in India. Not a player. |

### 9.1 What would change our calculus

A Meta-owned product that integrates directly into WhatsApp Business with Indian language support and zero fees. This is the existential risk. Mitigation: move fast, build the retention loop, make ourselves expensive to replicate even if free tooling appears.

---

## 10. Open questions / risks

### Risks we can't avoid

- **Meta policy change** — WhatsApp Business API pricing or rules could change overnight and break our unit economics. Mitigation: Phase 1 on Evolution API means we're not dependent on Meta for the first 500 users.
- **Worker supply gaps** — if we have employers but no workers in a city, the no-workers follow-up soaks them up but doesn't convert. Mitigation: manual worker onboarding via `/admin/workers/add` and ground partnerships.
- **Payment disputes** — users paying ₹20 and then claiming they didn't get results. Mitigation: idempotent payment processing, results_data stored in DB, able to prove delivery on any dispute.
- **Regulatory** — DPDP Act enforcement is uncertain. Mitigation: phone masking, soft-delete, right-to-delete path.

### Open strategic questions

1. **Is ₹20 the right price or should it be ₹20 / ₹60?** We don't know until we A/B test in live traffic. Candidate tests after Phase 1 saturation.
2. **Should workers pay?** Free today. Could introduce ₹100/month "boosted visibility" in Phase 4. Risk: kills the low-friction signup promise.
3. **Do we build a rating system?** Yes eventually, no in Phase 1. Rating systems are easy to game and add cognitive load to workers.
4. **Should we integrate with UPI autopay for subscription-like employer plans?** Probably in Phase 4 for high-volume buyers (property managers, small contractors).
5. **Do we localise the skill taxonomy for non-Hindi-belt markets?** Yes, but not in Phase 1. South Indian skills ontology is genuinely different (e.g. "maid" vs "house help" vs "iron-wala" has different connotations in Tamil Nadu).

---

## 11. The one-line pitch

> NaukriSaathi is the WhatsApp bot that delivers five local verified service worker phone numbers for ₹20 in thirty seconds, no app required — serving the 470 million Indians who already use WhatsApp for everything.

If that sentence stops being true, we're off-mission.

---

## 12. Related documents

- [`features.md`](./features.md) — user-facing features that implement this strategy
- [`architecture.md`](./architecture.md) — what the boring-on-purpose infra buys us
- [`deployment.md`](./deployment.md) — how we ship fast enough to iterate
- [`security.md`](./security.md) — trust signals that enable the unit economics
