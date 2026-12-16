"""Small, dependency-free HTTP client for the AstroTrinity customer API."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


class CustomerAPIError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def normalize_api_base(value=None):
    base = (value or os.getenv("ASTRO_API_BASE_URL", "")).strip().rstrip("/")
    if not base:
        raise CustomerAPIError(
            "Enter your secure API address (for example https://api.example.com)."
        )
    parsed = urlsplit(base)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise CustomerAPIError("API address must be a valid HTTPS URL.")
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise CustomerAPIError("For security, customer accounts require HTTPS.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise CustomerAPIError("API address must not contain credentials or query parameters.")
    return base


class CustomerAPI:
    def __init__(self, base_url=None, token=None, timeout=15):
        self.base_url = normalize_api_base(base_url)
        self.token = token
        self.timeout = timeout

    def request(self, path, payload=None, method=None, authenticated=False):
        method = method or ("POST" if payload is not None else "GET")
        headers = {"Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        if authenticated:
            if not self.token:
                raise CustomerAPIError("Please sign in again.")
            headers["Authorization"] = "Bearer " + self.token
        request = Request(
            self.base_url + path,
            data=body,
            headers=headers,
            method=method
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                final_url = urlsplit(response.geturl())
                original_url = urlsplit(self.base_url)
                if (final_url.scheme != original_url.scheme
                        or final_url.netloc != original_url.netloc):
                    raise CustomerAPIError("The API redirected to an untrusted address.")
                raw = response.read(1024 * 1024)
                result = json.loads(raw.decode("utf-8")) if raw else {}
                return result if isinstance(result, dict) else {}
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read(65536).decode("utf-8")).get("detail")
            except Exception:
                detail = None
            message = detail if isinstance(detail, str) else "The request could not be completed."
            raise CustomerAPIError(message, exc.code) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise CustomerAPIError(
                "Could not reach the service. Check your connection and API address."
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CustomerAPIError("The service returned an invalid response.") from exc

    def register(self, email, password):
        return self.request("/customer/auth/register", {
            "email": email.strip(), "password": password
        })

    def verify_email(self, challenge_id, code):
        return self.request("/customer/auth/verify-email", {
            "challenge_id": challenge_id, "code": code.strip()
        })

    def resend_verification(self, email):
        return self.request("/customer/auth/resend-verification", {
            "email": email.strip()
        })

    def login(self, email, password):
        return self.request("/customer/auth/login", {
            "email": email.strip(), "password": password
        })

    def profile(self):
        return self.request("/customer/profile", authenticated=True)

    def update_profile(self, display_name, timezone, locale):
        return self.request(
            "/customer/profile",
            {"display_name": display_name, "timezone": timezone, "locale": locale},
            method="PATCH",
            authenticated=True
        )

    def forgot_password(self, email):
        return self.request("/customer/auth/forgot-password", {
            "email": email.strip()
        })

    def reset_password(self, challenge_id, code, new_password):
        return self.request("/customer/auth/reset-password", {
            "challenge_id": challenge_id,
            "code": code.strip(),
            "new_password": new_password
        })

    def delete_account(self, password):
        return self.request(
            "/customer/auth/account",
            {"password": password},
            method="DELETE",
            authenticated=True
        )

    def billing_plans(self):
        return self.request("/billing/plans")

    def create_checkout(self, plan_id, request_id):
        return self.request(
            "/billing/checkout",
            {"plan_id": plan_id, "request_id": request_id},
            authenticated=True
        )

    def verify_payment(self, order_reference, razorpay_order_id,
                       razorpay_payment_id, razorpay_signature):
        return self.request(
            "/billing/verify",
            {
                "order_reference": order_reference,
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            },
            authenticated=True
        )

    def entitlements(self):
        return self.request("/billing/entitlements", authenticated=True)

    def logout(self):
        if not self.token:
            return {"status": "logged_out"}
        return self.request("/customer/auth/logout", authenticated=True, method="POST")

    def destini_chat(self, message, language="en", conversation_id=""):
        return self.request(
            "/destini/chat",
            {"message": message, "language": language, "conversation_id": conversation_id},
            authenticated=True
        )

    def destini_export(self):
        return self.request("/destini/export", authenticated=True)

    def destini_conversations(self):
        return self.request("/destini/conversations", authenticated=True)

    def destini_conversation(self, conversation_id):
        from urllib.parse import quote
        return self.request(
            "/destini/conversations/" + quote(str(conversation_id), safe=""),
            authenticated=True
        )

    def delete_destini_conversation(self, conversation_id):
        from urllib.parse import quote
        return self.request(
            "/destini/conversations/" + quote(str(conversation_id), safe=""),
            authenticated=True,
            method="DELETE"
        )

    def folk_stories(self, search="", region="", state="", genre="",
                     language="en", page=1, page_size=5):
        query = urlencode({
            "search": search, "region": region, "state": state,
            "genre": genre or "", "language": language,
            "page": max(1, int(page)), "page_size": max(1, min(50, int(page_size)))
        })
        return self.request("/folk/stories?" + query)

    def folk_story(self, story_id, language="en"):
        # Language is validated locally and also selected from the detail response.
        if language not in ("en", "bn", "hi"):
            raise CustomerAPIError("Choose English, Bengali or Hindi.")
        return self.request(
            "/folk/stories/" + quote(str(story_id), safe="") +
            "?" + urlencode({"language": language})
        )

    def wellness_dashboard(self):
        return self.request("/wellness/dashboard", authenticated=True)

    def wellness_create_reminder(self, payload):
        return self.request("/wellness/reminders", payload, authenticated=True)

    def wellness_delete_reminder(self, reminder_id):
        from urllib.parse import quote
        return self.request(
            "/wellness/reminders/" + quote(str(reminder_id), safe=""),
            authenticated=True, method="DELETE"
        )

    def wellness_save_preferences(self, timezone, music_url):
        return self.request(
            "/wellness/preferences",
            {"timezone": timezone, "music_url": music_url},
            method="PUT", authenticated=True
        )

    def wellness_request_consultation(self, payload):
        return self.request("/wellness/consultations", payload, authenticated=True)

    def wellness_due_alerts(self):
        return self.request("/wellness/alerts/due", authenticated=True)
