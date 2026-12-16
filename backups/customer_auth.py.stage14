"""Customer authentication routes for AstroTrinity Ultra.

This module is deliberately separate from administrator authentication.
Customer passwords use Argon2id; email challenges and bearer sessions are
stored as hashes in the shared SQLite authentication database.
"""
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import time
from email.message import EmailMessage
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

CUSTOMER_OTP_TTL = 600
CUSTOMER_OTP_MAX_ATTEMPTS = 5
CUSTOMER_OTP_RESEND_SECONDS = 60
CUSTOMER_SESSION_IDLE_SECONDS = 7 * 24 * 60 * 60
CUSTOMER_SESSION_MAX_SECONDS = 30 * 24 * 60 * 60
CUSTOMER_LOGIN_MAX_FAILURES = 5
CUSTOMER_LOGIN_LOCK_SECONDS = 900
_PASSWORD_HASHER = PasswordHasher()


def _db_path():
    data_dir = Path(os.getenv(
        "ASTRO_DATA_DIR",
        str(Path.home() / ".astrotrinity_ultra")
    )).expanduser()
    return Path(os.getenv("ASTRO_DB_PATH", str(data_dir / "auth.db"))).expanduser()


def _db():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(str(path), timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        os.chmod(path.parent, 0o700)
        if path.exists():
            os.chmod(path, 0o600)
    except OSError:
        pass
    return db


def init_customer_auth_db():
    with _db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            email_verified INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created INTEGER NOT NULL,
            updated INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customer_email_challenges (
            id TEXT PRIMARY KEY,
            customer_id INTEGER,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            created INTEGER NOT NULL,
            expires INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        );

        CREATE INDEX IF NOT EXISTS idx_customer_challenge_email
        ON customer_email_challenges(email, purpose, created);

        CREATE TABLE IF NOT EXISTS customer_sessions (
            token_hash TEXT PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            created INTEGER NOT NULL,
            expires INTEGER NOT NULL,
            last_seen INTEGER NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        );

        CREATE INDEX IF NOT EXISTS idx_customer_session_customer
        ON customer_sessions(customer_id, expires);

        CREATE TABLE IF NOT EXISTS customer_login_limits (
            login_key TEXT PRIMARY KEY,
            failures INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER NOT NULL DEFAULT 0
        );
        """)


def normalize_email(email):
    value = str(email).strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("Enter a valid email address.")
    return value


def hash_customer_password(password):
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    if len(password) > 256:
        raise ValueError("Password is too long.")
    return _PASSWORD_HASHER.hash(password)


def verify_customer_password(encoded_hash, password):
    if not isinstance(password, str) or not password or len(password) > 256:
        return False
    try:
        return _PASSWORD_HASHER.verify(encoded_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def _otp_digest(challenge_id, purpose, code):
    pepper = os.getenv("ASTRO_CUSTOMER_OTP_PEPPER", "").strip()
    if len(pepper) < 32:
        raise RuntimeError("ASTRO_CUSTOMER_OTP_PEPPER must contain at least 32 characters.")
    message = f"{challenge_id}:{purpose}:{code}".encode("utf-8")
    return hmac.new(pepper.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _send_customer_code(email, code, purpose):
    subject = (
        "Verify your AstroTrinity Ultra account"
        if purpose == "verify"
        else "AstroTrinity Ultra password reset"
    )
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("ASTRO_SMTP_FROM", "").strip()
    message["To"] = email
    action = "verify your email address" if purpose == "verify" else "reset your password"
    message.set_content(
        f"Your AstroTrinity Ultra code to {action} is: {code}\n\n"
        "This code expires in ten minutes. Do not share it with anyone."
    )
    if not message["From"]:
        raise RuntimeError("ASTRO_SMTP_FROM is not configured.")
    host = os.getenv("ASTRO_SMTP_HOST", "").strip()
    username = os.getenv("ASTRO_SMTP_USERNAME", "").strip()
    password = os.getenv("ASTRO_SMTP_PASSWORD", "")
    if not host or not username or not password:
        raise RuntimeError("Customer email delivery is not configured.")
    port = int(os.getenv("ASTRO_SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)


def _create_customer_challenge(email, purpose, customer_id=None, deliver=True):
    now = int(time.time())
    challenge_id = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    digest = _otp_digest(challenge_id, purpose, code)

    with _db() as db:
        recent = db.execute(
            """SELECT created FROM customer_email_challenges
               WHERE email = ? AND purpose = ?
               ORDER BY created DESC LIMIT 1""",
            (email, purpose)
        ).fetchone()
        if recent and now - recent["created"] < CUSTOMER_OTP_RESEND_SECONDS:
            raise HTTPException(status_code=429, detail="Please wait before requesting another code.")
        db.execute(
            """UPDATE customer_email_challenges SET consumed = 1
               WHERE email = ? AND purpose = ? AND consumed = 0""",
            (email, purpose)
        )
        db.execute(
            """INSERT INTO customer_email_challenges
               (id, customer_id, email, purpose, otp_hash, created, expires, attempts, consumed)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)""",
            (challenge_id, customer_id, email, purpose, digest, now, now + CUSTOMER_OTP_TTL)
        )

    if deliver:
        try:
            _send_customer_code(email, code, purpose)
        except Exception:
            with _db() as db:
                db.execute(
                    "UPDATE customer_email_challenges SET consumed = 1 WHERE id = ?",
                    (challenge_id,)
                )
            raise
    return challenge_id


def _verify_customer_challenge(challenge_id, purpose, code):
    now = int(time.time())
    with _db() as db:
        row = db.execute(
            """SELECT * FROM customer_email_challenges
               WHERE id = ? AND purpose = ? AND consumed = 0""",
            (challenge_id, purpose)
        ).fetchone()
        if not row:
            return None
        if row["expires"] <= now or row["attempts"] >= CUSTOMER_OTP_MAX_ATTEMPTS:
            db.execute(
                "UPDATE customer_email_challenges SET consumed = 1 WHERE id = ?",
                (challenge_id,)
            )
            return None
        db.execute(
            "UPDATE customer_email_challenges SET attempts = attempts + 1 WHERE id = ?",
            (challenge_id,)
        )
        supplied = _otp_digest(challenge_id, purpose, code)
        if not hmac.compare_digest(supplied, row["otp_hash"]):
            return None
        db.execute(
            "UPDATE customer_email_challenges SET consumed = 1 WHERE id = ?",
            (challenge_id,)
        )
        return row["customer_id"]


def _login_key(email):
    return hashlib.sha256(email.encode("utf-8")).hexdigest()


def _login_locked(key):
    with _db() as db:
        row = db.execute(
            "SELECT locked_until FROM customer_login_limits WHERE login_key = ?",
            (key,)
        ).fetchone()
    return bool(row and row["locked_until"] > int(time.time()))


def _record_login_failure(key):
    now = int(time.time())
    with _db() as db:
        row = db.execute(
            "SELECT failures FROM customer_login_limits WHERE login_key = ?",
            (key,)
        ).fetchone()
        failures = (row["failures"] if row else 0) + 1
        locked_until = now + CUSTOMER_LOGIN_LOCK_SECONDS if failures >= CUSTOMER_LOGIN_MAX_FAILURES else 0
        db.execute(
            """INSERT INTO customer_login_limits(login_key, failures, locked_until)
               VALUES (?, ?, ?)
               ON CONFLICT(login_key) DO UPDATE SET
               failures = excluded.failures, locked_until = excluded.locked_until""",
            (key, failures, locked_until)
        )


def _clear_login_failures(key):
    with _db() as db:
        db.execute("DELETE FROM customer_login_limits WHERE login_key = ?", (key,))


def _create_customer_session(customer_id):
    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    with _db() as db:
        db.execute(
            """INSERT INTO customer_sessions
               (token_hash, customer_id, created, expires, last_seen, revoked)
               VALUES (?, ?, ?, ?, ?, 0)""",
            (token_hash, customer_id, now, now + CUSTOMER_SESSION_MAX_SECONDS, now)
        )
    return token


def _validate_customer_session(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Customer authentication required.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Invalid customer session.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    with _db() as db:
        row = db.execute(
            """SELECT s.*, c.email, c.status, c.email_verified
               FROM customer_sessions s JOIN customers c ON c.id = s.customer_id
               WHERE s.token_hash = ? AND s.revoked = 0""",
            (token_hash,)
        ).fetchone()
        if not row or row["status"] != "active" or not row["email_verified"]:
            raise HTTPException(status_code=401, detail="Invalid customer session.")
        if row["expires"] <= now or now - row["last_seen"] > CUSTOMER_SESSION_IDLE_SECONDS:
            db.execute("UPDATE customer_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
            raise HTTPException(status_code=401, detail="Customer session expired.")
        db.execute("UPDATE customer_sessions SET last_seen = ? WHERE token_hash = ?", (now, token_hash))
    return token_hash, row


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=256)


class VerifyEmailRequest(BaseModel):
    challenge_id: str = Field(min_length=20, max_length=200)
    code: str = Field(min_length=6, max_length=6)


class CustomerLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=256)

class ResendVerificationRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)



class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class ResetPasswordRequest(BaseModel):
    challenge_id: str = Field(min_length=20, max_length=200)
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=12, max_length=256)


def create_customer_router():
    init_customer_auth_db()
    router = APIRouter(prefix="/customer/auth", tags=["customer-auth"])

    @router.post("/register", status_code=202)
    def register(data: RegisterRequest):
        try:
            email = normalize_email(data.email)
            password_hash = hash_customer_password(data.password)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        now = int(time.time())
        with _db() as db:
            existing = db.execute("SELECT id FROM customers WHERE email = ?", (email,)).fetchone()
            if existing:
                return {"status": "verification_if_eligible_sent", "message": "If this address can be registered, a verification code will be sent."}
            cursor = db.execute(
                """INSERT INTO customers(email, password_hash, email_verified, status, created, updated)
                   VALUES (?, ?, 0, 'active', ?, ?)""",
                (email, password_hash, now, now)
            )
            customer_id = cursor.lastrowid
        try:
            challenge_id = _create_customer_challenge(email, "verify", customer_id)
        except HTTPException:
            raise
        except Exception:
            with _db() as db:
                db.execute("DELETE FROM customers WHERE id = ? AND email_verified = 0", (customer_id,))
            raise HTTPException(status_code=503, detail="Verification email could not be sent.")
        return {
            "status": "verification_sent",
            "challenge_id": challenge_id,
            "expires_in": CUSTOMER_OTP_TTL
        }

    @router.post("/resend-verification", status_code=202)
    def resend_verification(data: ResendVerificationRequest):
        try:
            email = normalize_email(data.email)
        except ValueError:
            email = "invalid-" + hashlib.sha256(str(data.email).encode("utf-8")).hexdigest() + "@invalid.local"
        with _db() as db:
            customer = db.execute(
                "SELECT id FROM customers WHERE email = ? AND email_verified = 0 AND status = 'active'",
                (email,)
            ).fetchone()
        try:
            challenge_id = _create_customer_challenge(
                email, "verify", customer["id"] if customer else None,
                deliver=bool(customer)
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Verification service is temporarily unavailable.")
        return {
            "status": "if_account_needs_verification_code_sent",
            "challenge_id": challenge_id,
            "expires_in": CUSTOMER_OTP_TTL
        }

    @router.post("/verify-email")
    def verify_email(data: VerifyEmailRequest):
        if not re.fullmatch(r"[0-9]{6}", data.code):
            raise HTTPException(status_code=422, detail="Code must contain exactly six digits.")
        customer_id = _verify_customer_challenge(data.challenge_id, "verify", data.code)
        if not customer_id:
            raise HTTPException(status_code=401, detail="Invalid or expired verification code.")
        with _db() as db:
            db.execute(
                "UPDATE customers SET email_verified = 1, updated = ? WHERE id = ?",
                (int(time.time()), customer_id)
            )
        return {"status": "email_verified", "message": "Your email address is verified. You can now sign in."}

    @router.post("/login")
    def login(data: CustomerLoginRequest):
        try:
            email = normalize_email(data.email)
        except ValueError:
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        key = _login_key(email)
        if _login_locked(key):
            raise HTTPException(status_code=429, detail="Sign-in temporarily locked.")
        with _db() as db:
            customer = db.execute("SELECT * FROM customers WHERE email = ?", (email,)).fetchone()
        valid = bool(customer and verify_customer_password(customer["password_hash"], data.password))
        if not valid or not customer or customer["status"] != "active":
            _record_login_failure(key)
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if not customer["email_verified"]:
            raise HTTPException(status_code=403, detail="Verify your email address before signing in.")
        _clear_login_failures(key)
        token = _create_customer_session(customer["id"])
        return {
            "status": "authenticated",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": CUSTOMER_SESSION_MAX_SECONDS,
            "idle_timeout_seconds": CUSTOMER_SESSION_IDLE_SECONDS
        }

    @router.get("/me")
    def me(authorization: str = Header(default="")):
        _, customer = _validate_customer_session(authorization)
        return {
            "authenticated": True,
            "customer_id": customer["customer_id"],
            "email": customer["email"],
            "role": "customer"
        }

    @router.post("/logout")
    def logout(authorization: str = Header(default="")):
        token_hash, _ = _validate_customer_session(authorization)
        with _db() as db:
            db.execute("UPDATE customer_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))
        return {"status": "logged_out"}

    @router.post("/forgot-password", status_code=202)
    def forgot_password(data: ForgotPasswordRequest):
        try:
            email = normalize_email(data.email)
        except ValueError:
            # Same outward response for malformed/unknown addresses.
            return {"status": "if_account_exists_code_sent"}
        with _db() as db:
            customer = db.execute(
                "SELECT id FROM customers WHERE email = ? AND email_verified = 1 AND status = 'active'",
                (email,)
            ).fetchone()
        try:
            challenge_id = _create_customer_challenge(
                email, "reset", customer["id"] if customer else None,
                deliver=bool(customer)
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Password recovery is temporarily unavailable.")
        # The challenge ID is returned uniformly; a challenge for an unknown
        # address has no linked customer and can never reset an account.
        return {
            "status": "if_account_exists_code_sent",
            "challenge_id": challenge_id,
            "expires_in": CUSTOMER_OTP_TTL
        }

    @router.delete("/account")
    def delete_account(
        data: DeleteAccountRequest,
        authorization: str = Header(default="")
    ):
        token_hash, session = _validate_customer_session(authorization)
        customer_id = session["customer_id"]
        with _db() as db:
            customer = db.execute(
                "SELECT email, password_hash FROM customers WHERE id = ?",
                (customer_id,)
            ).fetchone()
        if not customer or not verify_customer_password(customer["password_hash"], data.password):
            raise HTTPException(status_code= 401, detail="Password confirmation failed.")
        login_key = _login_key(customer["email"])
        with _db() as db:
            # Remove dependent authentication records before deleting the account.
            billing_tables = {
                row["name"] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            if "billing_orders" in billing_tables:
                # Preserve transaction records for accounting while detaching PII.
                db.execute(
                    "UPDATE billing_orders SET customer_id = NULL WHERE customer_id = ?",
                    (customer_id,)
                )
            if "customer_entitlements" in billing_tables:
                db.execute(
                    "UPDATE customer_entitlements SET status = 'revoked' WHERE customer_id = ?",
                    (customer_id,)
                )
            # Purge customer-owned wellness schedules, preferences and consultation requests.
            try:
                from wellness import purge_customer_data as purge_wellness_data
                purge_wellness_data(customer_id)
            except ImportError:
                pass
            # Purge customer-owned Destini cloud data as part of account deletion.
            try:
                from destini_cloud import purge_customer_data
                purge_customer_data(customer_id)
            except ImportError:
                pass
            db.execute("DELETE FROM customer_email_challenges WHERE customer_id = ?", (customer_id,))
            db.execute("DELETE FROM customer_sessions WHERE customer_id = ?", (customer_id,))
            # Retain audit history without retaining a direct customer foreign key.
            audit_table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'customer_admin_audit'"
            ).fetchone()
            if audit_table:
                db.execute(
                    "UPDATE customer_admin_audit SET customer_id = NULL, detail = 'account deleted' WHERE customer_id = ?",
                    (customer_id,)
                )
            db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
            db.execute("DELETE FROM customer_login_limits WHERE login_key = ?", (login_key,))
        return {"status": "account_deleted", "message": "Your account and active sessions have been deleted."}

    @router.post("/reset-password")
    def reset_password(data: ResetPasswordRequest):
        if not re.fullmatch(r"[0-9]{6}", data.code):
            raise HTTPException(status_code=422, detail="Code must contain exactly six digits.")
        customer_id = _verify_customer_challenge(data.challenge_id, "reset", data.code)
        if not customer_id:
            raise HTTPException(status_code=401, detail="Invalid or expired recovery code.")
        try:
            password_hash = hash_customer_password(data.new_password)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        now = int(time.time())
        with _db() as db:
            db.execute(
                "UPDATE customers SET password_hash = ?, updated = ? WHERE id = ?",
                (password_hash, now, customer_id)
            )
            db.execute(
                "UPDATE customer_sessions SET revoked = 1 WHERE customer_id = ?",
                (customer_id,)
            )
        return {"status": "password_reset", "message": "Password updated. Please sign in again."}

    return router
