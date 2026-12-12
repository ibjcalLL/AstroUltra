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