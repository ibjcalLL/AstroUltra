# AstroUltra authentication

## Administrator login
Administrator sign-in always requires a six-digit email OTP. The fixed administrator identity remains server-side as ASTRO_ADMIN_USERNAME and is never entered or displayed in the app. A password may be supplied as an optional additional check; when configured, it is verified against the Argon2id hash ASTRO_ADMIN_PASSWORD_HASH. Leaving the password blank skips that extra check but never skips email OTP.

The primary OTP goes to ASTRO_ADMIN_EMAIL. If that mailbox cannot receive mail, the app offers a separate recovery flow that sends a different-stage OTP to ASTRO_ADMIN_RECOVERY_EMAIL. The recovery address must be different from the primary address. Primary and recovery challenges cannot be interchanged. Both codes expire after five minutes, are single-use, and are limited to five attempts. The OTP is generated with Python's cryptographic random generator; only an HMAC-SHA256 digest is stored, using ASTRO_OTP_PEPPER.

## Required server environment
Set these values in the deployment secret manager or protected environment. Do not commit real values to Git:
- ASTRO_ADMIN_USERNAME: unique administrator login name.
- ASTRO_ADMIN_EMAIL: primary administrator OTP destination (configured as pppal.ju@gmail.com).
- ASTRO_ADMIN_RECOVERY_EMAIL: separate recovery OTP destination (configured as ibjcal.literarylanguage@gmail.com).
- ASTRO_ADMIN_PASSWORD_HASH: optional Argon2id hash for the extra password check; omit it for OTP-only sign-in.
- ASTRO_OTP_PEPPER: long, random secret used to HMAC OTP values.
- ASTRO_SMTP_FROM: verified sender address.
- ASTRO_SMTP_HOST and ASTRO_SMTP_PORT: SMTP server and port (port defaults to 587).
- ASTRO_SMTP_USERNAME and ASTRO_SMTP_PASSWORD: SMTP credentials.

Optional: ASTRO_DATA_DIR (default ~/.astrotrinity_ultra), ASTRO_DB_PATH, ASTRO_API_HOST (default 0.0.0.0), and PORT (default 8000).

## Generate optional password hash
Only configure this if you want the optional extra password check. Generate an Argon2id hash interactively (the plaintext password is not echoed):
```bash
python -c 'from argon2 import PasswordHasher; import getpass; print(PasswordHasher().hash(getpass.getpass("New admin password: ")))'
```
Generate a separate OTP pepper:
```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```
Use a unique password of at least 12 characters. Store the resulting hash and pepper in your hosting provider's secret manager. Never paste the plaintext password, SMTP password, or pepper into source control or support chats.

## Login API flow
1. POST /admin/auth/login with an empty JSON object for OTP-only sign-in, or include password only when using the optional extra check. The server resolves the fixed administrator identity privately. A successful response contains challenge_id and expires_in, but no access token.
2. POST /admin/auth/verify-email with challenge_id and the six-digit primary email code. Only after successful OTP verification does the API issue an opaque bearer token.
3. If the primary mailbox is unavailable, POST /admin/auth/recovery/request, then POST /admin/auth/recovery/verify with its challenge_id and the six-digit recovery email code. Recovery challenges are separate from primary challenges.
4. Send Authorization: Bearer <access-token> to protected routes.

The token is a random opaque value, not a JWT. The database stores only its SHA-256 hash. The API enforces a 15-minute idle timeout and an eight-hour absolute lifetime. Logout revokes the session.

Protected routes: GET /admin/auth/me, POST /admin/auth/logout, and GET /admin/portal/status.

## Operational notes
- Deploy the API behind HTTPS. The application uses TLS for SMTP STARTTLS, but Uvicorn itself is not configured for public HTTPS.
- Keep the SQLite database and its containing directory private. The application attempts to set directory permissions to 0700 and database permissions to 0600 on POSIX systems.
- Back up the database securely; it contains OTP challenge metadata, session hashes, rate-limit state, and audit events.
- Rotate the SMTP password and OTP pepper if exposed. Pepper rotation invalidates outstanding OTP challenges.
- Do not expose the API directly to the public internet without a TLS reverse proxy, firewall, and edge rate limiting.