# AstroUltra v9 — Oracle Cloud Always Free beta hosting

This is a **single-instance beta deployment guide**, not a production availability guarantee. It keeps the existing SQLite data model on one persistent VM. Do not run multiple backend instances against independent local database files.

## Why this deployment target

The current backend persists authentication, billing, Destini and wellness state in SQLite. A small persistent VM is the least disruptive first hosting target. Oracle publishes Always Free ARM compute allocations, but capacity is not guaranteed in every home region. If the VM shape is unavailable, do not silently switch to an ephemeral host or expose the API without HTTPS.

Official references:
- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- https://www.oracle.com/cloud/free/

## What is and is not automated

The repository can supply deployment configuration, but it cannot create an Oracle tenancy, accept account terms, verify payment identity, allocate a VM, configure DNS, or store secrets in the user's cloud account. Those actions require the account owner.

No cloud server is provisioned by this guide. Do not put passwords, API keys, SMTP credentials, Razorpay secrets, private SSH keys, or backup keys in GitHub files, app code, or chat.

## 1. Create the free cloud account and VM

1. Open https://www.oracle.com/cloud/free/ and create an account. Select the home region carefully; Always Free compute must be provisioned in the tenancy's home region.
2. In the OCI Console, create an **Always Free eligible** Ampere A1 ARM VM using a supported Ubuntu LTS or Oracle Linux image. Start small (1 OCPU / 6 GB RAM) and stay within the currently displayed Always Free allocation. The published maximum allocation is up to 2 OCPUs and 12 GB RAM, subject to availability.
3. Attach a persistent boot volume. Keep the VM in one availability domain and one region.
4. Add your own SSH public key at VM creation. Never enable password-based SSH login.
5. In the VCN security list or Network Security Group, allow TCP 80 and 443 from the internet. Allow TCP 22 only from your current trusted public IP. Do not open port 8000.
6. Reserve a public IP if the console offers it within your free allocation. Point a DNS A record such as `api.your-domain.example` to that IP. A domain name is required for normal publicly trusted HTTPS with the Caddy configuration below.
7. Create an instance backup/volume backup plan if available to you. Do not assume an Always Free VM alone provides a backup or recovery SLA.

Oracle may report that an Always Free shape has no host capacity in your region. If so, wait or choose another supported availability domain in the same home region; do not upgrade to paid resources without reviewing the cost first.

## 2. Harden the VM before deploying

Connect over SSH using your private key. Update the OS, install security updates, and configure a host firewall. Example for Ubuntu:

```bash
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get install -y git curl ca-certificates ufw fail2ban
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from YOUR_TRUSTED_PUBLIC_IP to any port 22 proto tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

Replace `YOUR_TRUSTED_PUBLIC_IP` before running the SSH rule. Keep the OCI network firewall and VM firewall aligned. Enable automatic security updates using the OS-supported unattended-upgrades mechanism. Keep SSH key-only, disable root SSH login, and do not expose the backend port publicly.

## 3. Install the application

Use a supported Python 3.11 runtime (as specified in the main deployment guide), Git, and build tools required by `pyswisseph`. Confirm the Python version before proceeding:

```bash
python3.11 --version
```

Create a dedicated service account and directories:

```bash
sudo useradd --system --home /opt/astroultra --shell /usr/sbin/nologin astroultra
sudo install -d -o astroultra -g astroultra -m 0750 /opt/astroultra
sudo install -d -o astroultra -g astroultra -m 0700 /var/lib/astroultra
sudo install -d -o root -g astroultra -m 0750 /etc/astroultra
```

Clone the approved v9 branch into `/opt/astroultra` using your own GitHub access method. Do not place a GitHub personal access token in a clone URL or shell history. Then install dependencies in a virtual environment:

```bash
sudo -u astroultra python3.11 -m venv /opt/astroultra/venv
sudo -u astroultra /opt/astroultra/venv/bin/pip install --upgrade pip
sudo -u astroultra /opt/astroultra/venv/bin/pip install -r /opt/astroultra/requirements.txt
```

Do not deploy a branch until its Python and security checks pass and the Android release remains separately validated.

## 4. Configure backend secrets

Create `/etc/astroultra/astroultra.env` from the repository's `.env.example` template using a secure editor on the VM. Set at minimum:

- `ASTRO_ENV=production`
- `ASTRO_API_HOST=127.0.0.1`
- `PORT=8000`
- `ASTRO_DATA_DIR=/var/lib/astroultra`
- `ASTRO_ALLOWED_HOSTS=api.your-domain.example`
- `ASTRO_ADMIN_USERNAME` and an Argon2id `ASTRO_ADMIN_PASSWORD_HASH`
- Independent high-entropy `ASTRO_OTP_PEPPER` and `ASTRO_CUSTOMER_OTP_PEPPER`
- SMTP host, username, password, sender and TLS settings

Generate distinct peppers locally on the VM with `openssl rand -hex 32`. Generate the admin password hash locally with the installed Argon2 library; never store the plaintext password in the env file. Use a unique administrator password and enable email OTP only after SMTP delivery has been tested.

Set ownership and permissions:

```bash
sudo chown root:astroultra /etc/astroultra/astroultra.env
sudo chmod 0640 /etc/astroultra/astroultra.env
```

Leave Razorpay and Destini AI variables unset until their provider, privacy, webhook and payment tests are complete. Never put backend secrets in the Android APK.

## 5. Install the service and HTTPS reverse proxy

Copy `deploy/oracle-cloud/astroultra.service` to `/etc/systemd/system/astroultra.service`, then enable it. Install Caddy using the official instructions for your OS and use `deploy/oracle-cloud/Caddyfile.example` as the starting configuration. Replace the example domain with your real DNS name.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now astroultra
sudo systemctl status astroultra
```

Caddy should proxy only to `127.0.0.1:8000` and automatically manage TLS certificates after DNS and ports 80/443 are correct. Do not publish Uvicorn directly. Set the Android build's `ASTRO_API_BASE_URL` to the resulting HTTPS origin; do not hard-code a secret into the app.

## 6. Data protection and backups — mandatory before real users

- Keep all SQLite databases under `/var/lib/astroultra`, owned by the service account, mode 0700 for the directory and restrictive file permissions.
- Run exactly one backend instance. Do not horizontally scale this SQLite deployment.
- Before any backup, use SQLite's online backup API (or stop the service for a consistent filesystem snapshot). Do not blindly copy a live SQLite database file while writes are active.
- Encrypt backups before sending them off the VM. Store the encryption recovery key separately from the VM and restrict backup access.
- Keep at least one off-site backup and perform a restore drill into a separate test directory before onboarding customers.
- Monitor disk space, database integrity, service health, failed OTPs, authentication throttling, webhook failures and backup completion.
- Define retention and deletion procedures for personal data, audit logs and AI-provider data.

The Always Free account does not itself provide a complete application backup, restore or incident-response service. If you cannot arrange encrypted off-site backups and test a restore, use synthetic test data only.

## 7. Release gates

Do not call the service production-ready until all are complete:

- [ ] Cloud account owner has reviewed the free-tier limits and billing controls.
- [ ] SSH key-only access, restricted SSH source IP, OS updates and host firewall verified.
- [ ] HTTPS works and port 8000 is unreachable from the public internet.
- [ ] Production secrets are stored outside Git and app package.
- [ ] Admin and customer email OTP tested end-to-end.
- [ ] Persistent SQLite paths, permissions, encrypted off-site backups and restore tested.
- [ ] Health check, rate limits, host allowlist and logs reviewed.
- [ ] Android app points to the correct HTTPS API and online/offline behavior is tested.
- [ ] Payment test mode, webhook signature verification, refunds and entitlement expiry tested; live sales remain disabled until separately approved.
- [ ] Physical Android startup tests pass on the Redmi A2 and Redmi 13C 5G.

A free VM is a useful beta host, not a high-availability or production SLA. Review current OCI terms, free resource eligibility and billing before creating resources.
