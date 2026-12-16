"""Super-admin controls for safe Razorpay activation.

Provider credentials remain runtime secrets. This module stores only an activation
flag and an explicit administrator attestation; it never stores bank details or keys.
"""
import os
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from billing import PLAN_DEFINITIONS, _plan_price, _db


def _mode_and_configuration():
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if key_id.startswith("rzp_test_"):
        mode = "test"
    elif key_id.startswith("rzp_live_"):
        mode = "live"
    else:
        mode = "not_configured"
    plans = {}
    for plan_id in PLAN_DEFINITIONS:
        try:
            plans[plan_id] = _plan_price(plan_id) is not None
        except HTTPException:
            plans[plan_id] = False
    return {
        "mode": mode,
        "key_id_configured": bool(key_id),
        "key_secret_configured": bool(key_secret),
        "webhook_secret_configured": bool(webhook_secret),
        "plans_configured": plans,
    }


def init_billing_admin_db():
    with _db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS billing_runtime_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS billing_admin_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event TEXT NOT NULL,
            mode TEXT NOT NULL,
            created INTEGER NOT NULL,
            detail TEXT NOT NULL DEFAULT ''
        );
        """)


def payments_enabled():
    init_billing_admin_db()
    with _db() as db:
        row = db.execute(
            "SELECT setting_value FROM billing_runtime_settings WHERE setting_key = 'razorpay_enabled'"
        ).fetchone()
    return bool(row and row["setting_value"] == "1")


class ActivationRequest(BaseModel):
    enabled: bool
    confirm_merchant_verified: bool = False


def create_billing_admin_router(validate_admin_session):
    init_billing_admin_db()
    router = APIRouter(prefix="/admin/billing/razorpay", tags=["admin-billing"])

    def authorize(authorization):
        if not authorization:
            raise HTTPException(status_code=401, detail="Administrator authentication required.")
        try:
            validate_admin_session(authorization)
        except Exception:
            raise HTTPException(status_code=401, detail="Invalid administrator session.")

    def snapshot():
        config = _mode_and_configuration()
        config["payments_enabled"] = payments_enabled()
        config["merchant_verification_confirmation"] = False
        with _db() as db:
            row = db.execute(
                "SELECT setting_value FROM billing_runtime_settings WHERE setting_key = 'merchant_verified_confirmed'"
            ).fetchone()
            config["merchant_verification_confirmation"] = bool(row and row["setting_value"] == "1")
        config["ready_for_test_activation"] = (
            config["mode"] == "test" and config["key_secret_configured"]
            and config["webhook_secret_configured"]
            and any(config["plans_configured"].values())
        )
        config["ready_for_live_activation"] = (
            config["mode"] == "live" and config["key_secret_configured"]
            and config["webhook_secret_configured"]
            and any(config["plans_configured"].values())
            and config["merchant_verification_confirmation"]
        )
        return config

    @router.get("")
    def get_status(authorization: str = Header(default="")):
        authorize(authorization)
        return snapshot()

    @router.post("/activation")
    def set_activation(data: ActivationRequest, authorization: str = Header(default="")):
        authorize(authorization)
        config = _mode_and_configuration()
        if data.enabled:
            if config["mode"] == "not_configured":
                raise HTTPException(status_code=409, detail="Configure a valid Razorpay test or live Key ID first.")
            if not config["key_secret_configured"] or not config["webhook_secret_configured"]:
                raise HTTPException(status_code=409, detail="Configure the Razorpay API secret and webhook secret first.")
            if not any(config["plans_configured"].values()):
                raise HTTPException(status_code=409, detail="Configure at least one valid premium plan price first.")
            if config["mode"] == "live" and not data.confirm_merchant_verified:
                raise HTTPException(status_code=409, detail="Confirm that Razorpay has approved the merchant account and verified its settlement bank account.")
        now = int(time.time())
        verified = bool(data.enabled and config["mode"] == "live" and data.confirm_merchant_verified)
        with _db() as db:
            db.execute(
                """INSERT INTO billing_runtime_settings(setting_key, setting_value, updated)
                   VALUES ('razorpay_enabled', ?, ?)
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value, updated=excluded.updated""",
                ("1" if data.enabled else "0", now)
            )
            db.execute(
                """INSERT INTO billing_runtime_settings(setting_key, setting_value, updated)
                   VALUES ('merchant_verified_confirmed', ?, ?)
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value, updated=excluded.updated""",
                ("1" if verified else "0", now)
            )
            db.execute(
                "INSERT INTO billing_admin_audit(event, mode, created, detail) VALUES (?, ?, ?, ?)",
                ("payments_enabled" if data.enabled else "payments_disabled",
                 config["mode"], now, "admin activation switch")
            )
        return snapshot()

    return router
