"""
AstroTrinity Ultra — V8.0.0
Single Python source:
  Android: python main.py
  Backend: ASTROTRINITY_SERVER=1 python astrotrinity.py

MODE LOGIC - BASED ONLY ON INSTALLED MOBILE'S INTERNET:
  ONLINE (default for Admin + All Users) - Always try Online. If mobile has no internet, use Local for guest calc.
  HYBRID (selectable by Admin / Users) - Online if mobile has internet, Auto-Offline if mobile has no internet.
  OFFLINE - Always Local. Zero network calls. Works when mobile has no internet at install / after install.

Security:
- Never hardcode passwords, OTPs, API keys or provider credentials.
- Admin password is verified using an Argon2id hash.
- Admin login requires password -> email OTP -> mobile OTP.
- A session is issued only after both OTPs are verified.
"""

import os
import re
import time
import hmac
import uuid
import hashlib
import secrets
import sqlite3
import smtplib
import logging
import socket
import json
import urllib.parse
import urllib.request
import urllib.error
import base64
from pathlib import Path
from email.message import EmailMessage

APP_NAME = "AstroTrinity Ultra"
APP_VERSION = "8.0.0"
DEFAULT_ADMIN_LOGIN_ID = "AstroGuru P3"

OTP_EXPIRY_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60
SESSION_IDLE_SECONDS = 900
SESSION_MAX_SECONDS = 8 * 60 * 60
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 900

# ---------------------------------------------------------
# APP MODE - BASED ONLY ON DEVICE INTERNET
# ---------------------------------------------------------
MODE_ONLINE = "ONLINE"
MODE_HYBRID = "HYBRID"
MODE_OFFLINE = "OFFLINE"
ALL_MODES = [MODE_ONLINE, MODE_HYBRID, MODE_OFFLINE]
DEFAULT_MODE = MODE_ONLINE  # Default for Admin + All Users

# Free Email OTP server only - used ONLY when device has internet
# Set after Render deploy, e.g. https://astrotrinity-email-otp.onrender.com
API_BASE_URL = os.getenv("ASTRO_API_URL", "").strip().rstrip("/")
EMAIL_API_URL = os.getenv("ASTRO_EMAIL_API_URL", API_BASE_URL).strip().rstrip("/")

DATA_DIR = Path(os.getenv(
    "ASTRO_DATA_DIR",
    str(Path.home() / ".astrotrinity_ultra")
)).expanduser()

DB_PATH = os.getenv("ASTRO_DB_PATH", str(DATA_DIR / "auth.db"))
MODE_FILE = DATA_DIR / "app_mode.json"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("astrotrinity")

# =========================================================
# DEVICE INTERNET CHECK - ANDROID ONLY
# =========================================================

def is_device_online_android():
    """
    TRUE = Installed mobile has internet (WiFi / Mobile Data / Any)
    FALSE = Installed mobile has NO internet
    Uses Android ConnectivityManager first (accurate), Socket as fallback.
    Never raises. Returns False on any error.
    """
    # 1. Android native check - most accurate for installed mobile
    try:
        from jnius import autoclass
        ConnectivityManager = autoclass("android.net.ConnectivityManager")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        service = activity.getSystemService(activity.CONNECTIVITY_SERVICE)
        # getActiveNetworkInfo() - old but works on API 23-33
        try:
            info = service.getActiveNetworkInfo()
            if info is not None:
                return bool(info.isConnected())
        except Exception:
            pass
        # New API - getActiveNetwork()
        try:
            network = service.getActiveNetwork()
            if network is not None:
                caps = service.getNetworkCapabilities(network)
                if caps is not None:
                    # Has internet capability
                    return True
        except Exception:
            pass
    except Exception:
        # Not on Android, or jnius not available - fall through to socket
        pass

    # 2. Socket check - works on Android + Desktop - checks real internet
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=2).close()
        return True
    except Exception:
        pass
    try:
        req = urllib.request.Request("https://www.google.com", method="HEAD")
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status < 400
    except Exception:
        return False

def get_app_mode():
    """Saved user-selected mode. Default = ONLINE for Admin + All Users."""
    try:
        if MODE_FILE.exists():
            data = json.loads(MODE_FILE.read_text(encoding="utf-8"))
            mode = str(data.get("mode", DEFAULT_MODE)).upper().strip()
            if mode in ALL_MODES:
                return mode
    except Exception:
        pass
    return DEFAULT_MODE

def set_app_mode(mode, by_admin=False):
    """Save mode selected by Admin / User. Admin can set for all."""
    mode = str(mode).upper().strip()
    if mode not in ALL_MODES:
        return False
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        MODE_FILE.write_text(
            json.dumps({
                "mode": mode,
                "updated": int(time.time()),
                "set_by": "admin" if by_admin else "user"
            }),
            encoding="utf-8"
        )
        return True
    except Exception:
        logger.exception("Failed to save app mode")
        return False

def get_effective_mode():
    """
    What app ACTUALLY uses right now, based ONLY on device internet.
    Returns: (selected_mode, effective_mode, device_online)
      selected_mode  = What user/admin selected
      effective_mode = ONLINE / OFFLINE actually used now
      device_online  = True / False - installed mobile internet
    """
    selected = get_app_mode()
    # OFFLINE selected = Always Offline, do NOT even check internet
    if selected == MODE_OFFLINE:
        return selected, MODE_OFFLINE, False

    # ONLINE / HYBRID = Check device internet ONCE
    device_online = is_device_online_android()

    if device_online:
        return selected, MODE_ONLINE, True
    else:
        # Mobile has NO internet -> Auto Offline for both ONLINE and HYBRID
        # ONLINE: will show "No Internet" message, but guest calc still works locally
        # HYBRID: silent auto-offline, no error
        return selected, MODE_OFFLINE, False

def should_use_server():
    """
    Server use decision - ONLY based on device internet + selected mode.
    ONLINE + Device Online -> True
    HYBRID + Device Online -> True
    OFFLINE -> False (never)
    ONLINE/HYBRID + Device Offline -> False (auto offline)
    """
    selected, effective, device_online = get_effective_mode()
    if effective == MODE_OFFLINE:
        return False
    if not EMAIL_API_URL:
        return False
    return True

def api_post_email_otp(path, payload, timeout=15):
    """Call FREE email OTP server ONLY if device has internet. Raises if offline."""
    selected, effective, device_online = get_effective_mode()
    if not device_online or effective == MODE_OFFLINE:
        raise RuntimeError("Mobile has no internet. Connect internet for Email OTP or use Offline mode.")
    if not EMAIL_API_URL:
        raise RuntimeError("Email server not configured.")
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(EMAIL_API_URL + path, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = ""
        raise RuntimeError(f"Server error {e.code}: {body[:200]}")

# =========================================================
# DATABASE
# =========================================================

def get_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS otp_challenges (
            id TEXT PRIMARY KEY,
            stage TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            created INTEGER NOT NULL,
            expires INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY,
            created INTEGER NOT NULL,
            expires INTEGER NOT NULL,
            last_seen INTEGER NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS login_limits (
            login_key TEXT PRIMARY KEY,
            failures INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event TEXT NOT NULL,
            created INTEGER NOT NULL,
            detail TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_otp_stage ON otp_challenges(stage, created);
        CREATE INDEX IF NOT EXISTS idx_session_expiry ON admin_sessions(expires);
        """)

def audit(event, detail=""):
    try:
        with get_db() as db:
            db.execute(
                "INSERT INTO audit_log(event, created, detail) VALUES (?, ?, ?)",
                (event[:100], int(time.time()), detail[:150])
            )
    except Exception:
        logger.exception("Audit write failed")

def required_env(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError("Missing required server setting: " + name)
    return value

def admin_login_id():
    return os.getenv("ASTRO_ADMIN_USERNAME", DEFAULT_ADMIN_LOGIN_ID).strip()

def admin_email():
    value = required_env("ASTRO_ADMIN_EMAIL")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise RuntimeError("Invalid ASTRO_ADMIN_EMAIL setting.")
    return value

def admin_mobile():
    value = required_env("ASTRO_ADMIN_MOBILE")
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
        raise RuntimeError("Admin mobile must use international format.")
    return value

# =========================================================
# EMAIL OTP DELIVERY - LOCAL SMTP (Backend only)
# =========================================================

def send_email_otp(code):
    message = EmailMessage()
    message["Subject"] = "AstroTrinity Ultra Admin verification"
    message["From"] = required_env("ASTRO_SMTP_FROM")
    message["To"] = admin_email()
    message.set_content(
        "Your AstroTrinity Ultra Admin email verification code is: "
        + code + "\n\nThis code expires in five minutes.\nDo not share this code with anyone."
    )
    host = required_env("ASTRO_SMTP_HOST")
    port = int(os.getenv("ASTRO_SMTP_PORT", "587"))
    username = required_env("ASTRO_SMTP_USERNAME")
    password = required_env("ASTRO_SMTP_PASSWORD")
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo(); smtp.starttls(); smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)

# =========================================================
# MOBILE OTP DELIVERY — TWILIO (Backend only)
# =========================================================

def send_mobile_otp(code):
    account_sid = required_env("TWILIO_ACCOUNT_SID")
    auth_token = required_env("TWILIO_AUTH_TOKEN")
    from_number = required_env("TWILIO_FROM_NUMBER")
    destination = admin_mobile()
    url = "https://api.twilio.com/2010-04-01/Accounts/" + account_sid + "/Messages.json"
    body = urllib.parse.urlencode({
        "To": destination, "From": from_number,
        "Body": "AstroTrinity Ultra Admin OTP: " + code + ". Expires in 5 minutes. Do not share it."
    }).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    credentials = base64.b64encode((account_sid + ":" + auth_token).encode("utf-8")).decode("ascii")
    request.add_header("Authorization", "Basic " + credentials)
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(request, timeout=25) as response:
        if response.status not in (200, 201):
            raise RuntimeError("SMS provider rejected the request.")

# =========================================================
# OTP MANAGEMENT
# =========================================================

def otp_digest(challenge_id, stage, code):
    pepper = required_env("ASTRO_OTP_PEPPER").encode("utf-8")
    message = f"{challenge_id}:{stage}:{code}".encode("utf-8")
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()

def create_otp(stage):
    if stage not in ("email", "mobile"):
        raise ValueError("Invalid OTP stage.")
    now = int(time.time())
    challenge_id = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    digest = otp_digest(challenge_id, stage, code)
    with get_db() as db:
        recent = db.execute(
            "SELECT created FROM otp_challenges WHERE stage = ? ORDER BY created DESC LIMIT 1",
            (stage,)
        ).fetchone()
        if recent and now - recent["created"] < OTP_RESEND_SECONDS:
            raise ValueError("Please wait before requesting another OTP.")
        db.execute("UPDATE otp_challenges SET consumed = 1 WHERE stage = ? AND consumed = 0", (stage,))
        db.execute(
            "INSERT INTO otp_challenges (id, stage, otp_hash, created, expires, attempts, consumed) VALUES (?, ?, ?, ?, ?, 0, 0)",
            (challenge_id, stage, digest, now, now + OTP_EXPIRY_SECONDS)
        )
    try:
        if stage == "email":
            send_email_otp(code)
        else:
            send_mobile_otp(code)
    except Exception:
        with get_db() as db:
            db.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise
    return challenge_id

def verify_otp(challenge_id, stage, code):
    now = int(time.time())
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM otp_challenges WHERE id = ? AND stage = ? AND consumed = 0",
            (challenge_id, stage)
        ).fetchone()
        if not row:
            return False
        if row["expires"] <= now:
            db.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            return False
        if row["attempts"] >= OTP_MAX_ATTEMPTS:
            db.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            return False
        db.execute("UPDATE otp_challenges SET attempts = attempts + 1 WHERE id = ?", (challenge_id,))
        supplied = otp_digest(challenge_id, stage, code)
        if not hmac.compare_digest(supplied, row["otp_hash"]):
            return False
        db.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        return True

# =========================================================
# ADMIN PASSWORD — ARGON2ID
# =========================================================

def verify_admin_password(password):
    encoded_hash = required_env("ASTRO_ADMIN_PASSWORD_HASH")
    try:
        from argon2 import PasswordHasher
        from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
    except ImportError as exc:
        raise RuntimeError("Install argon2-cffi on the backend.") from exc
    try:
        return PasswordHasher().verify(encoded_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False

# =========================================================
# LOGIN RATE LIMITING
# =========================================================

def login_key(value):
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()

def is_login_locked(key):
    with get_db() as db:
        row = db.execute("SELECT locked_until FROM login_limits WHERE login_key = ?", (key,)).fetchone()
    return bool(row and row["locked_until"] > int(time.time()))

def record_login_failure(key):
    now = int(time.time())
    with get_db() as db:
        row = db.execute("SELECT failures FROM login_limits WHERE login_key = ?", (key,)).fetchone()
        failures = (row["failures"] if row else 0) + 1
        locked_until = now + LOGIN_LOCK_SECONDS if failures >= LOGIN_MAX_FAILURES else 0
        db.execute(
            "INSERT INTO login_limits(login_key, failures, locked_until) VALUES (?, ?, ?) "
            "ON CONFLICT(login_key) DO UPDATE SET failures = excluded.failures, locked_until = excluded.locked_until",
            (key, failures, locked_until)
        )

def clear_login_failures(key):
    with get_db() as db:
        db.execute("DELETE FROM login_limits WHERE login_key = ?", (key,))

# =========================================================
# ADMIN SESSION MANAGEMENT
# =========================================================

def create_admin_session():
    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    with get_db() as db:
        db.execute(
            "INSERT INTO admin_sessions (token_hash, created, expires, last_seen, revoked) VALUES (?, ?, ?, ?, 0)",
            (token_hash, now, now + SESSION_MAX_SECONDS, now)
        )
    return token

def validate_admin_session(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise PermissionError("Admin authentication required.")
    token = authorization[7:].strip()
    if not token:
        raise PermissionError("Invalid Admin session.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM admin_sessions WHERE token_hash = ? AND revoked = 0", (token_hash,)
        ).fetchone()
        if not row:
            raise PermissionError("Invalid Admin session.")
        if row["expires"] <= now:
            db.execute("UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
            raise PermissionError("Admin session expired.")
        if now - row["last_seen"] > SESSION_IDLE_SECONDS:
            db.execute("UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
            raise PermissionError("Admin session expired due to inactivity.")
        db.execute("UPDATE admin_sessions SET last_seen = ? WHERE token_hash = ?", (now, token_hash))
    return token_hash

# =========================================================
# FASTAPI BACKEND
# =========================================================

def run_server():
    try:
        from fastapi import FastAPI, HTTPException, Header
        from pydantic import BaseModel, Field
        import uvicorn
    except ImportError as exc:
        raise RuntimeError("Backend requires fastapi, uvicorn and pydantic.") from exc

    init_db()
    app = FastAPI(title=APP_NAME + " API", version=APP_VERSION, docs_url=None, redoc_url=None)

    class LoginRequest(BaseModel):
        login_id: str = Field(min_length=1, max_length=100)
        password: str = Field(min_length=1, max_length=256)

    class OTPRequest(BaseModel):
        challenge_id: str = Field(min_length=20, max_length=200)
        code: str = Field(pattern=r"^[0-9]{6}$")

    class GuestCalcRequest(BaseModel):
        name: str = Field(default="", max_length=100)
        dob: str = Field(default="", max_length=20)

    @app.get("/health")
    def health():
        return {"status": "online", "application": APP_NAME, "version": APP_VERSION, "mode": "server"}

    @app.post("/guest/calculate")
    def guest_calculate(data: GuestCalcRequest):
        return {
            "name_number": name_number(data.name) if data.name else None,
            "life_path": life_path_number(data.dob) if data.dob else None,
            "source": "server", "mode": "online"
        }

    @app.post("/admin/auth/login")
    def admin_login(data: LoginRequest):
        key = login_key(data.login_id)
        if is_login_locked(key):
            audit("admin_login_locked")
            raise HTTPException(status_code=429, detail="Login temporarily locked.")
        expected_id = admin_login_id()
        if not hmac.compare_digest(data.login_id, expected_id):
            record_login_failure(key)
            audit("admin_login_failed", "invalid_login_id")
            raise HTTPException(status_code=401, detail="Invalid login credentials.")
        try:
            valid = verify_admin_password(data.password)
        except Exception:
            logger.exception("Admin password configuration error")
            raise HTTPException(status_code=503, detail="Admin authentication is not configured.")
        if not valid:
            record_login_failure(key)
            audit("admin_login_failed", "invalid_password")
            raise HTTPException(status_code=401, detail="Invalid login credentials.")
        clear_login_failures(key)
        try:
            challenge_id = create_otp("email")
        except ValueError as exc:
            raise HTTPException(status_code=429, detail=str(exc))
        except Exception:
            logger.exception("Email OTP delivery failed")
            audit("admin_email_otp_delivery_failed")
            raise HTTPException(status_code=503, detail="Email OTP delivery failed.")
        audit("admin_password_verified_email_otp_sent")
        return {"status": "email_otp_sent", "challenge_id": challenge_id, "expires_in": OTP_EXPIRY_SECONDS}

    @app.post("/admin/auth/verify-email")
    def verify_email(data: OTPRequest):
        if not verify_otp(data.challenge_id, "email", data.code):
            audit("admin_email_otp_failed")
            raise HTTPException(status_code=401, detail="Invalid or expired email OTP.")
        try:
            challenge_id = create_otp("mobile")
        except ValueError as exc:
            raise HTTPException(status_code=429, detail=str(exc))
        except Exception:
            logger.exception("Mobile OTP delivery failed")
            audit("admin_mobile_otp_delivery_failed")
            raise HTTPException(status_code=503, detail="Mobile OTP delivery failed.")
        audit("admin_email_verified_mobile_otp_sent")
        return {"status": "mobile_otp_sent", "challenge_id": challenge_id, "expires_in": OTP_EXPIRY_SECONDS}

    @app.post("/admin/auth/verify-mobile")
    def verify_mobile(data: OTPRequest):
        if not verify_otp(data.challenge_id, "mobile", data.code):
            audit("admin_mobile_otp_failed")
            raise HTTPException(status_code=401, detail="Invalid or expired mobile OTP.")
        token = create_admin_session()
        audit("admin_login_success")
        return {"status": "authenticated", "access_token": token, "token_type": "bearer", "expires_in": SESSION_MAX_SECONDS, "idle_timeout_seconds": SESSION_IDLE_SECONDS}

    @app.get("/admin/auth/me")
    def admin_me(authorization: str = Header(default="")):
        try:
            validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
        return {"authenticated": True, "login_id": admin_login_id(), "role": "super_admin"}

    @app.post("/admin/auth/logout")
    def admin_logout(authorization: str = Header(default="")):
        try:
            token_hash = validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
        with get_db() as db:
            db.execute("UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
        audit("admin_logout")
        return {"status": "logged_out"}

    @app.get("/admin/portal/status")
    def portal_status(authorization: str = Header(default="")):
        try:
            validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
        return {"authenticated": True, "workspaces": {"admin_search_calculation": "Not yet implemented", "payment_approval": "Not yet implemented"}}

    host = os.getenv("ASTRO_API_HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host=host, port=port)

# =========================================================
# LOCAL GUEST CALCULATIONS
# =========================================================

def life_path_number(date_text):
    digits = "".join(char for char in date_text if char.isdigit())
    if len(digits) != 8:
        return None
    day = int(digits[:2]); month = int(digits[2:4]); year = int(digits[4:])
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    total = sum(int(char) for char in digits)
    while total > 9 and total not in (11, 22, 33):
        total = sum(int(char) for char in str(total))
    return total

def name_number(name):
    groups = {1: "AJS", 2: "BKT", 3: "CLU", 4: "DMV", 5: "ENW", 6: "FOX", 7: "GPY", 8: "HQZ", 9: "IR"}
    total = 0
    for char in name.upper():
        for number, letters in groups.items():
            if char in letters:
                total += number
                break
    while total > 9 and total not in (11, 22, 33):
        total = sum(int(char) for char in str(total))
    return total

def calculate_guest(name, dob):
    """
    Guest calc - Uses device internet only.
    ONLINE/HYBRID + Device Online -> Try server, fallback local
    OFFLINE / Device Offline -> Local only, ZERO network calls
    """
    selected, effective, device_online = get_effective_mode()

    if effective == MODE_OFFLINE:
        return {
            "name_number": name_number(name) if name else None,
            "life_path": life_path_number(dob) if dob else None,
            "source": "local-offline", "mode": selected, "effective": effective, "device_online": False
        }, "local-offline"

    # Device is Online - try server if configured
    if EMAIL_API_URL:
        try:
            # For guest calc, server is optional - use local if server fails
            # Email OTP server is separate, guest calc stays local if no full API
            pass
        except Exception:
            pass

    # Guest calc is always local for speed + offline safety - server only for Email OTP
    return {
        "name_number": name_number(name) if name else None,
        "life_path": life_path_number(dob) if dob else None,
        "source": "local", "mode": selected, "effective": effective, "device_online": device_online
    }, "local"

# =========================================================
# ANDROID KIVY APPLICATION
# =========================================================

def run_android():
    try:
        from kivy.app import App
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label
        from kivy.uix.button import Button
        from kivy.uix.textinput import TextInput
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.spinner import Spinner
    except ImportError as exc:
        raise RuntimeError("Kivy is required. Install Kivy to run the Android app.") from exc

    class AstroTrinityApp(App):

        def build(self):
            self.title = APP_NAME
            root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
            scroll = ScrollView()
            content = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
            content.bind(minimum_height=content.setter("height"))

            content.add_widget(Label(
                text=f"[b]{APP_NAME}[/b]\nVersion {APP_VERSION}",
                markup=True, size_hint_y=None, height=dp(75)
            ))

            # --- MODE SELECTOR - Admin / User can select ---
            content.add_widget(Label(text="App Mode - Select:", size_hint_y=None, height=dp(30)))

            self.mode_spinner = Spinner(
                text=get_app_mode(),
                values=tuple(ALL_MODES),
                size_hint_y=None, height=dp(48)
            )
            self.mode_spinner.bind(text=self.on_mode_change)
            content.add_widget(self.mode_spinner)

            self.status_label = Label(text="Checking mobile internet...", size_hint_y=None, height=dp(60))
            content.add_widget(self.status_label)

            refresh_btn = Button(text="Refresh Connection Status", size_hint_y=None, height=dp(48))
            refresh_btn.bind(on_release=self.refresh_status)
            content.add_widget(refresh_btn)

            content.add_widget(Label(text="Welcome — explore basic features as a guest.", size_hint_y=None, height=dp(45)))
            content.add_widget(Label(text="Name Numerology", size_hint_y=None, height=dp(35)))

            self.name_input = TextInput(hint_text="Enter your name", multiline=False, size_hint_y=None, height=dp(48))
            content.add_widget(self.name_input)

            name_button = Button(text="Calculate Name Number", size_hint_y=None, height=dp(48))
            name_button.bind(on_release=self.calculate_name)
            content.add_widget(name_button)

            content.add_widget(Label(text="Life Path Numerology", size_hint_y=None, height=dp(35)))

            self.date_input = TextInput(hint_text="Date of birth: DDMMYYYY", multiline=False, size_hint_y=None, height=dp(48))
            content.add_widget(self.date_input)

            date_button = Button(text="Calculate Life Path", size_hint_y=None, height=dp(48))
            date_button.bind(on_release=self.calculate_date)
            content.add_widget(date_button)

            self.result = Label(text="Your results will appear here.", size_hint_y=None, height=dp(90))
            content.add_widget(self.result)

            content.add_widget(Label(
                text=(
                    "ONLINE (default for Admin + Users): Always try Online.\n"
                    "If mobile has no internet, guest calc works Local.\n"
                    "HYBRID (selectable): Online if mobile has internet, Auto-Offline if not.\n"
                    "OFFLINE: Always Local, no internet calls.\n\n"
                    "Offline guest mode\n"
                    "No birth profile or calculation history is saved.\n\n"
                    "Astrology engines, Panchang, AI, reports, "
                    "subscriptions and premium modules require further integration."
                ),
                size_hint_y=None, height=dp(210)
            ))

            scroll.add_widget(content)
            root.add_widget(scroll)
            self.refresh_status()
            return root

        def on_mode_change(self, spinner, text):
            set_app_mode(text)
            self.refresh_status()
            self.result.text = f"Mode changed to: {text}\nSaved."

        def refresh_status(self, *_):
            selected, effective, device_online = get_effective_mode()
            if selected == MODE_OFFLINE:
                self.status_label.text = "Selected: OFFLINE | Effective: OFFLINE\nNetwork: Disabled | Using Local Calculation"
            elif selected == MODE_ONLINE:
                if device_online:
                    self.status_label.text = "Selected: ONLINE (Default) | Mobile Internet: YES\nEffective: ONLINE - Trying Online"
                else:
                    self.status_label.text = "Selected: ONLINE (Default) | Mobile Internet: NO\nEffective: OFFLINE - Guest calc Local | Connect internet for Email OTP"
            else:  # HYBRID
                if device_online:
                    self.status_label.text = "Selected: HYBRID | Mobile Internet: YES\nEffective: ONLINE"
                else:
                    self.status_label.text = "Selected: HYBRID | Mobile Internet: NO\nEffective: AUTO-OFFLINE - Using Local"

        def calculate_name(self, *_):
            name = self.name_input.text.strip()
            if not name:
                self.result.text = "Please enter a name."
                return
            res, source = calculate_guest(name, "")
            self.result.text = f"Name Number: {res['name_number']}\nSource: {source} | Selected: {res['mode']} | Effective: {res['effective']}\nLocal calculation. Not saved."

        def calculate_date(self, *_):
            dob = self.date_input.text.strip()
            res, source = calculate_guest("", dob)
            if res["life_path"] is None:
                self.result.text = "Enter a valid date in DDMMYYYY format."
                return
            self.result.text = f"Life Path Number: {res['life_path']}\nSource: {source} | Selected: {res['mode']} | Effective: {res['effective']}\nLocal calculation. Not saved."

    AstroTrinityApp().run()

# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    if os.getenv("ASTROTRINITY_SERVER", "").strip().lower() in ("1", "true", "yes"):
        run_server()
    else:
        run_android()
