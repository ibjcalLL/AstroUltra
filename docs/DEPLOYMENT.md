# Deployment and release gates

## Runtime architecture

AstroUltra has two processes/roles:
- The Kivy Android/desktop client.
- The FastAPI service started with `ASTROTRINITY_SERVER=1 python astrotrinity.py`.

The client communicates with the service through `ASTRO_API_BASE_URL`. Use a public HTTPS origin for real customers. Keep the API behind a TLS-terminating reverse proxy or managed HTTPS ingress; do not expose a plain Uvicorn listener directly to the public internet.

## Backend installation

1. Use a supported Python 3.11 runtime and a dedicated, unprivileged service account.
2. Install dependencies with `python -m pip install -r requirements.txt`.
3. Create a persistent private data directory owned by the service account (for example `/var/lib/astroultra`).
4. Configure the variables in `.env.example` through the hosting provider secret manager. Set ASTRO_ADMIN_EMAIL to the primary admin mailbox and ASTRO_ADMIN_RECOVERY_EMAIL to the separate recovery mailbox. The configured admin addresses are pppal.ju@gmail.com and ibjcal.literarylanguage@gmail.com. Use separate, high-entropy values for ASTRO_OTP_PEPPER and ASTRO_CUSTOMER_OTP_PEPPER. The admin password hash is optional; email OTP is compulsory.
5. Configure SMTP and verify SPF, DKIM and DMARC for the sender domain. Test primary admin OTP, recovery admin OTP, and customer email OTP delivery.
6. Start the service using `ASTROTRINITY_SERVER=1 python astrotrinity.py`, with `ASTRO_API_HOST=127.0.0.1` behind a local reverse proxy, or bind only to a private service network. Set `PORT` to the platform-provided port.
7. Route the public HTTPS origin to the service and configure `ASTRO_API_BASE_URL` in the client build/release environment.
8. Confirm `GET /health` returns status `online`. This is a liveness check, not a full dependency/readiness check.

## Persistence and scaling

The current implementation uses SQLite databases for authentication, billing, Destini and wellness data. Use a persistent encrypted volume, a single application instance, strict filesystem permissions and scheduled encrypted backups with tested restores. Do not horizontally scale multiple application instances against independent local SQLite files: customer sessions, paid entitlements, conversations, moderation knowledge and reminders would diverge. A managed relational database plus schema migrations and concurrency review is a prerequisite for multi-instance production.

## Optional providers

### Razorpay

Keep `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` exclusively in backend secrets. Configure plan prices as integer paise. Begin with Razorpay test mode and a test webhook. Validate order creation, checkout, server-side payment verification, webhook signature validation, duplicate webhook handling, refunds and entitlement behavior. Do not enable live checkout until Razorpay merchant onboarding and settlement-bank verification are complete in the official Razorpay dashboard and an end-to-end live test is approved. AstroUltra does not collect bank credentials or card/UPI secrets.

The current plans are fixed-duration passes; they do not auto-renew. Tax invoices/GST, recurring mandates, chargebacks, partial-refund workflows and reconciliation need separate operational/legal review.

### Destini Designer AI

Set `DESTINI_LLM_API_KEY` and `DESTINI_LLM_MODEL` only in backend secrets. Use a provider endpoint over HTTPS. Review the provider's data-processing and retention terms and disclose that customer chat content is sent to that provider. Keep cloud AI unavailable until this review and a real provider test are complete. The shared SQLite data store requires persistent storage and a single instance.

### Email OTP

SMTP is required for administrator and customer verification/recovery. Validate sender identity, TLS certificate verification, delivery, resend throttling and bounce handling. Do not add SMS recovery without a separately approved provider and privacy/security review.

## Android packaging

The repository includes a Buildozer debug-APK workflow. A green Python test run does not validate Android packaging. Require a successful Android workflow and inspect its APK artifact. Install and test on physical devices across the supported Android versions, including:
- first launch, API connectivity and TLS errors;
- registration, email verification, login, logout, password reset and deletion;
- payment test checkout and return path;
- Destini chat, history restore, moderation and export;
- reminder creation, exact-alarm permission, notification permission, snooze, reboot, timezone changes, battery restrictions and force-stop behavior;
- accessibility, screen sizes, keyboard handling, app background/resume and offline errors.

A debug APK is not a Play Store release. Configure application signing, package/version policy, privacy disclosures, store listing, content rating and release track separately.

## Security, privacy and operations

- Terminate HTTPS and enable HSTS at the edge.
- Add IP/device rate limits, bot protection and request-size limits. Application-level account throttles do not replace edge controls.
- Store provider credentials in a secret manager and rotate them after suspected exposure.
- Restrict database, logs and backup access; encrypt storage and backups.
- Set retention/deletion policies for customer accounts, billing records, audit events and provider-side AI data.
- Monitor authentication failures, OTP delivery failures, provider errors, webhook failures, disk/database health and backup completion.
- Test database restore and incident response before onboarding paying customers.
- Publish reviewed Terms, Privacy Policy, refund/cancellation disclosures, contact/support details and applicable Indian tax/business disclosures.

## Release checklist

- [ ] Production domain, HTTPS ingress, firewall and edge rate limiting configured.
- [ ] All admin/customer secrets set in a secret manager; no secrets in Git or app bundle.
- [ ] SMTP verified and admin/customer OTP tested end-to-end.
- [ ] Persistent storage, encrypted backups and restore test completed.
- [ ] Single-instance SQLite operating model accepted, or relational DB migration completed.
- [ ] Privacy notice and provider AI data disclosure reviewed and published.
- [ ] Destini provider configured and tested, or cloud AI clearly left unavailable.
- [ ] Razorpay test checkout/webhooks/refund behavior tested; live mode disabled until merchant approval.
- [ ] Android debug APK workflow passed and artifact installed on physical devices.
- [ ] Android permissions, reminders, reboot/timezone behavior and force-stop limitations tested.
- [ ] Store signing, privacy declarations, support channel, terms and refund policy prepared.
- [ ] Astrology feature claims match the actual implementation; no unsupported birth-chart/Kundli/Panchang claims.
- [ ] Operational monitoring, support ownership and incident/credential-rotation procedures assigned.

A release is not production-ready merely because the Python unit tests pass or a pull request is open.
