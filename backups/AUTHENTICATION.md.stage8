# AstroUltra authentication

## Administrator login
The administrator API uses three checks:
1. The fixed administrator identity configured server-side as ASTRO_ADMIN_USERNAME (never entered or displayed in the app).
2. A password verified against an Argon2id encoded hash (ASTRO_ADMIN_PASSWORD_HASH).
3. A six-digit email OTP sent to ASTRO_ADMIN_EMAIL.

The password itself is never stored in the repository or database. Configure only the Argon2id hash in the server environment. The OTP is generated with Python's cryptographic random generator; only an HMAC-SHA256 digest is stored, using the separate ASTRO_OTP_PEPPER secret.

## Required server environment
Set these values in the deployment secret manager or protected environment. Do not commit real values to Git:
- ASTRO_ADMIN_USERNAME: unique administrator login name.
- ASTRO_ADMIN_PASSWORD_HASH: Argon2id encoded password hash.
- ASTRO_ADMIN_EMAIL: destination address for administrator OTP.
- ASTRO_OTP_PEPPER: long, random secret used to HMAC OTP values.
- ASTRO_SMTP_FROM: verified sender address.
- ASTRO_SMTP_HOST and ASTRO_SMTP_PORT: SMTP server and port (port defaults to 587).
- ASTRO_SMTP_USERNAME and ASTRO_SMTP_PASSWORD: SMTP credentials.

Optional: ASTRO_DATA_DIR (default ~/.astrotrinity_ultra), ASTRO_DB_PATH, ASTRO_API_HOST (default 0.0.0.0), and PORT (default 8000).

## Generate secrets
Generate an Argon2id hash interactively (the plaintext password is not echoed):
```bash
python -c 'from argon2 import PasswordHasher; import getpass; print(PasswordHasher().hash(getpass.getpass("New admin password: ")))'
```
Generate a separate OTP pepper:
```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```
Use a unique password of at least 12 characters. Store the resulting hash and pepper in your hosting provider's secret manager. Never paste the plaintext password, SMTP password, or pepper into source control or support chats.

## Login API flow
1. POST /admin/auth/login with JSON field password only. The server resolves the fixed administrator identity privately. A successful response contains challenge_id and expires_in, but no access token.
2. POST /admin/auth/verify-email with challenge_id and the six-digit code. Only after successful OTP verification does the API issue an opaque bearer token.
3. Send Authorization: Bearer <access-token> to protected routes.

The token is a random opaque value, not a JWT. The database stores only its SHA-256 hash. The API enforces a 15-minute idle timeout and an eight-hour absolute lifetime. Logout revokes the session.

Protected routes: GET /admin/auth/me, POST /admin/auth/logout, and GET /admin/portal/status.

## Operational notes
- Deploy the API behind HTTPS. The application uses TLS for SMTP STARTTLS, but Uvicorn itself is not configured for public HTTPS.
- Keep the SQLite database and its containing directory private. The application attempts to set directory permissions to 0700 and database permissions to 0600 on POSIX systems.
- Back up the database securely; it contains OTP challenge metadata, session hashes, rate-limit state, and audit events.
- Rotate the SMTP password and OTP pepper if exposed. Pepper rotation invalidates outstanding OTP challenges.
- Do not expose the API directly to the public internet without a TLS reverse proxy, firewall, and edge rate limiting.