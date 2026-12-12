# AstroUltra security baseline

## Implemented in Stage 1
- Administrator username is configured explicitly; the former built-in default username is no longer accepted as a fallback.
- Administrator password is required and verified using Argon2id via argon2-cffi.
- A valid password is not sufficient: email OTP verification is also required before a session is created.
- OTP values are generated with secrets, stored only as HMAC-SHA256 digests, expire after five minutes, and allow at most five attempts per challenge.
- OTP resend cooldown remains 60 seconds.
- SMTP STARTTLS uses the platform's default certificate-verifying SSL context.
- Session tokens are cryptographically random; only SHA-256 token hashes are persisted.
- Sessions retain the 15-minute idle timeout, eight-hour maximum lifetime, and explicit logout revocation.
- Login failure lockout remains five failures for 15 minutes, and failed password attempts now count toward it. The counter is cleared only after successful OTP verification.
- Authentication data directory/database permissions are restricted where the operating system supports POSIX permissions.

## Required deployment controls
Before public launch:
1. Put the API behind HTTPS with a correctly configured reverse proxy.
2. Add IP/network-level rate limiting and bot protection at the edge.
3. Use a managed secret store; never commit runtime secrets.
4. Restrict database and backup access; encrypt backups at rest.
5. Configure SMTP SPF, DKIM, and DMARC for reliable OTP delivery.
6. Add monitoring and alerting for repeated login failures and unusual session activity.
7. Test restore procedures and define a security incident/credential rotation process.
8. Run dependency and static-analysis scans, then exercise authentication endpoints with automated tests.

## Known limitations to address in later stages
- Login throttling is currently keyed by the submitted login name, not by IP/device, and is not a substitute for edge rate limiting.
- OTP attempts are capped per challenge. Add aggregate OTP abuse controls and IP-based limits before public exposure.
- There is no administrator recovery workflow, passkey support, or second administrator account management.
- There is no customer identity system, RBAC administration, subscription entitlement enforcement, or payment authorization yet.
- The Kivy guest interface is not yet wired to these API endpoints.
- SQLite is suitable for an initial single-instance deployment; evaluate PostgreSQL and migrations before horizontal scaling.
- Set ASTRO_API_HOST appropriately for the deployment topology. Binding to 0.0.0.0 is safe only behind the intended network controls.