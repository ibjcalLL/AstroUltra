"""Tests for paid-access order and entitlement invariants."""
import asyncio
import hashlib
import hmac
import os
import tempfile
import time
import unittest
from starlette.requests import Request
from unittest.mock import patch

import billing
import customer_auth


class BillingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ASTRO_DB_PATH": os.path.join(self.temp_dir.name, "billing.db"),
            "RAZORPAY_KEY_ID": "rzp_test_key",
            "RAZORPAY_KEY_SECRET": "test-razorpay-secret",
            "RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret",
            "ASTRO_PLAN_MONTHLY_PRICE_PAISE": "19900",
            "ASTRO_PLAN_ANNUAL_PRICE_PAISE": "149900",
        })
        self.env.start()
        customer_auth.init_customer_auth_db()
        billing.init_billing_db()
        with billing._db() as db:
            db.execute(
                "INSERT OR REPLACE INTO billing_runtime_settings(setting_key, setting_value, updated) VALUES ('razorpay_enabled', '1', ?)",
                (int(time.time()),)
            )
        now = int(time.time())
        with customer_auth._db() as db:
            cursor = db.execute(
                """INSERT INTO customers
                   (email, password_hash, email_verified, status, created, updated)
                   VALUES (?, ?, 1, 'active', ?, ?)""",
                ("billing@example.com",
                 customer_auth.hash_customer_password("A-Strong-Test-Password-2026!"),
                 now, now)
            )
            self.customer_id = cursor.lastrowid

    def tearDown(self):
        self.env.stop()
        self.temp_dir.cleanup()

    def _insert_order(self, order_id="order_test_123", amount=19900):
        now = int(time.time())
        with billing._db() as db:
            db.execute(
                """INSERT INTO billing_orders
                   (id, customer_id, client_request_id, plan_id, amount_paise,
                    currency, provider_order_id, status, created, updated)
                   VALUES (?, ?, ?, 'premium_monthly', ?, 'INR', ?, 'pending', ?, ?)""",
                ("a" * 32, self.customer_id, "client-request-id-123456",
                 amount, order_id, now, now)
            )

    def test_plan_catalog_uses_server_configured_prices(self):
        plans = {item["id"]: item for item in billing.list_plans()}
        self.assertEqual(plans["premium_monthly"]["amount_paise"], 19900)
        self.assertTrue(plans["premium_annual"]["available"])

    def test_missing_price_disables_plan(self):
        with patch.dict(os.environ, {"ASTRO_PLAN_MONTHLY_PRICE_PAISE": ""}):
            plans = {item["id"]: item for item in billing.list_plans()}
        self.assertFalse(plans["premium_monthly"]["available"])
        self.assertIsNone(plans["premium_monthly"]["amount_paise"])

    def test_payment_signature_is_order_bound(self):
        message = b"order_test_123|pay_test_456"
        signature = hmac.new(
            b"test-razorpay-secret", message, hashlib.sha256
        ).hexdigest()
        self.assertTrue(billing._payment_signature_valid(
            "order_test_123", "pay_test_456", signature
        ))
        self.assertFalse(billing._payment_signature_valid(
            "order_other", "pay_test_456", signature
        ))

    def test_webhook_signature_uses_exact_raw_body(self):
        raw = b'{"event":"payment.captured"}'
        signature = hmac.new(
            b"test-webhook-secret", raw, hashlib.sha256
        ).hexdigest()
        self.assertTrue(billing._webhook_signature_valid(raw, signature))
        self.assertFalse(billing._webhook_signature_valid(raw + b" ", signature))

    def test_checkout_order_uses_server_price_and_is_idempotent(self):
        with patch.object(billing, "_provider_request", return_value={"id": "order_created_123"}) as provider:
            first = billing._create_checkout_order(
                self.customer_id, "premium_monthly", "same-request-id-123456"
            )
            second = billing._create_checkout_order(
                self.customer_id, "premium_monthly", "same-request-id-123456"
            )
        self.assertEqual(first["provider_order_id"], "order_created_123")
        self.assertEqual(second["order_reference"], first["order_reference"])
        self.assertEqual(first["amount_paise"], 19900)
        self.assertEqual(provider.call_count, 1)

    def test_checkout_request_id_cannot_be_reused_for_another_plan(self):
        with patch.object(billing, "_provider_request", return_value={"id": "order_created_123"}):
            billing._create_checkout_order(
                self.customer_id, "premium_monthly", "same-request-id-123456"
            )
            with self.assertRaises(Exception):
                billing._create_checkout_order(
                    self.customer_id, "premium_annual", "same-request-id-123456"
                )

    def test_captured_order_activates_entitlement_once(self):
        self._insert_order()
        self.assertTrue(billing._activate_paid_order(
            "order_test_123", "pay_test_456", 19900, "INR"
        ))
        self.assertTrue(billing._activate_paid_order(
            "order_test_123", "pay_test_456", 19900, "INR"
        ))
        with billing._db() as db:
            row = db.execute(
                "SELECT status, payment_id FROM billing_orders WHERE provider_order_id = ?",
                ("order_test_123",)
            ).fetchone()
            count = db.execute(
                "SELECT COUNT(*) FROM customer_entitlements WHERE source_order_id = ?",
                ("a" * 32,)
            ).fetchone()[0]
        self.assertEqual(row["status"], "paid")
        self.assertEqual(row["payment_id"], "pay_test_456")
        self.assertEqual(count, 1)

    def test_amount_mismatch_does_not_grant_access(self):
        self._insert_order()
        self.assertFalse(billing._activate_paid_order(
            "order_test_123", "pay_test_456", 1, "INR"
        ))
        with billing._db() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM customer_entitlements"
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_entitlement_helper_checks_active_time_window(self):
        self._insert_order()
        self.assertFalse(billing.customer_has_entitlement(self.customer_id, now=100000))
        billing._activate_paid_order("order_test_123", "pay_test_456", 19900, "INR")
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))
        self.assertFalse(billing.customer_has_entitlement(self.customer_id, "admin"))

    def test_entitlement_guard_rejects_free_customer(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as raised:
            billing.require_customer_entitlement(self.customer_id)
        self.assertEqual(raised.exception.status_code, 403)

    def _checkout_launch(self):
        self._insert_order()
        with billing._db() as db:
            row = db.execute(
                "SELECT * FROM billing_orders WHERE provider_order_id = ?",
                ("order_test_123",)
            ).fetchone()
        response = billing._checkout_response(row)
        return response

    def test_hosted_checkout_page_is_short_lived_and_does_not_expose_secret(self):
        checkout = self._checkout_launch()
        router = billing.create_billing_router(
            lambda authorization: (None, {"customer_id": self.customer_id})
        )
        page = next(
            route.endpoint for route in router.routes
            if getattr(route, "path", "") == "/billing/checkout-session/{token}"
        )
        response = page(checkout["checkout_token"])
        self.assertIn("checkout.razorpay.com/v1/checkout.js", response.body.decode("utf-8"))
        self.assertIn("order_test_123", response.body.decode("utf-8"))
        self.assertNotIn("test-razorpay-secret", response.body.decode("utf-8"))
        self.assertGreater(checkout["checkout_expires_at"], int(time.time()))

    def test_checkout_session_rejects_invalid_token(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as raised:
            billing._checkout_session("!" * 40)
        self.assertIn(raised.exception.status_code, (404, 410))

    def test_hosted_checkout_verifies_captured_payment_and_grants_access(self):
        checkout = self._checkout_launch()
        signature = hmac.new(
            b"test-razorpay-secret",
            b"order_test_123|pay_test456",
            hashlib.sha256
        ).hexdigest()
        request = billing.CheckoutSessionVerifyRequest(
            razorpay_payment_id="pay_test456",
            razorpay_signature=signature
        )
        with patch.object(billing, "_verify_provider_payment", return_value={
            "order_id": "order_test_123",
            "status": "captured",
            "amount": 19900,
            "currency": "INR",
            "id": "pay_test456",
        }):
            result = billing._verify_checkout_session(checkout["checkout_token"], request)
        self.assertEqual(result["status"], "paid")
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))
        with billing._db() as db:
            consumed = db.execute(
                "SELECT consumed FROM billing_checkout_sessions WHERE token_hash = ?",
                (hashlib.sha256(checkout["checkout_token"].encode("utf-8")).hexdigest(),)
            ).fetchone()["consumed"]
        self.assertEqual(consumed, 1)

    def _webhook_endpoint(self):
        router = billing.create_billing_router(lambda authorization: (None, {"customer_id": self.customer_id}))
        return next(
            route.endpoint for route in router.routes
            if getattr(route, "path", "") == "/billing/webhooks/razorpay"
        )

    def _call_webhook(self, endpoint, event_id, payload):
        import json
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(
            b"test-webhook-secret", raw, hashlib.sha256
        ).hexdigest()

        async def receive():
            return {"type": "http.request", "body": raw, "more_body": False}

        request = Request(
            {"type": "http", "method": "POST", "path": "/billing/webhooks/razorpay",
             "headers": []},
            receive
        )
        return asyncio.run(endpoint(request, signature, event_id))

    def test_captured_webhook_activates_and_deduplicates(self):
        self._insert_order()
        endpoint = self._webhook_endpoint()
        payload = {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {
                "order_id": "order_test_123",
                "id": "pay_test_456",
                "amount": 19900,
                "currency": "INR",
                "status": "captured"
            }}}
        }
        self.assertEqual(self._call_webhook(endpoint, "evt_test_001", payload)["status"], "accepted")
        self.assertEqual(self._call_webhook(endpoint, "evt_test_001", payload)["status"], "duplicate_ignored")
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))

    def test_failed_webhook_processing_can_be_retried(self):
        endpoint = self._webhook_endpoint()
        payload = {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {
                "order_id": "order_test_123",
                "id": "pay_test_456",
                "amount": 19900,
                "currency": "INR",
                "status": "captured"
            }}}
        }
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            self._call_webhook(endpoint, "evt_retry_001", payload)
        self._insert_order()
        self.assertEqual(self._call_webhook(endpoint, "evt_retry_001", payload)["status"], "accepted")
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))

    def test_partial_refunds_accumulate_before_entitlement_revocation(self):
        self._insert_order()
        billing._activate_paid_order("order_test_123", "pay_test_456", 19900, "INR")
        first = {"id": "rfnd_test_001", "payment_id": "pay_test_456",
                 "amount": 10000, "status": "processed"}
        self.assertTrue(billing._apply_processed_refund(first))
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))
        with billing._db() as db:
            status = db.execute(
                "SELECT status FROM billing_orders WHERE provider_order_id = ?",
                ("order_test_123",)
            ).fetchone()["status"]
        self.assertEqual(status, "partially_refunded")
        # A repeated refund ID must not be counted twice.
        self.assertTrue(billing._apply_processed_refund(first))
        self.assertTrue(billing.customer_has_entitlement(self.customer_id))
        second = {"id": "rfnd_test_002", "payment_id": "pay_test_456",
                  "amount": 9900, "status": "processed"}
        self.assertTrue(billing._apply_processed_refund(second))
        self.assertFalse(billing.customer_has_entitlement(self.customer_id))
        with billing._db() as db:
            status = db.execute(
                "SELECT status FROM billing_orders WHERE provider_order_id = ?",
                ("order_test_123",)
            ).fetchone()["status"]
            refunded = db.execute(
                "SELECT SUM(amount_paise) FROM billing_refunds WHERE payment_id = ?",
                ("pay_test_456",)
            ).fetchone()[0]
        self.assertEqual(status, "refunded")
        self.assertEqual(refunded, 19900)

    def test_unprocessed_or_invalid_refund_is_rejected(self):
        self.assertFalse(billing._apply_processed_refund({
            "id": "rfnd_test_003", "payment_id": "pay_test_456",
            "amount": 1000, "status": "pending"
        }))


if __name__ == "__main__":
    unittest.main()
