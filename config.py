"""
Configuration: environment variables, model settings, timing.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_API_URL: str = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL: str = "llama-3.3-70b-versatile"
LLM_TEMPERATURE: float = 0.0   # MUST be 0 — judge requires deterministic output
LLM_MAX_TOKENS: int = 500
LLM_TIMEOUT_SECONDS: int = 25  # 5s margin inside 30s judge timeout

# ---------------------------------------------------------------------------
# Bot identity
# ---------------------------------------------------------------------------
TEAM_NAME: str = "DKR_Vera"
TEAM_MEMBERS: list = ["Dilip Kumar Rewar"]
CONTACT_EMAIL: str = "diliprewar23@gmail.com"
BOT_VERSION: str = "2.0.0"
SUBMITTED_AT: str = "2026-06-05T11:00:00Z"
BOT_APPROACH: str = (
    "Trigger-kind-dispatched composer: each trigger.kind routes to a specialised "
    "prompt variant. Groq Llama-3.3-70b at temperature=0 for determinism. "
    "Auto-reply detection + graceful exit. Full 4-context grounding (category/merchant/trigger/customer)."
)

# ---------------------------------------------------------------------------
# Valid context scopes (per official spec)
# ---------------------------------------------------------------------------
VALID_SCOPES: set = {"category", "merchant", "customer", "trigger"}

# ---------------------------------------------------------------------------
# Conversation limits
# ---------------------------------------------------------------------------
MAX_TURNS: int = 5
MAX_ACTIONS_PER_TICK: int = 20

# ---------------------------------------------------------------------------
# IST offset (UTC+5:30)
# ---------------------------------------------------------------------------
IST_OFFSET_HOURS: float = 5.5

# ---------------------------------------------------------------------------
# Auto-reply detection patterns
# ---------------------------------------------------------------------------
AUTO_REPLY_PATTERNS: list = [
    "thank you for contacting",
    "our team will respond",
    "we will get back to you",
    "automated response",
    "this is an automated",
    "out of office",
    "currently unavailable",
    "will respond shortly",
    "aapki jaankari ke liye shukriya",
    "main aapki",
    "aapki madad ke liye shukriya",
]
