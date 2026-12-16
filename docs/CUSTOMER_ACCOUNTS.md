# Customer accounts API

Stage 2 adds customer identity endpoints separately from the administrator endpoints. Customer accounts are not administrator accounts and do not receive administrator roles.

## Required configuration

Use the existing SMTP settings from docs/AUTHENTICATION.md and configure one additional secret:

- ASTRO_CUSTOMER_OTP_PEPPER: a separate random secret of at least 32 characters used to HMAC customer verification and recovery codes.

Generate it with:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Never commit the pepper or SMTP credentials to source control. The customer tables are created automatically in the configured SQLite authentication database.

## Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /customer/auth/register | Create a pending account and email a verification code |
| POST | /customer/auth/verify-email | Verify the email code and activate email verification |
| POST | /customer/auth/resend-verification | Request a replacement verification code |
| POST | /customer/auth/login | Sign in with verified email and password |
| GET | /customer/auth/me | Return the authenticated customer profile |
| POST | /customer/auth/logout | Revoke the current customer session |
| POST | /customer/auth/forgot-password | Request an email recovery code |
| POST | /customer/auth/reset-password | Set a new password after code verification |

### Register

```json
{
  "email": "customer@example.com",
  "password": "Use-A-Unique-Password-2026!"
}
```

The password must be at least 12 characters. A successful new registration returns a challenge_id and sends a six-digit code to the supplied email address. Existing addresses receive a generic response rather than an explicit account-exists error.

### Verify email

```json
{
  "challenge_id": "challenge-id-from-register",
  "code": "six-digit-code"
}
```

Codes expire after ten minutes, allow at most five attempts per challenge, and are subject to a 60-second resend cooldown. The resend endpoint uses a generic response for addresses that do not have a pending verification. The code itself is never stored; only its HMAC-SHA256 digest is persisted.

### Login and protected routes

POST /customer/auth/login accepts email and password. A successful response contains an opaque bearer access token. Send it as Authorization: Bearer <access-token> to /customer/auth/me and /customer/auth/logout.

Customer sessions have a seven-day idle timeout and a 30-day absolute lifetime. Logout revokes the session. Password reset revokes all sessions belonging to that customer.

### Password recovery

POST /customer/auth/forgot-password accepts an email address and returns a challenge identifier in a generic response. A code is delivered only for an active, verified account. POST /customer/auth/reset-password accepts challenge_id, code, and new_password. Successful reset revokes existing customer sessions.

## Security boundaries and remaining work

- Customer sessions and tables are separate from administrator sessions and tables.
- Passwords are stored as Argon2id hashes. Raw passwords are not stored.
- Email OTP values are generated using Python secrets and stored only as HMAC digests with a dedicated customer pepper.
- Login failures are throttled by normalized email. Add IP/device throttling at the edge before public launch.
- Add a verification-code resend endpoint with abuse controls, stronger anti-enumeration controls, and audit/monitoring coverage before commercial release.
- This is an API foundation; the Kivy guest UI is not yet connected to customer registration or login.
- Subscription plans, entitlements, payment processing, account deletion/export, consent, and privacy workflows are not implemented by this stage.
- Keep the API behind HTTPS and protect all environment secrets and database backups.

## Stage 3: customer profile and administration

The profile API is available at `/customer/profile`:
- GET returns the signed-in customer's email, display name, timezone, locale, and account creation timestamp.
- PATCH updates display name, timezone, and locale. The email address is immutable through this endpoint.

Super-admin management endpoints are protected by the existing administrator session:
- GET `/admin/customers` supports search, status filtering, and bounded pagination.
- GET `/admin/customers/{customer_id}` returns one customer record.
- POST `/admin/customers/{customer_id}/suspend` suspends access and revokes every active customer session.
- POST `/admin/customers/{customer_id}/reactivate` restores account status; the customer must sign in again.
- POST `/admin/customers/{customer_id}/revoke-sessions` revokes active sessions without changing account status.
- GET `/admin/customer-audit` returns management events, optionally filtered by customer ID.

Stage 3 adds an additive SQLite migration for profile fields and a dedicated customer-management audit table. The current administrator authentication model has one `super_admin` role with explicit customer-read, customer-manage, and audit-read permissions. It does not yet create staff accounts or expose delegated staff roles. This does not replace external IP rate limiting, HTTPS, monitoring, privacy/legal workflows, or a production database migration/backup plan.


## Stage 4: customer app interface

The Kivy client now includes account registration, email verification, sign-in, an in-memory authenticated session, a customer dashboard, profile editing, sign-out, and guest numerology tools. It calls the existing customer API through the standard-library `customer_api.py` client.

Set `ASTRO_API_BASE_URL` to the public HTTPS API origin, or enter it on the sign-in/registration screen. Plain HTTP is accepted only for localhost development. Android builds request the INTERNET permission. The access token is kept in app memory and is not written to disk; closing the app therefore requires the customer to sign in again. Password recovery and account deletion are not yet exposed in the Kivy screens.

The UI is an initial functional integration, not a final store-ready design. Test it on target Android devices and desktop platforms, including network failure, email verification, and session expiry, before release.


## Stage 5: account recovery and deletion

The customer app now exposes:
- Password recovery from the sign-in screen. The API returns a generic eligibility message and a challenge ID; only an eligible verified account receives a recovery email.
- Password reset using the email OTP, with the existing minimum password length and challenge expiry/attempt limits.
- Self-service account deletion from the signed-in dashboard. The customer must re-enter the current password before deletion is performed.

The `DELETE /customer/auth/account` endpoint requires a valid customer bearer session and current password. It deletes the customer record, email challenges, sessions, and email-keyed login-limit record. Related admin audit rows are retained without the customer foreign key and marked as an account deletion, avoiding direct account linkage. The deletion action cannot be undone. This is not a substitute for defining a legally compliant retention schedule for backups, logs, billing records, and statutory records.

Password reset revokes all active sessions. Account deletion is intentionally explicit and requires both an authenticated session and password confirmation. Deployments should still add IP/device rate limiting, abuse monitoring, and a clear privacy/retention policy before production.


## Stage 6: paid-access and checkout foundation

The billing API introduces a Razorpay-backed, one-time premium access purchase flow. It is not automatic recurring billing.

### Endpoints

- `GET /billing/plans`: returns the configured plan catalogue and INR prices in paise.
- `POST /billing/checkout`: authenticated customer creates a provider order. The server determines the amount from environment configuration; the client cannot submit a price.
- `POST /billing/verify`: authenticated customer submits the internal order reference and Razorpay Checkout response. The server checks the signature against the provider order ID stored in its own database, then fetches the payment from Razorpay and requires the matching order, amount, currency, and `captured` status.
- `GET /billing/entitlements`: returns currently active premium feature entitlements.
- `POST /billing/webhooks/razorpay`: validates the HMAC signature against the exact raw request body and deduplicates by `x-razorpay-event-id`. Captured payments activate access. Fully processed refunds revoke access; partial refunds are marked for manual review.

### Configuration

Set these secrets in the backend runtime, never in the mobile app or repository:
- `RAZORPAY_KEY_ID`
- `RAZORPAY_KEY_SECRET`
- `RAZORPAY_WEBHOOK_SECRET`

Set merchant-approved prices as integer paise:
- `ASTRO_PLAN_MONTHLY_PRICE_PAISE`
- `ASTRO_PLAN_ANNUAL_PRICE_PAISE`

Plans remain unavailable until their price is configured. Use Razorpay test credentials and a test webhook secret in staging. Configure Razorpay to capture payments automatically; the verification endpoint intentionally grants no access to an authorised-but-uncaptured payment.

### Important scope and production gates

The monthly and annual products are fixed-duration access passes (30 and 365 days) in this stage. They do not auto-renew and must not be marketed as recurring subscriptions. Refunds, tax invoices, GST handling, chargeback/dispute workflows, subscription cancellation, recurring mandates, dunning, and provider reconciliation jobs are not yet implemented. Partial refunds require manual review. Configure and test webhook delivery on a public HTTPS endpoint, add rate limits and operational alerts, and obtain merchant/payment compliance review before accepting live payments. Never store or proxy card numbers, CVV, UPI PINs, or other payment credentials through AstroUltra.


## Stage 7: Razorpay administrator controls

The super-admin-only endpoints are:
- `GET /admin/billing/razorpay`: returns payment activation state, inferred test/live mode, and boolean configuration checks. It never returns API secrets.
- `POST /admin/billing/razorpay/activation`: body contains `enabled` and optional `confirm_merchant_verified`. Payments are disabled by default. Activation requires a recognized Razorpay key mode, API secret, webhook secret, and at least one valid plan price. Live activation additionally requires the administrator to confirm that Razorpay has approved the merchant account and verified its settlement bank account.

Example activation payload for test mode:

```json
{"enabled": true}
```

Example activation payload for live mode, only after Razorpay onboarding and bank verification are complete:

```json
{"enabled": true, "confirm_merchant_verified": true}
```

Disabling payments does not disable the signed webhook endpoint, so payment/refund events for existing orders can still be processed. Customer checkout is blocked while the switch is off. The switch and a minimal activation audit record are stored in the application database; provider credentials remain in protected backend environment secrets. AstroUltra does not store the proprietor's bank account details. Configure the settlement bank only through the official Razorpay merchant dashboard.

The live confirmation is an administrator attestation, not an automated verification of KYC or bank ownership. Do not treat the switch as evidence that Razorpay has approved the account. Live payments must remain off until Razorpay itself has completed merchant verification and a real end-to-end test has passed.


## Stage 10: in-app customer administration

The Kivy Admin Dashboard exposes the existing protected customer-management API:
- Search customers by email or display name, filter all/active/suspended, and paginate the first 50 matches.
- Open account details (ID, email, display name, verification state, status, locale/timezone, creation timestamp).
- Suspend or reactivate accounts and revoke customer sessions. The app asks for an explicit second confirmation before these actions.
- The server remains authoritative: every request requires a valid administrator bearer session and the appropriate customer-read/manage permission. Suspending a customer revokes their sessions in the backend.
