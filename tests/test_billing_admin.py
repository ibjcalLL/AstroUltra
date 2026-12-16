"""Tests for administrator-controlled Razorpay activation gates."""
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import billing
import billing_admin


class BillingAdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ASTRO_DB_PATH": os.path.join(self.tmp.name, "admin-billing.db"),
            "RAZORPAY_KEY_ID": "rzp_test_key",
            "RAZORPAY_KEY_SECRET": "test-secret",
            "RAZORPAY_WEBHOOK_SECRET": "webhook-secret",
            "ASTRO_PLAN_MONTHLY_PRICE_PAISE": "19900",
            "ASTRO_PLAN_ANNUAL_PRICE_PAISE": "",
        })
        self.env.start()
        billing.init_billing_db()
        billing_admin.init_billing_admin_db()
        self.router = billing_admin.create_billing_admin_router(lambda token: None)
        self.status = next(r.endpoint for r in self.router.routes if r.path == "/admin/billing/razorpay")
        self.activate = next(r.endpoint for r in self.router.routes if r.path.endswith("/activation"))

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_default_is_disabled_and_secrets_are_not_returned(self):
        result = self.status("Bearer admin")
        self.assertFalse(result["payments_enabled"])
        self.assertTrue(result["key_secret_configured"])
        self.assertNotIn("test-secret", str(result))
        self.assertNotIn("webhook-secret", str(result))

    def test_test_mode_can_be_enabled_when_configuration_ready(self):
        result = self.activate(billing_admin.ActivationRequest(enabled=True), "Bearer admin")
        self.assertTrue(result["payments_enabled"])
        self.assertTrue(billing_admin.payments_enabled())

    def test_live_mode_requires_explicit_merchant_confirmation(self):
        with patch.dict(os.environ, {"RAZORPAY_KEY_ID": "rzp_live_key"}):
            with self.assertRaises(HTTPException) as raised:
                self.activate(billing_admin.ActivationRequest(enabled=True), "Bearer admin")
            self.assertEqual(raised.exception.status_code, 409)
            result = self.activate(
                billing_admin.ActivationRequest(enabled=True, confirm_merchant_verified=True),
                "Bearer admin"
            )
            self.assertTrue(result["payments_enabled"])
            self.assertTrue(result["merchant_verification_confirmation"])

    def test_missing_webhook_secret_blocks_activation(self):
        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": ""}):
            with self.assertRaises(HTTPException):
                self.activate(billing_admin.ActivationRequest(enabled=True), "Bearer admin")

    def test_admin_session_is_required(self):
        router = billing_admin.create_billing_admin_router(lambda token: (_ for _ in ()).throw(PermissionError()))
        endpoint = next(r.endpoint for r in router.routes if r.path == "/admin/billing/razorpay")
        with self.assertRaises(HTTPException) as raised:
            endpoint("Bearer invalid")
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
