"""
Trigger-based routing — the real architecture.

Flow:
  available_triggers (list of trigger IDs from /v1/tick)
  → look up each TriggerContext from store
  → find merchant + category + optional customer
  → check suppression key
  → return list of RouteTarget for composer to process

No LLM involved here — pure deterministic lookup + filtering.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class RouteTarget:
    """Everything the composer needs for one message."""
    trigger_id: str
    trigger_kind: str
    trigger_scope: str          # "merchant" | "customer"
    trigger_urgency: int
    trigger_payload: Dict[str, Any]
    suppression_key: str
    expires_at: Optional[str]

    merchant_id: str
    merchant_payload: Dict[str, Any]

    category_slug: str
    category_payload: Dict[str, Any]

    customer_id: Optional[str] = None
    customer_payload: Optional[Dict[str, Any]] = None

    send_as: str = "vera"  # "vera" | "merchant_on_behalf"


def build_route_targets(
    available_trigger_ids: List[str],
    now_str: str,
    store,  # StateStore — passed in to avoid circular import
) -> List[RouteTarget]:
    """
    Resolve trigger IDs → RouteTarget list.
    Filters out: unknown triggers, suppressed triggers, expired triggers.
    Sorts by urgency descending.
    """
    targets: List[RouteTarget] = []

    for tid in available_trigger_ids:
        trigger = store.get_trigger(tid)
        if not trigger:
            continue

        # Skip suppressed
        suppression_key = trigger.get("suppression_key", "")
        if suppression_key and store.is_suppressed(suppression_key):
            continue

        # Skip if there's already an open conversation for this trigger
        merchant_id = trigger.get("merchant_id", "")
        if store.has_open_conversation(merchant_id, tid):
            continue

        # Skip expired
        expires_at = trigger.get("expires_at")
        if expires_at:
            try:
                exp = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                now = datetime.fromisoformat(now_str.replace("Z", "+00:00"))
                if now > exp:
                    continue
            except Exception:
                pass

        # Resolve merchant
        if not merchant_id:
            continue
        merchant = store.get_merchant(merchant_id)
        if not merchant:
            continue

        # Resolve category
        category_slug = merchant.get("category_slug", "")
        category = store.get_category(category_slug)
        if not category:
            category = {}  # degrade gracefully

        # Resolve customer (optional)
        customer_id = trigger.get("customer_id")
        customer = store.get_customer(customer_id) if customer_id else None

        # Determine send_as
        trigger_scope = trigger.get("scope", "merchant")
        send_as = "merchant_on_behalf" if trigger_scope == "customer" and customer_id else "vera"

        targets.append(RouteTarget(
            trigger_id=tid,
            trigger_kind=trigger.get("kind", "unknown"),
            trigger_scope=trigger_scope,
            trigger_urgency=trigger.get("urgency", 1),
            trigger_payload=trigger.get("payload", {}),
            suppression_key=suppression_key,
            expires_at=expires_at,
            merchant_id=merchant_id,
            merchant_payload=merchant,
            category_slug=category_slug,
            category_payload=category,
            customer_id=customer_id,
            customer_payload=customer,
            send_as=send_as,
        ))

    # Sort by urgency descending (5 = most urgent first)
    targets.sort(key=lambda t: t.trigger_urgency, reverse=True)
    return targets


# ---------------------------------------------------------------------------
# Context summarization helpers (natural language → LLM prompt)
# ---------------------------------------------------------------------------

def _get(d: Dict, *keys, default="N/A"):
    for k in keys:
        if k in d:
            val = d[k]
            return val if val is not None else default
    return default


def summarize_merchant(merchant: Dict[str, Any]) -> str:
    identity = merchant.get("identity", {})
    name = _get(identity, "name", default="Unknown Merchant")
    owner = _get(identity, "owner_first_name", default="")
    city = _get(identity, "city", default="")
    locality = _get(identity, "locality", default="")
    languages = identity.get("languages", [])
    verified = identity.get("verified", False)

    sub = merchant.get("subscription", {})
    plan = _get(sub, "plan", default="unknown")
    days_left = _get(sub, "days_remaining", default="?")
    sub_status = _get(sub, "status", default="unknown")

    perf = merchant.get("performance", {})
    views = _get(perf, "views", default="?")
    calls = _get(perf, "calls", default="?")
    ctr = _get(perf, "ctr", default="?")
    leads = _get(perf, "leads", default="?")
    delta = perf.get("delta_7d", {})
    views_d = _get(delta, "views_pct", default=None)
    calls_d = _get(delta, "calls_pct", default=None)

    offers_active = [o["title"] for o in merchant.get("offers", []) if o.get("status") == "active"]
    signals = merchant.get("signals", [])
    conv_hist = merchant.get("conversation_history", [])

    cust_agg = merchant.get("customer_aggregate", {})
    total_cust = _get(cust_agg, "total_unique_ytd", default="?")
    lapsed = _get(cust_agg, "lapsed_180d_plus", default="?")
    retention = _get(cust_agg, "retention_6mo_pct", default="?")

    review_themes = merchant.get("review_themes", [])
    themes_str = "; ".join(
        f"{t.get('theme')} ({t.get('sentiment')}, {t.get('occurrences_30d')}x in 30d)"
        for t in review_themes[:3]
    ) if review_themes else "none"

    last_conv = ""
    if conv_hist:
        lc = conv_hist[-1]
        last_conv = f"\nLast Vera touch: [{lc.get('from')}] \"{lc.get('body', '')[:80]}\" — engagement: {lc.get('engagement', '?')}"

    views_trend = f" (7d: {'+' if views_d and views_d > 0 else ''}{int(views_d * 100) if isinstance(views_d, float) else '?'}%)" if views_d is not None else ""
    calls_trend = f" (7d: {'+' if calls_d and calls_d > 0 else ''}{int(calls_d * 100) if isinstance(calls_d, float) else '?'}%)" if calls_d is not None else ""

    lines = [
        f"Merchant: {name}" + (f" (owner: {owner})" if owner else ""),
        f"Location: {locality}, {city} | Languages: {', '.join(languages)} | Verified: {verified}",
        f"Subscription: {sub_status} — {plan} plan, {days_left} days remaining",
        f"Performance (30d): views={views}{views_trend}, calls={calls}{calls_trend}, CTR={ctr}, leads={leads}",
        f"Active offers: {', '.join(offers_active) if offers_active else 'none'}",
        f"Customers: {total_cust} total YTD, {lapsed} lapsed 180d+, {retention} 6mo retention",
        f"Signals: {', '.join(signals) if signals else 'none'}",
        f"Review themes: {themes_str}",
    ]
    if last_conv:
        lines.append(last_conv)
    return "\n".join(lines)


def summarize_category(category: Dict[str, Any], max_digest: int = 3) -> str:
    if not category:
        return "Category context not available."

    voice = category.get("voice", {})
    peer = category.get("peer_stats", {})
    digest = category.get("digest", [])[:max_digest]
    catalog = category.get("offer_catalog", [])[:5]
    trends = category.get("trend_signals", [])[:2]
    seasonal = category.get("seasonal_beats", [])[:2]

    digest_str = "\n".join(
        f"  - [{d.get('kind')}] {d.get('title')} (source: {d.get('source', '?')})"
        + (f" — {d.get('summary', '')[:120]}" if d.get("summary") else "")
        for d in digest
    ) if digest else "  (no digest items)"

    catalog_str = ", ".join(c.get("title", "") for c in catalog) if catalog else "none"
    trend_str = "; ".join(
        f"'{t.get('query')}' {'+' if t.get('delta_yoy', 0) > 0 else ''}{int(t.get('delta_yoy', 0) * 100)}% YoY"
        for t in trends
    ) if trends else "none"

    seasonal_str = "; ".join(
        f"{s.get('month_range')}: {s.get('note')}" for s in seasonal
    ) if seasonal else "none"

    return (
        f"Category: {category.get('slug', '?')} | Voice: {voice.get('tone', '?')}\n"
        f"Taboos (never say): {voice.get('vocab_taboo', [])[:4]}\n"
        f"Peer stats: avg_rating={peer.get('avg_rating', '?')}, avg_ctr={peer.get('avg_ctr', '?')}, "
        f"avg_views_30d={peer.get('avg_views_30d', '?')}\n"
        f"Offer catalog: {catalog_str}\n"
        f"This week's digest:\n{digest_str}\n"
        f"Trends: {trend_str}\n"
        f"Seasonal: {seasonal_str}"
    )


def summarize_trigger(trigger_payload: Dict[str, Any], trigger_kind: str, category: Dict[str, Any]) -> str:
    """Build a natural-language description of the trigger payload."""
    lines = [f"Trigger payload for kind='{trigger_kind}':"]

    # For research_digest: resolve the digest item
    top_item_id = trigger_payload.get("top_item_id")
    if top_item_id and category:
        for d in category.get("digest", []):
            if d.get("id") == top_item_id:
                lines.append(
                    f"  Featured digest item: [{d.get('kind')}] {d.get('title')}\n"
                    f"  Source: {d.get('source', '?')}\n"
                    f"  Summary: {d.get('summary', '?')}\n"
                    f"  Actionable: {d.get('actionable', '?')}"
                )
                if d.get("trial_n"):
                    lines.append(f"  Trial size: {d['trial_n']} patients")
                break
    else:
        # Generic payload dump (concise)
        for k, v in trigger_payload.items():
            if k not in ("category",):
                lines.append(f"  {k}: {v}")

    return "\n".join(lines)


def summarize_customer(customer: Optional[Dict[str, Any]]) -> str:
    if not customer:
        return ""
    identity = customer.get("identity", {})
    rel = customer.get("relationship", {})
    prefs = customer.get("preferences", {})
    state = customer.get("state", "unknown")

    return (
        f"## CUSTOMER (message sent on merchant's behalf)\n"
        f"Name: {identity.get('name', '?')} | Language: {identity.get('language_pref', 'en')}\n"
        f"State: {state} | Visits: {rel.get('visits_total', '?')}\n"
        f"Last visit: {rel.get('last_visit', '?')} | Services: {rel.get('services_received', [])}\n"
        f"Preferences: slots={prefs.get('preferred_slots', '?')}\n"
    )
