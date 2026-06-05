# Vera — magicpin Merchant Growth Bot
### DKR Submission | magicpin AI Challenge: "Build Vera Better"

Vera is a stateful FastAPI bot that composes high-compulsion Hinglish WhatsApp messages for Indian merchants using 4 context layers and deterministic trigger routing.

---

## Architecture

```
Judge pushes contexts → /v1/context (store.py)
Judge calls tick      → /v1/tick   (router.py → composer.py → Groq LLM)
Merchant replies      → /v1/reply  (composer.py → Groq LLM)
```

**Pipeline:** Triage (deterministic routing) → Compose (LLM with persuasion framing)

**Stack:** FastAPI + uvicorn | Groq Llama-3.3-70b-versatile | httpx | Pydantic v2

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your Groq API key
cp .env.example .env
# Edit .env and add your GROQ_API_KEY

# 3. Start the server
uvicorn main:app --reload --port 8000

# 4. In another terminal, run the test harness
python test_harness.py
```

---

## API Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/v1/healthz` | Liveness probe |
| GET | `/v1/metadata` | Bot identity |
| POST | `/v1/context` | Receive merchant/category/engagement/decision_quality context |
| POST | `/v1/tick` | Generate proactive outbound messages |
| POST | `/v1/reply` | Handle merchant replies |

---

## Trigger Types & Priority

| Priority | Trigger | Condition |
|----------|---------|-----------|
| 1 | `search_miss_alert` | missed_searches_yesterday > 10 |
| 2 | `rating_recovery` | avg_rating < 3.5 |
| 3 | `visibility_nudge` | visibility_score < 50 |
| 4 | `re_engagement` | last_login_days_ago > 7 |
| 5 | `profile_completion` | profile_completeness < 70% |
| 6 | `celebration_upsell` | weekly_orders > 30 OR rating > 4.5 |
| 7 | `onboarding_welcome` | merchant_age_days < 7 |

---

## Deployment (Railway)

1. Push to GitHub (`.env` is in `.gitignore` — set `GROQ_API_KEY` in Railway dashboard)
2. Connect Railway to your GitHub repo
3. Railway auto-detects `Procfile` and deploys
4. Set env var `GROQ_API_KEY` in Railway dashboard
5. Get your public URL and submit to magicpin

---

## Key Design Decisions

- **No LangChain/LangGraph** — raw httpx + Groq keeps latency low and failure surface small
- **Deterministic routing** — trigger selection never touches the LLM; fast, reliable, debuggable
- **4-layer JSON parsing** — LLM output is always parsed safely; never crashes
- **IST-aware timing** — quiet hours 10 PM–7 AM, peak windows 9-11 AM and 6-9 PM
- **Fallback messages** — even if Groq fails, response is warm Hinglish (not an error)
# redeployed Fri Jun  5 13:23:43 IST 2026
# reset Fri Jun  5 13:49:15 IST 2026
