"""Server-side premium authorization tests for comparative readings."""
import unittest
from unittest.mock import patch
from fastapi import HTTPException

import comparative_api


class ComparativePremiumGateTests(unittest.TestCase):
    def test_free_customer_is_blocked_before_calculation(self):
        def deny(customer_id):
            self.assertEqual(customer_id, 42)
            raise HTTPException(status_code=403, detail="Premium required.")

        router = comparative_api.create_comparative_router(
            lambda token: ("token-hash", {"customer_id": 42}),
            require_premium=deny,
        )
        endpoint = next(r.endpoint for r in router.routes if r.path == "/comparative/reading")
        request = comparative_api.ComparativeRequest(
            full_name="Test User",
            birth_date="1990-01-01",
            birth_time="12:00:00",
            timezone="Asia/Kolkata",
            latitude=22.5726,
            longitude=88.3639,
        )
        with patch.object(comparative_api, "comparative_reading") as calculate:
            with self.assertRaises(HTTPException) as raised:
                endpoint(request, "Bearer customer")
        self.assertEqual(raised.exception.status_code, 403)
        calculate.assert_not_called()

    def test_premium_gate_is_checked_using_authenticated_customer_id(self):
        seen = []
        router = comparative_api.create_comparative_router(
            lambda token: ("token-hash", {"customer_id": 99}),
            require_premium=lambda customer_id: seen.append(customer_id),
        )
        endpoint = next(r.endpoint for r in router.routes if r.path == "/comparative/reading")
        request = comparative_api.ComparativeRequest(
            full_name="Test User",
            birth_date="1990-01-01",
            birth_time="12:00:00",
            timezone="Asia/Kolkata",
            latitude=22.5726,
            longitude=88.3639,
        )
        with unittest.mock.patch.object(comparative_api, "comparative_reading", return_value={"ok": True}):
            result = endpoint(request, "Bearer customer")
        self.assertEqual(seen, [99])
        self.assertEqual(result, {"ok": True})


if __name__ == "__main__":
    unittest.main()
