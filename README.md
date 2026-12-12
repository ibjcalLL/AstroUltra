# AstroUltra

AstroTrinity Ultra is a cross-platform Kivy guest application with an optional FastAPI backend.

## Project status
The current application includes local guest numerology calculations and an optional administrator API. Customer accounts, subscription billing, premium entitlements, and the complete commercial product experience are not yet implemented.

## Backend setup
Install backend dependencies:
```bash
python -m pip install -r requirements.txt
```
Configure the administrator username, Argon2id password hash, OTP pepper, administrator email, and SMTP credentials as described in docs/AUTHENTICATION.md. Then start the API:
```bash
ASTROTRINITY_SERVER=1 python astrotrinity.py
```
Do not expose the API publicly without HTTPS termination, network controls, and protected runtime secrets. See docs/SECURITY.md.

## Platform app
Install Kivy separately for desktop/Android development and run:
```bash
python astrotrinity.py
```

## Documentation
- Administrator authentication and API flow: docs/AUTHENTICATION.md
- Security baseline and remaining work: docs/SECURITY.md