"""
Persuasion framework selection — maps trigger types to Cialdini/Fogg principles.
Returns structured config that the composer injects into the LLM prompt.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class PersuasionConfig:
    primary: str
    secondary: str
    key_data_point: str
    trigger_explanation: str


# ---------------------------------------------------------------------------
# Trigger → persuasion mapping
# Inspired by Cialdini's 7 principles + Fogg's B=MAP framework
# ---------------------------------------------------------------------------

TRIGGER_PERSUASION_MAP: Dict[str, PersuasionConfig] = {

    "search_miss_alert": PersuasionConfig(
        primary="Loss Aversion",
        secondary="Urgency",
        key_data_point="missed_searches_yesterday — exact number of customers who searched but didn't find the merchant",
        trigger_explanation=(
            "The merchant missed real customer searches yesterday because their listing "
            "didn't appear. This is the strongest possible trigger — real, measurable revenue lost. "
            "Frame as immediate loss, not future opportunity. Use 😮 emoji."
        ),
    ),

    "rating_recovery": PersuasionConfig(
        primary="Authority",
        secondary="Concrete Action",
        key_data_point="current avg_rating vs area average rating, number of recent negative reviews",
        trigger_explanation=(
            "The merchant's rating is below 3.5. Poor ratings directly hurt order volume. "
            "Use authority framing ('top merchants do this'), give one specific, easy action "
            "(reply to reviews), and show the measurable impact (rating improves by ~0.3 points). "
            "Never shame — encourage with data."
        ),
    ),

    "visibility_nudge": PersuasionConfig(
        primary="Loss Aversion",
        secondary="Social Proof",
        key_data_point="visibility_score vs area_avg_visibility — the gap is the hook",
        trigger_explanation=(
            "The merchant's visibility score is below 50, meaning they're being outranked by "
            "competitors in search results. Frame as: 'competitors are getting YOUR customers.' "
            "Compare to area average. Give one specific action to fix it (add photos, update timing)."
        ),
    ),

    "re_engagement": PersuasionConfig(
        primary="Loss Aversion",
        secondary="Scarcity",
        key_data_point="last_login_days_ago + any missed_searches or competitive changes during absence",
        trigger_explanation=(
            "The merchant hasn't logged in for 7+ days. Their listing may have gone stale while "
            "competitors stayed active. Frame as: 'you've been missing out while others moved ahead.' "
            "Create urgency around a seasonal or competitive event if possible."
        ),
    ),

    "profile_completion": PersuasionConfig(
        primary="Ability",
        secondary="Anchoring",
        key_data_point="profile_completeness percentage — show current % and what 100% means in visibility terms",
        trigger_explanation=(
            "The merchant's profile is less than 70% complete. This directly suppresses their "
            "search ranking. Use ability framing — 'sirf 5 min ka kaam' — to overcome the "
            "perceived effort barrier. Anchor with the visibility gain (e.g., '2x visibility'). "
            "Show the specific missing elements if available."
        ),
    ),

    "celebration_upsell": PersuasionConfig(
        primary="Reciprocity",
        secondary="Consistency",
        key_data_point="weekly_orders or rating — the specific achievement that makes this feel earned",
        trigger_explanation=(
            "The merchant is performing well. Celebrate genuinely before the ask. "
            "Use reciprocity framing: 'you've worked hard, here's a reward/opportunity.' "
            "Consistency: 'you've been on this growth path — next step is natural.' "
            "The upsell should feel like a logical next step, not a sales pitch."
        ),
    ),

    "onboarding_welcome": PersuasionConfig(
        primary="Liking",
        secondary="Ability",
        key_data_point="merchant name and business type — personalise the welcome completely",
        trigger_explanation=(
            "New merchant, joined in the last 7 days. First impression is critical. "
            "Use warm, friendly tone (liking). Give exactly ONE easy first step (ability). "
            "Don't overwhelm with options. End with a specific action they can take right now. "
            "Use 🙏 emoji — respectful and warm."
        ),
    ),
}


def get_persuasion_config(trigger_type: str) -> PersuasionConfig:
    return TRIGGER_PERSUASION_MAP.get(
        trigger_type,
        PersuasionConfig(
            primary="Loss Aversion",
            secondary="Social Proof",
            key_data_point="any relevant merchant metric",
            trigger_explanation="General merchant nudge — use available context to personalise.",
        ),
    )


def build_persuasion_note(config: PersuasionConfig, merchant_payload: Dict[str, Any]) -> str:
    """
    Generate a concise natural-language note about the persuasion strategy
    to inject into the LLM prompt. Keeps things clear for the model.
    """
    return (
        f"Primary persuasion: {config.primary}\n"
        f"Secondary persuasion: {config.secondary}\n"
        f"Key data to reference: {config.key_data_point}\n"
        f"Context: {config.trigger_explanation}"
    )
