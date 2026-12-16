"""Super-admin customer management API for AstroTrinity Ultra.

This module reuses the customer database and delegates administrator session
validation to the existing admin authentication implementation.
"""
import os
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

ROLE_PERMISSIONS = {
    "super_admin": frozenset({
        "customers.read", "customers.manage", "audit.read"
    })
}


def _db_path():
    data_dir = Path(os.getenv(
        "ASTRO_DATA_DIR", str(Path.home() / ".astrotrinity_ultra")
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


def init_customer_management_db():
    """Apply additive, backward-compatible customer profile/audit migrations."""
    with _db() as db:
        columns = {
            row["name"] for row in db.execute("PRAGMA table_info(customers)")
        }
        if "display_name" not in columns:
            db.execute("ALTER TABLE customers ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
        if "timezone" not in columns:
            db.execute("ALTER TABLE customers ADD COLUMN timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata'")
        if "locale" not in columns:
            db.execute("ALTER TABLE customers ADD COLUMN locale TEXT NOT NULL DEFAULT 'en'")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS customer_admin_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_role TEXT NOT NULL,
            event TEXT NOT NULL,
            customer_id INTEGER,
            created INTEGER NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        );
        CREATE INDEX IF NOT EXISTS idx_customer_admin_audit_created
        ON customer_admin_audit(created);
        CREATE INDEX IF NOT EXISTS idx_customer_admin_audit_customer
        ON customer_admin_audit(customer_id, created);
        """)


def _authorize(validator, authorization, permission):
    if not authorization:
        raise HTTPException(status_code=401, detail="Administrator authentication required.")
    try:
        validator(authorization)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid administrator session.")
    if permission not in ROLE_PERMISSIONS["super_admin"]:
        raise HTTPException(status_code=403, detail="Permission denied.")


def _audit(event, customer_id=None, detail=""):
    with _db() as db:
        db.execute(
            """INSERT INTO customer_admin_audit
               (actor_role, event, customer_id, created, detail)
               VALUES ('super_admin', ?, ?, ?, ?)""",
            (event[:80], customer_id, int(time.time()), detail[:240])
        )


class ProfileUpdate(BaseModel):
    display_name: str = Field(default="", max_length=80)
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    locale: str = Field(default="en", min_length=2, max_length=12)


def create_customer_profile_router(validate_customer_session):
    init_customer_management_db()
    router = APIRouter(prefix="/customer/profile", tags=["customer-profile"])

    @router.get("")
    def get_profile(authorization: str = Header(default="")):
        _, customer = validate_customer_session(authorization)
        with _db() as db:
            row = db.execute(
                "SELECT id, email, display_name, timezone, locale, created FROM customers WHERE id = ?",
                (customer["customer_id"],)
            ).fetchone()
        return dict(row)

    @router.patch("")
    def update_profile(data: ProfileUpdate, authorization: str = Header(default="")):
        _, customer = validate_customer_session(authorization)
        display_name = data.display_name.strip()
        timezone = data.timezone.strip()
        locale = data.locale.strip().lower()
        if not timezone or not locale:
            raise HTTPException(status_code=422, detail="Timezone and locale are required.")
        with _db() as db:
            db.execute(
                """UPDATE customers SET display_name = ?, timezone = ?, locale = ?, updated = ?
                   WHERE id = ?""",
                (display_name, timezone, locale, int(time.time()), customer["customer_id"])
            )
            row = db.execute(
                "SELECT id, email, display_name, timezone, locale, created FROM customers WHERE id = ?",
                (customer["customer_id"],)
            ).fetchone()
        return dict(row)

    return router


def create_customer_admin_router(validate_admin_session):
    init_customer_management_db()
    router = APIRouter(prefix="/admin/customers", tags=["admin-customer-management"])

    @router.get("")
    def list_customers(
        search: str = Query(default="", max_length=254),
        status: str = Query(default="all", pattern="^(all|active|suspended)$"),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0, le=1000000),
        authorization: str = Header(default="")
    ):
        _authorize(validate_admin_session, authorization, "customers.read")
        clauses, values = [], []
        if search.strip():
            term = "%" + search.strip().lower() + "%"
            clauses.append("(lower(email) LIKE ? OR lower(display_name) LIKE ?)")
            values.extend([term, term])
        if status != "all":
            clauses.append("status = ?")
            values.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with _db() as db:
            total = db.execute("SELECT COUNT(*) FROM customers" + where, values).fetchone()[0]
            rows = db.execute(
                """SELECT id, email, display_name, email_verified, status, created, updated
                   FROM customers""" + where + " ORDER BY created DESC LIMIT ? OFFSET ?",
                values + [limit, offset]
            ).fetchall()
        return {"items": [dict(row) for row in rows], "total": total,
                "limit": limit, "offset": offset}

    @router.get("/{customer_id}")
    def get_customer(customer_id: int, authorization: str = Header(default="")):
        _authorize(validate_admin_session, authorization, "customers.read")
        with _db() as db:
            row = db.execute(
                """SELECT id, email, display_name, timezone, locale, email_verified,
                          status, created, updated
                   FROM customers WHERE id = ?""",
                (customer_id,)
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Customer not found.")
        return dict(row)

    @router.post("/{customer_id}/suspend")
    def suspend_customer(customer_id: int, authorization: str = Header(default="")):
        _authorize(validate_admin_session, authorization, "customers.manage")
        with _db() as db:
            row = db.execute("SELECT id, status FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Customer not found.")
            if row["status"] != "suspended":
                db.execute(
                    "UPDATE customers SET status = 'suspended', updated = ? WHERE id = ?",
                    (int(time.time()), customer_id)
                )
                db.execute(
                    "UPDATE customer_sessions SET revoked = 1 WHERE customer_id = ?",
                    (customer_id,)
                )
        _audit("customer_suspended", customer_id)
        return {"status": "suspended", "customer_id": customer_id, "sessions_revoked": True}

    @router.post("/{customer_id}/reactivate")
    def reactivate_customer(customer_id: int, authorization: str = Header(default="")):
        _authorize(validate_admin_session, authorization, "customers.manage")
        with _db() as db:
            row = db.execute("SELECT id FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Customer not found.")
            db.execute(
                "UPDATE customers SET status = 'active', updated = ? WHERE id = ?",
                (int(time.time()), customer_id)
            )
        _audit("customer_reactivated", customer_id)
        return {"status": "active", "customer_id": customer_id}

    @router.post("/{customer_id}/revoke-sessions")
    def revoke_sessions(customer_id: int, authorization: str = Header(default="")):
        _authorize(validate_admin_session, authorization, "customers.manage")
        with _db() as db:
            row = db.execute("SELECT id FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Customer not found.")
            cursor = db.execute(
                "UPDATE customer_sessions SET revoked = 1 WHERE customer_id = ? AND revoked = 0",
                (customer_id,)
            )
            count = cursor.rowcount
        _audit("customer_sessions_revoked", customer_id, f"count={count}")
        return {"status": "sessions_revoked", "customer_id": customer_id, "revoked_count": count}

    return router


def create_customer_audit_router(validate_admin_session):
    init_customer_management_db()
    router = APIRouter(prefix="/admin/customer-audit", tags=["admin-audit"])

    @router.get("")
    def list_audit(
        customer_id: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0, le=1000000),
        authorization: str = Header(default="")
    ):
        _authorize(validate_admin_session, authorization, "audit.read")
        where = " WHERE customer_id = ?" if customer_id else ""
        params = [customer_id] if customer_id else []
        with _db() as db:
            rows = db.execute(
                """SELECT id, actor_role, event, customer_id, created, detail
                   FROM customer_admin_audit""" + where +
                " ORDER BY created DESC, id DESC LIMIT ? OFFSET ?",
                params + [limit, offset]
            ).fetchall()
        return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}

    return router
