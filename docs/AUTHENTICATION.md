# AstroUltra authentication

## Administrator login

Administrator sign-in is passwordless. The app displays an **Admin Login** button; selecting it requests a six-digit, single-use email OTP sent to the configured administrator email. The app does not ask for or transmit an administrator username or password.

The OTP is generated with Python's cryptographic random generator. Only an HMAC-SHA256 digest is stored, using the separate `ASTRO_OTP_PEPPER` secret. Codes are sent to the primary administrator email and, when configured, copied to the recovery mailbox. Access to either inbox is sufficient to complete login. Codes expire after five minutes, are single-use, allow at most five attempts, and have a 60-second resend cooldown. Repeated invalid attempts trigger a temporary 15-minute lock. Successful verification issues an opaque bearer token; the database stores only its SHA-256 hash. Sessions have a 15-minute idle timeout and an eight-hour absolute lifetime. Logout revokes the session.

## Required server environment

Set these values in the deployment secret manager or protected environment. Never commit real values to Git:

- `ASTRO_ADMIN_EMAIL`: primary registered administrator OTP destination.
- `ASTRO_ADMIN_RECOVERY_EMAIL`: optional recovery mailbox that receives a copy of each admin OTP. Anyone with access to this mailbox can also complete administrator login, so protect it as a second admin credential.
- `ASTRO_OTP_PEPPER`: long, random secret used to HMAC OTP values.
- `ASTRO_SMTP_FROM`: verified sender address.
- `ASTRO_SMTP_HOST` and `ASTRO_SMTP_PORT`: SMTP server and port (port defaults to 587).
- `ASTRO_SMTP_USERNAME` and `ASTRO_SMTP_PASSWORD`: SMTP credentials.

The customer-account subsystem separately uses Argon2id password hashing; `argon2-cffi` remains a server dependency for customer passwords. It is not an administrator login requirement.

Optional: `ASTRO_DATA_DIR` (default `~/.astrotrinity_ultra`), `ASTRO_DB_PATH`, `ASTRO_API_HOST` (default `0.0.0.0`), and `PORT` (default 8000).

## Login API flow

1. `POST /admin/auth/login` with an empty JSON object. The server sends an OTP and returns `challenge_id` and `expires_in`; it does not issue a session token.
2. `POST /admin/auth/verify-email` with `challenge_id` and the six-digit code. Only successful OTP verification issues an opaque bearer token.
3. Send `Authorization: Bearer <access-token>` to protected routes.

Protected routes include `GET /admin/auth/me`, `POST /admin/auth/logout`, and `GET /admin/portal/status`.

## Operational notes

- Deploy the API behind HTTPS. The application uses TLS for SMTP STARTTLS, but Uvicorn itself is not configured for public HTTPS.
- Keep the SQLite database and its containing directory private. The application attempts to set directory permissions to 0700 and database permissions to 0600 on POSIX systems.
- Back up the database securely; it contains OTP challenge metadata, session hashes, rate-limit state, and audit events.
- Rotate the SMTP password and OTP pepper if exposed. Pepper rotation invalidates outstanding OTP challenges.
- Do not expose the API directly to the public internet without a TLS reverse proxy, firewall, and edge rate limiting.
