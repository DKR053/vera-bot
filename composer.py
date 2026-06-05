"""
LLM interaction layer.
- Groq API calls (async, temperature=0)
- 4-layer robust JSON parsing
- Auto-reply detection
- compose_tick_message() → full TickAction fields
- compose_reply() → ReplyResponse fields
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from config import (
    AUTO_REPLY_PATTERNS,
    GROQ_API_KEY,
    GROQ_API_URL,
    GROQ_MODEL,
    LLM_MAX_TOKENS,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
)
from prompts import (
    build_data_fallback,
    FALLBACK_REPLY,
    VERA_SYSTEM_PROMPT,
    REPLY_PROMPT_TEMPLATE,
    get_tick_prompt,
)
from router import (
    RouteTarget,
    extract_mandatory_merchant_facts,
    summarize_category,
    summarize_customer,
    summarize_merchant,
    summarize_trigger,
)

# Semaphore — max 5 concurrent Groq calls to avoid rate limiting + timeouts
import asyncio
_groq_semaphore = asyncio.Semaphore(5)
from store import Conversation

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Auto-reply detection
# ---------------------------------------------------------------------------

def is_auto_reply(message: str) -> bool:
    """Heuristic: canned auto-reply phrases used by WA Business."""
    msg_lower = message.lower().strip()
    return any(pat in msg_lower for pat in AUTO_REPLY_PATTERNS)


def is_negative(message: str) -> bool:
    """Hard rejection / opt-out."""
    msg_lower = message.lower()
    neg_words = [
        "not interested", "stop", "unsubscribe", "remove", "don't message",
        "dont message", "nahi chahiye", "band karo", "mat bhejo", "hatao",
        "no thanks", "no thank you", "leave me alone", "spam", "useless",
    ]
    return any(w in msg_lower for w in neg_words)


def is_commitment(message: str) -> bool:
    """Explicit YES / commitment to proceed."""
    msg_lower = message.lower()
    yes_words = [
        "yes", "ok", "okay", "sure", "haan", "ha ", "let's do", "lets do",
        "go ahead", "proceed", "confirm", "done", "karo", "bhejiye", "chaliye",
        "sounds good", "perfect", "great",
    ]
    return any(w in msg_lower for w in yes_words)


# ---------------------------------------------------------------------------
# Groq API call
# ---------------------------------------------------------------------------

async def _call_groq(system_prompt: str, user_prompt: str) -> Optional[str]:
    if not GROQ_API_KEY:
        logger.error("GROQ_API_KEY not set")
        return None

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": LLM_TEMPERATURE,
        "max_tokens": LLM_MAX_TOKENS,
    }

    try:
        async with _groq_semaphore:
            async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
                t0 = time.monotonic()
                resp = await client.post(GROQ_API_URL, headers=headers, json=body)
                elapsed = time.monotonic() - t0
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"].strip()
                logger.info("Groq OK %.2fs | %d chars", elapsed, len(text))
                return text
    except httpx.TimeoutException:
        logger.error("Groq timed out after %ds", LLM_TIMEOUT_SECONDS)
    except httpx.HTTPStatusError as e:
        logger.error("Groq HTTP %s: %s", e.response.status_code, e.response.text[:200])
    except Exception as e:
        logger.error("Groq call failed: %s", e)
    return None


# ---------------------------------------------------------------------------
# 4-layer JSON parsing
# ---------------------------------------------------------------------------

def _parse_json(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    # Layer 1: direct
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # Layer 2: first {...} block
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    # Layer 3: code fence
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass
    logger.warning("JSON parse failed: %s", raw[:200])
    return None


# ---------------------------------------------------------------------------
# Tick composer
# ---------------------------------------------------------------------------

async def compose_tick_message(target: RouteTarget) -> Optional[Dict[str, Any]]:
    """
    Returns a dict with all TickAction fields, or None if should not send.
    """
    merchant_summary = summarize_merchant(target.merchant_payload)
    category_summary = summarize_category(target.category_payload)
    trigger_context = summarize_trigger(
        target.trigger_payload, target.trigger_kind,
        target.category_payload, target.merchant_payload
    )
    customer_section = summarize_customer(target.customer_payload)
    mandatory_facts = extract_mandatory_merchant_facts(
        target.merchant_payload, target.category_payload, target.trigger_kind
    )

    # Prior conversation history for this merchant
    conv_history = ""
    hist = target.merchant_payload.get("conversation_history", [])
    if hist:
        lines = [f"[{h.get('from')}] {h.get('body', '')[:100]} ({h.get('engagement', '?')})"
                 for h in hist[-3:]]
        conv_history = "\n".join(lines)

    user_prompt = get_tick_prompt(
        trigger_kind=target.trigger_kind,
        trigger_urgency=target.trigger_urgency,
        trigger_scope=target.trigger_scope,
        trigger_context=trigger_context,
        merchant_summary=merchant_summary,
        category_summary=category_summary,
        customer_section=customer_section,
        conversation_history=conv_history,
        mandatory_facts=mandatory_facts,
    )

    raw = await _call_groq(VERA_SYSTEM_PROMPT, user_prompt)
    if raw is None:
        fallback_body = build_data_fallback(
            target.trigger_kind, target.merchant_payload, target.trigger_payload
        )
        return {
            "send": True,
            "body": fallback_body,
            "cta": "open_ended",
            "template_name": f"vera_{target.trigger_kind}_v1",
            "template_params": _extract_merchant_name(target.merchant_payload),
            "rationale": f"Data-driven fallback for {target.trigger_kind} — LLM unavailable",
        }

    parsed = _parse_json(raw)
    if parsed is None:
        fallback_body = build_data_fallback(
            target.trigger_kind, target.merchant_payload, target.trigger_payload
        )
        return {
            "send": True,
            "body": fallback_body,
            "cta": "open_ended",
            "template_name": f"vera_{target.trigger_kind}_v1",
            "template_params": _extract_merchant_name(target.merchant_payload),
            "rationale": f"Data-driven fallback for {target.trigger_kind} — JSON parse failed",
        }

    # Validate "send" decision
    should_send = parsed.get("send", True)
    body = (parsed.get("body") or "").strip()
    if not should_send or not body:
        return None

    # Strip URLs from body — hard judge penalty
    body = _strip_urls(body)

    return {
        "send": True,
        "body": body,
        "cta": parsed.get("cta", "open_ended"),
        "template_name": parsed.get("template_name", f"vera_{target.trigger_kind}_v1"),
        "template_params": parsed.get("template_params", _extract_merchant_name(target.merchant_payload)),
        "rationale": parsed.get("rationale", f"Trigger: {target.trigger_kind}"),
    }


def _strip_urls(text: str) -> str:
    """Remove URLs — hard -3 penalty per URL in judge."""
    return re.sub(r"https?://\S+", "", text).strip()


def _extract_merchant_name(merchant: Dict[str, Any]) -> List[str]:
    identity = merchant.get("identity", {})
    name = identity.get("owner_first_name") or identity.get("name") or "there"
    return [name]


# ---------------------------------------------------------------------------
# Reply composer
# ---------------------------------------------------------------------------

async def compose_reply(
    conversation: Conversation,
    merchant_message: str,
    turn_number: int,
    from_role: str,
    merchant_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Returns {"action": ..., "body": ..., "cta": ..., "wait_seconds": ..., "rationale": ...}
    """
    from config import MAX_TURNS

    # Hard rules before calling LLM

    # Auto-reply detection
    if is_auto_reply(merchant_message):
        conversation.auto_reply_count += 1
        if conversation.auto_reply_count >= 2:
            return {
                "action": "end",
                "body": None,
                "cta": None,
                "wait_seconds": None,
                "rationale": f"Auto-reply received {conversation.auto_reply_count}x in a row — closing conversation.",
            }
        return {
            "action": "wait",
            "body": None,
            "cta": None,
            "wait_seconds": 14400,  # 4 hours
            "rationale": "Detected merchant auto-reply (canned thank-you phrasing). Backing off 4h to wait for owner.",
        }
    else:
        conversation.auto_reply_count = 0  # reset on real reply

    # Hard rejection
    if is_negative(merchant_message):
        return {
            "action": "end",
            "body": None,
            "cta": None,
            "wait_seconds": None,
            "rationale": "Merchant explicitly opted out — closing without further engagement.",
        }

    # Max turns
    if turn_number >= MAX_TURNS:
        return {
            "action": "end",
            "body": "Shukriya ji! Jab bhi kuch chahiye, main yahan hoon. 🙏",
            "cta": "none",
            "wait_seconds": None,
            "rationale": f"Reached max turn limit ({MAX_TURNS}) — warm close.",
        }

    # LLM decision
    merchant_summary = summarize_merchant(merchant_payload) if merchant_payload else "Merchant context not available."
    user_prompt = REPLY_PROMPT_TEMPLATE.format(
        merchant_summary=merchant_summary,
        trigger_kind=conversation.trigger_kind,
        conversation_history=conversation.history_text(),
        turn_number=turn_number,
        from_role=from_role,
        merchant_message=merchant_message,
    )

    raw = await _call_groq(VERA_SYSTEM_PROMPT, user_prompt)
    if raw is None:
        return {**FALLBACK_REPLY, "wait_seconds": None}

    parsed = _parse_json(raw)
    if parsed is None:
        return {**FALLBACK_REPLY, "wait_seconds": None}

    action = parsed.get("action", "end")
    if action not in ("send", "wait", "end"):
        action = "end"

    body = (parsed.get("body") or "").strip()

    # Strip URLs from body
    if body:
        body = _strip_urls(body)

    # If action=send but no body — degrade to end
    if action == "send" and not body:
        return {
            "action": "end",
            "body": None,
            "cta": None,
            "wait_seconds": None,
            "rationale": "LLM returned send with empty body — safe close.",
        }

    # Anti-repetition check
    last = conversation.last_vera_message()
    if body and last and body.strip() == last.strip():
        body = ""
        action = "end"

    return {
        "action": action,
        "body": body if body else None,
        "cta": parsed.get("cta") if action == "send" else None,
        "wait_seconds": parsed.get("wait_seconds") if action == "wait" else None,
        "rationale": parsed.get("rationale", f"Turn {turn_number} decision"),
    }
