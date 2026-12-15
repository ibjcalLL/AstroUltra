
"""
AstroTrinity Ultra — V9.0.0
Single Python source:
  Desktop (macOS/Linux/Windows): python3 astrotrinity.py
  Android package: use this file as Buildozer's main.py entry point
  Backend: ASTROTRINITY_SERVER=1 python3 astrotrinity.py

Typical desktop setup:
  python3 -m pip install kivy
  python3 astrotrinity.py

Backend setup:
  python3 -m pip install fastapi uvicorn pydantic
  ASTROTRINITY_SERVER=1 python3 astrotrinity.py

Security:
- Never hardcode passwords, OTPs, API keys or provider credentials.
- Admin identity is fixed in server configuration and never displayed or sent by the app.
- Admin login requires the configured Argon2id password followed by email OTP.
- A session is issued only after successful email OTP verification.

Compatibility:
- The Kivy interface can run on Android and desktop hosts when Kivy is installed.
- The API backend is an optional separate server mode.
"""

import os
import re
import time
import hmac
import hashlib
import secrets
import sqlite3
import smtplib
import logging
import ssl
from pathlib import Path
from email.message import EmailMessage
from datetime import datetime
from destini_designer import DestiniDesigner, LANGUAGES, LANGUAGE_NAMES

APP_NAME = "AstroTrinity Ultra"
APP_VERSION = "9.0.2"
OTP_EXPIRY_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60
SESSION_IDLE_SECONDS = 900
SESSION_MAX_SECONDS = 8 * 60 * 60
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 900

DATA_DIR = Path(os.getenv(
    "ASTRO_DATA_DIR",
    str(Path.home() / ".astrotrinity_ultra")
)).expanduser()

DB_PATH = os.getenv("ASTRO_DB_PATH", str(DATA_DIR / "auth.db"))

def configure_app_data_directory(path):
    """Use Android's app-private writable directory for local databases."""
    global DATA_DIR, DB_PATH
    directory = Path(path).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    DATA_DIR = directory
    DB_PATH = str(directory / "auth.db")
    return directory


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("astrotrinity")


# =========================================================
# DATABASE
# =========================================================

def get_db():
    database_path = Path(DB_PATH).expanduser()
    database_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(database_path.parent, 0o700)
    except OSError:
        logger.warning("Could not restrict authentication data directory permissions.")
    db = sqlite3.connect(str(database_path), timeout=20)
    try:
        if database_path.exists():
            os.chmod(database_path, 0o600)
    except OSError:
        logger.warning("Could not restrict authentication database permissions.")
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

        CREATE INDEX IF NOT EXISTS idx_otp_stage
        ON otp_challenges(stage, created);

        CREATE INDEX IF NOT EXISTS idx_session_expiry
        ON admin_sessions(expires);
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
    return required_env("ASTRO_ADMIN_USERNAME")


def verify_admin_password(password):
    """Verify the configured Argon2id password hash; fail closed on misconfiguration."""
    encoded_hash = required_env("ASTRO_ADMIN_PASSWORD_HASH")
    if not password or len(password) < 12:
        return False
    try:
        from argon2 import PasswordHasher
        from argon2.exceptions import (
            InvalidHashError, VerificationError, VerifyMismatchError
        )
        return PasswordHasher().verify(encoded_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False
    except ImportError as exc:
        raise RuntimeError("Admin password verification requires argon2-cffi.") from exc


def admin_email():
    value = required_env("ASTRO_ADMIN_EMAIL")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise RuntimeError("Invalid ASTRO_ADMIN_EMAIL setting.")
    return value


def admin_recovery_email():
    value = required_env("ASTRO_ADMIN_RECOVERY_EMAIL")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise RuntimeError("Invalid ASTRO_ADMIN_RECOVERY_EMAIL setting.")
    if value.casefold() == admin_email().casefold():
        raise RuntimeError("Admin recovery email must be different from the primary email.")
    return value


# =========================================================
# EMAIL OTP DELIVERY
# =========================================================

def send_email_otp(code, recovery=False):
    recipient = admin_recovery_email() if recovery else admin_email()
    message = EmailMessage()
    message["Subject"] = (
        "AstroTrinity Ultra Admin recovery verification"
        if recovery else "AstroTrinity Ultra Admin verification"
    )
    message["From"] = required_env("ASTRO_SMTP_FROM")
    message["To"] = recipient

    message.set_content(
        "Your AstroTrinity Ultra Admin "
        + ("recovery " if recovery else "")
        + "verification code is: "
        + code
        + "\n\nThis code expires in five minutes."
        + "\nDo not share this code with anyone."
    )

    host = required_env("ASTRO_SMTP_HOST")
    port = int(os.getenv("ASTRO_SMTP_PORT", "587"))
    username = required_env("ASTRO_SMTP_USERNAME")
    password = required_env("ASTRO_SMTP_PASSWORD")

    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)


# =========================================================
# OTP MANAGEMENT
# =========================================================

def otp_digest(challenge_id, stage, code):
    pepper = required_env("ASTRO_OTP_PEPPER").encode("utf-8")
    message = f"{challenge_id}:{stage}:{code}".encode("utf-8")

    return hmac.new(
        pepper,
        message,
        hashlib.sha256
    ).hexdigest()


def create_otp(stage="email"):
    # Separate stages prevent primary and recovery codes from being interchanged.
    if stage not in ("email", "recovery"):
        raise ValueError("Unsupported Admin OTP stage.")

    now = int(time.time())
    challenge_id = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    digest = otp_digest(challenge_id, stage, code)

    # Single-admin system: throttle each OTP channel.
    with get_db() as db:
        recent = db.execute(
            """
            SELECT created FROM otp_challenges
            WHERE stage = ?
            ORDER BY created DESC LIMIT 1
            """,
            (stage,)
        ).fetchone()

        if recent and now - recent["created"] < OTP_RESEND_SECONDS:
            raise ValueError("Please wait before requesting another OTP.")

        db.execute(
            """
            UPDATE otp_challenges
            SET consumed = 1
            WHERE stage = ? AND consumed = 0
            """,
            (stage,)
        )

        db.execute(
            """
            INSERT INTO otp_challenges
            (id, stage, otp_hash, created, expires, attempts, consumed)
            VALUES (?, ?, ?, ?, ?, 0, 0)
            """,
            (
                challenge_id,
                stage,
                digest,
                now,
                now + OTP_EXPIRY_SECONDS
            )
        )

    try:
        send_email_otp(code, recovery=(stage == "recovery"))
    except Exception:
        with get_db() as db:
            db.execute(
                "UPDATE otp_challenges SET consumed = 1 WHERE id = ?",
                (challenge_id,)
            )
        raise

    return challenge_id


def verify_otp(challenge_id, stage, code):
    now = int(time.time())

    with get_db() as db:
        row = db.execute(
            """
            SELECT * FROM otp_challenges
            WHERE id = ? AND stage = ? AND consumed = 0
            """,
            (challenge_id, stage)
        ).fetchone()

        if not row:
            return False

        if row["expires"] <= now:
            db.execute(
                "UPDATE otp_challenges SET consumed = 1 WHERE id = ?",
                (challenge_id,)
            )
            return False

        if row["attempts"] >= OTP_MAX_ATTEMPTS:
            db.execute(
                "UPDATE otp_challenges SET consumed = 1 WHERE id = ?",
                (challenge_id,)
            )
            return False

        db.execute(
            "UPDATE otp_challenges SET attempts = attempts + 1 WHERE id = ?",
            (challenge_id,)
        )

        supplied = otp_digest(challenge_id, stage, code)

        if not hmac.compare_digest(supplied, row["otp_hash"]):
            return False

        db.execute(
            "UPDATE otp_challenges SET consumed = 1 WHERE id = ?",
            (challenge_id,)
        )

        return True


# =========================================================
# LOGIN RATE LIMITING
# =========================================================

def login_key(value):
    return hashlib.sha256(
        value.strip().lower().encode("utf-8")
    ).hexdigest()


def is_login_locked(key):
    with get_db() as db:
        row = db.execute(
            "SELECT locked_until FROM login_limits WHERE login_key = ?",
            (key,)
        ).fetchone()

    return bool(row and row["locked_until"] > int(time.time()))


def record_login_failure(key):
    now = int(time.time())

    with get_db() as db:
        row = db.execute(
            "SELECT failures FROM login_limits WHERE login_key = ?",
            (key,)
        ).fetchone()

        failures = (row["failures"] if row else 0) + 1
        locked_until = (
            now + LOGIN_LOCK_SECONDS
            if failures >= LOGIN_MAX_FAILURES
            else 0
        )

        db.execute(
            """
            INSERT INTO login_limits(login_key, failures, locked_until)
            VALUES (?, ?, ?)
            ON CONFLICT(login_key) DO UPDATE SET
                failures = excluded.failures,
                locked_until = excluded.locked_until
            """,
            (key, failures, locked_until)
        )


def clear_login_failures(key):
    with get_db() as db:
        db.execute(
            "DELETE FROM login_limits WHERE login_key = ?",
            (key,)
        )


# =========================================================
# ADMIN SESSION MANAGEMENT
# =========================================================

def create_admin_session():
    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())

    with get_db() as db:
        db.execute(
            """
            INSERT INTO admin_sessions
            (token_hash, created, expires, last_seen, revoked)
            VALUES (?, ?, ?, ?, 0)
            """,
            (
                token_hash,
                now,
                now + SESSION_MAX_SECONDS,
                now
            )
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
            """
            SELECT * FROM admin_sessions
            WHERE token_hash = ? AND revoked = 0
            """,
            (token_hash,)
        ).fetchone()

        if not row:
            raise PermissionError("Invalid Admin session.")

        if row["expires"] <= now:
            db.execute(
                "UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?",
                (token_hash,)
            )
            raise PermissionError("Admin session expired.")

        if now - row["last_seen"] > SESSION_IDLE_SECONDS:
            db.execute(
                "UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?",
                (token_hash,)
            )
            raise PermissionError("Admin session expired due to inactivity.")

        db.execute(
            "UPDATE admin_sessions SET last_seen = ? WHERE token_hash = ?",
            (now, token_hash)
        )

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
        raise RuntimeError(
            "Backend requires fastapi, uvicorn and pydantic."
        ) from exc

    init_db()

    app = FastAPI(
        title=APP_NAME + " API",
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None
    )

    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from security_middleware import SecurityMiddleware
    allowed_hosts = [item.strip() for item in os.getenv("ASTRO_ALLOWED_HOSTS", "").split(",") if item.strip()]
    production = os.getenv("ASTRO_ENV", "").strip().lower() == "production"
    if production and not allowed_hosts:
        raise RuntimeError("ASTRO_ALLOWED_HOSTS must list exact API hostnames in production.")
    if allowed_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.add_middleware(SecurityMiddleware)

    # Customer identity and administration remain separate from admin login.
    from customer_auth import create_customer_router, _validate_customer_session
    from customer_admin import (
        create_customer_profile_router,
        create_customer_admin_router,
        create_customer_audit_router,
    )
    app.include_router(create_customer_router())
    app.include_router(create_customer_profile_router(_validate_customer_session))

    from billing import create_billing_router, require_customer_entitlement
    from billing_admin import create_billing_admin_router
    app.include_router(create_billing_router(_validate_customer_session))
    app.include_router(create_billing_admin_router(validate_admin_session))

    from destini_cloud import (
        create_destini_customer_router,
        create_destini_admin_router,
    )
    app.include_router(create_destini_customer_router(_validate_customer_session, require_customer_entitlement))
    app.include_router(create_destini_admin_router(validate_admin_session))
    from wellness import create_wellness_router, create_wellness_admin_router
    app.include_router(create_wellness_router(_validate_customer_session))
    app.include_router(create_wellness_admin_router(validate_admin_session))
    from comparative_api import create_comparative_router
    app.include_router(create_comparative_router(_validate_customer_session, require_customer_entitlement))

    def _validate_admin_for_customer_tools(authorization):
        try:
            return validate_admin_session(authorization)
        except PermissionError:
            raise

    app.include_router(create_customer_admin_router(_validate_admin_for_customer_tools))
    app.include_router(create_customer_audit_router(_validate_admin_for_customer_tools))

    class LoginRequest(BaseModel):
        # Password is optional; primary email OTP is always compulsory.
        password: str = Field(default="", max_length=256)

    class OTPRequest(BaseModel):
        challenge_id: str = Field(min_length=20, max_length=200)
        code: str = Field(min_length=6, max_length=6)

    @app.get("/health")
    def health():
        return {
            "status": "online",
            "application": APP_NAME,
            "version": APP_VERSION
        }

    @app.post("/admin/auth/login")
    def admin_login(data: LoginRequest):
        expected_id = admin_login_id()
        key = login_key(expected_id)

        if is_login_locked(key):
            audit("admin_login_locked")
            raise HTTPException(
                status_code=429,
                detail="Login temporarily locked."
            )

        # Email OTP is the required factor. A password is checked only when
        # the administrator chooses to provide the optional extra password.
        if data.password and data.password.strip():
            try:
                password_ok = verify_admin_password(data.password)
            except RuntimeError:
                logger.exception("Optional admin password verifier is not configured")
                raise HTTPException(
                    status_code=503,
                    detail="Optional password verification is not configured."
                )
            if not password_ok:
                record_login_failure(key)
                audit("admin_login_failed", "invalid_optional_password")
                raise HTTPException(
                    status_code=401,
                    detail="Invalid optional password."
                )

        try:
            challenge_id = create_otp("email")
        except ValueError as exc:
            raise HTTPException(status_code=429, detail=str(exc))
        except Exception:
            logger.exception("Email OTP delivery failed")
            audit("admin_email_otp_delivery_failed")
            raise HTTPException(
                status_code=503,
                detail="Email OTP delivery failed."
            )

        audit("admin_email_otp_sent")

        return {
            "status": "email_otp_sent",
            "message": "Verification code sent. Verify the email OTP to complete login.",
            "challenge_id": challenge_id,
            "expires_in": OTP_EXPIRY_SECONDS
        }

    @app.post("/admin/auth/verify-email")
    def verify_email(data: OTPRequest):
        if not re.fullmatch(r"[0-9]{6}", data.code):
            raise HTTPException(
                status_code=422,
                detail="OTP must contain exactly six digits."
            )

        if not verify_otp(data.challenge_id, "email", data.code):
            audit("admin_email_otp_failed")
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired email OTP."
            )

        clear_login_failures(login_key(admin_login_id()))
        token = create_admin_session()
        audit("admin_login_success")

        return {
            "status": "authenticated",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": SESSION_MAX_SECONDS,
            "idle_timeout_seconds": SESSION_IDLE_SECONDS
        }

    @app.post("/admin/auth/recovery/request")
    def request_admin_recovery():
        expected_id = admin_login_id()
        key = login_key(expected_id)
        if is_login_locked(key):
            audit("admin_recovery_locked")
            raise HTTPException(status_code=429, detail="Admin recovery temporarily locked.")
        try:
            challenge_id = create_otp("recovery")
        except ValueError as exc:
            raise HTTPException(status_code=429, detail=str(exc))
        except Exception:
            logger.exception("Admin recovery OTP delivery failed")
            audit("admin_recovery_otp_delivery_failed")
            raise HTTPException(
                status_code=503,
                detail="Recovery email delivery is unavailable. Check the server email configuration."
            )
        audit("admin_recovery_otp_sent")
        return {
            "status": "recovery_otp_sent",
            "message": "A recovery verification code was sent to the configured recovery mailbox.",
            "challenge_id": challenge_id,
            "expires_in": OTP_EXPIRY_SECONDS
        }

    @app.post("/admin/auth/recovery/verify")
    def verify_admin_recovery(data: OTPRequest):
        if not re.fullmatch(r"[0-9]{6}", data.code):
            raise HTTPException(status_code=422, detail="OTP must contain exactly six digits.")
        if not verify_otp(data.challenge_id, "recovery", data.code):
            audit("admin_recovery_otp_failed")
            raise HTTPException(status_code=401, detail="Invalid or expired recovery OTP.")
        clear_login_failures(login_key(admin_login_id()))
        token = create_admin_session()
        audit("admin_recovery_login_success")
        return {
            "status": "authenticated",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": SESSION_MAX_SECONDS,
            "idle_timeout_seconds": SESSION_IDLE_SECONDS
        }

    @app.get("/admin/auth/me")
    def admin_me(authorization: str = Header(default="")):
        try:
            validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))

        return {
            "authenticated": True,
            "role": "super_admin"
        }

    @app.post("/admin/auth/logout")
    def admin_logout(authorization: str = Header(default="")):
        try:
            token_hash = validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))

        with get_db() as db:
            db.execute(
                "UPDATE admin_sessions SET revoked = 1 WHERE token_hash = ?",
                (token_hash,)
            )

        audit("admin_logout")
        return {"status": "logged_out"}

    @app.get("/admin/portal/status")
    def portal_status(authorization: str = Header(default="")):
        try:
            validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))

        return {
            "authenticated": True,
            "workspaces": {
                "customer_accounts": "available",
                "customer_management": "available",
                "razorpay_controls": "available",
                "destini_designer": "available",
                "destini_faq_moderation": "available",
                "wellness_consultations": "available",
                "yoga_meditation_reminders": "available",
                "yantra_mantra_remedies": "available",
                "comparative_astrology_kp_numerology_palmistry": "available"
            }
        }

    host = os.getenv("ASTRO_API_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))

    uvicorn.run(app, host=host, port=port)


# =========================================================
# LOCAL GUEST CALCULATIONS
# =========================================================

def life_path_number(date_text):
    """Calculate a numerology life-path number from DDMMYYYY or DD-MM-YYYY."""
    digits = "".join(char for char in str(date_text) if char.isdigit())
    if len(digits) != 8:
        return None

    try:
        birth_date = datetime.strptime(digits, "%d%m%Y").date()
    except ValueError:
        return None

    total = sum(int(char) for char in birth_date.strftime("%d%m%Y"))
    while total > 9 and total not in (11, 22, 33):
        total = sum(int(char) for char in str(total))
    return total


def name_number(name):
    groups = {
        1: "AJS",
        2: "BKT",
        3: "CLU",
        4: "DMV",
        5: "ENW",
        6: "FOX",
        7: "GPY",
        8: "HQZ",
        9: "IR"
    }

    total = 0
    for char in str(name).upper():
        for number, letters in groups.items():
            if char in letters:
                total += number
                break

    while total > 9 and total not in (11, 22, 33):
        total = sum(int(char) for char in str(total))

    return total


# =========================================================
# ANDROID KIVY APPLICATION
# =========================================================

def run_android():
    """Launch the customer-aware Kivy interface on Android or desktop."""
    try:
        from kivy.app import App
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label
        from kivy.uix.button import Button
        from kivy.uix.textinput import TextInput
        from kivy.uix.scrollview import ScrollView
        from kivy.utils import platform as kivy_platform
        from kivy.core.window import Window
        from kivy.clock import Clock
    except ImportError as exc:
        raise RuntimeError(
            "Kivy is required. Install Kivy to run the Android app."
        ) from exc

    class AstroTrinityApp(App):
        NAVY = (0.045, 0.055, 0.15, 1)
        PURPLE = (0.39, 0.27, 0.82, 1)
        GOLD = (0.98, 0.77, 0.34, 1)
        LIGHT = (0.955, 0.955, 0.985, 1)
        INK = (0.10, 0.12, 0.22, 1)

        def build(self):
            self.title = APP_NAME
            self.api = None
            self.admin_api = None
            self.network_online = False
            self.network_checked = False
            self.current_page = "home"
            self.admin_challenge_id = ""
            self.challenge_id = ""
            self.customer_email = ""
            if kivy_platform == "android":
                # Path.home() is not a reliable writable app-data location on Android.
                # Kivy provides the per-install sandbox directory via user_data_dir.
                configure_app_data_directory(self.user_data_dir)
            self.destini = DestiniDesigner(DATA_DIR / "destini_designer.db")
            self.destini_language = "en"
            self.destini_conversation_id = ""
            self.destini_delete_candidate = None
            if kivy_platform not in ("android", "ios"):
                Window.size = (430, 850)
            Window.clearcolor = self.LIGHT

            self.root_box = BoxLayout(
                orientation="vertical", padding=dp(12), spacing=dp(8)
            )
            header = BoxLayout(
                orientation="vertical", size_hint_y=None, height=dp(128),
                padding=(dp(12), dp(8)), spacing=dp(3)
            )
            header.canvas.before.clear()
            from kivy.graphics import Color, Rectangle
            with header.canvas.before:
                Color(*self.NAVY)
                self.header_rect = Rectangle(pos=header.pos, size=header.size)
            header.bind(pos=self._sync_header, size=self._sync_header)
            header_top = BoxLayout(
                orientation="horizontal", size_hint_y=None, height=dp(48),
                spacing=dp(8)
            )
            header_top.add_widget(Label(
                text="[b]✦ ASTROULTRA[/b]", markup=True,
                color=self.GOLD, font_size="20sp", halign="left"
            ))
            header_top.add_widget(self._button(
                "DESTINI", lambda *_: self.show_page("destini"), primary=True
            ))
            header_top.add_widget(self._button(
                "ADMIN", lambda *_: self.show_page("admin"), primary=False
            ))
            header.add_widget(header_top)
            header.add_widget(Label(
                text="Your personal cosmic companion",
                color=(0.88, 0.9, 1, 1), font_size="12sp", halign="left",
                size_hint_y=None, height=dp(18)
            ))
            remedy_header = BoxLayout(
                orientation="horizontal", size_hint_y=None, height=dp(38), spacing=dp(8)
            )
            yantra_header = self._button("✧ YANTRA REMEDY", lambda *_: self.show_page("yantra_remedy"))
            yantra_header.background_color = (0.02, 0.48, 0.55, 1)
            mantra_header = self._button("ॐ MANTRA REMEDY", lambda *_: self.show_page("mantra_remedy"))
            mantra_header.background_color = (0.62, 0.22, 0.40, 1)
            remedy_header.add_widget(yantra_header)
            remedy_header.add_widget(mantra_header)
            header.add_widget(remedy_header)
            self.root_box.add_widget(header)

            self.status = Label(
                text="Welcome. Explore as a guest or sign in for your account.",
                color=self.INK, size_hint_y=None, height=dp(38),
                halign="left", valign="middle"
            )
            self.status.bind(size=lambda obj, val: setattr(obj, "text_size", val))
            self.root_box.add_widget(self.status)

            self.scroll = ScrollView()
            self.page = BoxLayout(
                orientation="vertical", spacing=dp(10), padding=dp(6),
                size_hint_y=None
            )
            self.page.bind(minimum_height=self.page.setter("height"))
            self.scroll.add_widget(self.page)
            self.root_box.add_widget(self.scroll)

            nav = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
            for caption, target in (
                ("⌂ Home", "home"), ("✧ Explore", "discover"),
                ("◉ My Space", "dashboard"), ("✦ Premium", "premium"),
                ("☾ Destini", "destini"), ("◎ Profile", "profile")
            ):
                nav.add_widget(self._button(
                    caption,
                    lambda _btn, p=target: self.show_page(
                        "login" if p in ("dashboard", "profile") and not (self.api and self.api.token) else p
                    ),
                    p in ("discover", "destini")
                ))
            self.root_box.add_widget(nav)
            remedy_footer = BoxLayout(
                orientation="horizontal", size_hint_y=None, height=dp(42), spacing=dp(8)
            )
            yantra_footer = self._button("YANTRA REMEDY", lambda *_: self.show_page("yantra_remedy"))
            yantra_footer.background_color = (0.02, 0.48, 0.55, 1)
            mantra_footer = self._button("MANTRA REMEDY", lambda *_: self.show_page("mantra_remedy"))
            mantra_footer.background_color = (0.62, 0.22, 0.40, 1)
            remedy_footer.add_widget(yantra_footer)
            remedy_footer.add_widget(mantra_footer)
            self.root_box.add_widget(remedy_footer)
            self._wellness_check_inflight = False
            self.show_page("home")
            Clock.schedule_once(lambda _dt: self._refresh_network_state(), 0.25)
            Clock.schedule_interval(lambda _dt: self._refresh_network_state(), 8)
            return self.root_box

        def on_resume(self):
            """Re-check connectivity whenever Android brings AstroUltra back."""
            Clock.schedule_once(lambda _dt: self._refresh_network_state(), 0)
            return True

        def _sync_header(self, widget, _value):
            self.header_rect.pos = widget.pos
            self.header_rect.size = widget.size

        def _label(self, text, height=dp(38), size="15sp", color=None, markup=False):
            item = Label(
                text=text, markup=markup, color=color or self.INK,
                size_hint_y=None, height=height, halign="left",
                valign="middle", font_size=size
            )
            item.bind(size=lambda obj, val: setattr(obj, "text_size", (val[0], None)))
            return item

        def _input(self, hint, password=False, multiline=False):
            field = TextInput(
                hint_text=hint, password=password, multiline=multiline,
                size_hint_y=None, height=dp(48), padding=(dp(12), dp(12)),
                foreground_color=self.INK, background_color=(1, 1, 1, 1),
                cursor_color=self.PURPLE
            )
            return field

        def _button(self, caption, callback, primary=True):
            from kivy.graphics import Color, RoundedRectangle
            button = Button(
                text=caption, size_hint_y=None, height=dp(50),
                background_normal="", background_color=(0, 0, 0, 0),
                color=((1, 1, 1, 1) if primary else self.NAVY),
                bold=True, font_size="13sp"
            )
            fill = self.PURPLE if primary else (0.91, 0.89, 0.99, 1)
            with button.canvas.before:
                Color(*fill)
                button._rounded_bg = RoundedRectangle(
                    pos=button.pos, size=button.size, radius=[dp(14)]
                )
            button.bind(
                pos=lambda widget, _value: setattr(widget._rounded_bg, "pos", widget.pos),
                size=lambda widget, _value: setattr(widget._rounded_bg, "size", widget.size)
            )
            button.bind(on_release=callback)
            return button

        def _panel(self, background=(1, 1, 1, 1), padding_value=14):
            from kivy.graphics import Color, RoundedRectangle
            panel = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(8),
                padding=dp(padding_value)
            )
            panel.bind(minimum_height=panel.setter("height"))
            with panel.canvas.before:
                Color(*background)
                panel._rounded_bg = RoundedRectangle(
                    pos=panel.pos, size=panel.size, radius=[dp(18)]
                )
            panel.bind(
                pos=lambda widget, _value: setattr(widget._rounded_bg, "pos", widget.pos),
                size=lambda widget, _value: setattr(widget._rounded_bg, "size", widget.size)
            )
            return panel

        def _section_heading(self, caption):
            self.page.add_widget(self._label(
                "[b]" + caption + "[/b]", dp(36), "16sp", self.NAVY, True
            ))

        def _feature_tile(self, title, description, target, accent=True):
            tile = self._panel(
                (0.97, 0.96, 1, 1) if accent else (1, 1, 1, 1), 12
            )
            tile.add_widget(self._label(
                "[b]" + title + "[/b]", dp(30), "15sp",
                self.PURPLE if accent else self.NAVY, True
            ))
            tile.add_widget(self._label(description, dp(42), "12sp"))
            tile.add_widget(self._button(
                "Open " + title, lambda *_: self.show_page(target), accent
            ))
            self.page.add_widget(tile)

        def _add_title(self, title, subtitle=""):
            self.page.add_widget(self._label(
                "[b]" + title + "[/b]", dp(46), "22sp", self.NAVY, True
            ))
            if subtitle:
                self.page.add_widget(self._label(subtitle, dp(48), "13sp"))

        def _set_status(self, message):
            self.status.text = message

        def _refresh_network_state(self, *_args):
            """Use Android validated-network state, not just Wi-Fi/mobile toggles."""
            try:
                from connectivity import is_internet_available
                online = bool(is_internet_available())
            except Exception:
                logger.exception("Connectivity check failed closed.")
                online = False
            was_checked = self.network_checked
            was_online = self.network_online
            self.network_checked = True
            self.network_online = online
            if online:
                self._set_status("ONLINE · Internet connection verified.")
                if was_checked and not was_online and self.current_page == "offline_search":
                    self.show_page("home")
            else:
                self._set_status("OFFLINE · Internet required. Limited offline search is available.")
                if self.current_page != "offline_search":
                    self.show_page("offline_search")

        def _offline_search_page(self):
            from folk_myths import search_stories
            self._add_title("Offline search", "Limited offline mode · only information bundled with this app is searchable.")
            self.page.add_widget(self._label(
                "Connect to the internet to use accounts, cloud astrology, KP services, Destini AI, premium access and synchronization. Offline search uses the local folklore library only.",
                dp(92), "12sp"
            ))
            self.offline_search_input = self._input("Search local stories, regions or traditions")
            self.page.add_widget(self.offline_search_input)
            self.page.add_widget(self._button("Search offline library", self._run_offline_search))
            self.offline_search_results = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(8)
            )
            self.offline_search_results.bind(
                minimum_height=self.offline_search_results.setter("height")
            )
            self.page.add_widget(self.offline_search_results)
            self.page.add_widget(self._button("Retry internet connection", self._refresh_network_state, False))
            self._run_offline_search()

        def _run_offline_search(self, *_args):
            from folk_myths import search_stories
            if not hasattr(self, "offline_search_results"):
                return
            query = self.offline_search_input.text if hasattr(self, "offline_search_input") else ""
            rows = search_stories(query)
            self.offline_search_results.clear_widgets()
            if not rows:
                self.offline_search_results.add_widget(self._label(
                    "No local results found. Try a different keyword.", dp(48), "12sp"
                ))
                return
            for item in rows:
                self.offline_search_results.add_widget(self._label(
                    "[b]" + item["title"] + "[/b] · " + item["region"] + "\n" + item["description"],
                    dp(100), "12sp", self.NAVY, True
                ))

        def _run_async(self, operation, success):
            self._set_status("Please wait…")
            def work():
                try:
                    result = operation()
                    error = None
                except Exception as exc:
                    result, error = None, exc
                Clock.schedule_once(
                    lambda _dt: success(result, error), 0
                )
            import threading
            threading.Thread(target=work, daemon=True).start()

        def _api_from_field(self, field):
            from customer_api import CustomerAPI
            self.api = CustomerAPI(field.text.strip())
            return self.api

        def show_page(self, name):
            # Full application areas are online-first. Only the bundled local search
            # remains available when Android reports no validated internet route.
            if self.network_checked and not self.network_online and name != "offline_search":
                name = "offline_search"
            self.current_page = name
            self.page.clear_widgets()
            if name == "home":
                self._add_title("AstroUltra", "A richer universe of traditional wisdom and personal discovery.")
                hero = self._panel((0.08, 0.09, 0.23, 1), 16)
                hero.add_widget(self._label("[b]✦ DISCOVER YOUR COSMIC STORY[/b]", dp(34), "14sp", self.GOLD, True))
                hero.add_widget(self._label(
                    "Astrology · KP · Numerology · Palmistry",
                    dp(36), "18sp", (1, 1, 1, 1)
                ))
                hero.add_widget(self._label(
                    "Explore multiple traditions, compare methods and keep your journey in one place.",
                    dp(48), "12sp", (0.9, 0.91, 1, 1)
                ))
                hero.add_widget(self._button(
                    "Open my personal space",
                    lambda *_: self.show_page("dashboard" if self.api and self.api.token else "login")
                ))
                self.page.add_widget(hero)
                self._section_heading("Start exploring")
                self._feature_tile("Comparative Predictions", "Explore astrology, KP, numerology and palmistry together.", "comparative_prediction" if self.api and self.api.token else "login")
                self._feature_tile("Destini Designer", "A multilingual conversational companion.", "destini", False)
                self._feature_tile("Free Numerology", "Try name and life-path calculations.", "guest")
                self._feature_tile("Wellness Studio", "Yoga, meditation and mindful routines.", "wellness_dashboard", False)
                self.page.add_widget(self._button("Create a free account", lambda *_: self.show_page("register")))
                self.page.add_widget(self._button("Explore all features", lambda *_: self.show_page("discover"), False))
                self.page.add_widget(self._label(
                    "Traditional and reflective guidance only. No result is a guaranteed prediction or substitute for professional advice.",
                    dp(58), "11sp"
                ))
            elif name == "login":
                self._login_page()
            elif name == "register":
                self._register_page()
            elif name == "verify":
                self._verify_page()
            elif name == "forgot":
                self._forgot_page()
            elif name == "reset":
                self._reset_page()
            elif name == "delete":
                self._delete_page()
            elif name == "dashboard":
                self._dashboard_page()
            elif name == "discover":
                self._discovery_page()
            elif name == "premium":
                self._premium_page()
            elif name == "profile":
                self._profile_page()
            elif name == "folk_explorer":
                self._folk_explorer_page()
            elif name == "comparative_prediction":
                self._comparative_prediction_page()
            elif name == "wellness_dashboard":
                self._wellness_dashboard_page()
            elif name == "wellness_reminder":
                self._wellness_reminder_page()
            elif name == "wellness_music":
                self._wellness_music_page()
            elif name == "wellness_consultation":
                self._wellness_consultation_page()
            elif name == "admin":
                self._admin_page()
            elif name == "admin_otp":
                self._admin_otp_page()
            elif name == "admin_dashboard":
                self._admin_dashboard_page()
            elif name == "admin_billing":
                self._admin_billing_page()
            elif name == "admin_wellness":
                self._admin_wellness_page()
            elif name == "admin_customers":
                self._admin_customers_page()
            elif name == "admin_customer_detail":
                self._admin_customer_detail_page()
            elif name == "destini":
                self._destini_page()
            elif name == "yantra_remedy":
                self._remedy_page("yantra")
            elif name == "mantra_remedy":
                self._remedy_page("mantra")
            elif name == "admin_bot_training":
                self._admin_bot_training_page()
            elif name == "offline_search":
                self._offline_search_page()
            elif name == "guest":
                self._guest_page()

        def _login_page(self):
            self._add_title("Sign in", "Welcome back. Enter your account details.")
            self.api_base = self._input("Secure API address (https://api.example.com)")
            from os import getenv
            self.api_base.text = getenv("ASTRO_API_BASE_URL", "")
            self.email_input = self._input("Email address")
            self.password_input = self._input("Password", password=True)
            for widget in (self.api_base, self.email_input, self.password_input):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Sign in securely", self._do_login))
            self.page.add_widget(self._button("Forgot password?", lambda *_: self.show_page("forgot"), False))
            self.page.add_widget(self._label("New here? Use Register to create an account.", dp(42), "13sp"))

        def _do_login(self, *_):
            try:
                api = self._api_from_field(self.api_base)
            except Exception as exc:
                self._set_status(str(exc))
                return
            email, password = self.email_input.text.strip(), self.password_input.text
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.api = type(api)(api.base_url, token=result.get("access_token"))
                self.customer_email = email
                self._set_status("Signed in. Loading your dashboard…")
                self._run_async(self.api.profile, self._profile_loaded)
            self._run_async(lambda: api.login(email, password), complete)

        def _profile_loaded(self, profile, error):
            if error:
                self._set_status(str(error))
                return
            self.customer_email = profile.get("email", self.customer_email)
            self.show_page("dashboard")
            self._set_status("You are signed in.")

        def _register_page(self):
            self._add_title("Create your account", "Register with a valid email address. A verification code will be sent.")
            self.api_base = self._input("Secure API address (https://api.example.com)")
            from os import getenv
            self.api_base.text = getenv("ASTRO_API_BASE_URL", "")
            self.email_input = self._input("Email address")
            self.password_input = self._input("Create password (at least 12 characters)", password=True)
            self.confirm_input = self._input("Confirm password", password=True)
            for widget in (self.api_base, self.email_input, self.password_input, self.confirm_input):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Create account", self._do_register))

        def _do_register(self, *_):
            if self.password_input.text != self.confirm_input.text:
                self._set_status("Passwords do not match.")
                return
            try:
                api = self._api_from_field(self.api_base)
            except Exception as exc:
                self._set_status(str(exc))
                return
            email, password = self.email_input.text.strip(), self.password_input.text
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.challenge_id = result.get("challenge_id", "")
                self.customer_email = email
                self._set_status("If eligible, a verification email has been sent.")
                self.show_page("verify")
            self._run_async(lambda: api.register(email, password), complete)

        def _verify_page(self):
            self._add_title("Verify your email", "Enter the six-digit code sent to " + (self.customer_email or "your email") + ".")
            self.code_input = self._input("6-digit verification code")
            self.page.add_widget(self.code_input)
            self.page.add_widget(self._button("Verify email", self._do_verify))
            self.page.add_widget(self._button(
                "Back to sign in", lambda *_: self.show_page("login"), False
            ))

        def _do_verify(self, *_):
            if not self.challenge_id:
                self._set_status("Please register again to request a new verification code.")
                return
            api = self.api
            code = self.code_input.text.strip()
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self._set_status("Email verified. You can now sign in.")
                self.show_page("login")
            self._run_async(lambda: api.verify_email(self.challenge_id, code), complete)

        def _folk_explorer_page(self):
            self.folk_selected_genre = getattr(self, "folk_selected_genre", None)
            self.folk_page_number = getattr(self, "folk_page_number", 1)
            self._folk_explorer_render()

        def _folk_select_genre(self, genre):
            self.folk_selected_genre = genre
            self.folk_page_number = 1
            self._folk_explorer_render()

        def _folk_change_page(self, delta):
            from folk_myths import list_stories
            result = list_stories(
                self.folk_selected_genre, self.folk_page_number, page_size=5
            )
            self.folk_page_number = max(1, min(
                result["pages"], self.folk_page_number + delta
            ))
            self._folk_explorer_render()

        def _folk_explorer_render(self):
            from kivy.uix.boxlayout import BoxLayout
            from folk_myths import genres, list_stories

            self.page.clear_widgets()
            self._add_title(
                "Explore your Curiosity",
                "Indian Folk and Regional Myths and Beliefs"
            )
            self.page.add_widget(self._label(
                "Discover regional stories, sacred traditions, legendary heroes and local beliefs. "
                "Every entry has a brief introduction; traditions may differ between communities.",
                dp(76), "13sp"
            ))

            self.page.add_widget(self._label("Browse by genre", dp(32), "16sp", self.PURPLE))
            choices = [("All genres", None)] + [(name, name) for name in genres()]
            for offset in range(0, len(choices), 2):
                category_row = BoxLayout(
                    orientation="horizontal", size_hint_y=None,
                    height=dp(44), spacing=dp(6)
                )
                for caption, selected in choices[offset:offset + 2]:
                    button = self._button(
                        caption,
                        lambda *_args, value=selected: self._folk_select_genre(value),
                        primary=(self.folk_selected_genre == selected)
                    )
                    button.height = dp(44)
                    category_row.add_widget(button)
                self.page.add_widget(category_row)

            result = list_stories(
                self.folk_selected_genre, self.folk_page_number, page_size=5
            )
            self.folk_page_number = result["page"]
            self.page.add_widget(self._label(
                "{} · {} stories · Page {} of {}".format(
                    result["genre"], result["total"], result["page"], result["pages"]
                ),
                dp(34), "13sp", self.PURPLE
            ))
            for index, story in enumerate(result["stories"], start=1):
                self.page.add_widget(self._label(
                    "[b]{}. {}[/b]".format(
                        (result["page"] - 1) * 5 + index, story["title"]
                    ),
                    dp(38), "15sp", self.NAVY, True
                ))
                self.page.add_widget(self._label(
                    "{} · {}".format(story["region"], story["genre"]),
                    dp(28), "11sp", self.PURPLE
                ))
                self.page.add_widget(self._label(
                    story["description"], dp(68), "13sp"
                ))

            pager = BoxLayout(
                orientation="horizontal", size_hint_y=None,
                height=dp(48), spacing=dp(8)
            )
            previous = self._button(
                "Previous", lambda *_: self._folk_change_page(-1), False
            )
            previous.disabled = result["page"] <= 1
            pager.add_widget(previous)
            pager.add_widget(self._label(
                "{}/{}".format(result["page"], result["pages"]),
                dp(42), "14sp", self.NAVY
            ))
            following = self._button(
                "Next", lambda *_: self._folk_change_page(1)
            )
            following.disabled = result["page"] >= result["pages"]
            pager.add_widget(following)
            self.page.add_widget(pager)
            self.page.add_widget(self._label(
                "Folklore is presented as cultural storytelling and living tradition, "
                "not as verified history or a claim that supernatural events are factual.",
                dp(68), "11sp"
            ))
            self.page.add_widget(self._button(
                "Back to account dashboard" if self.api and self.api.token else "Back to Home",
                lambda *_: self.show_page(
                    "dashboard" if self.api and self.api.token else "home"
                ),
                False
            ))

        def _dashboard_page(self):
            self._add_title("Your cosmic dashboard", "One personal space for insight, learning and wellbeing.")
            hero = self._panel((0.08, 0.09, 0.23, 1), 16)
            hero.add_widget(self._label(
                "[b]✦ YOUR JOURNEY, YOUR UNIVERSE[/b]", dp(30), "13sp", self.GOLD, True
            ))
            hero.add_widget(self._label(
                "Welcome back, " + (self.customer_email or "member"),
                dp(42), "19sp", (1, 1, 1, 1)
            ))
            hero.add_widget(self._label(
                "Explore traditional systems with transparent methods and a clear personal workspace.",
                dp(48), "12sp", (0.88, 0.89, 1, 1)
            ))
            hero.add_widget(self._button("Explore all features", lambda *_: self.show_page("discover")))
            self.page.add_widget(hero)
            self._section_heading("Your quick access")
            self._feature_tile(
                "Comparative Reading",
                "Compare six astrology frameworks, KP layers, numerology and palmistry.",
                "comparative_prediction"
            )
            self._feature_tile(
                "Destini Designer",
                "Ask in English, বাংলা or हिन्दी and explore guided questions.",
                "destini", False
            )
            self._feature_tile(
                "Wellness Studio",
                "Yoga, meditation, reminders, music and consultation requests.",
                "wellness_dashboard"
            )
            self._feature_tile(
                "Explore Library",
                "Browse the offline curiosity collection.",
                "folk_explorer", False
            )
            self.page.add_widget(self._button("My profile & account", lambda *_: self.show_page("profile"), False))
            self.page.add_widget(self._button("Discover every feature", lambda *_: self.show_page("discover")))
            self.page.add_widget(self._button("View Premium plans", lambda *_: self.show_page("premium"), False))
            self.page.add_widget(self._button("Delete my account", lambda *_: self.show_page("delete"), False))
            self.page.add_widget(self._button("Sign out", self._do_logout, False))

        def _discovery_page(self):
            self._add_title("Explore AstroUltra", "Choose a path. Return whenever you need.")
            self._feature_tile(
                "Astrology & KP", "Multi-method chart comparison and one-second time sensitivity.",
                "comparative_prediction"
            )
            self._feature_tile(
                "Numerology", "Name and birth-date number systems, including Lo Shu.",
                "guest", False
            )
            self._feature_tile(
                "Palmistry", "Traditional hand-shape, mount and line observations inside comparative readings.",
                "comparative_prediction"
            )
            self._feature_tile(
                "Destini Designer", "Conversational guidance in three supported languages.",
                "destini", False
            )
            self._feature_tile(
                "Yantra & Mantra Remedies", "Explore traditional remedy content with context and care.",
                "yantra_remedy"
            )
            self._feature_tile(
                "Yoga & Meditation", "Build routines and request a consultation.",
                "wellness_dashboard", False
            )
            self._feature_tile(
                "Premium Membership", "Compare server-configured plans and view your active access.",
                "premium"
            )
            self.page.add_widget(self._button("Back to my dashboard", lambda *_: self.show_page("dashboard"), False))



        def _comparative_prediction_page(self):
            self._add_title(
                "All-in-One Comparative Predictions",
                "Astrology · KP Astrology · Numerology · Palmistry"
            )
            if not self.api or not self.api.token:
                self.page.add_widget(self._label(
                    "Sign in to calculate and view a private comparative reading.",
                    dp(58), "13sp"
                ))
                self.page.add_widget(self._button("Sign in", lambda *_: self.show_page("login")))
                return
            self.page.add_widget(self._label(
                "Enter the recorded local birth time to the nearest second, IANA timezone and birth-place coordinates. "
                "Palmistry uses your own observations; no hand photo is required.",
                dp(92), "12sp"
            ))
            self.comparative_fields = {}
            fields = [
                ("full_name", "Full name in Roman letters (for name numerology)", ""),
                ("birth_date", "Birth date YYYY-MM-DD", ""),
                ("birth_time", "Birth time HH:MM:SS (seconds required)", ""),
                ("timezone", "IANA timezone e.g. Asia/Kolkata", "Asia/Kolkata"),
                ("latitude", "Birth latitude (-90 to 90)", ""),
                ("longitude", "Birth longitude (-180 to 180)", ""),
                ("target_year", "Tajika annual chart year (e.g. 2026)", ""),
            ]
            for key, hint, default in fields:
                field = self._input(hint)
                field.text = default
                self.comparative_fields[key] = field
                self.page.add_widget(field)
            self.page.add_widget(self._label(
                "Palmistry observations (optional): hand shape earth/air/fire/water; "
                "finger length short/balanced/long; thumb flexible/balanced/firm.",
                dp(70), "12sp"
            ))
            for key, hint in [
                ("hand_shape", "Hand shape: earth, air, fire or water"),
                ("finger_length", "Finger length: short, balanced or long"),
                ("thumb_style", "Thumb: flexible, balanced or firm"),
                ("mounts", "Mounts e.g. Jupiter=prominent, Venus=balanced"),
                ("lines", "Lines e.g. heart=clear, head=straight, life=deep, fate=faint"),
            ]:
                field = self._input(hint)
                self.comparative_fields[key] = field
                self.page.add_widget(field)
            self.page.add_widget(self._button(
                "Calculate all methods and compare", self._comparative_submit
            ))
            self.comparative_output = TextInput(
                text="Your comparative report will appear here.",
                readonly=True, multiline=True, size_hint_y=None, height=dp(760),
                font_size="12sp", foreground_color=self.INK,
                background_color=(1, 1, 1, 1)
            )
            self.page.add_widget(self.comparative_output)
            self.page.add_widget(self._button(
                "Back to account dashboard", lambda *_: self.show_page("dashboard"), False
            ))

        def _comparative_submit(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Please sign in to calculate a comparative report.")
                return
            fields = self.comparative_fields
            def parse_observations(value):
                result = {}
                for item in value.split(","):
                    if "=" in item:
                        key, observation = item.split("=", 1)
                        key, observation = key.strip(), observation.strip().lower()
                        if key and observation:
                            result[key] = observation
                return result
            try:
                payload = {
                    "full_name": fields["full_name"].text.strip(),
                    "birth_date": fields["birth_date"].text.strip(),
                    "birth_time": fields["birth_time"].text.strip(),
                    "timezone": fields["timezone"].text.strip(),
                    "latitude": float(fields["latitude"].text.strip()),
                    "longitude": float(fields["longitude"].text.strip()),
                    "palmistry": {
                        "hand_shape": fields["hand_shape"].text.strip().lower(),
                        "finger_length": fields["finger_length"].text.strip().lower(),
                        "thumb_style": fields["thumb_style"].text.strip().lower(),
                        "mounts": parse_observations(fields["mounts"].text),
                        "lines": parse_observations(fields["lines"].text),
                    }
                }
                if fields["target_year"].text.strip():
                    payload["target_year"] = int(fields["target_year"].text.strip())
            except ValueError:
                self._set_status("Check the birth coordinates and target year. Use decimal latitude/longitude.")
                return
            self._set_status("Calculating planetary positions, KP subdivisions and comparative methods…")
            self._run_async(
                lambda: self.api.comparative_reading(payload),
                self._comparative_loaded
            )

        def _comparative_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            import json
            sections = [
                ("ASTROLOGY — SIX METHODS", result.get("astrology_methods", [])),
                ("KP ASTROLOGY — FIVE METHODS", result.get("kp_methods", [])),
                ("NUMEROLOGY — FIVE METHODS", result.get("numerology_methods", [])),
                ("PALMISTRY — FIVE METHODS", result.get("palmistry_methods", [])),
            ]
            output = [
                "BIRTH DATA\n" + json.dumps(result.get("birth_data", {}), indent=2, ensure_ascii=False),
                "\nONE-SECOND TIME SENSITIVITY\n" + json.dumps(result.get("time_sensitivity", {}), indent=2, ensure_ascii=False),
            ]
            for heading, items in sections:
                output.append("\n" + heading)
                for item in items:
                    output.append(json.dumps(item, indent=2, ensure_ascii=False))
            output.append("\nCROSS-SYSTEM THEMES\n" + json.dumps(
                result.get("comparative_themes", []), indent=2, ensure_ascii=False
            ))
            output.append("\nCALCULATION NOTES\n" + "\n".join(
                "• " + str(note) for note in result.get("calculation_notes", [])
            ))
            self.comparative_output.text = "\n\n".join(output)
            self._set_status("Comparative report calculated. One-second sensitivity is measured, not predictive certainty.")

        def _admin_wellness_page(self):
            self._add_title("Wellness consultation requests", "Review customer requests and confirm or decline availability.")
            self.admin_wellness_results = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(8)
            )
            self.admin_wellness_results.bind(
                minimum_height=self.admin_wellness_results.setter("height")
            )
            self.page.add_widget(self.admin_wellness_results)
            self.page.add_widget(self._button("Refresh requests", self._admin_wellness_load, False))
            self.page.add_widget(self._button("Back to Admin Dashboard", lambda *_: self.show_page("admin_dashboard"), False))
            self._admin_wellness_load()

        def _admin_wellness_load(self, *_):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Please verify Admin OTP again.")
                return
            self._run_async(self.admin_api.wellness_consultations, self._admin_wellness_loaded)

        def _admin_wellness_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            self.admin_wellness_results.clear_widgets()
            for item in result.get("consultations", []):
                self.admin_wellness_results.add_widget(self._label(
                    "{} · {} {} ({})\n{}\n{}\nStatus: {}".format(
                        item.get("topic", "Consultation"),
                        item.get("preferred_date", ""), item.get("preferred_time", ""),
                        item.get("timezone", ""), item.get("notes", ""),
                        "Customer ID " + str(item.get("customer_id", "")),
                        item.get("status", "requested")
                    ), dp(100), "13sp"
                ))
                if item.get("status") == "requested":
                    actions = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
                    actions.add_widget(self._button(
                        "Confirm", lambda *_args, cid=item["id"]: self._admin_wellness_review(cid, "confirmed")
                    ))
                    actions.add_widget(self._button(
                        "Decline", lambda *_args, cid=item["id"]: self._admin_wellness_review(cid, "declined"), False
                    ))
                    self.admin_wellness_results.add_widget(actions)
            if not result.get("consultations"):
                self.admin_wellness_results.add_widget(self._label("No consultation requests awaiting review.", dp(50), "13sp"))

        def _admin_wellness_review(self, consultation_id, status):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Please verify Admin OTP again.")
                return
            self._run_async(
                lambda: self.admin_api.review_wellness_consultation(consultation_id, status),
                lambda result, error: self._admin_wellness_action_done(result, error)
            )

        def _admin_wellness_action_done(self, result, error):
            if error:
                self._set_status(str(error))
                return
            self._set_status("Consultation request " + result.get("status", "updated") + ".")
            self._admin_wellness_load()

        def _wellness_dashboard_page(self):
            self._add_title("Wellness & Meditation", "Build a calmer routine with reminders you control.")
            self.page.add_widget(self._label(
                "Choose your practice time and weekdays. Android can schedule local reminders outside the app; exact delivery depends on Android alarm and notification permissions.",
                dp(76), "13sp"
            ))
            self.page.add_widget(self._button(
                "Enable Android background reminders",
                self._enable_native_wellness_alerts, False
            ))
            for caption, kind in (
                ("Yoga practice", "yoga"),
                ("Meditation session", "meditation"),
                ("Meditation music", "music"),
                ("Mantra utterance timing", "mantra"),
            ):
                self.page.add_widget(self._button(
                    "Set " + caption + " reminder",
                    lambda *_args, selected=kind: self._open_wellness_reminder(selected)
                ))
            self.page.add_widget(self._button(
                "Meditation music library / link", lambda *_: self.show_page("wellness_music"), False
            ))
            self.page.add_widget(self._button(
                "Request a Yoga / Meditation consultation",
                lambda *_: self.show_page("wellness_consultation")
            ))
            self.page.add_widget(self._label("Your scheduled practices", dp(36), "16sp", self.PURPLE))
            self.wellness_reminders_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(6)
            )
            self.wellness_reminders_box.bind(
                minimum_height=self.wellness_reminders_box.setter("height")
            )
            self.page.add_widget(self.wellness_reminders_box)
            self.page.add_widget(self._button("Refresh wellness dashboard", self._wellness_refresh, False))
            self.page.add_widget(self._button("Back to account dashboard", lambda *_: self.show_page("dashboard"), False))
            self._wellness_refresh()

        def _wellness_refresh(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Sign in to save your wellness schedule across devices.")
                return
            self._run_async(self.api.wellness_dashboard, self._wellness_loaded)

        def _wellness_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            if not hasattr(self, "wellness_reminders_box"):
                return
            self.wellness_reminders_box.clear_widgets()
            reminders = result.get("reminders", [])
            alarm_status = {}
            try:
                from android_alarm import sync_reminders
                alarm_status = sync_reminders(reminders)
            except Exception:
                logger.exception("Native wellness alarm synchronization failed")
            if not reminders:
                self.wellness_reminders_box.add_widget(self._label(
                    "No reminders yet. Choose a practice above to create your first schedule.",
                    dp(60), "13sp"
                ))
            for item in reminders:
                days = ", ".join(str(day) for day in item.get("days", []))
                row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(58), spacing=dp(5))
                row.add_widget(self._label(
                    "{} · {} · {} · {} min".format(
                        item.get("title", item.get("kind", "Practice")),
                        item.get("local_time", ""), days, item.get("duration_minutes", 20)
                    ), dp(54), "12sp"
                ))
                row.add_widget(self._button(
                    "Delete", lambda *_args, rid=item["id"]: self._wellness_delete(rid), False
                ))
                self.wellness_reminders_box.add_widget(row)
            consultations = result.get("consultations", [])
            if consultations:
                self.wellness_reminders_box.add_widget(self._label(
                    "Consultation requests: " + str(len(consultations)) +
                    " · latest status: " + str(consultations[0].get("status", "requested")),
                    dp(42), "12sp"
                ))
            self._set_status(alarm_status.get("message", "Wellness schedule synchronized."))

        def _enable_native_wellness_alerts(self, *_):
            try:
                from android_alarm import request_notification_permission, request_exact_alarm_access
                notification_result = request_notification_permission()
                exact_result = request_exact_alarm_access()
                if not notification_result.get("supported"):
                    self._set_status("Android background reminders are available only in the Android app.")
                elif exact_result.get("granted"):
                    self._set_status("Reminder permissions are ready. Your saved schedule will be synchronized.")
                    self._wellness_refresh()
                else:
                    self._set_status("Allow exact alarms in Android Settings. AstroUltra will use an inexact fallback until then.")
            except Exception as exc:
                self._set_status("Could not open Android reminder settings: " + str(exc))

        def _open_wellness_reminder(self, kind):
            self.wellness_selected_kind = kind
            self.show_page("wellness_reminder")

        def _wellness_reminder_page(self):
            kind = getattr(self, "wellness_selected_kind", "meditation")
            labels = {"yoga": "Yoga practice", "meditation": "Meditation session",
                      "music": "Meditation music", "mantra": "Mantra utterance"}
            self._add_title(labels.get(kind, "Wellness reminder"), "Set the exact time and days that suit your routine.")
            self.wellness_title_input = self._input("Reminder name")
            self.wellness_title_input.text = labels.get(kind, "Wellness practice")
            self.wellness_time_input = self._input("Time in 24-hour format, e.g. 06:30")
            self.wellness_time_input.text = "06:30"
            self.wellness_days_input = self._input("Weekdays: 0=Mon, 1=Tue ... 6=Sun")
            self.wellness_days_input.text = "0,1,2,3,4,5,6"
            self.wellness_duration_input = self._input("Session duration in minutes (1–180)")
            self.wellness_duration_input.text = "20"
            self.wellness_timezone_input = self._input("IANA timezone, e.g. Asia/Kolkata")
            self.wellness_timezone_input.text = "Asia/Kolkata"
            for widget in (self.wellness_title_input, self.wellness_time_input,
                           self.wellness_days_input, self.wellness_duration_input,
                           self.wellness_timezone_input):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Save my reminder", self._wellness_create))
            self.page.add_widget(self._button("Cancel", lambda *_: self.show_page("wellness_dashboard"), False))

        def _wellness_create(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Please sign in to save reminders.")
                return
            try:
                days = [int(value.strip()) for value in self.wellness_days_input.text.split(",") if value.strip()]
                payload = {"kind": self.wellness_selected_kind,
                           "title": self.wellness_title_input.text.strip(),
                           "local_time": self.wellness_time_input.text.strip(),
                           "timezone": self.wellness_timezone_input.text.strip(),
                           "days": days,
                           "duration_minutes": int(self.wellness_duration_input.text.strip()),
                           "enabled": True}
            except ValueError:
                self._set_status("Check the weekday numbers and session duration.")
                return
            self._run_async(lambda: self.api.wellness_create_reminder(payload),
                            lambda result, error: self._wellness_action_complete(result, error, "Reminder saved."))

        def _wellness_action_complete(self, result, error, success_message):
            if error:
                self._set_status(str(error))
                return
            self._set_status(success_message)
            self.show_page("wellness_dashboard")

        def _wellness_delete(self, reminder_id):
            if self.api and self.api.token:
                self._run_async(lambda: self.api.wellness_delete_reminder(reminder_id),
                                lambda result, error: self._wellness_action_complete(result, error, "Reminder deleted."))

        def _wellness_music_page(self):
            self._add_title("Meditation Music", "Save a trusted HTTPS music or ambient-audio link and open it when ready.")
            self.wellness_music_url = self._input("Your meditation music URL (HTTPS)")
            self.wellness_music_timezone = self._input("Your timezone, e.g. Asia/Kolkata")
            self.wellness_music_timezone.text = "Asia/Kolkata"
            for widget in (self.wellness_music_url, self.wellness_music_timezone):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Save music preference", self._wellness_save_music))
            self.page.add_widget(self._button("Open meditation music", self._wellness_open_music))
            self.page.add_widget(self._label(
                "Playback opens your chosen provider in a browser. AstroUltra does not host or redistribute music.",
                dp(58), "12sp"
            ))
            self.page.add_widget(self._button("Back to Wellness", lambda *_: self.show_page("wellness_dashboard"), False))
            if self.api and self.api.token:
                self._run_async(self.api.wellness_dashboard, self._wellness_music_loaded)

        def _wellness_music_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            if hasattr(self, "wellness_music_url"):
                self.wellness_music_url.text = result.get("music_url", "")
                self.wellness_music_timezone.text = result.get("timezone", "Asia/Kolkata")

        def _wellness_save_music(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Please sign in to save music preferences.")
                return
            self._run_async(lambda: self.api.wellness_save_preferences(
                self.wellness_music_timezone.text.strip(), self.wellness_music_url.text.strip()),
                lambda result, error: self._set_status(str(error) if error else "Meditation music preference saved."))

        def _wellness_open_music(self, *_):
            from urllib.parse import urlsplit
            import webbrowser
            value = self.wellness_music_url.text.strip()
            parsed = urlsplit(value)
            if parsed.scheme != "https" or not parsed.netloc:
                self._set_status("Enter a valid HTTPS music link first.")
                return
            webbrowser.open(value)

        def _wellness_consultation_page(self):
            self._add_title("Yoga & Meditation Consultation", "Send a preferred time request. The team must confirm availability.")
            self.wellness_topic_input = self._input("Consultation topic, e.g. beginner yoga guidance")
            self.wellness_date_input = self._input("Preferred date: YYYY-MM-DD")
            self.wellness_time_input = self._input("Preferred time: HH:MM (24-hour)")
            self.wellness_consult_timezone = self._input("Timezone, e.g. Asia/Kolkata")
            self.wellness_consult_timezone.text = "Asia/Kolkata"
            self.wellness_notes_input = self._input("Goals or notes (optional)", multiline=True)
            self.wellness_notes_input.height = dp(100)
            for widget in (self.wellness_topic_input, self.wellness_date_input,
                           self.wellness_time_input, self.wellness_consult_timezone,
                           self.wellness_notes_input):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Submit consultation request", self._wellness_submit_consultation))
            self.page.add_widget(self._button("Back to Wellness", lambda *_: self.show_page("wellness_dashboard"), False))

        def _wellness_submit_consultation(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Please sign in to request a consultation.")
                return
            payload = {"topic": self.wellness_topic_input.text.strip(),
                       "preferred_date": self.wellness_date_input.text.strip(),
                       "preferred_time": self.wellness_time_input.text.strip(),
                       "timezone": self.wellness_consult_timezone.text.strip(),
                       "notes": self.wellness_notes_input.text.strip()}
            self._run_async(lambda: self.api.wellness_request_consultation(payload),
                            lambda result, error: self._wellness_action_complete(
                                result, error, "Consultation request saved. Await confirmation."))

        def _poll_wellness_alerts(self, _dt):
            if not self.api or not self.api.token or self._wellness_check_inflight:
                return
            self._wellness_check_inflight = True
            api = self.api
            def work():
                try:
                    result, error = api.wellness_due_alerts(), None
                except Exception as exc:
                    result, error = None, exc
                def finish(_dt):
                    self._wellness_check_inflight = False
                    if error or not result:
                        return
                    for alert in result.get("alerts", []):
                        message = "{} · {} minute session".format(
                            alert.get("title", "Your wellness practice"),
                            alert.get("duration_minutes", 20))
                        try:
                            from plyer import notification
                            notification.notify(
                                title="AstroTrinity · " + alert.get("kind", "Wellness").title(),
                                message=message, timeout=10)
                        except Exception:
                            self._set_status("Reminder: " + message)
                Clock.schedule_once(finish, 0)
            import threading
            threading.Thread(target=work, daemon=True).start()

        def _forgot_page(self):
            self._add_title("Reset your password", "We will send a recovery code if an eligible account exists.")
            self.api_base = self._input("Secure API address (https://api.example.com)")
            from os import getenv
            self.api_base.text = getenv("ASTRO_API_BASE_URL", "")
            self.recovery_email = self._input("Account email address")
            for widget in (self.api_base, self.recovery_email):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Send recovery code", self._do_forgot))
            self.page.add_widget(self._button("Back to sign in", lambda *_: self.show_page("login"), False))

        def _do_forgot(self, *_):
            try:
                api = self._api_from_field(self.api_base)
            except Exception as exc:
                self._set_status(str(exc))
                return
            email = self.recovery_email.text.strip()
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.recovery_challenge_id = result.get("challenge_id", "")
                self.customer_email = email
                self.show_page("reset")
                self._set_status("If the account exists, a recovery code has been sent.")
            self._run_async(lambda: api.forgot_password(email), complete)

        def _reset_page(self):
            self._add_title("Choose a new password", "Enter the recovery code sent to " + (self.customer_email or "your email") + ".")
            self.recovery_code = self._input("Six-digit recovery code")
            self.new_password = self._input("New password (at least 12 characters)", password=True)
            self.confirm_new_password = self._input("Confirm new password", password=True)
            for widget in (self.recovery_code, self.new_password, self.confirm_new_password):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Update password", self._do_reset))
            self.page.add_widget(self._button("Back to sign in", lambda *_: self.show_page("login"), False))

        def _do_reset(self, *_):
            if self.new_password.text != self.confirm_new_password.text:
                self._set_status("Passwords do not match.")
                return
            if len(self.new_password.text) < 12:
                self._set_status("Password must contain at least 12 characters.")
                return
            api = self.api
            challenge = getattr(self, "recovery_challenge_id", "")
            code, password = self.recovery_code.text.strip(), self.new_password.text
            if not api or not challenge:
                self._set_status("Please request a new recovery code.")
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self._set_status("Password updated. Please sign in with your new password.")
                self.show_page("login")
            self._run_async(lambda: api.reset_password(challenge, code, password), complete)

        def _delete_page(self):
            self._add_title("Delete account", "This permanently deletes your account and signs out all devices. This action cannot be undone.")
            self.page.add_widget(self._label("To confirm, enter your current password. Your account will only be deleted after you press the confirmation button.", dp(82), "13sp"))
            self.delete_password = self._input("Current password", password=True)
            self.page.add_widget(self.delete_password)
            self.page.add_widget(self._button("Permanently delete my account", self._do_delete))
            self.page.add_widget(self._button("Cancel", lambda *_: self.show_page("dashboard"), False))

        def _do_delete(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Please sign in again before deleting your account.")
                return
            password = self.delete_password.text
            if not password:
                self._set_status("Enter your current password to confirm.")
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                try:
                    from android_alarm import clear_reminders
                    clear_reminders()
                except Exception:
                    logger.exception("Could not clear local Android wellness alarms after account deletion")
                self.api = None
                self.customer_email = ""
                self.show_page("home")
                self._set_status("Your account has been deleted.")
            self._run_async(lambda: self.api.delete_account(password), complete)

        def _premium_page(self):
            self._add_title("AstroUltra Premium", "Choose transparent, time-limited access to enhanced experiences.")
            hero = self._panel((0.08, 0.09, 0.23, 1), 15)
            hero.add_widget(self._label("[b]✦ YOUR NEXT CHAPTER[/b]", dp(30), "14sp", self.GOLD, True))
            hero.add_widget(self._label(
                "Premium plans unlock eligible features for the plan period. "
                "All prices and availability are loaded from the secure server.",
                dp(58), "12sp", (0.92, 0.93, 1, 1)
            ))
            self.page.add_widget(hero)
            self.premium_status = self._label("Checking plan availability…", dp(54), "12sp")
            self.page.add_widget(self.premium_status)
            self.premium_plan_area = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(12)
            )
            self.premium_plan_area.bind(
                minimum_height=self.premium_plan_area.setter("height")
            )
            self.page.add_widget(self.premium_plan_area)
            self.page.add_widget(self._button(
                "Refresh my premium access", self._refresh_premium, False
            ))
            self.page.add_widget(self._button(
                "Back to My Space", lambda *_: self.show_page("dashboard"), False
            ))
            if not self.api or not self.api.token:
                self.premium_status.text = "Sign in to view account-specific access and create a secure payment order."
                self.page.add_widget(self._button(
                    "Sign in to continue", lambda *_: self.show_page("login")
                ))
                return
            self._run_async(self.api.billing_plans, self._premium_plans_loaded)
            self._run_async(self.api.entitlements, self._premium_entitlements_loaded)

        def _premium_plans_loaded(self, result, error):
            if error:
                self.premium_status.text = "Plans could not be loaded: " + str(error)
                return
            plans = result.get("plans", [])
            self.premium_plan_area.clear_widgets()
            if not plans:
                self.premium_plan_area.add_widget(self._label(
                    "No plans are currently configured. Please check again later.",
                    dp(56), "12sp"
                ))
                return
            for plan in plans:
                card = self._panel((0.97, 0.96, 1, 1), 13)
                card.add_widget(self._label(
                    "[b]" + str(plan.get("name", "Premium plan")) + "[/b]",
                    dp(32), "16sp", self.PURPLE, True
                ))
                amount = plan.get("amount_paise")
                if amount is None:
                    price_text = "Price not configured"
                else:
                    price_text = "₹{:,.2f} INR".format(int(amount) / 100)
                card.add_widget(self._label(
                    "[b]" + price_text + "[/b] · " +
                    str(plan.get("duration_days", 0)) + " days",
                    dp(34), "15sp", self.NAVY, True
                ))
                card.add_widget(self._label(
                    str(plan.get("description", "")),
                    dp(42), "12sp"
                ))
                available = bool(plan.get("available"))
                if available:
                    card.add_widget(self._button(
                        "Create secure payment order",
                        lambda _btn, plan_id=plan.get("id"): self._start_premium_checkout(plan_id)
                    ))
                else:
                    card.add_widget(self._label(
                        "Currently unavailable · pricing or payment activation needs configuration.",
                        dp(42), "11sp"
                    ))
                self.premium_plan_area.add_widget(card)

        def _premium_entitlements_loaded(self, result, error):
            if error:
                self.premium_status.text = "Access status unavailable: " + str(error)
                return
            entitlements = result.get("entitlements", [])
            if not entitlements:
                self.premium_status.text = "Free access · no active premium entitlements."
                return
            from datetime import datetime, timezone
            lines = ["Active premium access:"]
            for item in entitlements:
                expires = item.get("expires_at")
                expiry_text = (
                    datetime.fromtimestamp(int(expires), timezone.utc).strftime("%d %b %Y %H:%M UTC")
                    if expires else "expiry unavailable"
                )
                lines.append("• " + str(item.get("feature", "premium")) + " · expires " + expiry_text)
            self.premium_status.text = "\n".join(lines)

        def _start_premium_checkout(self, plan_id):
            if not self.api or not self.api.token:
                self.show_page("login")
                return
            import secrets
            request_id = secrets.token_urlsafe(24)
            self._run_async(
                lambda: self.api.create_checkout(plan_id, request_id),
                self._premium_order_created
            )

        def _premium_order_created(self, result, error):
            if error:
                self._set_status("Payment order was not created: " + str(error))
                return
            self.premium_plan_area.clear_widgets()
            card = self._panel((0.08, 0.09, 0.23, 1), 15)
            card.add_widget(self._label("[b]SECURE ORDER CREATED[/b]", dp(30), "14sp", self.GOLD, True))
            card.add_widget(self._label(
                str(result.get("plan_name", "Premium plan")) + "\n" +
                "Amount: ₹{:,.2f} {}".format(
                    int(result.get("amount_paise", 0)) / 100,
                    str(result.get("currency", "INR"))
                ) + "\nOrder reference: " + str(result.get("order_reference", "")),
                dp(88), "12sp", (1, 1, 1, 1)
            ))
            card.add_widget(self._label(
                "Continue in the official Razorpay checkout. AstroUltra never asks for your card number, UPI PIN or banking OTP. Premium access is activated only after server-side payment verification.",
                dp(100), "11sp", (0.92, 0.93, 1, 1)
            ))
            token = result.get("checkout_token")
            if not token:
                self._set_status("Secure checkout session was not returned. No payment has been collected.")
                return
            self.pending_checkout_url = self.api.base_url + "/billing/checkout-session/" + str(token)
            card.add_widget(self._button(
                "Open secure Razorpay checkout", self._open_premium_checkout
            ))
            card.add_widget(self._button(
                "I have completed payment — refresh access", self._refresh_premium, False
            ))
            self.premium_plan_area.add_widget(card)
            self._set_status("Secure checkout session created. Complete payment in Razorpay, then return here and refresh access.")
        
        def _open_premium_checkout(self, *_):
            url = getattr(self, "pending_checkout_url", "")
            if not url:
                self._set_status("No active checkout session. Create a new order first.")
                return
            try:
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                Intent = autoclass("android.content.Intent")
                Uri = autoclass("android.net.Uri")
                intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                PythonActivity.mActivity.startActivity(intent)
                self._set_status("Checkout opened in your browser. Complete payment there, then return to AstroUltra.")
                return
            except Exception:
                pass
            try:
                import webbrowser
                opened = webbrowser.open(url)
                self._set_status(
                    "Checkout opened in your browser. Complete payment there, then return to AstroUltra."
                    if opened else "Could not open the browser automatically. Please retry on a device with a browser installed."
                )
            except Exception:
                self._set_status("Could not open the browser. Please retry or use another supported device.")

        def _refresh_premium(self, *_):
            if not self.api or not self.api.token:
                self.show_page("login")
                return
            self._run_async(self.api.billing_plans, self._premium_plans_loaded)
            self._run_async(self.api.entitlements, self._premium_entitlements_loaded)

        def _profile_page(self):
            self._add_title("My profile", "Manage your basic account preferences.")
            self.display_name = self._input("Display name")
            self.timezone = self._input("Timezone (e.g. Asia/Kolkata)")
            self.locale = self._input("Language / locale (e.g. en)")
            self.timezone.text = "Asia/Kolkata"
            self.locale.text = "en"
            for widget in (self.display_name, self.timezone, self.locale):
                self.page.add_widget(widget)
            self.page.add_widget(self._button("Save profile", self._save_profile))
            self.page.add_widget(self._button("Back to dashboard", lambda *_: self.show_page("dashboard"), False))
            self._run_async(self.api.profile, self._fill_profile)

        def _fill_profile(self, profile, error):
            if error:
                self._set_status(str(error))
                return
            self.display_name.text = profile.get("display_name", "")
            self.timezone.text = profile.get("timezone", "Asia/Kolkata")
            self.locale.text = profile.get("locale", "en")

        def _save_profile(self, *_):
            values = (
                self.display_name.text.strip(),
                self.timezone.text.strip(),
                self.locale.text.strip()
            )
            self._run_async(
                lambda: self.api.update_profile(*values),
                lambda result, error: self._set_status(
                    str(error) if error else "Profile saved successfully."
                )
            )

        def _do_logout(self, *_):
            api = self.api
            def complete(_result, error):
                self.api = None
                self.customer_email = ""
                self.show_page("home")
                self._set_status(str(error) if error else "You have signed out.")
            if api:
                self._run_async(api.logout, complete)
            else:
                complete({}, None)

        def _admin_page(self):
            self._add_title("Administrator access", "Private admin sign-in. A code sent to your registered admin email is compulsory.")
            self.admin_api_base = self._input("Secure API address (https://api.example.com)")
            from os import getenv
            self.admin_api_base.text = getenv("ASTRO_API_BASE_URL", "")
            self.admin_password = self._input("Optional extra password (leave blank to skip)", password=True)
            self.page.add_widget(self.admin_api_base)
            self.page.add_widget(self.admin_password)
            self.page.add_widget(self._button("Send compulsory Admin email OTP", self._admin_request_otp))
            self.page.add_widget(self._button("Use recovery email instead", self._admin_request_recovery, False))
            self.page.add_widget(self._label(
                "Email OTP is always required. The password is optional. Use the recovery email only if the primary Admin mailbox cannot receive the code.",
                dp(76), "12sp"
            ))
            self.page.add_widget(self._button("Back to home", lambda *_: self.show_page("home"), False))

        def _admin_request_otp(self, *_):
            try:
                from admin_api import AdminAPI
                api = AdminAPI(self.admin_api_base.text.strip())
            except Exception as exc:
                self._set_status(str(exc))
                return
            password = self.admin_password.text.strip() if hasattr(self, "admin_password") else ""
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.admin_api = api
                self.admin_auth_mode = "email"
                self.admin_challenge_id = result.get("challenge_id", "")
                self.show_page("admin_otp")
                self._set_status("Admin email OTP sent. Enter the six-digit code to continue.")
            self._run_async(lambda: api.login(password or None), complete)

        def _admin_request_recovery(self, *_):
            try:
                from admin_api import AdminAPI
                api = AdminAPI(self.admin_api_base.text.strip())
            except Exception as exc:
                self._set_status(str(exc))
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.admin_api = api
                self.admin_auth_mode = "recovery"
                self.admin_challenge_id = result.get("challenge_id", "")
                self.show_page("admin_otp")
                self._set_status("Recovery OTP sent to the configured recovery mailbox.")
            self._run_async(api.request_recovery_otp, complete)

        def _admin_otp_page(self):
            recovery = getattr(self, "admin_auth_mode", "email") == "recovery"
            destination = "recovery email" if recovery else "primary Admin email"
            self._add_title("Admin verification", "Enter the six-digit, time-limited code sent to your " + destination + ".")
            self.admin_otp_input = self._input("6-digit Admin OTP")
            self.page.add_widget(self.admin_otp_input)
            self.page.add_widget(self._button("Verify OTP and open dashboard", self._admin_verify_otp))
            self.page.add_widget(self._button("Back to Admin sign-in", lambda *_: self.show_page("admin"), False))

        def _admin_verify_otp(self, *_):
            code = self.admin_otp_input.text.strip()
            if len(code) != 6 or not code.isdigit():
                self._set_status("Enter the six-digit verification code.")
                return
            if not self.admin_api or not self.admin_challenge_id:
                self._set_status("Your verification request has expired. Start Admin sign-in again.")
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.admin_api.token = result.get("access_token")
                self.show_page("admin_dashboard")
                self._set_status("Administrator access verified.")
            if getattr(self, "admin_auth_mode", "email") == "recovery":
                operation = lambda: self.admin_api.verify_recovery_email(self.admin_challenge_id, code)
            else:
                operation = lambda: self.admin_api.verify_email(self.admin_challenge_id, code)
            self._run_async(operation, complete)

        def _admin_dashboard_page(self):
            self._add_title("Command centre", "Private operations workspace · protected administrator session.")
            secure = self._panel((0.08, 0.09, 0.23, 1), 14)
            secure.add_widget(self._label("[b]SECURE ADMIN SESSION[/b]", dp(30), "13sp", self.GOLD, True))
            secure.add_widget(self._label(
                "Administrator identity remains hidden. Email OTP verification and automatic session expiry are enforced.",
                dp(54), "12sp", (0.9, 0.91, 1, 1)
            ))
            self.page.add_widget(secure)
            self._section_heading("Operations")
            self._feature_tile("Customer management", "Review accounts, status and access.", "admin_customers")
            self._feature_tile("Payments & plans", "Review Razorpay configuration and checkout controls.", "admin_billing", False)
            self._feature_tile("Destini content studio", "Moderate FAQs and manage assistant knowledge.", "admin_bot_training")
            self._feature_tile("Consultation desk", "Review wellness consultation requests.", "admin_wellness", False)
            self.page.add_widget(self._button("Refresh payment status", self._admin_billing_status, False))
            self.page.add_widget(self._button("Sign out of Admin", self._admin_logout, False))

        def _destini_page(self):
            self._add_title("✦ Destini Designer", "Your conversational astrology companion · English · বাংলা · हिन्दी")
            language_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
            for code in LANGUAGES:
                language_row.add_widget(self._button(
                    LANGUAGE_NAMES[code],
                    lambda *_args, selected=code: self._destini_set_language(selected),
                    code == self.destini_language
                ))
            self.page.add_widget(language_row)
            self.destini_question_input = self._input(
                "Ask anything about astrology, relationships, career, or your birth chart…",
                multiline=True
            )
            self.destini_question_input.height = dp(88)
            self.page.add_widget(self.destini_question_input)
            self.page.add_widget(self._button("Send to Destini Designer", self._destini_ask))
            self.destini_answer_label = self._label(
                "Namaste! Sign in to use cloud AI conversations and sync your chat history across devices. Guest mode uses the built-in FAQ guide.",
                dp(220), "14sp"
            )
            self.page.add_widget(self.destini_answer_label)
            self.page.add_widget(self._label("Suggested questions", dp(32), "15sp", self.GOLD))
            self.destini_suggestions_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(5)
            )
            self.destini_suggestions_box.bind(
                minimum_height=self.destini_suggestions_box.setter("height")
            )
            self.page.add_widget(self.destini_suggestions_box)
            self._destini_refresh_suggestions()
            if self.api and self.api.token:
                self.page.add_widget(self._button("My synchronized conversations", self._destini_load_chats, False))
            self.page.add_widget(self._label(
                "Cloud chat privacy: signed-in conversations are saved to your account and sent to the configured AI provider to generate replies. Do not share passwords, OTPs, bank details or other sensitive information.",
                dp(72), "11sp", (0.45, 0.25, 0.32, 1)
            ))
            self.page.add_widget(self._label(
                "Astrology is a traditional reflective practice, not guaranteed prediction. Destini does not replace qualified medical, legal or financial advice.",
                dp(66), "11sp"
            ))

        def _destini_set_language(self, language):
            self.destini_language = language if language in LANGUAGES else "en"
            self.show_page("destini")

        def _destini_refresh_suggestions(self, suggestions=None):
            if not hasattr(self, "destini_suggestions_box"):
                return
            self.destini_suggestions_box.clear_widgets()
            items = suggestions or self.destini.suggestions(self.destini_language, 5)
            for question in items[:5]:
                self.destini_suggestions_box.add_widget(self._button(
                    question,
                    lambda *_args, value=question: self._destini_use_suggestion(value),
                    False
                ))

        def _destini_use_suggestion(self, question):
            self.destini_question_input.text = question
            self._destini_ask()

        def _destini_ask(self, *_):
            question = self.destini_question_input.text.strip()
            if not question:
                self.destini_answer_label.text = {
                    "en": "Please type a question first.",
                    "bn": "প্রথমে একটি প্রশ্ন লিখুন।",
                    "hi": "कृपया पहले अपना प्रश्न লিখুন।"
                }[self.destini_language]
                return
            if self.api and self.api.token:
                self._run_async(
                    lambda: self.api.destini_chat(
                        question, self.destini_language, self.destini_conversation_id
                    ),
                    self._destini_chat_complete
                )
                return
            result = self.destini.answer(question, self.destini_language)
            prefix = "✦ " + result.get("category", "Destini Designer") + "\n\n" if result.get("matched") else "✦ Destini Designer · Guest FAQ\n\n"
            self.destini_answer_label.text = prefix + result["answer"]
            self._destini_refresh_suggestions(result.get("suggestions"))

        def _destini_chat_complete(self, result, error):
            if error:
                self.destini_answer_label.text = "Cloud chat unavailable: " + str(error)
                return
            self.destini_conversation_id = result.get("conversation_id", self.destini_conversation_id)
            self.destini_answer_label.text = "✦ Destini Designer · Cloud AI\n\n" + result.get("answer", "")
            self.destini_question_input.text = ""

        def _destini_load_chats(self, *_):
            if not self.api or not self.api.token:
                self._set_status("Sign in to view synchronized conversations.")
                return
            self._run_async(self.api.destini_conversations, self._destini_chats_loaded)

        def _destini_chats_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            self.destini_chats_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(5)
            )
            self.destini_chats_box.bind(
                minimum_height=self.destini_chats_box.setter("height")
            )
            for item in result.get("items", []):
                chat_row = BoxLayout(
                    orientation="horizontal", size_hint_y=None,
                    height=dp(48), spacing=dp(5)
                )
                chat_row.add_widget(self._button(
                    (item.get("title") or "Destini conversation")[:72],
                    lambda *_args, cid=item["id"]: self._destini_open_chat(cid),
                    False
                ))
                delete_button = self._button(
                    "Delete", lambda *_args, cid=item["id"]: self._destini_delete_chat(cid),
                    False
                )
                delete_button.background_color = (0.62, 0.22, 0.40, 1)
                chat_row.add_widget(delete_button)
                self.destini_chats_box.add_widget(chat_row)
            self.page.add_widget(self._label("Your cloud conversations", dp(32), "14sp", self.GOLD))
            self.page.add_widget(self.destini_chats_box)
            self._set_status("Cloud conversations synchronized.")

        def _destini_delete_chat(self, conversation_id):
            if not self.api or not self.api.token:
                return
            if self.destini_delete_candidate != conversation_id:
                self.destini_delete_candidate = conversation_id
                self._set_status("Tap Delete again to confirm permanent removal of this conversation.")
                return
            self.destini_delete_candidate = None
            self._run_async(
                lambda: self.api.delete_destini_conversation(conversation_id),
                self._destini_delete_chat_complete
            )

        def _destini_delete_chat_complete(self, result, error):
            if error:
                self._set_status("Could not delete conversation: " + str(error))
                return
            self.destini_conversation_id = ""
            self._set_status("Conversation deleted from your cloud account.")
            self._destini_load_chats()

        def _destini_open_chat(self, conversation_id):
            self._run_async(
                lambda: self.api.destini_conversation(conversation_id),
                self._destini_chat_loaded
            )

        def _destini_chat_loaded(self, result, error):
            if error:
                self._set_status(str(error))
                return
            self.destini_conversation_id = result.get("conversation_id", "")
            lines = []
            for item in result.get("messages", [])[-8:]:
                speaker = "You" if item["role"] == "user" else "Destini"
                lines.append(speaker + ": " + item["content"])
            self.destini_answer_label.text = "\n\n".join(lines)
            self._set_status("Conversation restored from your cloud account.")

        def _remedy_page(self, kind):
            if kind == "yantra":
                self._add_title("✧ Yantra Remedy", "Traditional sacred geometry and symbolic focus")
                self.page.add_widget(self._label(
                    "Yantras are geometric designs used in some Hindu spiritual traditions as aids for meditation, devotion and focused intention. Different traditions associate different yantras with particular deities or symbolic themes.",
                    dp(150), "15sp"
                ))
                self.page.add_widget(self._label(
                    "Explore respectfully: learn the tradition and meaning, use a yantra as a personal contemplative practice if it is meaningful to you, and avoid claims that a diagram guarantees wealth, health, marriage or protection.",
                    dp(125), "14sp", (0.02, 0.48, 0.55, 1)
                ))
            else:
                self._add_title("ॐ Mantra Remedy", "Traditional sound, prayer and mindful repetition")
                self.page.add_widget(self._label(
                    "Mantras are sacred words, syllables or verses repeated in particular spiritual traditions. People may use them for prayer, meditation, devotion or calming attention. Pronunciation, initiation and practice guidance can vary by lineage.",
                    dp(150), "15sp"
                ))
                self.page.add_widget(self._label(
                    "Choose practices freely and respectfully. A mantra is not a guaranteed cure or a substitute for medical care, practical action or professional support. No one should pressure you to pay for a ritual or promise certain results.",
                    dp(125), "14sp", (0.62, 0.22, 0.40, 1)
                ))
            self.page.add_widget(self._button(
                "Ask Destini Designer about " + ("Yantras" if kind == "yantra" else "Mantras"),
                lambda *_: self.show_page("destini")
            ))

        def _admin_bot_training_page(self):
            self._add_title("Destini Designer · Training", "Review unanswered questions and approve new multilingual FAQs.")
            pending = self.destini.pending_questions(30)
            self.page.add_widget(self._label(
                str(len(pending)) + " unanswered question(s) awaiting review on this device.",
                dp(42), "13sp", self.PURPLE
            ))
            self.destini_pending_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(5)
            )
            self.destini_pending_box.bind(
                minimum_height=self.destini_pending_box.setter("height")
            )
            for item in pending:
                self.destini_pending_box.add_widget(self._button(
                    "[" + item["language"].upper() + "] " + item["question"],
                    lambda *_args, row=item: self._destini_select_pending(row),
                    False
                ))
            self.page.add_widget(self.destini_pending_box)
            self.page.add_widget(self._label("Shared cloud moderation queue", dp(34), "14sp", (0.02, 0.48, 0.55, 1)))
            self.destini_cloud_pending_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(5)
            )
            self.destini_cloud_pending_box.bind(
                minimum_height=self.destini_cloud_pending_box.setter("height")
            )
            self.page.add_widget(self.destini_cloud_pending_box)
            self.destini_cloud_pending_selected_id = None
            self.page.add_widget(self._label("Recent moderation audit", dp(32), "14sp", (0.62, 0.22, 0.40, 1)))
            self.destini_audit_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(4)
            )
            self.destini_audit_box.bind(
                minimum_height=self.destini_audit_box.setter("height")
            )
            self.page.add_widget(self.destini_audit_box)
            if self.admin_api and self.admin_api.token:
                self._admin_load_cloud_destini_pending()
                self._admin_load_destini_audit()
            self.page.add_widget(self._label("Question in all three languages", dp(34), "14sp", self.GOLD))
            self.destini_train_q_en = self._input("Question · English")
            self.destini_train_q_bn = self._input("প্রশ্ন · বাংলা")
            self.destini_train_q_hi = self._input("प्रश्न · हिन्दी")
            self.page.add_widget(self.destini_train_q_en)
            self.page.add_widget(self.destini_train_q_bn)
            self.page.add_widget(self.destini_train_q_hi)
            self.page.add_widget(self._label("Approved answer in all three languages", dp(34), "14sp", self.GOLD))
            self.destini_train_a_en = self._input("Answer · English", multiline=True)
            self.destini_train_a_bn = self._input("উত্তর · বাংলা", multiline=True)
            self.destini_train_a_hi = self._input("उत्तर · हिन्दी", multiline=True)
            for field in (self.destini_train_a_en, self.destini_train_a_bn, self.destini_train_a_hi):
                field.height = dp(100)
                self.page.add_widget(field)
            self.destini_pending_selected_id = None
            self.page.add_widget(self._button("Approve and add to Destini knowledge", self._destini_save_training))
            self.page.add_widget(self._button("Back to Admin Dashboard", lambda *_: self.show_page("admin_dashboard"), False))
            self.page.add_widget(self._label(
                "Training is moderated: review each shared question, verify its source, then approve or reject. Approved FAQs are stored centrally and synchronize across signed-in devices.",
                dp(80), "11sp"
            ))

        def _admin_load_cloud_destini_pending(self):
            if not self.admin_api or not self.admin_api.token:
                return
            self._run_async(
                lambda: self.admin_api.destini_pending("pending", 50),
                self._admin_cloud_destini_pending_loaded
            )

        def _admin_load_destini_audit(self):
            if not self.admin_api or not self.admin_api.token:
                return
            self._run_async(self.admin_api.destini_audit, self._admin_destini_audit_loaded)

        def _admin_destini_audit_loaded(self, result, error):
            if error:
                self._set_status("Moderation audit unavailable: " + str(error))
                return
            self.destini_audit_box.clear_widgets()
            for item in result.get("items", [])[:10]:
                self.destini_audit_box.add_widget(self._label(
                    "#" + str(item["pending_id"]) + " · " + item["decision"].upper()
                    + " · " + str(item["reviewer"]),
                    dp(28), "11sp", self.INK
                ))

        def _admin_cloud_destini_pending_loaded(self, result, error):
            if error:
                self._set_status("Cloud moderation queue unavailable: " + str(error))
                return
            self.destini_cloud_pending_box.clear_widgets()
            items = result.get("items", [])
            self.destini_cloud_pending_box.add_widget(self._label(
                str(len(items)) + " shared question(s) awaiting moderation.",
                dp(32), "12sp", (0.02, 0.48, 0.55, 1)
            ))
            for item in items:
                row = BoxLayout(
                    orientation="horizontal", size_hint_y=None,
                    height=dp(48), spacing=dp(5)
                )
                row.add_widget(self._button(
                    "[" + item["language"].upper() + "] " + item["question"][:90],
                    lambda *_args, selected=item: self._destini_select_cloud_pending(selected),
                    False
                ))
                reject = self._button(
                    "Reject", lambda *_args, selected=item: self._destini_reject_cloud_pending(selected["id"]),
                    False
                )
                reject.background_color = (0.62, 0.22, 0.40, 1)
                row.add_widget(reject)
                self.destini_cloud_pending_box.add_widget(row)

        def _destini_select_cloud_pending(self, item):
            self.destini_cloud_pending_selected_id = int(item["id"])
            self.destini_pending_selected_id = None
            target = {"en": self.destini_train_q_en, "bn": self.destini_train_q_bn, "hi": self.destini_train_q_hi}.get(item["language"], self.destini_train_q_en)
            target.text = item["question"]
            self._set_status("Shared question selected. Complete all translations and answers before approving.")

        def _destini_reject_cloud_pending(self, pending_id):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Administrator sign-in required.")
                return
            self._run_async(
                lambda: self.admin_api.review_destini_question(pending_id, "reject", note="Rejected by administrator"),
                self._destini_cloud_review_complete
            )

        def _destini_cloud_review_complete(self, result, error):
            if error:
                self._set_status("Moderation action failed: " + str(error))
                return
            self._set_status("Cloud FAQ moderation updated.")
            self._admin_load_cloud_destini_pending()
            self._admin_load_destini_audit()

        def _destini_select_pending(self, item):
            self.destini_pending_selected_id = item["id"]
            if item["language"] == "bn":
                self.destini_train_q_bn.text = item["question"]
            elif item["language"] == "hi":
                self.destini_train_q_hi.text = item["question"]
            else:
                self.destini_train_q_en.text = item["question"]
            self._set_status("Pending question selected. Complete all language versions and answers before approval.")

        def _destini_save_training(self, *_):
            questions = {
                "en": self.destini_train_q_en.text,
                "bn": self.destini_train_q_bn.text,
                "hi": self.destini_train_q_hi.text
            }
            answers = {
                "en": self.destini_train_a_en.text,
                "bn": self.destini_train_a_bn.text,
                "hi": self.destini_train_a_hi.text
            }
            if self.destini_cloud_pending_selected_id is not None:
                if not self.admin_api or not self.admin_api.token:
                    self._set_status("Administrator sign-in required.")
                    return
                self._run_async(
                    lambda: self.admin_api.review_destini_question(
                        self.destini_cloud_pending_selected_id,
                        "approve", questions, answers
                    ),
                    self._destini_cloud_review_complete
                )
                self.destini_cloud_pending_selected_id = None
                return
            try:
                self.destini.add_custom_faq(
                    questions, answers, self.destini_pending_selected_id
                )
            except ValueError as exc:
                self._set_status(str(exc))
                return
            self._set_status("Approved FAQ added to local guest knowledge.")
            self.show_page("admin_bot_training")

        def _admin_customers_page(self):
            self._add_title("Customer management", "Search accounts and manage access securely.")
            self.admin_customer_search = self._input("Search by email or display name")
            self.page.add_widget(self.admin_customer_search)
            filters = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(6))
            for label, status in (("All", "all"), ("Active", "active"), ("Suspended", "suspended")):
                filters.add_widget(self._button(
                    label,
                    lambda *_args, selected=status: self._admin_load_customers(selected),
                    False
                ))
            self.page.add_widget(filters)
            self.admin_customer_results = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(6)
            )
            self.admin_customer_results.bind(
                minimum_height=self.admin_customer_results.setter("height")
            )
            self.page.add_widget(self.admin_customer_results)
            self.page.add_widget(self._button("Search customers", lambda *_: self._admin_load_customers(), True))
            self.page.add_widget(self._button("Back to Admin Dashboard", lambda *_: self.show_page("admin_dashboard"), False))
            self._admin_load_customers("all")

        def _admin_load_customers(self, status=None, *_):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Please verify Admin OTP again.")
                self.show_page("admin")
                return
            if status:
                self.admin_customer_status = status
            selected = getattr(self, "admin_customer_status", "all")
            search = self.admin_customer_search.text if hasattr(self, "admin_customer_search") else ""
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self.admin_customer_results.clear_widgets()
                items = result.get("items", [])
                self.admin_customer_results.add_widget(self._label(
                    str(result.get("total", 0)) + " matching customer account(s)",
                    dp(34), "13sp", self.PURPLE
                ))
                if not items:
                    self.admin_customer_results.add_widget(self._label(
                        "No customers found.", dp(42), "13sp"
                    ))
                for customer in items:
                    customer_id = int(customer.get("id", 0))
                    title = customer.get("display_name") or customer.get("email") or "Customer"
                    status_text = str(customer.get("status", "unknown")).upper()
                    self.admin_customer_results.add_widget(self._button(
                        str(title) + " · " + status_text + " · #" + str(customer_id),
                        lambda *_args, cid=customer_id: self._admin_open_customer(cid),
                        False
                    ))
                self._set_status("Customer list refreshed.")
            self._run_async(
                lambda: self.admin_api.list_customers(search, selected, 50, 0),
                complete
            )

        def _admin_open_customer(self, customer_id):
            self.admin_selected_customer_id = int(customer_id)
            self.show_page("admin_customer_detail")

        def _admin_customer_detail_page(self):
            self._add_title("Customer details", "Review account status before taking action.")
            self.admin_customer_detail_summary = self._label("Loading customer details…", dp(130), "13sp")
            self.page.add_widget(self.admin_customer_detail_summary)
            self.admin_customer_action_box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(6)
            )
            self.admin_customer_action_box.bind(
                minimum_height=self.admin_customer_action_box.setter("height")
            )
            self.page.add_widget(self.admin_customer_action_box)
            self.page.add_widget(self._button(
                "Back to customer list", lambda *_: self.show_page("admin_customers"), False
            ))
            self._admin_load_customer_detail()

        def _admin_load_customer_detail(self):
            customer_id = getattr(self, "admin_selected_customer_id", 0)
            def complete(result, error):
                if error:
                    self.admin_customer_detail_summary.text = "Could not load customer: " + str(error)
                    self._set_status(str(error))
                    return
                self.admin_customer_detail_record = result
                fields = [
                    "Customer ID: " + str(result.get("id", "")),
                    "Email: " + str(result.get("email", "")),
                    "Display name: " + str(result.get("display_name") or "—"),
                    "Email verified: " + ("Yes" if result.get("email_verified") else "No"),
                    "Account status: " + str(result.get("status", "unknown")).upper(),
                    "Timezone: " + str(result.get("timezone") or "—"),
                    "Locale: " + str(result.get("locale") or "—"),
                    "Created (UTC timestamp): " + str(result.get("created", "")),
                ]
                self.admin_customer_detail_summary.text = "\n".join(fields)
                self.admin_customer_action_box.clear_widgets()
                status = result.get("status")
                if status == "suspended":
                    self.admin_customer_action_box.add_widget(self._button(
                        "Reactivate customer",
                        lambda *_: self._admin_confirm_customer_action("reactivate")
                    ))
                else:
                    self.admin_customer_action_box.add_widget(self._button(
                        "Suspend customer",
                        lambda *_: self._admin_confirm_customer_action("suspend")
                    ))
                self.admin_customer_action_box.add_widget(self._button(
                    "Revoke all customer sessions",
                    lambda *_: self._admin_confirm_customer_action("revoke"),
                    False
                ))
            self._run_async(lambda: self.admin_api.customer_detail(customer_id), complete)

        def _admin_confirm_customer_action(self, action):
            self.admin_pending_customer_action = action
            labels = {
                "suspend": "Confirm suspension: this blocks customer access and revokes sessions.",
                "reactivate": "Confirm reactivation: the customer can sign in again.",
                "revoke": "Confirm revocation of all active customer sessions."
            }
            self.admin_customer_action_box.clear_widgets()
            self.admin_customer_action_box.add_widget(self._label(
                labels[action], dp(66), "13sp"
            ))
            self.admin_customer_action_box.add_widget(self._button(
                "Confirm " + action.upper(),
                self._admin_execute_customer_action
            ))
            self.admin_customer_action_box.add_widget(self._button(
                "Cancel",
                lambda *_: self._admin_load_customer_detail(),
                False
            ))

        def _admin_execute_customer_action(self, *_):
            action = getattr(self, "admin_pending_customer_action", "")
            customer_id = getattr(self, "admin_selected_customer_id", 0)
            operations = {
                "suspend": self.admin_api.suspend_customer,
                "reactivate": self.admin_api.reactivate_customer,
                "revoke": self.admin_api.revoke_customer_sessions,
            }
            if action not in operations:
                self._set_status("No valid customer action is pending.")
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    self._admin_load_customer_detail()
                    return
                self._set_status("Customer action completed: " + action + ".")
                self._admin_load_customer_detail()
            self._run_async(lambda: operations[action](customer_id), complete)

        def _admin_billing_page(self):
            self._add_title("Payment controls", "Manage checkout availability. Provider secrets remain on the server.")
            self.admin_billing_summary = self._label("Loading secure payment configuration…", dp(150), "13sp")
            self.page.add_widget(self.admin_billing_summary)
            self.page.add_widget(self._button("Refresh configuration", self._admin_billing_status, False))
            self.admin_billing_actions = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(6)
            )
            self.admin_billing_actions.bind(
                minimum_height=self.admin_billing_actions.setter("height")
            )
            self.page.add_widget(self.admin_billing_actions)
            self.page.add_widget(self._button("Back to Admin Dashboard", lambda *_: self.show_page("admin_dashboard"), False))
            self._admin_billing_status()

        def _admin_billing_status(self, *_):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Please verify Admin OTP again.")
                self.show_page("admin")
                return
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    if hasattr(self, "admin_billing_summary"):
                        self.admin_billing_summary.text = "Could not load payment settings: " + str(error)
                    return
                plans = result.get("plans_configured", {})
                lines = [
                    "Gateway mode: " + str(result.get("mode", "unknown")).upper(),
                    "Customer checkout: " + ("ENABLED" if result.get("payments_enabled") else "DISABLED"),
                    "Key ID configured: " + ("Yes" if result.get("key_id_configured") else "No"),
                    "API secret configured: " + ("Yes" if result.get("key_secret_configured") else "No"),
                    "Webhook secret configured: " + ("Yes" if result.get("webhook_secret_configured") else "No"),
                    "Monthly plan configured: " + ("Yes" if plans.get("premium_monthly") else "No"),
                    "Annual plan configured: " + ("Yes" if plans.get("premium_annual") else "No"),
                    "Live merchant verification confirmed: " + ("Yes" if result.get("merchant_verification_confirmation") else "No"),
                    "Test activation ready: " + ("Yes" if result.get("ready_for_test_activation") else "No"),
                    "Live activation ready: " + ("Yes" if result.get("ready_for_live_activation") else "No"),
                    "",
                    "Add or rotate Razorpay secrets only in your hosting provider's secret manager. This screen never displays them."
                ]
                summary = "\n".join(lines)
                if hasattr(self, "admin_billing_summary"):
                    self.admin_billing_summary.text = summary
                if hasattr(self, "admin_billing_actions"):
                    self.admin_billing_actions.clear_widgets()
                    mode = result.get("mode")
                    if mode == "test":
                        self.admin_billing_actions.add_widget(self._button(
                            "Enable TEST payments",
                            lambda *_: self._admin_set_billing_activation(True, False)
                        ))
                    elif mode == "live":
                        self.admin_billing_actions.add_widget(self._button(
                            "Enable LIVE payments · confirm merchant and bank verified",
                            lambda *_: self._admin_set_billing_activation(True, True)
                        ))
                    self.admin_billing_actions.add_widget(self._button(
                        "Disable customer checkout",
                        lambda *_: self._admin_set_billing_activation(False, False),
                        False
                    ))
                self._set_status("Payment settings refreshed.")
            self._run_async(self.admin_api.billing_status, complete)

        def _admin_set_billing_activation(self, enabled, confirm_merchant_verified=False):
            if not self.admin_api or not self.admin_api.token:
                self._set_status("Please verify Admin OTP again.")
                self.show_page("admin")
                return
            if enabled and confirm_merchant_verified:
                self._set_status("You are attesting that Razorpay approved the live merchant account and verified its settlement bank account.")
            def complete(result, error):
                if error:
                    self._set_status(str(error))
                    return
                self._set_status("Customer checkout " + ("enabled" if result.get("payments_enabled") else "disabled") + ".")
                self._admin_billing_status()
            self._run_async(
                lambda: self.admin_api.set_billing_activation(enabled, confirm_merchant_verified),
                complete
            )

        def _admin_logout(self, *_):
            api = self.admin_api
            def complete(_result, error):
                self.admin_api = None
                self.admin_challenge_id = ""
                self.show_page("home")
                self._set_status(str(error) if error else "Admin session signed out.")
            if api and api.token:
                self._run_async(api.logout, complete)
            else:
                complete({}, None)

        def _guest_page(self):
            self._add_title("Free numerology tools", "These calculations run locally on this device.")
            self.name_input = self._input("Enter your name")
            self.date_input = self._input("Date of birth: DDMMYYYY")
            self.page.add_widget(self._label("Name numerology", dp(32), "16sp", self.PURPLE))
            self.page.add_widget(self.name_input)
            self.page.add_widget(self._button("Calculate name number", self.calculate_name))
            self.page.add_widget(self._label("Life path numerology", dp(32), "16sp", self.PURPLE))
            self.page.add_widget(self.date_input)
            self.page.add_widget(self._button("Calculate life path", self.calculate_date))
            self.result = self._label("Your result will appear here.", dp(70), "16sp", self.NAVY)
            self.page.add_widget(self.result)
            self.page.add_widget(self._label(
                "Guest calculations are not saved to an account.",
                dp(45), "12sp"
            ))

        def calculate_name(self, *_):
            name = self.name_input.text.strip()
            if not name:
                self.result.text = "Please enter a name."
                return
            self.result.text = "Name Number: " + str(name_number(name))

        def calculate_date(self, *_):
            result = life_path_number(self.date_input.text.strip())
            self.result.text = (
                "Life Path Number: " + str(result)
                if result is not None else "Enter a valid date in DDMMYYYY format."
            )

    AstroTrinityApp().run()


# =========================================================
# ENTRY POINT
# =========================================================

def run_host_app():
    """Run the shared Kivy UI on Android or a desktop host."""
    run_android()


if __name__ == "__main__":
    if os.getenv("ASTROTRINITY_SERVER", "").strip().lower() in (
        "1", "true", "yes"
    ):
        run_server()
    else:
        run_host_app()
