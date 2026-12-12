"""Tests for secure self-service customer account deletion."""
import os
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import customer_auth
import customer_admin


class CustomerAccountLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ASTRO_DB_PATH": os.path.join(self.temp_dir.name, "lifecycle.db"),
            "ASTRO_CUSTOMER_OTP_PEPPER": "test-only-pepper-value-0123456789-abcdef",
        })
        self.env.start()
        customer_auth.init_customer_auth_db()
        customer_admin.init_customer_management_db()
        now = int(time.time())
        with customer_auth._db() as db:
            cursor = db.execute(
                """INSERT INTO customers
                   (email, password_hash, email_verified, status, created, updated)
                   VALUES (?, ?, 1, 'active', ?, ?)""",
                ("delete-me@example.com",
                 customer_auth.hash_customer_password("A-Strong-Test-Password-2026!"),
                 now, now)
            )
            self.customer_id = cursor.lastrowid
            db.execute(
                """INSERT INTO customer_email_challenges
                   (id, customer_id, email, purpose, otp_hash, created, expires)
                   VALUES ('test-challenge-id', ?, ?, 'reset', 'digest', ?, ?)""",
                (self.customer_id, "delete-me@example.com", now, now + 600)
            )
            db.execute(
                """INSERT INTO customer_admin_audit
                   (actor_role, event, customer_id, created, detail)
                   VALUES ('super_admin', 'test_event', ?, ?, '')""",
                (self.customer_id, now)
            )
        self.token = customer_auth._create_customer_session(self.customer_id)
        self.delete_endpoint = next(
            route.endpoint for route in customer_auth.create_customer_router().routes
            if getattr(route, "path", "") == "/customer/auth/account"
        )

    def tearDown(self):
        self.env.stop()
        self.temp_dir.cleanup()

    def test_wrong_password_does_not_delete_account(self):
        with self.assertRaises(HTTPException) as raised:
            self.delete_endpoint(
                customer_auth.DeleteAccountRequest(password="wrong-password"),
                "Bearer " + self.token
            )
        self.assertEqual(raised.exception.status_code, 401)
        with customer_auth._db() as db:
            self.assertIsNotNone(db.execute(
                "SELECT id FROM customers WHERE id = ?", (self.customer_id,)
            ).fetchone())

    def test_delete_removes_account_and_auth_records(self):
        result = self.delete_endpoint(
            customer_auth.DeleteAccountRequest(password="A-Strong-Test-Password-2026!"),
            "Bearer " + self.token
        )
        self.assertEqual(result["status"], "account_deleted")
        with customer_auth._db() as db:
            self.assertIsNone(db.execute(
                "SELECT id FROM customers WHERE id = ?", (self.customer_id,)
            ).fetchone())
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM customer_sessions WHERE customer_id = ?",
                (self.customer_id,)
            ).fetchone()[0], 0)
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM customer_email_challenges WHERE customer_id = ?",
                (self.customer_id,)
            ).fetchone()[0], 0)
            audit = db.execute(
                "SELECT customer_id, detail FROM customer_admin_audit WHERE event = 'test_event'"
            ).fetchone()
            self.assertIsNone(audit["customer_id"])
            self.assertEqual(audit["detail"], "account deleted")
        with self.assertRaises(HTTPException):
            customer_auth._validate_customer_session("Bearer " + self.token)


if __name__ == "__main__":
    unittest.main()
