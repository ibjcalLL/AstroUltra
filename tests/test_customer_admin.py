"""Tests for customer profile migrations and admin authorization."""
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import customer_auth
import customer_admin


class CustomerAdminTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ASTRO_DB_PATH": os.path.join(self.temp_dir.name, "stage3.db"),
            "ASTRO_CUSTOMER_OTP_PEPPER": "test-only-pepper-value-0123456789-abcdef",
        })
        self.env.start()
        customer_auth.init_customer_auth_db()
        customer_admin.init_customer_management_db()

    def tearDown(self):
        self.env.stop()
        self.temp_dir.cleanup()

    def test_profile_columns_migrate_additively(self):
        with customer_admin._db() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(customers)")}
            self.assertTrue({"display_name", "timezone", "locale"}.issubset(columns))
            row = db.execute(
                "SELECT display_name, timezone, locale FROM customers"
            ).fetchone()
            self.assertIsNone(row)

    def test_management_migration_is_idempotent(self):
        customer_admin.init_customer_management_db()
        customer_admin.init_customer_management_db()
        with customer_admin._db() as db:
            names = {row["name"] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
        self.assertIn("customer_admin_audit", names)

    def test_super_admin_has_only_declared_customer_permissions(self):
        permissions = customer_admin.ROLE_PERMISSIONS["super_admin"]
        self.assertIn("customers.read", permissions)
        self.assertIn("customers.manage", permissions)
        self.assertIn("audit.read", permissions)
        self.assertNotIn("billing.refund", permissions)

    def test_missing_admin_session_is_rejected(self):
        def validator(_):
            raise PermissionError("bad token")
        with self.assertRaises(HTTPException) as raised:
            customer_admin._authorize(validator, "Bearer bad", "customers.read")
        self.assertEqual(raised.exception.status_code, 401)

    def test_missing_authorization_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            customer_admin._authorize(lambda _: None, "", "customers.read")
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
