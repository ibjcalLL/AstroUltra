"""Unit tests for Stage 1 administrator credential verification."""
import os
import unittest
from unittest.mock import patch

from argon2 import PasswordHasher

import astrotrinity


class AdminPasswordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "AstroUltra-Test-Password-2026!"
        cls.password_hash = PasswordHasher().hash(cls.password)

    def test_accepts_matching_argon2id_password(self):
        with patch.dict(os.environ, {"ASTRO_ADMIN_PASSWORD_HASH": self.password_hash}):
            self.assertTrue(astrotrinity.verify_admin_password(self.password))

    def test_rejects_wrong_password(self):
        with patch.dict(os.environ, {"ASTRO_ADMIN_PASSWORD_HASH": self.password_hash}):
            self.assertFalse(astrotrinity.verify_admin_password("Not-The-Correct-Password"))

    def test_rejects_password_shorter_than_twelve_characters(self):
        with patch.dict(os.environ, {"ASTRO_ADMIN_PASSWORD_HASH": self.password_hash}):
            self.assertFalse(astrotrinity.verify_admin_password("short"))

    def test_fails_closed_when_hash_is_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                astrotrinity.verify_admin_password(self.password)


if __name__ == "__main__":
    unittest.main()
