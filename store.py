"""
In-memory state management:
- Context store: category / merchant / customer / trigger (per real spec)
- Conversation store with state machine
- Suppression key tracking (dedup)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class ConversationState(str, Enum):
    INITIATED = "INITIATED"
    ACTIVE = "ACTIVE"
    WAITING = "WAITING"
    CLOSED_SUCCESS = "CLOSED_SUCCESS"
    CLOSED_REJECTED = "CLOSED_REJECTED"
    CLOSED_TIMEOUT = "CLOSED_TIMEOUT"
    CLOSED_MAX_TURNS = "CLOSED_MAX_TURNS"
    CLOSED_AUTO_REPLY = "CLOSED_AUTO_REPLY"

    def is_closed(self) -> bool:
        return self in {
            ConversationState.CLOSED_SUCCESS,
            ConversationState.CLOSED_REJECTED,
            ConversationState.CLOSED_TIMEOUT,
            ConversationState.CLOSED_MAX_TURNS,
            ConversationState.CLOSED_AUTO_REPLY,
        }


class MessageEntry:
    __slots__ = ("role", "message", "turn", "timestamp")

    def __init__(self, role: str, message: str, turn: int) -> None:
        self.role = role
        self.message = message
        self.turn = turn
        self.timestamp = datetime.now(timezone.utc)


class Conversation:
    def __init__(
        self,
        conversation_id: str,
        merchant_id: str,
        customer_id: Optional[str],
        trigger_id: str,
        trigger_kind: str,
        suppression_key: str,
        initial_message: str = "",
    ) -> None:
        self.conversation_id = conversation_id
        self.merchant_id = merchant_id
        self.customer_id = customer_id
        self.trigger_id = trigger_id
        self.trigger_kind = trigger_kind
        self.suppression_key = suppression_key
        self.state = ConversationState.INITIATED
        self.message_history: List[MessageEntry] = []
        self.auto_reply_count: int = 0
        self.created_at = datetime.now(timezone.utc)
        self.last_activity_at = datetime.now(timezone.utc)

        if initial_message:
            self.add_message("vera", initial_message, turn=1)

    def add_message(self, role: str, message: str, turn: int) -> None:
        self.message_history.append(MessageEntry(role=role, message=message, turn=turn))
        self.last_activity_at = datetime.now(timezone.utc)

    def history_text(self, max_turns: int = 8) -> str:
        recent = self.message_history[-max_turns:]
        lines = []
        for m in recent:
            speaker = "Vera" if m.role == "vera" else ("Customer" if m.role == "customer" else "Merchant")
            lines.append(f"{speaker}: {m.message}")
        return "\n".join(lines)

    def merchant_turn_count(self) -> int:
        return sum(1 for m in self.message_history if m.role in ("merchant", "customer"))

    def is_closed(self) -> bool:
        return self.state.is_closed()

    def last_vera_message(self) -> Optional[str]:
        for m in reversed(self.message_history):
            if m.role == "vera":
                return m.message
        return None


class StateStore:
    def __init__(self) -> None:
        # {scope: {context_id: {"version": int, "payload": dict}}}
        self._contexts: Dict[str, Dict[str, Dict[str, Any]]] = {
            "category": {}, "merchant": {}, "customer": {}, "trigger": {}
        }

        # {conversation_id: Conversation}
        self._conversations: Dict[str, Conversation] = {}

        # suppression: {suppression_key: datetime of last send}
        self._suppressed: Dict[str, datetime] = {}

    # ------------------------------------------------------------------
    # Context store
    # ------------------------------------------------------------------

    def store_context(
        self, scope: str, context_id: str, version: int, payload: Dict[str, Any]
    ) -> Tuple[bool, Optional[int]]:
        """
        Returns (stored: bool, current_version: Optional[int]).
        stored=False means the version was stale — caller should return 409.
        """
        bucket = self._contexts.setdefault(scope, {})
        existing = bucket.get(context_id)
        if existing and existing["version"] >= version:
            return False, existing["version"]
        bucket[context_id] = {"version": version, "payload": payload}
        return True, None

    def get_context(self, scope: str, context_id: str) -> Optional[Dict[str, Any]]:
        entry = self._contexts.get(scope, {}).get(context_id)
        return entry["payload"] if entry else None

    def get_all(self, scope: str) -> List[Dict[str, Any]]:
        return [v["payload"] for v in self._contexts.get(scope, {}).values()]

    def get_context_counts(self) -> Dict[str, int]:
        return {scope: len(ids) for scope, ids in self._contexts.items()}

    def get_trigger(self, trigger_id: str) -> Optional[Dict[str, Any]]:
        return self.get_context("trigger", trigger_id)

    def get_merchant(self, merchant_id: str) -> Optional[Dict[str, Any]]:
        return self.get_context("merchant", merchant_id)

    def get_customer(self, customer_id: str) -> Optional[Dict[str, Any]]:
        return self.get_context("customer", customer_id)

    def get_category(self, category_slug: str) -> Optional[Dict[str, Any]]:
        return self.get_context("category", category_slug)

    # ------------------------------------------------------------------
    # Conversations
    # ------------------------------------------------------------------

    def create_conversation(
        self,
        merchant_id: str,
        customer_id: Optional[str],
        trigger_id: str,
        trigger_kind: str,
        suppression_key: str,
        initial_message: str = "",
    ) -> Conversation:
        conv_id = f"conv_{merchant_id}_{trigger_id}_{uuid.uuid4().hex[:8]}"
        conv = Conversation(
            conversation_id=conv_id,
            merchant_id=merchant_id,
            customer_id=customer_id,
            trigger_id=trigger_id,
            trigger_kind=trigger_kind,
            suppression_key=suppression_key,
            initial_message=initial_message,
        )
        self._conversations[conv_id] = conv
        return conv

    def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        return self._conversations.get(conversation_id)

    def active_conversation_count(self) -> int:
        return sum(1 for c in self._conversations.values() if not c.is_closed())

    def has_open_conversation(self, merchant_id: str, trigger_id: str) -> bool:
        for conv in self._conversations.values():
            if conv.merchant_id == merchant_id and conv.trigger_id == trigger_id and not conv.is_closed():
                return True
        return False

    # ------------------------------------------------------------------
    # Suppression (dedup)
    # ------------------------------------------------------------------

    def is_suppressed(self, suppression_key: str) -> bool:
        return suppression_key in self._suppressed

    def suppress(self, suppression_key: str) -> None:
        self._suppressed[suppression_key] = datetime.now(timezone.utc)


# Singleton
store = StateStore()
