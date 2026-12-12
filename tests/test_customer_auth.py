"""Unit tests for customer account authentication helpers."""
import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import customer_auth
from fastapi import HTTPException


class CustomerAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ASTRO_DB_PATH": os.path.join(self.temp_dir.name, "test-auth.db"),
            "ASTRO_CUSTOMER_OTP_PEPPER": "test-only-pepper-value-0123456789-abcdef",
        })
        self.env.start()
        customer_auth.init_customer_auth_db()

    def tearDown(self):
        self.env.stop()
        self.temp_dir.cleanup()

    def test_normalizes_email(self):
        self.assertEqual(
            customer_auth.normalize_email("  PERSON@Example.COM "),
            "person@example.com"
        )

    def test_rejects_invalid_email(self):
        with self.assertRaises(ValueError):
            customer_auth.normalize_email("not-an-email")

    def test_password_hash_round_trip(self):
        password = "Customer-Test-Password-2026!"
        encoded = customer_auth.hash_customer_password(password)
        self.assertTrue(customer_auth.verify_customer_password(encoded, password))
        self.assertFalse(customer_auth.verify_customer_password(encoded, "wrong-password"))

    def test_password_minimum_length(self):
        with self.assertRaises(ValueError):
            customer_auth.hash_customer_password("short")

    def test_otp_digest_is_bound_to_purpose(self):
        first = customer_auth._otp_digest("challenge-123", "verify", "123456")
        second = customer_auth._otp_digest("challenge-123", "reset", "123456")
        self.assertNotEqual(first, second)

    def test_customer_session_is_hash_backed_and_validated(self):
        now = int(time.time())
        with customer_auth._db() as db:
            cursor = db.execute(
                """INSERT INTO customers
                   (email, password_hash, email_verified, status, created, updated)
                   VALUES (?, ?, 1, 'active', ?, ?)""",
                ("member@example.com", customer_auth.hash_customer_password("Another-Test-Password-2026!"), now, now)
            )
            customer_id = cursor.lastrowid

        token = customer_auth._create_customer_session(customer_id)
        token_hash, customer = customer_auth._validate_customer_session("Bearer " + token)
        self.assertEqual(customer["email"], "member@example.com")
        self.assertEqual(len(token_hash), 64)
        with customer_auth._db() as db:
            stored = db.execute(
                "SELECT token_hash FROM customer_sessions WHERE customer_id = ?",
                (customer_id,)
            ).fetchone()["token_hash"]
        self.assertEqual(stored, token_hash)
        self.assertNotEqual(stored, token)

    def test_unverified_customer_cannot_create_session_access(self):
        now = int(time.time())
        with customer_auth._db() as db:
            cursor = db.execute(
                """INSERT INTO customers
                   (email, password_hash, email_verified, status, created, updated)
                   VALUES (?, ?, 0, 'active', ?, ?)""",
                ("pending@example.com", customer_auth.hash_customer_password("Another-Test-Password-2026!"), now, now)
            )
            customer_id = cursor.lastrowid
        token = customer_auth._create_customer_session(customer_id)
        with self.assertRaises(HTTPException) as raised:
            customer_auth._validate_customer_session("Bearer " + token)
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
