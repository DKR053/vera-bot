"""
Pydantic v2 request/response models matching the REAL judge API contract.
Source: challenge-testing-brief.md + examples/api-call-examples.md
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel


# ---------------------------------------------------------------------------
# POST /v1/context
# ---------------------------------------------------------------------------

class ContextRequest(BaseModel):
    scope: Literal["category", "merchant", "customer", "trigger"]
    context_id: str
    version: int
    payload: Dict[str, Any]
    delivered_at: str  # ISO 8601 string


class ContextAccepted(BaseModel):
    accepted: Literal[True] = True
    ack_id: str
    stored_at: str


class ContextRejected(BaseModel):
    accepted: Literal[False] = False
    reason: str
    current_version: int


# ---------------------------------------------------------------------------
# POST /v1/tick
# ---------------------------------------------------------------------------

class TickRequest(BaseModel):
    now: str  # ISO 8601
    available_triggers: List[str]


class TickAction(BaseModel):
    conversation_id: str
    merchant_id: str
    customer_id: Optional[str] = None
    send_as: Literal["vera", "merchant_on_behalf"]
    trigger_id: str
    template_name: str
    template_params: List[str]
    body: str
    cta: str  # "open_ended" | "binary_yes_no" | "binary_confirm_cancel" | "multi_choice_slot" | "none"
    suppression_key: str
    rationale: str


class TickResponse(BaseModel):
    actions: List[TickAction]


# ---------------------------------------------------------------------------
# POST /v1/reply
# ---------------------------------------------------------------------------

class ReplyRequest(BaseModel):
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    from_role: Literal["merchant", "customer"]
    message: str
    received_at: str
    turn_number: int


class ReplyResponse(BaseModel):
    action: Literal["send", "wait", "end"]
    body: Optional[str] = None          # present when action="send"
    cta: Optional[str] = None           # present when action="send"
    wait_seconds: Optional[int] = None  # present when action="wait"
    rationale: str


# ---------------------------------------------------------------------------
# GET /v1/healthz
# ---------------------------------------------------------------------------

class HealthzResponse(BaseModel):
    status: str
    uptime_seconds: float
    contexts_loaded: Dict[str, int]  # keys: category, merchant, customer, trigger


# ---------------------------------------------------------------------------
# GET /v1/metadata
# ---------------------------------------------------------------------------

class MetadataResponse(BaseModel):
    team_name: str
    team_members: List[str]
    model: str
    approach: str
    contact_email: str
    version: str
    submitted_at: str
