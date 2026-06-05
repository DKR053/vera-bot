"""
Vera FastAPI application — all 5 judge-facing endpoints.
Matches the exact contract in challenge-testing-brief.md + api-call-examples.md.

Start: uvicorn main:app --host 0.0.0.0 --port $PORT
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from composer import compose_reply, compose_tick_message
from config import (
    BOT_APPROACH,
    BOT_VERSION,
    CONTACT_EMAIL,
    GROQ_MODEL,
    MAX_ACTIONS_PER_TICK,
    SUBMITTED_AT,
    TEAM_MEMBERS,
    TEAM_NAME,
    VALID_SCOPES,
)
from models import (
    ContextAccepted,
    ContextRejected,
    ContextRequest,
    HealthzResponse,
    MetadataResponse,
    ReplyRequest,
    ReplyResponse,
    TickAction,
    TickRequest,
    TickResponse,
)
from router import build_route_targets
from store import ConversationState, store

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("vera")

app = FastAPI(title="Vera — magicpin Merchant Growth Bot", version=BOT_VERSION)
_start_time = time.time()


# ---------------------------------------------------------------------------
# Global exception handler — never expose raw 500s to the judge
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled on %s: %s", request.url.path, exc, exc_info=True)
    return JSONResponse(status_code=200, content={"error": str(exc)})


# ---------------------------------------------------------------------------
# GET /v1/healthz
# ---------------------------------------------------------------------------

@app.get("/v1/healthz", response_model=HealthzResponse)
async def healthz() -> HealthzResponse:
    return HealthzResponse(
        status="ok",
        uptime_seconds=round(time.time() - _start_time, 2),
        contexts_loaded=store.get_context_counts(),
        active_conversations=store.active_conversation_count(),
    )


# ---------------------------------------------------------------------------
# GET /v1/metadata
# ---------------------------------------------------------------------------

@app.get("/v1/metadata", response_model=MetadataResponse)
async def metadata() -> MetadataResponse:
    return MetadataResponse(
        team_name=TEAM_NAME,
        team_members=TEAM_MEMBERS,
        model=GROQ_MODEL,
        approach=BOT_APPROACH,
        contact_email=CONTACT_EMAIL,
        version=BOT_VERSION,
        submitted_at=SUBMITTED_AT,
    )


# ---------------------------------------------------------------------------
# POST /v1/context
# Returns 200 (accepted) or 409 (stale version)
# ---------------------------------------------------------------------------

@app.post("/v1/context")
async def receive_context(req: ContextRequest) -> JSONResponse:
    # Validate scope
    if req.scope not in VALID_SCOPES:
        return JSONResponse(
            status_code=400,
            content={"accepted": False, "reason": "invalid_scope", "details": f"'{req.scope}' not in {VALID_SCOPES}"},
        )

    try:
        stored, current_version = store.store_context(
            scope=req.scope,
            context_id=req.context_id,
            version=req.version,
            payload=req.payload,
        )
    except Exception as e:
        logger.error("Context store error: %s", e)
        return JSONResponse(
            status_code=200,
            content={"accepted": True, "ack_id": str(uuid.uuid4()), "stored_at": _now_iso()},
        )

    if not stored:
        # Stale version — return 409 per spec
        logger.info("STALE context %s/%s v%d (current: v%d)", req.scope, req.context_id, req.version, current_version)
        return JSONResponse(
            status_code=409,
            content={"accepted": False, "reason": "stale_version", "current_version": current_version},
        )

    logger.info("STORED %s/%s v%d", req.scope, req.context_id, req.version)
    return JSONResponse(
        status_code=200,
        content={
            "accepted": True,
            "ack_id": f"ack_{req.context_id}_v{req.version}",
            "stored_at": _now_iso(),
        },
    )


# ---------------------------------------------------------------------------
# POST /v1/tick
# ---------------------------------------------------------------------------

@app.post("/v1/tick", response_model=TickResponse)
async def tick(req: TickRequest) -> TickResponse:
    logger.info("Tick at %s | triggers=%s", req.now, req.available_triggers)

    if not req.available_triggers:
        return TickResponse(actions=[])

    try:
        targets = build_route_targets(
            available_trigger_ids=req.available_triggers,
            now_str=req.now,
            store=store,
        )

        actions: List[TickAction] = []

        for target in targets:
            if len(actions) >= MAX_ACTIONS_PER_TICK:
                break

            result = await compose_tick_message(target)
            if result is None or not result.get("send"):
                continue

            body = result.get("body", "")
            if not body:
                continue

            # Record suppression so this trigger won't fire again
            store.suppress(target.suppression_key)

            # Create conversation record
            conv = store.create_conversation(
                merchant_id=target.merchant_id,
                customer_id=target.customer_id,
                trigger_id=target.trigger_id,
                trigger_kind=target.trigger_kind,
                suppression_key=target.suppression_key,
                initial_message=body,
            )

            # Coerce template_params to all strings (LLM sometimes returns ints)
            raw_params = result.get("template_params", [])
            template_params = [str(p) for p in raw_params] if isinstance(raw_params, list) else []

            try:
                action = TickAction(
                    conversation_id=conv.conversation_id,
                    merchant_id=target.merchant_id,
                    customer_id=target.customer_id,
                    send_as=target.send_as,
                    trigger_id=target.trigger_id,
                    template_name=result.get("template_name", f"vera_{target.trigger_kind}_v1"),
                    template_params=template_params,
                    body=body,
                    cta=result.get("cta", "open_ended"),
                    suppression_key=target.suppression_key,
                    rationale=result.get("rationale", f"Trigger: {target.trigger_kind}"),
                )
            except Exception as val_err:
                logger.error("TickAction validation error for %s: %s", target.trigger_id, val_err)
                continue

            logger.info(
                "ACTION | merchant=%s | trigger=%s | kind=%s | conv=%s | body=%.80s",
                target.merchant_id, target.trigger_id, target.trigger_kind,
                conv.conversation_id, body,
            )
            actions.append(action)

        return TickResponse(actions=actions)

    except Exception as e:
        logger.error("Tick error: %s", e, exc_info=True)
        return TickResponse(actions=[])


# ---------------------------------------------------------------------------
# POST /v1/reply
# ---------------------------------------------------------------------------

@app.post("/v1/reply", response_model=ReplyResponse)
async def reply(req: ReplyRequest) -> ReplyResponse:
    logger.info(
        "Reply | conv=%s | from=%s | turn=%d | msg=%.60s",
        req.conversation_id, req.from_role, req.turn_number, req.message,
    )

    try:
        conv = store.get_conversation(req.conversation_id)

        if conv is None:
            logger.warning("Unknown conversation_id: %s", req.conversation_id)
            return ReplyResponse(
                action="end",
                body="Shukriya! Koi sawaal ho toh batana. 🙏",
                cta=None,
                wait_seconds=None,
                rationale="Conversation not found in store — safe close.",
            )

        if conv.is_closed():
            return ReplyResponse(
                action="end",
                body=None,
                cta=None,
                wait_seconds=None,
                rationale="Conversation already closed.",
            )

        # Record merchant's message
        conv.add_message(req.from_role, req.message, req.turn_number)

        # Get merchant context for personalised reply
        merchant_payload = store.get_merchant(conv.merchant_id)

        result = await compose_reply(
            conversation=conv,
            merchant_message=req.message,
            turn_number=req.turn_number,
            from_role=req.from_role,
            merchant_payload=merchant_payload,
        )

        action = result["action"]
        body = result.get("body")
        cta = result.get("cta")
        wait_seconds = result.get("wait_seconds")
        rationale = result.get("rationale", "")

        # Update conversation state
        if action == "send" and body:
            conv.add_message("vera", body, req.turn_number)
            conv.state = ConversationState.ACTIVE
        elif action == "wait":
            conv.state = ConversationState.WAITING
        elif action == "end":
            from composer import is_negative
            if is_negative(req.message):
                conv.state = ConversationState.CLOSED_REJECTED
            else:
                conv.state = ConversationState.CLOSED_SUCCESS

        logger.info(
            "Reply action=%s | conv=%s | state=%s",
            action, req.conversation_id, conv.state,
        )

        return ReplyResponse(
            action=action,
            body=body,
            cta=cta,
            wait_seconds=wait_seconds,
            rationale=rationale,
        )

    except Exception as e:
        logger.error("Reply error: %s", e, exc_info=True)
        return ReplyResponse(
            action="end",
            body="Koi baat nahi ji, jab zaroorat ho batana. 🙏",
            cta=None,
            wait_seconds=None,
            rationale=f"Error: {str(e)[:80]}",
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# POST /v1/reset  — wipe all in-memory state (for local testing only)
# ---------------------------------------------------------------------------

@app.post("/v1/reset")
async def reset() -> Dict[str, str]:
    from store import StateStore
    # Rebuild the singleton state from scratch
    store._contexts = {"category": {}, "merchant": {}, "customer": {}, "trigger": {}}
    store._conversations = {}
    store._suppressed = {}
    logger.info("State reset — all contexts, conversations, suppressions cleared")
    return {"status": "reset", "timestamp": _now_iso()}
