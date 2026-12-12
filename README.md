# AstroUltra — AstroTrinity Ultra

Cross-platform Kivy application with an optional FastAPI authentication backend.

## Current product scope
- Local guest-mode name numerology and life-path calculation.
- Responsive dashboard navigation for Android and desktop.
- Optional Admin authentication using email OTP.
- SQLite-backed OTP challenges, sessions, login throttling and audit events.
- Guest calculations run locally and are not saved.

## Run locally
```bash
python -m pip install -r requirements.txt
python astrotrinity.py
```
Kivy is required for the user interface.

## Optional API server
Configure secrets using environment variables; never commit credentials.
Required: `ASTRO_ADMIN_EMAIL`, `ASTRO_SMTP_FROM`, `ASTRO_SMTP_HOST`,
`ASTRO_SMTP_USERNAME`, `ASTRO_SMTP_PASSWORD`, `ASTRO_OTP_PEPPER`.
Optional: `ASTRO_ADMIN_USERNAME`, `ASTRO_SMTP_PORT`, `ASTRO_DATA_DIR`,
`ASTRO_DB_PATH`, `ASTRO_API_HOST`, `PORT`.

Start with `ASTROTRINITY_SERVER=1 python astrotrinity.py`.

## Android packaging and signing
Buildozer configuration is in `buildozer.spec`. Build/release signing is not
performed as part of source changes. Keep Android keystore files and passwords
outside GitHub; maintain encrypted offline backups.

## Stability and security
Do not expose the API publicly without HTTPS, production server configuration,
monitoring, backup/restore tests and security review. Use a strong random
`ASTRO_OTP_PEPPER` and unique SMTP credentials.

This is an early foundation, not yet a complete commercial astrology platform.
Payments, subscription entitlements, astrology/Panchang engines, reports,
customer support and production analytics are not implemented. Numerology
output is informational/reflective, not scientific advice.

## Development
Changes are staged on `development/commercial-stability`; review and test each
change before merging it into `main`.
