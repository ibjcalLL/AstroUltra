"""Tests for the private administrator API client."""
import unittest
from unittest.mock import patch

from admin_api import AdminAPI


class AdminAPIClientTests(unittest.TestCase):
    def setUp(self):
        self.api = AdminAPI("https://api.example.test")

    def test_login_sends_password_without_admin_username(self):
        with patch.object(self.api, "request", return_value={"challenge_id": "opaque"}) as request:
            result = self.api.login("a-long-test-password")
        self.assertEqual(result["challenge_id"], "opaque")
        request.assert_called_once_with(
            "/admin/auth/login",
            {"password": "a-long-test-password"}
        )
        self.assertNotIn("login_id", request.call_args.args[1])

    def test_email_otp_verification_uses_challenge(self):
        with patch.object(self.api, "request", return_value={"access_token": "token"}) as request:
            self.api.verify_email("challenge-id", "123456")
        request.assert_called_once_with(
            "/admin/auth/verify-email",
            {"challenge_id": "challenge-id", "code": "123456"}
        )

    def test_payment_status_is_authenticated(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"payments_enabled": False}) as request:
            self.api.billing_status()
        request.assert_called_once_with(
            "/admin/billing/razorpay",
            authenticated=True
        )

    def test_payment_activation_sends_explicit_live_confirmation(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"payments_enabled": True}) as request:
            self.api.set_billing_activation(True, True)
        request.assert_called_once_with(
            "/admin/billing/razorpay/activation",
            {"enabled": True, "confirm_merchant_verified": True},
            authenticated=True
        )

    def test_disabling_checkout_does_not_claim_live_verification(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"payments_enabled": False}) as request:
            self.api.set_billing_activation(False)
        self.assertEqual(
            request.call_args.args[1],
            {"enabled": False, "confirm_merchant_verified": False}
        )

    def test_logout_revokes_authenticated_admin_session(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"status": "logged_out"}) as request:
            self.api.logout()
        request.assert_called_once_with(
            "/admin/auth/logout",
            authenticated=True,
            method="POST"
        )


if __name__ == "__main__":
    unittest.main()
