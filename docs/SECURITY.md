# AstroUltra security baseline and incident response

## Implemented application controls
- Administrator authentication uses passwordless email OTP with single-use challenges, expiry, resend throttling, attempt limits and temporary lockouts.
- Customer passwords use Argon2id; OTP challenges and bearer sessions are stored as digests.
- Authentication modules enforce session expiry, revocation, lockouts and OTP attempt limits.
- Provider credentials remain server-side.
- Stage 20 adds response security headers, bounded request bodies, process-local IP rate limits, strict production host allowlisting and CI security scanning.
- Android alarm receivers are explicitly non-exported; API clients require HTTPS outside localhost and reject cross-origin redirects.

## Important limits
No app can guarantee complete malware protection. These controls do not scan customer devices, provide endpoint antivirus, or clean a compromised host. The in-process rate limiter is secondary, process-local and not a substitute for an edge WAF or distributed limiter.

## Required production controls
1. Put the API behind a managed WAF/reverse proxy with DDoS protection, bot controls, rate limits and request-size limits.
2. Configure the proxy to overwrite forwarded-IP headers. Never trust client-supplied X-Forwarded-For.
3. Set ASTRO_ENV=production and ASTRO_ALLOWED_HOSTS to exact API hostnames. Production startup fails closed without the allowlist.
4. Tune ASTRO_MAX_BODY_BYTES, ASTRO_RATE_LIMIT_PER_MINUTE and ASTRO_AUTH_RATE_LIMIT_PER_MINUTE.
5. Bind Uvicorn to a private interface behind TLS ingress; use TLS 1.2+ and HSTS.
6. Keep credentials in a secret manager and rotate secrets immediately after suspected exposure.
7. Run as a non-root user with least privilege, private writable data storage and restricted network access.
8. Encrypt backups, test restores, monitor auth/webhook/provider failures, and patch dependencies promptly.
9. Before multi-instance deployment, migrate SQLite to a managed relational DB and use a shared rate-limit store such as Redis.

## CI security scanning
The security workflow runs Gitleaks, CodeQL, pip-audit and Bandit. Bandit reports medium findings for manual triage and fails the build on high-severity findings. The current medium findings include parameterized SQL assembled only from fixed filter fragments and HTTPS-only urllib calls; review each report entry before release. GitHub's Dependency Review action additionally requires the repository Dependency Graph feature to be enabled in Settings > Security.

## Malware or compromise response
1. Isolate the affected server/runner from the network; preserve logs and forensic evidence.
2. Disable affected credentials and revoke sessions; rotate SMTP, Razorpay and AI-provider secrets from a clean device.
3. Rebuild from a known-good reviewed commit on a trusted CI runner. Do not restore executable files from an untrusted backup.
4. Restore only verified data backups, patch the entry point, and validate scans before reconnecting.
5. Notify affected users/providers/regulators where required by law and contract.

## Public-launch checklist
- [ ] WAF/DDoS, TLS ingress, host allowlist, edge rate limits and body caps configured.
- [ ] Production secrets stored in a secret manager and rotated from any previous exposure.
- [ ] Security scans pass and all high/critical findings are triaged.
- [ ] Persistent data encrypted; backups and restores tested.
- [ ] Android package built from reviewed source, signed with protected release credentials and physically tested.
- [ ] Incident response and support ownership assigned.
