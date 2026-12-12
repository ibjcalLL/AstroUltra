"""Private administrator API client; no administrator username is sent by the app."""
from urllib.parse import quote
from customer_api import CustomerAPI


class AdminAPI(CustomerAPI):
    def login(self, password):
        return self.request("/admin/auth/login", {"password": password})

    def verify_email(self, challenge_id, code):
        return self.request("/admin/auth/verify-email", {
            "challenge_id": challenge_id,
            "code": code.strip()
        })

    def billing_status(self):
        return self.request(
            "/admin/billing/razorpay",
            authenticated=True
        )

    def set_billing_activation(self, enabled, confirm_merchant_verified=False):
        return self.request(
            "/admin/billing/razorpay/activation",
            {
                "enabled": bool(enabled),
                "confirm_merchant_verified": bool(confirm_merchant_verified),
            },
            authenticated=True
        )

    def list_customers(self, search="", status="all", limit=25, offset=0):
        query = (
            "?search=" + quote(search.strip(), safe="")
            + "&status=" + quote(status, safe="")
            + "&limit=" + str(max(1, min(int(limit), 100)))
            + "&offset=" + str(max(0, int(offset)))
        )
        return self.request(
            "/admin/customers" + query,
            authenticated=True
        )

    def customer_detail(self, customer_id):
        return self.request(
            "/admin/customers/" + str(int(customer_id)),
            authenticated=True
        )

    def suspend_customer(self, customer_id):
        return self.request(
            "/admin/customers/" + str(int(customer_id)) + "/suspend",
            {},
            authenticated=True
        )

    def reactivate_customer(self, customer_id):
        return self.request(
            "/admin/customers/" + str(int(customer_id)) + "/reactivate",
            {},
            authenticated=True
        )

    def revoke_customer_sessions(self, customer_id):
        return self.request(
            "/admin/customers/" + str(int(customer_id)) + "/revoke-sessions",
            {},
            authenticated=True
        )

    def logout(self):
        if not self.token:
            return {"status": "logged_out"}
        return self.request(
            "/admin/auth/logout",
            authenticated=True,
            method="POST"
        )

    def destini_pending(self, status="pending", limit=50):
        return self.request(
            "/admin/destini/pending?status=" + quote(status, safe="")
            + "&limit=" + str(max(1, min(int(limit), 100))),
            authenticated=True
        )

    def review_destini_question(self, pending_id, decision, questions=None, answers=None, category="Community reviewed", note=""):
        return self.request(
            "/admin/destini/pending/" + str(int(pending_id)) + "/review",
            {
                "decision": decision,
                "questions": questions or {},
                "answers": answers or {},
                "category": category,
                "note": note
            },
            authenticated=True
        )

    def destini_knowledge(self):
        return self.request("/admin/destini/knowledge", authenticated=True)

    def destini_audit(self, limit=50):
        return self.request(
            "/admin/destini/audit?limit=" + str(max(1, min(int(limit), 200))),
            authenticated=True
        )

    def wellness_consultations(self, status="requested", limit=50):
        return self.request(
            "/admin/wellness/consultations?status=" + quote(status, safe="")
            + "&limit=" + str(max(1, min(int(limit), 100))),
            authenticated=True
        )

    def review_wellness_consultation(self, consultation_id, status):
        return self.request(
            "/admin/wellness/consultations/" + quote(str(consultation_id), safe="") + "/review",
            {"status": status},
            authenticated=True
        )

    def folk_stories(self):
        return self.request("/admin/folk/stories", authenticated=True)

    def save_folk_story(self, payload):
        return self.request("/admin/folk/stories", payload, authenticated=True)

    def set_folk_story_status(self, story_id, publish):
        action = "publish" if publish else "unpublish"
        return self.request(
            "/admin/folk/stories/" + quote(str(story_id), safe="") + "/" + action,
            {},
            authenticated=True
        )
