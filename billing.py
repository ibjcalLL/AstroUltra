"""Razorpay-backed one-time premium access and entitlement foundation.

This module never handles card data. The provider-hosted checkout collects payment
credentials; this API creates orders and verifies captured payments server-side.
Recurring auto-renewal, refund initiation and tax invoicing are deliberately not included.
"""
import hashlib
import html
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import APIRouter, Header, HTTPException, Request as FastAPIRequest
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

PROVIDER_API = "https://api.razorpay.com/v1"
PLAN_DEFINITIONS = {
    "premium_monthly": {
        "name": "Premium Monthly",
        "duration_days": 30,
        "price_env": "ASTRO_PLAN_MONTHLY_PRICE_PAISE",
        "description": "30 days of AstroTrinity Ultra premium access",
    },
    "premium_annual": {
        "name": "Premium Annual",
        "duration_days": 365,
        "price_env": "ASTRO_PLAN_ANNUAL_PRICE_PAISE",
        "description": "365 days of AstroTrinity Ultra premium access",
    },
}


def _db_path():
    data_dir = Path(os.getenv(
        "ASTRO_DATA_DIR", str(Path.home() / ".astrotrinity_ultra")
    )).expanduser()
    return Path(os.getenv("ASTRO_DB_PATH", str(data_dir / "auth.db"))).expanduser()


def _db():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(str(path), timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        os.chmod(path.parent, 0o700)
        if path.exists():
            os.chmod(path, 0o600)
    except OSError:
        pass
    return db


def init_billing_db():
    with _db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS billing_orders (
            id TEXT PRIMARY KEY,
            customer_id INTEGER,
            client_request_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            amount_paise INTEGER NOT NULL,
            currency TEXT NOT NULL,
            provider_order_id TEXT UNIQUE,
            payment_id TEXT UNIQUE,
            status TEXT NOT NULL,
            created INTEGER NOT NULL,
            updated INTEGER NOT NULL,
            UNIQUE(customer_id, client_request_id)
        );
        CREATE INDEX IF NOT EXISTS idx_billing_orders_customer
        ON billing_orders(customer_id, created);

        CREATE TABLE IF NOT EXISTS customer_entitlements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            feature TEXT NOT NULL,
            source_order_id TEXT NOT NULL,
            starts INTEGER NOT NULL,
            expires INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            UNIQUE(source_order_id, feature)
        );
        CREATE INDEX IF NOT EXISTS idx_customer_entitlements_active
        ON customer_entitlements(customer_id, feature, status, expires);

        CREATE TABLE IF NOT EXISTS billing_checkout_sessions (
            token_hash TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            expires INTEGER NOT NULL,
            consumed INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_billing_checkout_order
        ON billing_checkout_sessions(order_id, expires);

        CREATE TABLE IF NOT EXISTS billing_webhook_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            received INTEGER NOT NULL,
            processed INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS billing_refunds (
            refund_id TEXT PRIMARY KEY,
            payment_id TEXT NOT NULL,
            amount_paise INTEGER NOT NULL,
            status TEXT NOT NULL,
            created INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_billing_refunds_payment
        ON billing_refunds(payment_id, status);
        CREATE TABLE IF NOT EXISTS billing_runtime_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS billing_admin_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event TEXT NOT NULL,
            mode TEXT NOT NULL,
            created INTEGER NOT NULL,
            detail TEXT NOT NULL DEFAULT ''
        );
        """)


def _plan_price(plan_id):
    plan = PLAN_DEFINITIONS.get(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Unknown plan.")
    raw = os.getenv(plan["price_env"], "").strip()
    if not raw:
        return None
    try:
        amount = int(raw)
    except ValueError:
        raise HTTPException(status_code=503, detail="Billing plan pricing is misconfigured.")
    if amount < 100 or amount > 100000000:
        raise HTTPException(status_code=503, detail="Billing plan pricing is outside the permitted range.")
    return amount


def list_plans():
    plans = []
    for plan_id, definition in PLAN_DEFINITIONS.items():
        amount = _plan_price(plan_id)
        plans.append({
            "id": plan_id,
            "name": definition["name"],
            "description": definition["description"],
            "duration_days": definition["duration_days"],
            "currency": "INR",
            "amount_paise": amount,
            "available": amount is not None and _payments_enabled(),
        })
    return plans


def _payments_enabled():
    with _db() as db:
        row = db.execute(
            "SELECT setting_value FROM billing_runtime_settings WHERE setting_key = 'razorpay_enabled'"
        ).fetchone()
    return bool(row and row["setting_value"] == "1")


def customer_has_entitlement(customer_id, feature="premium", now=None):
    """Return whether a customer currently holds a named feature entitlement."""
    now = int(time.time()) if now is None else int(now)
    with _db() as db:
        row = db.execute(
            """SELECT 1 FROM customer_entitlements
               WHERE customer_id = ? AND feature = ? AND status = 'active'
                 AND starts <= ? AND expires > ? LIMIT 1""",
            (int(customer_id), str(feature), now, now)
        ).fetchone()
    return row is not None


def require_customer_entitlement(customer_id, feature="premium"):
    """Raise a safe API error when the requested paid feature is not active."""
    if not customer_has_entitlement(customer_id, feature):
        raise HTTPException(status_code=403, detail="This feature requires an active premium plan.")


def _provider_credentials():
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise HTTPException(status_code=503, detail="Online payments are not configured.")
    return key_id, key_secret


def _provider_request(method, path, payload=None):
    key_id, key_secret = _provider_credentials()
    auth = (key_id + ":" + key_secret).encode("utf-8")
    import base64
    headers = {
        "Authorization": "Basic " + base64.b64encode(auth).decode("ascii"),
        "Accept": "application/json",
    }
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    request = Request(PROVIDER_API + path, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read(262144)
        result = json.loads(raw.decode("utf-8")) if raw else {}
        if not isinstance(result, dict):
            raise ValueError("Invalid provider response.")
        return result
    except HTTPError as exc:
        # Do not expose provider response bodies or credentials to customers.
        raise HTTPException(status_code=502, detail="Payment provider rejected the request.") from exc
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Payment provider is temporarily unavailable.") from exc


def _customer_from_session(validate_customer_session, authorization):
    _, customer = validate_customer_session(authorization)
    return int(customer["customer_id"])


def _create_checkout_order(customer_id, plan_id, client_request_id):
    if not _payments_enabled():
        raise HTTPException(status_code=503, detail="Online payments are currently disabled.")
    amount = _plan_price(plan_id)
    if amount is None:
        raise HTTPException(status_code=503, detail="This plan is not available for purchase yet.")
    plan = PLAN_DEFINITIONS[plan_id]
    now = int(time.time())
    with _db() as db:
        existing = db.execute(
            """SELECT * FROM billing_orders
               WHERE customer_id = ? AND client_request_id = ?""",
            (customer_id, client_request_id)
        ).fetchone()
        if existing:
            if existing["plan_id"] != plan_id:
                raise HTTPException(status_code=409, detail="Checkout request ID was already used for another plan.")
            if existing["status"] == "pending" and existing["provider_order_id"]:
                return _checkout_response(existing)
            if existing["status"] == "paid":
                raise HTTPException(status_code=409, detail="This checkout request has already been paid.")
            raise HTTPException(status_code=409, detail="This checkout request cannot be reused. Start a new checkout.")
        internal_id = uuid.uuid4().hex
        db.execute(
            """INSERT INTO billing_orders
               (id, customer_id, client_request_id, plan_id, amount_paise,
                currency, status, created, updated)
               VALUES (?, ?, ?, ?, ?, 'INR', 'creating', ?, ?)""",
            (internal_id, customer_id, client_request_id, plan_id, amount, now, now)
        )
    try:
        provider_order = _provider_request("POST", "/orders", {
            "amount": amount,
            "currency": "INR",
            "receipt": internal_id[:40],
            "notes": {"astro_order_id": internal_id, "plan_id": plan_id},
        })
        provider_order_id = provider_order.get("id")
        if not isinstance(provider_order_id, str) or not provider_order_id.startswith("order_"):
            raise HTTPException(status_code=502, detail="Payment provider returned an invalid order.")
    except Exception:
        with _db() as db:
            db.execute(
                "UPDATE billing_orders SET status = 'failed', updated = ? WHERE id = ? AND status = 'creating'",
                (int(time.time()), internal_id)
            )
        raise
    with _db() as db:
        db.execute(
            """UPDATE billing_orders SET provider_order_id = ?, status = 'pending', updated = ?
               WHERE id = ? AND status = 'creating'""",
            (provider_order_id, int(time.time()), internal_id)
        )
        row = db.execute("SELECT * FROM billing_orders WHERE id = ?", (internal_id,)).fetchone()
    return _checkout_response(row)


def _checkout_response(row):
    key_id, _ = _provider_credentials()
    plan = PLAN_DEFINITIONS[row["plan_id"]]
    launch_token = secrets.token_urlsafe(32)
    expires = int(time.time()) + 900
    token_hash = hashlib.sha256(launch_token.encode("utf-8")).hexdigest()
    with _db() as db:
        db.execute(
            "INSERT INTO billing_checkout_sessions(token_hash, order_id, expires, consumed) VALUES (?, ?, ?, 0)",
            (token_hash, row["id"], expires)
        )
    return {
        "order_reference": row["id"],
        "provider_order_id": row["provider_order_id"],
        "key_id": key_id,
        "amount_paise": row["amount_paise"],
        "currency": row["currency"],
        "plan_name": plan["name"],
        "description": plan["description"],
        "checkout_token": launch_token,
        "checkout_expires_at": expires,
    }


class CheckoutSessionVerifyRequest(BaseModel):
    razorpay_payment_id: str = Field(min_length=10, max_length=100, pattern=r"^pay_[A-Za-z0-9]+$")
    razorpay_signature: str = Field(min_length=32, max_length=128)


def _checkout_session(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,100}", token):
        raise HTTPException(status_code=404, detail="Checkout session not found.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with _db() as db:
        row = db.execute(
            """SELECT s.expires, s.consumed, o.*
               FROM billing_checkout_sessions s
               JOIN billing_orders o ON o.id = s.order_id
               WHERE s.token_hash = ?""",
            (token_hash,)
        ).fetchone()
    if not row or int(row["expires"]) < int(time.time()):
        raise HTTPException(status_code=410, detail="Checkout session expired. Create a new order.")
    return row, token_hash


def _checkout_page_html(row, token, nonce):
    key_id, _ = _provider_credentials()
    plan = PLAN_DEFINITIONS[row["plan_id"]]
    callback_path = "/billing/checkout-session/" + token + "/verify"
    template = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>AstroUltra secure checkout</title>
<style>body{font:16px system-ui,sans-serif;background:#10142d;color:#fff;margin:0;padding:24px}
main{max-width:520px;margin:8vh auto;background:#20264b;border-radius:18px;padding:28px}
h1{color:#f5d77b}button{background:#f5d77b;color:#171b38;border:0;border-radius:12px;padding:14px 20px;font-weight:700;font-size:16px}
#status{line-height:1.5;color:#d8defb}</style></head><body><main>
<h1>AstroUltra Premium</h1><p>PLAN_NAME</p>
<p>Amount: AMOUNT_TEXT CURRENCY_TEXT</p>
<p id="status">Your payment is processed by Razorpay. AstroUltra never receives or stores your card or UPI PIN.</p>
<button id="pay">Continue to secure payment</button>
<script src="https://checkout.razorpay.com/v1/checkout.js"></script>
<script nonce="NONCE_PLACEHOLDER">
const options={key:KEY_JSON,order_id:ORDER_JSON,amount:AMOUNT_JSON,currency:CURRENCY_JSON,name:"AstroUltra",description:DESCRIPTION_JSON,
handler:async function(response){
 document.getElementById("status").textContent="Verifying payment securely…";
 document.getElementById("pay").disabled=true;
 try{
  const result=await fetch(CALLBACK_JSON,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({razorpay_payment_id:response.razorpay_payment_id,razorpay_signature:response.razorpay_signature})});
  const data=await result.json();
  if(!result.ok) throw new Error(data.detail||"Payment verification failed.");
  document.getElementById("status").textContent="Payment verified. Premium access is active. Return to AstroUltra and refresh your access.";
  document.getElementById("pay").textContent="Payment verified";
 }catch(error){document.getElementById("status").textContent=error.message+" If money was deducted, contact support with your order reference.";document.getElementById("pay").disabled=false;}
},
modal:{ondismiss:function(){document.getElementById("status").textContent="Checkout closed. No premium access is granted until payment is verified.";}}};
document.getElementById("pay").addEventListener("click",function(){const checkout=new Razorpay(options);checkout.open();});
</script></main></body></html>"""
    replacements = {
        "PLAN_NAME": html.escape(plan["name"]),
        "AMOUNT_TEXT": format(int(row["amount_paise"]) / 100, ",.2f"),
        "CURRENCY_TEXT": html.escape(row["currency"]),
        "NONCE_PLACEHOLDER": html.escape(nonce),
        "KEY_JSON": json.dumps(key_id),
        "ORDER_JSON": json.dumps(row["provider_order_id"]),
        "AMOUNT_JSON": json.dumps(int(row["amount_paise"])),
        "CURRENCY_JSON": json.dumps(row["currency"]),
        "DESCRIPTION_JSON": json.dumps(plan["description"]),
        "CALLBACK_JSON": json.dumps(callback_path),
    }
    for marker, value in replacements.items():
        template = template.replace(marker, value)
    return template

def _verify_checkout_session(token, data):
    row, token_hash = _checkout_session(token)
    if row["status"] == "paid":
        return {"status": "paid", "message": "Premium access is already active."}
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail="This checkout order is no longer payable.")
    if not _payment_signature_valid(
        row["provider_order_id"], data.razorpay_payment_id, data.razorpay_signature
    ):
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")
    payment = _verify_provider_payment({"id": data.razorpay_payment_id})
    if not isinstance(payment, dict):
        raise HTTPException(status_code=409, detail="Payment provider could not confirm this payment.")
    if (payment.get("order_id") != row["provider_order_id"]
            or payment.get("status") != "captured"
            or int(payment.get("amount", -1)) != row["amount_paise"]
            or str(payment.get("currency", "")).upper() != row["currency"]):
        raise HTTPException(status_code=409, detail="Payment is not confirmed as captured.")
    if not _activate_paid_order(
        row["provider_order_id"], data.razorpay_payment_id,
        payment["amount"], payment["currency"]
    ):
        raise HTTPException(status_code=409, detail="Payment could not be applied to this order.")
    with _db() as db:
        db.execute("UPDATE billing_checkout_sessions SET consumed = 1 WHERE token_hash = ?", (token_hash,))
    return {"status": "paid", "message": "Payment verified. Premium access is now active."}


def _payment_signature_valid(provider_order_id, payment_id, signature):
    _, secret = _provider_credentials()
    message = (provider_order_id + "|" + payment_id).encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _webhook_signature_valid(raw_body, signature):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _activate_paid_order(provider_order_id, payment_id, amount, currency):
    now = int(time.time())
    with _db() as db:
        order = db.execute(
            "SELECT * FROM billing_orders WHERE provider_order_id = ?",
            (provider_order_id,)
        ).fetchone()
        if not order:
            return False
        if int(amount) != order["amount_paise"] or str(currency).upper() != order["currency"]:
            return False
        if order["status"] == "paid":
            return order["payment_id"] == payment_id
        if order["status"] not in ("pending", "creating"):
            return False
        plan = PLAN_DEFINITIONS.get(order["plan_id"])
        if not plan or not order["customer_id"]:
            return False
        previous = db.execute(
            """SELECT MAX(expires) AS expires FROM customer_entitlements
               WHERE customer_id = ? AND feature = 'premium' AND status = 'active' AND expires > ?""",
            (order["customer_id"], now)
        ).fetchone()
        starts = max(now, int(previous["expires"] or now))
        expires = starts + plan["duration_days"] * 86400
        db.execute(
            """UPDATE billing_orders SET status = 'paid', payment_id = ?, updated = ?
               WHERE id = ? AND status IN ('pending', 'creating')""",
            (payment_id, now, order["id"])
        )
        db.execute(
            """INSERT OR IGNORE INTO customer_entitlements
               (customer_id, feature, source_order_id, starts, expires, status)
               VALUES (?, 'premium', ?, ?, ?, 'active')""",
            (order["customer_id"], order["id"], starts, expires)
        )
        return True


def _verify_provider_payment(provider_payment):
    payment_id = provider_payment.get("id")
    if not isinstance(payment_id, str) or not payment_id.startswith("pay_"):
        return False
    payment = _provider_request("GET", "/payments/" + quote(payment_id, safe=""))
    return payment

def _apply_processed_refund(entity, now=None):
    """Record each processed refund once; revoke access only after full cumulative refund."""
    now = int(time.time()) if now is None else int(now)
    refund_id = entity.get("id")
    payment_id = entity.get("payment_id")
    amount = int(entity.get("amount", 0))
    status = entity.get("status", "processed")
    if (not isinstance(refund_id, str) or not refund_id.startswith("rfnd_")
            or not isinstance(payment_id, str) or not payment_id.startswith("pay_")
            or amount <= 0 or status != "processed"):
        return False
    with _db() as db:
        order = db.execute(
            "SELECT * FROM billing_orders WHERE payment_id = ?", (payment_id,)
        ).fetchone()
        if not order:
            return True
        db.execute(
            """INSERT OR IGNORE INTO billing_refunds
               (refund_id, payment_id, amount_paise, status, created)
               VALUES (?, ?, ?, 'processed', ?)""",
            (refund_id, payment_id, amount, now)
        )
        refunded = db.execute(
            """SELECT COALESCE(SUM(amount_paise), 0) AS total
               FROM billing_refunds WHERE payment_id = ? AND status = 'processed'""",
            (payment_id,)
        ).fetchone()["total"]
        if int(refunded) >= int(order["amount_paise"]):
            db.execute(
                "UPDATE billing_orders SET status = 'refunded', updated = ? WHERE id = ?",
                (now, order["id"])
            )
            db.execute(
                "UPDATE customer_entitlements SET status = 'revoked' WHERE source_order_id = ?",
                (order["id"],)
            )
        else:
            db.execute(
                "UPDATE billing_orders SET status = 'partially_refunded', updated = ? WHERE id = ?",
                (now, order["id"])
            )
    return True


class CheckoutRequest(BaseModel):
    plan_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=16, max_length=100)


class VerifyPaymentRequest(BaseModel):
    order_reference: str = Field(min_length=20, max_length=80)
    razorpay_order_id: str = Field(min_length=10, max_length=100)
    razorpay_payment_id: str = Field(min_length=10, max_length=100)
    razorpay_signature: str = Field(min_length=32, max_length=128)


def create_billing_router(validate_customer_session):
    init_billing_db()
    router = APIRouter(prefix="/billing", tags=["billing"])

    @router.get("/plans")
    def plans():
        return {"plans": list_plans(), "payment_provider": "razorpay"}

    @router.post("/checkout")
    def checkout(data: CheckoutRequest, authorization: str = Header(default="")):
        customer_id = _customer_from_session(validate_customer_session, authorization)
        if data.plan_id not in PLAN_DEFINITIONS:
            raise HTTPException(status_code=404, detail="Unknown plan.")
        return _create_checkout_order(customer_id, data.plan_id, data.request_id)

    @router.get("/checkout-session/{token}", response_class=HTMLResponse)
    def checkout_session_page(token: str):
        row, _ = _checkout_session(token)
        if row["status"] == "paid":
            return HTMLResponse("<h2>Payment already confirmed</h2><p>Return to AstroUltra and refresh premium access.</p>")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail="This checkout order is no longer payable.")
        nonce = secrets.token_urlsafe(18)
        return HTMLResponse(
            _checkout_page_html(row, token, nonce),
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; script-src 'self' 'nonce-" + nonce + "' https://checkout.razorpay.com; style-src 'unsafe-inline'; connect-src 'self' https://api.razorpay.com https://checkout.razorpay.com; frame-src https://api.razorpay.com https://checkout.razorpay.com; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'",
            },
        )

    @router.post("/checkout-session/{token}/verify")
    def verify_checkout_session(token: str, data: CheckoutSessionVerifyRequest):
        return _verify_checkout_session(token, data)

    @router.post("/verify")
    def verify_payment(data: VerifyPaymentRequest, authorization: str = Header(default="")):
        customer_id = _customer_from_session(validate_customer_session, authorization)
        with _db() as db:
            order = db.execute(
                "SELECT * FROM billing_orders WHERE id = ? AND customer_id = ?",
                (data.order_reference, customer_id)
            ).fetchone()
        if not order or order["provider_order_id"] != data.razorpay_order_id:
            raise HTTPException(status_code=404, detail="Checkout order not found.")
        if not _payment_signature_valid(
            order["provider_order_id"], data.razorpay_payment_id, data.razorpay_signature
        ):
            raise HTTPException(status_code=400, detail="Payment signature verification failed.")
        payment = _verify_provider_payment({"id": data.razorpay_payment_id})
        if (payment.get("order_id") != order["provider_order_id"]
                or payment.get("status") != "captured"
                or int(payment.get("amount", -1)) != order["amount_paise"]
                or str(payment.get("currency", "")).upper() != order["currency"]):
            raise HTTPException(status_code=409, detail="Payment is not confirmed as captured.")
        if not _activate_paid_order(
            order["provider_order_id"], data.razorpay_payment_id,
            payment["amount"], payment["currency"]
        ):
            raise HTTPException(status_code=409, detail="Payment could not be applied to this order.")
        return {"status": "paid", "message": "Premium access is now active."}

    @router.get("/entitlements")
    def entitlements(authorization: str = Header(default="")):
        customer_id = _customer_from_session(validate_customer_session, authorization)
        now = int(time.time())
        with _db() as db:
            rows = db.execute(
                """SELECT feature, MAX(expires) AS expires FROM customer_entitlements
                   WHERE customer_id = ? AND status = 'active' AND starts <= ? AND expires > ?
                   GROUP BY feature""",
                (customer_id, now, now)
            ).fetchall()
        return {
            "entitlements": [
                {"feature": row["feature"], "active": True, "expires_at": row["expires"]}
                for row in rows
            ]
        }

    @router.post("/webhooks/razorpay")
    async def razorpay_webhook(
        request: FastAPIRequest,
        signature: str = Header(default="", alias="X-Razorpay-Signature"),
        event_id: str = Header(default="", alias="x-razorpay-event-id"),
    ):
        chunks = []
        body_size = 0
        async for chunk in request.stream():
            body_size += len(chunk)
            if body_size > 1024 * 1024:
                raise HTTPException(status_code=413, detail="Webhook payload too large.")
            chunks.append(chunk)
        raw_body = b"".join(chunks)
        if not _webhook_signature_valid(raw_body, signature):
            raise HTTPException(status_code=401, detail="Invalid webhook signature.")
        if not event_id or len(event_id) > 200:
            raise HTTPException(status_code=400, detail="Missing webhook event identifier.")
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise HTTPException(status_code=400, detail="Invalid webhook payload.")
        event_type = payload.get("event", "")
        now = int(time.time())
        with _db() as db:
            prior = db.execute(
                "SELECT event_type, processed FROM billing_webhook_events WHERE event_id = ?",
                (event_id,)
            ).fetchone()
            if prior and prior["processed"]:
                return {"status": "duplicate_ignored"}
            if prior and prior["event_type"] != event_type[:100]:
                raise HTTPException(status_code=409, detail="Webhook event identifier conflict.")
            if not prior:
                db.execute(
                    "INSERT INTO billing_webhook_events(event_id, event_type, received, processed) VALUES (?, ?, ?, 0)",
                    (event_id, event_type[:100], now)
                )
        processed = True
        try:
            if event_type == "payment.captured":
                entity = payload["payload"]["payment"]["entity"]
                processed = _activate_paid_order(
                    entity["order_id"], entity["id"], entity["amount"], entity["currency"]
                )
            elif event_type == "refund.processed":
                entity = payload["payload"]["refund"]["entity"]
                processed = _apply_processed_refund(entity, now=now)
        except (KeyError, TypeError, ValueError):
            processed = False
        with _db() as db:
            db.execute(
                "UPDATE billing_webhook_events SET processed = ? WHERE event_id = ?",
                (1 if processed else 0, event_id)
            )
        if not processed:
            raise HTTPException(status_code=500, detail="Payment event could not be applied.")
        return {"status": "accepted"}

    return router
