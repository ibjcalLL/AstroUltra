"""Unit tests for passwordless administrator email OTP security."""
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import astrotrinity


class AdminOTPTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = astrotrinity.DB_PATH
        astrotrinity.DB_PATH = os.path.join(self.temp_dir.name, "admin-test.db")
        self.env = patch.dict(os.environ, {
            "ASTRO_OTP_PEPPER": "test-only-otp-pepper-0123456789abcdef"
        })
        self.env.start()
        astrotrinity.init_db()
        self.delivered = {}
        self.mail_patch = patch.object(
            astrotrinity,
            "send_email_otp",
            side_effect=lambda code: self.delivered.update(code=code)
        )
        self.mail_patch.start()

    def tearDown(self):
        self.mail_patch.stop()
        self.env.stop()
        astrotrinity.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_otp_is_single_use(self):
        challenge_id = astrotrinity.create_otp("email")
        code = self.delivered["code"]
        self.assertTrue(astrotrinity.verify_otp(challenge_id, "email", code))
        self.assertFalse(astrotrinity.verify_otp(challenge_id, "email", code))

    def test_wrong_code_does_not_authenticate(self):
        challenge_id = astrotrinity.create_otp("email")
        wrong_code = "000000" if self.delivered["code"] != "000000" else "000001"
        self.assertFalse(astrotrinity.verify_otp(challenge_id, "email", wrong_code))
        self.assertTrue(
            astrotrinity.verify_otp(
                challenge_id, "email", self.delivered["code"]
            )
        )

    def test_expired_otp_is_rejected(self):
        challenge_id = astrotrinity.create_otp("email")
        with astrotrinity.get_db() as db:
            db.execute(
                "UPDATE otp_challenges SET expires = ? WHERE id = ?",
                (int(time.time()) - 1, challenge_id)
            )
        self.assertFalse(
            astrotrinity.verify_otp(
                challenge_id, "email", self.delivered["code"]
            )
        )

    def test_otp_digest_is_bound_to_challenge_and_purpose(self):
        first = astrotrinity.otp_digest("challenge-a", "email", "123456")
        other_challenge = astrotrinity.otp_digest("challenge-b", "email", "123456")
        other_purpose = astrotrinity.otp_digest("challenge-a", "sms", "123456")
        self.assertNotEqual(first, other_challenge)
        self.assertNotEqual(first, other_purpose)


if __name__ == "__main__":
    unittest.main()
