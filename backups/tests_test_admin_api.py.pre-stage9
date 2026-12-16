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
