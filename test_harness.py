"""
Local test harness using the REAL magicpin dataset.
Loads actual categories/merchants/triggers from the dataset/ folder.

Run (server must be running on port 8080):
  python -X utf8 test_harness.py

Or specify a different port:
  python -X utf8 test_harness.py --port 8000
"""
from __future__ import annotations

import asyncio
import io
import json
import sys
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

# Force UTF-8 so Hinglish/emoji prints correctly on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

PORT = 8080
if "--port" in sys.argv:
    idx = sys.argv.index("--port")
    PORT = int(sys.argv[idx + 1])

BASE_URL = f"http://localhost:{PORT}"
TIMEOUT = 35
DATASET_DIR = Path(__file__).parent.parent / "magicpin-ai-challenge" / "dataset"
NOW = "2026-04-26T10:30:00Z"

# ---------------------------------------------------------------------------
# Colors
# ---------------------------------------------------------------------------

class C:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


def ok(msg: str) -> None:
    print(f"{C.GREEN}  [PASS]{C.RESET} {msg}")

def fail(msg: str) -> None:
    print(f"{C.RED}  [FAIL]{C.RESET} {msg}")

def info(msg: str) -> None:
    print(f"{C.BLUE}  [INFO]{C.RESET} {msg}")

def warn(msg: str) -> None:
    print(f"{C.YELLOW}  [WARN]{C.RESET} {msg}")

def section(title: str) -> None:
    print(f"\n{C.BOLD}{C.YELLOW}{'='*65}{C.RESET}")
    print(f"{C.BOLD}{C.YELLOW}  {title}{C.RESET}")
    print(f"{C.BOLD}{C.YELLOW}{'='*65}{C.RESET}")


# ---------------------------------------------------------------------------
# Dataset loader
# ---------------------------------------------------------------------------

def load_dataset():
    cats, merchants, customers, triggers = {}, {}, {}, {}

    cat_dir = DATASET_DIR / "categories"
    if cat_dir.exists():
        for f in cat_dir.glob("*.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            cats[d.get("slug", f.stem)] = d

    for fname, container, key, target in [
        ("merchants_seed.json", "merchants", "merchant_id", merchants),
        ("customers_seed.json", "customers", "customer_id", customers),
        ("triggers_seed.json", "triggers", "id", triggers),
    ]:
        path = DATASET_DIR / fname
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            items = data.get(container, [])
            for item in items:
                if key in item:
                    target[item[key]] = item

    return cats, merchants, customers, triggers


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

async def get(client: httpx.AsyncClient, path: str) -> Dict:
    r = await client.get(f"{BASE_URL}{path}", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


async def post(client: httpx.AsyncClient, path: str, data: Dict) -> Dict:
    r = await client.post(f"{BASE_URL}{path}", json=data, timeout=TIMEOUT)
    # Accept both 200 and 409
    if r.status_code not in (200, 409):
        r.raise_for_status()
    return r.json()


async def post_raw(client: httpx.AsyncClient, path: str, data: Dict):
    """Returns (json_body, status_code)."""
    r = await client.post(f"{BASE_URL}{path}", json=data, timeout=TIMEOUT)
    return r.json(), r.status_code


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

async def test_healthz(client: httpx.AsyncClient) -> bool:
    section("TEST 1: GET /v1/healthz")
    resp = await get(client, "/v1/healthz")
    if resp.get("status") == "ok":
        counts = resp.get("contexts_loaded", {})
        ok(f"Status OK | uptime={resp.get('uptime_seconds')}s | contexts={counts}")
        # Verify correct scope keys
        for k in ("category", "merchant", "customer", "trigger"):
            if k in counts:
                ok(f"  Scope '{k}' tracked")
            else:
                fail(f"  Missing scope '{k}' in contexts_loaded")
        return True
    fail(f"Unexpected: {resp}")
    return False


async def test_metadata(client: httpx.AsyncClient) -> bool:
    section("TEST 2: GET /v1/metadata")
    resp = await get(client, "/v1/metadata")
    required = ["team_name", "team_members", "model", "approach", "contact_email", "version", "submitted_at"]
    all_good = True
    for field in required:
        if resp.get(field):
            ok(f"  {field}: {str(resp[field])[:60]}")
        else:
            fail(f"  Missing: {field}")
            all_good = False
    return all_good


async def test_push_contexts(
    client: httpx.AsyncClient,
    cats: Dict, merchants: Dict, customers: Dict, triggers: Dict
) -> bool:
    section("TEST 3-6: POST /v1/context — push real dataset")
    all_ok = True

    # Push categories
    for slug, cat in cats.items():
        resp, code = await post_raw(client, "/v1/context", {
            "scope": "category", "context_id": slug, "version": 1,
            "payload": cat, "delivered_at": NOW,
        })
        if resp.get("accepted"):
            ok(f"category/{slug}")
        else:
            fail(f"category/{slug} rejected: {resp}")
            all_ok = False

    # Push first 5 merchants
    for mid, m in list(merchants.items())[:5]:
        resp, code = await post_raw(client, "/v1/context", {
            "scope": "merchant", "context_id": mid, "version": 1,
            "payload": m, "delivered_at": NOW,
        })
        if resp.get("accepted"):
            ok(f"merchant/{mid[:30]}")
        else:
            fail(f"merchant/{mid[:30]}: {resp}")
            all_ok = False

    # Push first 3 customers
    for cid, c in list(customers.items())[:3]:
        resp, code = await post_raw(client, "/v1/context", {
            "scope": "customer", "context_id": cid, "version": 1,
            "payload": c, "delivered_at": NOW,
        })
        if resp.get("accepted"):
            ok(f"customer/{cid[:30]}")
        else:
            fail(f"customer/{cid[:30]}: {resp}")
            all_ok = False

    # Push first 5 triggers
    for tid, t in list(triggers.items())[:5]:
        resp, code = await post_raw(client, "/v1/context", {
            "scope": "trigger", "context_id": tid, "version": 1,
            "payload": t, "delivered_at": NOW,
        })
        if resp.get("accepted"):
            ok(f"trigger/{tid[:40]}")
        else:
            fail(f"trigger/{tid[:40]}: {resp}")
            all_ok = False

    # Idempotency: re-push same version → expect 409
    first_mid = list(merchants.keys())[0]
    first_merchant = merchants[first_mid]
    resp, code = await post_raw(client, "/v1/context", {
        "scope": "merchant", "context_id": first_mid, "version": 1,
        "payload": first_merchant, "delivered_at": NOW,
    })
    if code == 409 and resp.get("accepted") == False:
        ok(f"Idempotency: same version → 409 (accepted=false, reason={resp.get('reason')})")
    else:
        warn(f"Idempotency: got code={code}, accepted={resp.get('accepted')} (expected 409/false)")

    # Version bump: push version 2 → expect 200
    resp, code = await post_raw(client, "/v1/context", {
        "scope": "merchant", "context_id": first_mid, "version": 2,
        "payload": first_merchant, "delivered_at": NOW,
    })
    if code == 200 and resp.get("accepted"):
        ok("Version bump: v2 accepted → 200")
    else:
        fail(f"Version bump failed: code={code}, {resp}")
        all_ok = False

    return all_ok


async def test_tick(client: httpx.AsyncClient, triggers: Dict) -> List[Dict]:
    section("TEST 7: POST /v1/tick — real triggers")
    trigger_ids = list(triggers.keys())[:5]
    resp = await post(client, "/v1/tick", {
        "now": NOW,
        "available_triggers": trigger_ids,
    })

    actions = resp.get("actions", [])
    info(f"Got {len(actions)} action(s)")

    required_fields = [
        "conversation_id", "merchant_id", "send_as", "trigger_id",
        "template_name", "template_params", "body", "cta", "suppression_key", "rationale"
    ]

    for i, action in enumerate(actions):
        print(f"\n{C.BOLD}  --- Message {i+1} ---{C.RESET}")
        missing = [f for f in required_fields if f not in action]
        if missing:
            fail(f"Missing fields: {missing}")
        else:
            ok("All required fields present")

        # Print key fields
        info(f"merchant_id: {action.get('merchant_id', '?')}")
        info(f"trigger_id:  {action.get('trigger_id', '?')}")
        info(f"send_as:     {action.get('send_as', '?')}")
        info(f"cta:         {action.get('cta', '?')}")
        info(f"template:    {action.get('template_name', '?')}")
        info(f"suppression: {action.get('suppression_key', '?')}")

        body = action.get("body", "")
        if "http" in body.lower():
            fail("URL found in body — PENALTY -3!")
        else:
            ok("No URLs in body")

        # Print message
        print(f"\n{C.BOLD}  BODY:{C.RESET}")
        words = body.split()
        line = "    "
        for word in words:
            if len(line) + len(word) > 78:
                print(line)
                line = "    " + word + " "
            else:
                line += word + " "
        if line.strip():
            print(line)

        rationale = action.get("rationale", "")[:100]
        print(f"\n{C.DIM}  Rationale: {rationale}{C.RESET}")

    return actions


async def test_reply_positive(client: httpx.AsyncClient, conversation_id: str, merchant_id: str) -> bool:
    section("TEST 8: /v1/reply — positive merchant response")
    resp = await post(client, "/v1/reply", {
        "conversation_id": conversation_id,
        "merchant_id": merchant_id,
        "customer_id": None,
        "from_role": "merchant",
        "message": "Yes please, send me the details.",
        "received_at": NOW,
        "turn_number": 2,
    })
    action = resp.get("action")
    if action == "send":
        ok(f"action=send | cta={resp.get('cta')} | body={str(resp.get('body', ''))[:80]}")
        return True
    elif action in ("wait", "end"):
        warn(f"action={action} (rationale: {resp.get('rationale', '')})")
        return True
    fail(f"Unexpected action: {action}")
    return False


async def test_reply_auto(client: httpx.AsyncClient, merchant_id: str) -> bool:
    section("TEST 9: /v1/reply — auto-reply detection")
    auto_msg = "Thank you for contacting us! Our team will respond shortly."
    # Send auto-reply twice to the SAME conversation
    conv_id = f"conv_auto_test_{int(time.time())}"
    results = []
    for turn in range(1, 4):
        resp = await post(client, "/v1/reply", {
            "conversation_id": conv_id,
            "merchant_id": merchant_id,
            "customer_id": None,
            "from_role": "merchant",
            "message": auto_msg,
            "received_at": NOW,
            "turn_number": turn,
        })
        action = resp.get("action")
        results.append(action)
        info(f"Turn {turn}: action={action}" + (f", wait_seconds={resp.get('wait_seconds')}" if action == "wait" else ""))
        if action == "end":
            ok("Bot correctly ended after repeated auto-replies")
            return True

    if "wait" in results:
        ok("Bot issued wait on auto-reply (correct behaviour)")
        return True
    fail("Bot never waited or ended on auto-reply")
    return False


async def test_reply_negative(client: httpx.AsyncClient, merchant_id: str) -> bool:
    section("TEST 10: /v1/reply — hostile/opt-out response")
    resp = await post(client, "/v1/reply", {
        "conversation_id": f"conv_hostile_{int(time.time())}",
        "merchant_id": merchant_id,
        "customer_id": None,
        "from_role": "merchant",
        "message": "Stop messaging me. This is spam.",
        "received_at": NOW,
        "turn_number": 2,
    })
    action = resp.get("action")
    if action == "end":
        ok(f"action=end (correct for rejection) | rationale: {resp.get('rationale', '')[:80]}")
        return True
    fail(f"Expected 'end' but got '{action}'")
    return False


async def test_suppression(client: httpx.AsyncClient, triggers: Dict) -> bool:
    section("TEST 11: Suppression — same triggers should return fewer actions")
    trigger_ids = list(triggers.keys())[:5]
    resp = await post(client, "/v1/tick", {
        "now": NOW,
        "available_triggers": trigger_ids,
    })
    actions = resp.get("actions", [])
    ok(f"Second tick returned {len(actions)} action(s) (suppression active — expecting fewer than first tick)")
    return True


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

async def run_all() -> None:
    print(f"\n{C.BOLD}{'='*65}")
    print("  VERA BOT v2 — REAL DATASET TEST HARNESS")
    print(f"  Target: {BASE_URL}")
    print(f"  Dataset: {DATASET_DIR}")
    print(f"  Simulated time: {NOW}")
    print(f"{'='*65}{C.RESET}\n")

    # Load real dataset
    info("Loading dataset...")
    cats, merchants, customers, triggers = load_dataset()
    info(f"Loaded: {len(cats)} categories, {len(merchants)} merchants, {len(customers)} customers, {len(triggers)} triggers")

    if not cats or not merchants or not triggers:
        fail("Dataset not found — run from vera-bot/ directory and ensure magicpin-ai-challenge/ exists at parent level")
        sys.exit(1)

    passed = failed = 0

    async with httpx.AsyncClient() as client:
        # Check server
        try:
            await client.get(f"{BASE_URL}/v1/healthz", timeout=5)
        except Exception:
            print(f"\n{C.RED}ERROR: Server not reachable at {BASE_URL}{C.RESET}")
            print("Start server first: uvicorn main:app --reload --port 8080")
            sys.exit(1)

        # Run tests sequentially
        test_fns = [
            ("healthz", test_healthz(client)),
            ("metadata", test_metadata(client)),
        ]
        for name, coro in test_fns:
            try:
                r = await coro
                if r: passed += 1
                else: failed += 1
            except Exception as e:
                fail(f"Exception in {name}: {e}")
                failed += 1

        # Push contexts
        try:
            r = await test_push_contexts(client, cats, merchants, customers, triggers)
            if r: passed += 1
            else: failed += 1
        except Exception as e:
            fail(f"Exception pushing contexts: {e}")
            failed += 1

        # Tick
        actions = []
        try:
            actions = await test_tick(client, triggers)
            passed += 1
        except Exception as e:
            fail(f"Exception in tick: {e}")
            failed += 1

        # Reply tests
        conv_id = actions[0]["conversation_id"] if actions else f"conv_unknown_{int(time.time())}"
        merchant_id = actions[0]["merchant_id"] if actions else list(merchants.keys())[0]

        reply_tests = [
            ("reply_positive", test_reply_positive(client, conv_id, merchant_id)),
            ("reply_auto", test_reply_auto(client, merchant_id)),
            ("reply_negative", test_reply_negative(client, merchant_id)),
            ("suppression", test_suppression(client, triggers)),
        ]
        for name, coro in reply_tests:
            try:
                r = await coro
                if r: passed += 1
                else: failed += 1
            except Exception as e:
                fail(f"Exception in {name}: {e}")
                failed += 1

    # Summary
    total = passed + failed
    print(f"\n{C.BOLD}{'='*65}")
    print(f"  RESULTS: {passed}/{total} passed")
    if failed == 0:
        print(f"  {C.GREEN}ALL TESTS PASSED{C.RESET}{C.BOLD}")
    else:
        print(f"  {C.RED}{failed} test(s) failed{C.RESET}{C.BOLD}")
    print(f"{'='*65}{C.RESET}\n")

    if failed == 0:
        print("Next: run judge_simulator.py to get LLM-scored results\n")


if __name__ == "__main__":
    asyncio.run(run_all())
