"""Tests for the dependency-free customer API client."""
import unittest
from unittest.mock import patch

from customer_api import CustomerAPI, CustomerAPIError, normalize_api_base


class CustomerAPITests(unittest.TestCase):
    def test_https_required_for_remote_hosts(self):
        self.assertEqual(normalize_api_base("https://api.example.com/"), "https://api.example.com")
        with self.assertRaises(CustomerAPIError):
            normalize_api_base("http://api.example.com")

    def test_local_http_allowed_for_development(self):
        self.assertEqual(normalize_api_base("http://localhost:8000/"), "http://localhost:8000")
        self.assertEqual(normalize_api_base("http://127.0.0.1:8000"), "http://127.0.0.1:8000")

    def test_reject_credentials_and_query_string(self):
        for value in (
            "https://user:pass@example.com",
            "https://api.example.com?token=x",
            "https://api.example.com#fragment",
        ):
            with self.subTest(value=value), self.assertRaises(CustomerAPIError):
                normalize_api_base(value)

    def test_missing_base_url_is_rejected(self):
        with patch.dict("os.environ", {"ASTRO_API_BASE_URL": ""}):
            with self.assertRaises(CustomerAPIError):
                normalize_api_base("")

    def test_authenticated_request_requires_token(self):
        api = CustomerAPI("https://api.example.com")
        with self.assertRaises(CustomerAPIError):
            api.profile()

    def test_customer_login_sends_expected_payload(self):
        api = CustomerAPI("https://api.example.com")
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return b'{"access_token":"opaque","token_type":"bearer"}'
            def geturl(self): return "https://api.example.com/customer/auth/login"
        with patch("customer_api.urlopen", return_value=Response()) as mocked:
            result = api.login("person@example.com", "a-long-test-password")
        self.assertEqual(result["access_token"], "opaque")
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.full_url, "https://api.example.com/customer/auth/login")
        self.assertIn(b'"email": "person@example.com"', request.data)

    def test_billing_methods_use_authenticated_endpoints(self):
        api = CustomerAPI("https://api.example.com", token="customer-token")
        class Response:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return self.body
            def geturl(self): return "https://api.example.com/billing/checkout"
        with patch("customer_api.urlopen", return_value=Response(b'{"provider_order_id":"order_123"}')) as mocked:
            result = api.create_checkout("premium_monthly", "request-id-123456")
        self.assertEqual(result["provider_order_id"], "order_123")
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.example.com/billing/checkout")
        self.assertEqual(request.get_header("Authorization"), "Bearer customer-token")

    def test_public_folklore_methods_encode_filters_and_language(self):
        api = CustomerAPI("https://api.example.com")
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return b'{"stories":[],"total":0,"page":1,"pages":1}'
            def geturl(self): return "https://api.example.com/folk/stories"
        with patch("customer_api.urlopen", return_value=Response()) as mocked:
            api.folk_stories(search="Behula & Lakhindar", region="West Bengal",
                             language="bn", page=2, page_size=5)
        request = mocked.call_args.args[0]
        self.assertIn("language=bn", request.full_url)
        self.assertIn("search=Behula+%26+Lakhindar", request.full_url)
        self.assertIsNone(request.get_header("Authorization"))

    def test_public_story_detail_encodes_id_and_rejects_unknown_language(self):
        api = CustomerAPI("https://api.example.com")
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return b'{"id":"story-1"}'
            def geturl(self): return "https://api.example.com/folk/stories/story%2F1?language=hi"
        with patch("customer_api.urlopen", return_value=Response()) as mocked:
            api.folk_story("story/1", "hi")
        self.assertIn("/folk/stories/story%2F1?language=hi",
                      mocked.call_args.args[0].full_url)
        with self.assertRaises(CustomerAPIError):
            api.folk_story("story-1", "fr")

    def test_cross_origin_redirect_is_rejected(self):
        api = CustomerAPI("https://api.example.com")
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _limit): return b'{}'
            def geturl(self): return "https://attacker.example/collect"
        with patch("customer_api.urlopen", return_value=Response()):
            with self.assertRaises(CustomerAPIError):
                api.login("person@example.com", "a-long-test-password")


if __name__ == "__main__":
    unittest.main()
