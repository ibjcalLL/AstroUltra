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

    def test_login_can_request_otp_without_password(self):
        with patch.object(self.api, "request", return_value={"challenge_id": "otp-only"}) as request:
            result = self.api.login()
        self.assertEqual(result["challenge_id"], "otp-only")
        request.assert_called_once_with("/admin/auth/login", {})

    def test_email_otp_verification_uses_challenge(self):
        with patch.object(self.api, "request", return_value={"access_token": "token"}) as request:
            self.api.verify_email("challenge-id", "123456")
        request.assert_called_once_with(
            "/admin/auth/verify-email",
            {"challenge_id": "challenge-id", "code": "123456"}
        )

    def test_recovery_otp_uses_separate_endpoint_and_stage(self):
        with patch.object(self.api, "request", return_value={"challenge_id": "recovery"}) as request:
            self.api.request_recovery_otp()
        request.assert_called_once_with("/admin/auth/recovery/request", {})
        with patch.object(self.api, "request", return_value={"access_token": "token"}) as request:
            self.api.verify_recovery_email("recovery-id", "654321")
        request.assert_called_once_with(
            "/admin/auth/recovery/verify",
            {"challenge_id": "recovery-id", "code": "654321"}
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

    def test_customer_search_uses_authenticated_query(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"items": [], "total": 0}) as request:
            self.api.list_customers("a+b@example.com", "active", 50, 0)
        request.assert_called_once_with(
            "/admin/customers?search=a%2Bb%40example.com&status=active&limit=50&offset=0",
            authenticated=True
        )

    def test_customer_actions_use_authenticated_admin_routes(self):
        self.api.token = "session-token"
        with patch.object(self.api, "request", return_value={"status": "suspended"}) as request:
            self.api.suspend_customer(42)
        request.assert_called_once_with(
            "/admin/customers/42/suspend", {}, authenticated=True
        )
        with patch.object(self.api, "request", return_value={"status": "active"}) as request:
            self.api.reactivate_customer(42)
        request.assert_called_once_with(
            "/admin/customers/42/reactivate", {}, authenticated=True
        )
        with patch.object(self.api, "request", return_value={"revoked_count": 2}) as request:
            self.api.revoke_customer_sessions(42)
        request.assert_called_once_with(
            "/admin/customers/42/revoke-sessions", {}, authenticated=True
        )

    def test_customer_detail_rejects_non_integer_identifier(self):
        with self.assertRaises(ValueError):
            self.api.customer_detail("not-an-id")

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
