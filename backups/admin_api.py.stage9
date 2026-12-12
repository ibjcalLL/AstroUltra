"""Private administrator API client; no administrator username is sent by the app."""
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

    def logout(self):
        if not self.token:
            return {"status": "logged_out"}
        return self.request(
            "/admin/auth/logout",
            authenticated=True,
            method="POST"
        )
