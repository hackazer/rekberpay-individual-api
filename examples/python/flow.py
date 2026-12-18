"""End-to-end Smart URL flow against the RekberPay personal API (stdlib only).

    python3 flow.py            real calls when REKBERPAY_API_KEY is set
    python3 flow.py --dry-run  print every request, call nothing (default without a key)

Steps: sign a link, create the escrow from it (the caller becomes the buyer),
list payment methods, start a payment, poll the payment status, then the
seller marks it shipped and the buyer confirms receipt, which releases it.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sign import build_signed_link  # noqa: E402

env = os.environ
BASE = env.get("REKBERPAY_API_BASE", "https://api.rekberpay.com/v1").rstrip("/")
DRY_RUN = "--dry-run" in sys.argv or not env.get("REKBERPAY_API_KEY")
BUYER_KEY = env.get("REKBERPAY_API_KEY") or ("<buyer-api-key>" if DRY_RUN else "")
SELLER_KEY = env.get("SELLER_API_KEY") or ("<seller-api-key>" if DRY_RUN else "")
SECRET = env.get("LINK_SIGNING_SECRET") or ("dry_run_secret_not_real" if DRY_RUN else "")
SELLER_ID = env.get("SELLER_ID") or ("00000002-0000-4000-8000-000000000000" if DRY_RUN else "")
METHOD = env.get("PAY_METHOD", "qris")
AMOUNT = int(env.get("AMOUNT", "250000"))
POLL_SECONDS = int(env.get("POLL_SECONDS", "120"))

if not SECRET or not SELLER_ID:
    sys.exit("Set LINK_SIGNING_SECRET and SELLER_ID (or run with --dry-run).")

# Canned answers for --dry-run, trimmed copies of the documented shapes.
ESCROW_ID = "00000001-0000-4000-8000-000000000000"
DRY = {
    "POST /escrows/from-link": {"success": True, "data": {"id": ESCROW_ID, "status": "pending_payment", "amount": f"{AMOUNT}.00", "partner_ref": "dry-run"}},
    "GET /gateways/available-methods": {"success": True, "data": [{"provider": "manual_qris", "supported_methods": ["qris"], "is_manual": True}]},
    f"POST /escrows/{ESCROW_ID}/pay": {"success": True, "data": {"payment_link_id": "00000003-0000-4000-8000-000000000000", "method": "qris", "provider": "manual_qris", "qr_code_url": "https://api.rekberpay.com/uploads/escrow/example.jpg", "amount": AMOUNT, "escrow_amount": AMOUNT, "expires_at": "2026-12-18T05:00:00.000Z"}},
    f"POST /escrows/{ESCROW_ID}/claim-payment": {"success": True, "data": {"id": ESCROW_ID, "status": "pending_review"}},
    f"GET /escrows/{ESCROW_ID}/payment-status": {"success": True, "data": {"status": "paid", "amount": f"{AMOUNT}.00"}},
    f"POST /escrows/{ESCROW_ID}/send": {"success": True, "data": {"id": ESCROW_ID, "status": "sent"}},
    f"POST /escrows/{ESCROW_ID}/confirm": {"success": True, "data": {"id": ESCROW_ID, "status": "released"}},
    f"GET /escrows/{ESCROW_ID}": {"success": True, "data": {"id": ESCROW_ID, "status": "released", "available_actions": []}},
}


def call(method, path, key=None, body=None, idempotent=None):
    if idempotent is None:
        idempotent = method != "GET"
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    if idempotent:
        headers["Idempotency-Key"] = str(uuid.uuid4())  # store it with your order to retry safely

    if DRY_RUN:
        shown = dict(headers)
        if key and not key.startswith("<"):
            shown["Authorization"] = "Bearer <redacted>"  # never print a real key
        print(f"\n> {method} {BASE}{path}")
        print("  headers", json.dumps(shown))
        if body is not None:
            print("  body   ", json.dumps(body))
        canned = DRY.get(f"{method} {path}")
        print("< (dry run) ", json.dumps(canned))
        return 200, canned

    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def must(result, label):
    status, body = result
    if body and body.get("success"):
        return body.get("data")
    err = (body or {}).get("error", {})
    raise RuntimeError(f"{label} failed: {status} {err.get('code', '')} {err.get('message', '')}".strip())


def main():
    print("DRY RUN: no network calls." if DRY_RUN else f"Calling {BASE}")

    # 1. Sign the link on your server. The amount is signed, so the buyer cannot change it.
    params = {
        "seller": SELLER_ID,
        "item": "Jasa Logo Design",
        "category": "service",
        "amount": AMOUNT,
        "ref": f"ORDER_{int(time.time() * 1000)}",
        "expires": int(time.time()) + 7 * 24 * 60 * 60,  # at most 30 days ahead
        "v": 1,
    }
    link = build_signed_link(params, SECRET)
    print("\nsigned link", link)

    # 2. Create the escrow. The API key's user becomes the buyer.
    escrow = must(call("POST", "/escrows/from-link", key=BUYER_KEY, body={"link": link}), "from-link")
    print("escrow", escrow["id"], escrow["status"])

    # 3. Payment methods (no auth needed), then start a payment as the buyer.
    gateways = must(call("GET", "/gateways/available-methods", idempotent=False), "available-methods")
    pay = must(call("POST", f"/escrows/{escrow['id']}/pay", key=BUYER_KEY, body={"method": METHOD}), "pay")
    to_pay = pay.get("pay_total", pay.get("amount"))  # a manual bank transfer must be paid to the exact pay_total
    where = pay.get("qr_code_url") or pay.get("va_number") or pay.get("payment_url") or ""
    print(f"pay Rp{to_pay} via {pay.get('method')} {where}")

    # Manual QRIS and bank transfer: after paying, the buyer reports it and RekberPay checks the transfer.
    is_manual = any(g.get("provider") == pay.get("provider") and g.get("is_manual") for g in gateways)
    if is_manual:
        if not DRY_RUN:
            input("Pay it, then press Enter to report the transfer... ")
        must(call("POST", f"/escrows/{escrow['id']}/claim-payment", key=BUYER_KEY, body={}), "claim-payment")

    # 4. Poll every 5 seconds. 404 NO_PAYMENT is not a failure. Stop on a final status.
    deadline = time.time() + POLL_SECONDS
    status = "pending"
    while time.time() < deadline:
        code, body = call("GET", f"/escrows/{escrow['id']}/payment-status", key=BUYER_KEY)
        if body and body.get("success"):
            status = body["data"]["status"]
        elif (body or {}).get("error", {}).get("code") != "NO_PAYMENT":
            must((code, body), "payment-status")
        print("payment status", status)
        if status in ("paid", "failed", "expired", "rejected", "fraud", "superseded"):
            break
        time.sleep(5)
    if status != "paid":
        print("Not paid yet. Keep polling later, or start a new payment when it expired.")
        return

    # 5. The seller marks it shipped (needs the seller's own key).
    if not SELLER_KEY:
        print("Paid. Set SELLER_API_KEY to mark it shipped, or let the seller do it in RekberPay.")
        return
    must(call("POST", f"/escrows/{escrow['id']}/send", key=SELLER_KEY, body={}), "send")

    # 6. The buyer confirms receipt. This normally releases in the same call.
    confirmed = must(call("POST", f"/escrows/{escrow['id']}/confirm", key=BUYER_KEY, body={}), "confirm")
    if confirmed.get("status") == "received":
        # Rare: left in `received`. Release it explicitly.
        must(call("POST", f"/escrows/{escrow['id']}/release", key=BUYER_KEY, body={}), "release")
    final = must(call("GET", f"/escrows/{escrow['id']}", key=BUYER_KEY), "get escrow")
    print("\nfinal escrow status", final["status"])


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        sys.exit(str(e))
