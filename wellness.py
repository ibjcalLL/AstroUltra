"""Customer wellness planner: reminders, meditation music links and consultation requests."""
import json
import os
import re
import sqlite3
import time
import uuid
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, validator

DATA_DIR = Path(os.getenv("ASTRO_DATA_DIR", str(Path.home() / ".astrotrinity_ultra"))).expanduser()
DB_PATH = Path(os.getenv("WELLNESS_DB_PATH", str(DATA_DIR / "wellness.db"))).expanduser()
KINDS = {"yoga", "meditation", "music", "mantra"}


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(DB_PATH.parent, 0o700)
    except OSError:
        pass
    db = sqlite3.connect(str(DB_PATH), timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS wellness_reminders (
      id TEXT PRIMARY KEY, customer_id INTEGER NOT NULL, kind TEXT NOT NULL,
      title TEXT NOT NULL, local_time TEXT NOT NULL, timezone TEXT NOT NULL,
      days TEXT NOT NULL, duration_minutes INTEGER NOT NULL,
      enabled INTEGER NOT NULL DEFAULT 1, last_fired TEXT NOT NULL DEFAULT '',
      created INTEGER NOT NULL, updated INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_wellness_customer
      ON wellness_reminders(customer_id, enabled);
    CREATE TABLE IF NOT EXISTS wellness_preferences (
      customer_id INTEGER PRIMARY KEY, timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
      music_url TEXT NOT NULL DEFAULT '', updated INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS wellness_consultations (
      id TEXT PRIMARY KEY, customer_id INTEGER NOT NULL, topic TEXT NOT NULL,
      preferred_date TEXT NOT NULL, preferred_time TEXT NOT NULL,
      timezone TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'requested', created INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS wellness_admin_audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT, consultation_id TEXT NOT NULL,
      action TEXT NOT NULL, created INTEGER NOT NULL
    );
    """)
    return db


def _customer(authorization, validate):
    try:
        _, customer = validate(authorization)
        return int(customer["customer_id"])
    except Exception:
        raise HTTPException(status_code=401, detail="Please sign in to use your wellness dashboard.")


def _timezone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise ValueError("Choose a valid IANA timezone, such as Asia/Kolkata.")
    return value


class ReminderCreate(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=80)
    local_time: str
    timezone: str = "Asia/Kolkata"
    days: list[int] = Field(default_factory=lambda: list(range(7)))
    duration_minutes: int = Field(default=20, ge=1, le=180)
    enabled: bool = True

    @validator("kind")
    def valid_kind(cls, value):
        if value not in KINDS:
            raise ValueError("Reminder type must be yoga, meditation, music or mantra.")
        return value

    @validator("local_time")
    def valid_time(cls, value):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Time must use 24-hour HH:MM format.")
        return value

    @validator("timezone")
    def valid_zone(cls, value):
        return _timezone(value)

    @validator("days")
    def valid_days(cls, value):
        if not value or len(value) > 7 or any(type(day) is not int or day < 0 or day > 6 for day in value) or len(set(value)) != len(value):
            raise ValueError("Select one or more weekdays (0=Monday through 6=Sunday).")
        return sorted(value)


class ConsultationCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=100)
    preferred_date: str
    preferred_time: str
    timezone: str = "Asia/Kolkata"
    notes: str = Field(default="", max_length=1000)

    @validator("preferred_date")
    def valid_date(cls, value):
        try:
            selected = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Date must use YYYY-MM-DD format.")
        if selected < date.today():
            raise ValueError("Choose today or a future date.")
        return value

    @validator("preferred_time")
    def valid_time(cls, value):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Time must use 24-hour HH:MM format.")
        return value

    @validator("timezone")
    def valid_zone(cls, value):
        return _timezone(value)


class PreferencesUpdate(BaseModel):
    timezone: str = "Asia/Kolkata"
    music_url: str = Field(default="", max_length=1000)

    @validator("timezone")
    def valid_zone(cls, value):
        return _timezone(value)

    @validator("music_url")
    def valid_music_url(cls, value):
        value = value.strip()
        if value:
            parsed = urlsplit(value)
            if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError("Music link must be a valid HTTPS URL without embedded credentials.")
        return value


def create_wellness_router(validate_customer_session):
    router = APIRouter(prefix="/wellness", tags=["wellness"])

    @router.get("/dashboard")
    def dashboard(authorization: str = Header(default="")):
        customer_id = _customer(authorization, validate_customer_session)
        with _db() as db:
            reminders = db.execute(
                "SELECT * FROM wellness_reminders WHERE customer_id=? ORDER BY local_time, kind",
                (customer_id,)
            ).fetchall()
            consultations = db.execute(
                """SELECT id, topic, preferred_date, preferred_time, timezone, notes, status, created
                   FROM wellness_consultations WHERE customer_id=? ORDER BY created DESC LIMIT 20""",
                (customer_id,)
            ).fetchall()
            prefs = db.execute(
                "SELECT timezone, music_url FROM wellness_preferences WHERE customer_id=?",
                (customer_id,)
            ).fetchone()
        return {
            "timezone": prefs["timezone"] if prefs else "Asia/Kolkata",
            "music_url": prefs["music_url"] if prefs else "",
            "reminders": [
                {**dict(row), "days": json.loads(row["days"]), "enabled": bool(row["enabled"])}
                for row in reminders
            ],
            "consultations": [dict(row) for row in consultations],
        }

    @router.post("/reminders", status_code=201)
    def create_reminder(data: ReminderCreate, authorization: str = Header(default="")):
        customer_id = _customer(authorization, validate_customer_session)
        reminder_id, now = uuid.uuid4().hex, int(time.time())
        with _db() as db:
            db.execute(
                """INSERT INTO wellness_reminders
                   (id, customer_id, kind, title, local_time, timezone, days,
                    duration_minutes, enabled, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (reminder_id, customer_id, data.kind, data.title.strip(),
                 data.local_time, data.timezone, json.dumps(data.days),
                 data.duration_minutes, int(data.enabled), now, now)
            )
        return {"status": "created", "reminder_id": reminder_id}

    @router.delete("/reminders/{reminder_id}")
    def delete_reminder(reminder_id: str, authorization: str = Header(default="")):
        customer_id = _customer(authorization, validate_customer_session)
        with _db() as db:
            result = db.execute(
                "DELETE FROM wellness_reminders WHERE id=? AND customer_id=?",
                (reminder_id, customer_id)
            )
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        return {"status": "deleted"}

    @router.put("/preferences")
    def save_preferences(data: PreferencesUpdate, authorization: str = Header(default="")):
        customer_id = _customer(authorization, validate_customer_session)
        with _db() as db:
            db.execute(
                """INSERT INTO wellness_preferences(customer_id, timezone, music_url, updated)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(customer_id) DO UPDATE SET
                   timezone=excluded.timezone, music_url=excluded.music_url, updated=excluded.updated""",
                (customer_id, data.timezone, data.music_url, int(time.time()))
            )
        return {"status": "saved", "timezone": data.timezone, "music_url": data.music_url}

    @router.post("/consultations", status_code=201)
    def request_consultation(data: ConsultationCreate, authorization: str = Header(default="")):
        customer_id = _customer(authorization, validate_customer_session)
        request_id = uuid.uuid4().hex
        with _db() as db:
            db.execute(
                """INSERT INTO wellness_consultations
                   (id, customer_id, topic, preferred_date, preferred_time, timezone, notes, created)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (request_id, customer_id, data.topic.strip(), data.preferred_date,
                 data.preferred_time, data.timezone, data.notes.strip(), int(time.time()))
            )
        return {"status": "requested", "request_id": request_id,
                "message": "Your consultation request has been saved. A team member must confirm availability."}

    @router.get("/alerts/due")
    def due_alerts(authorization: str = Header(default="")):
        """Claim matching reminders once per local calendar day and minute."""
        customer_id = _customer(authorization, validate_customer_session)
        now_utc = datetime.now().timestamp()
        with _db() as db:
            rows = db.execute(
                "SELECT * FROM wellness_reminders WHERE customer_id=? AND enabled=1",
                (customer_id,)
            ).fetchall()
            due = []
            for row in rows:
                local_now = datetime.fromtimestamp(now_utc, ZoneInfo(row["timezone"]))
                stamp = local_now.strftime("%Y-%m-%d %H:%M")
                if (local_now.strftime("%H:%M") == row["local_time"]
                        and local_now.weekday() in json.loads(row["days"])
                        and row["last_fired"] != stamp):
                    db.execute(
                        "UPDATE wellness_reminders SET last_fired=?, updated=? WHERE id=?",
                        (stamp, int(now_utc), row["id"])
                    )
                    due.append({
                        "id": row["id"], "kind": row["kind"], "title": row["title"],
                        "duration_minutes": row["duration_minutes"],
                        "local_time": row["local_time"]
                    })
        return {"alerts": due}

    return router


def purge_customer_data(customer_id):
    with _db() as db:
        db.execute("DELETE FROM wellness_reminders WHERE customer_id=?", (int(customer_id),))
        db.execute("DELETE FROM wellness_preferences WHERE customer_id=?", (int(customer_id),))
        db.execute("DELETE FROM wellness_consultations WHERE customer_id=?", (int(customer_id),))


class ConsultationReview(BaseModel):
    status: str

    @validator("status")
    def valid_status(cls, value):
        if value not in {"confirmed", "declined"}:
            raise ValueError("Status must be confirmed or declined.")
        return value


def create_wellness_admin_router(validate_admin_session):
    router = APIRouter(prefix="/admin/wellness", tags=["wellness-admin"])

    def authorize(authorization):
        try:
            validate_admin_session(authorization)
        except Exception:
            raise HTTPException(status_code=401, detail="Administrator verification required.")

    @router.get("/consultations")
    def list_consultations(status: str = "requested", limit: int = 50,
                           authorization: str = Header(default="")):
        authorize(authorization)
        if status not in {"requested", "confirmed", "declined", "all"}:
            raise HTTPException(status_code=422, detail="Invalid consultation status.")
        limit = max(1, min(int(limit), 100))
        query = """SELECT id, customer_id, topic, preferred_date, preferred_time,
                   timezone, notes, status, created
                   FROM wellness_consultations"""
        params = []
        if status != "all":
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY created DESC LIMIT ?"
        params.append(limit)
        with _db() as db:
            rows = db.execute(query, params).fetchall()
        return {"consultations": [dict(row) for row in rows]}

    @router.post("/consultations/{consultation_id}/review")
    def review_consultation(consultation_id: str, data: ConsultationReview,
                            authorization: str = Header(default="")):
        authorize(authorization)
        now = int(time.time())
        with _db() as db:
            result = db.execute(
                "UPDATE wellness_consultations SET status=? WHERE id=?",
                (data.status, consultation_id)
            )
            if not result.rowcount:
                raise HTTPException(status_code=404, detail="Consultation request not found.")
            db.execute(
                "INSERT INTO wellness_admin_audit(consultation_id, action, created) VALUES (?, ?, ?)",
                (consultation_id, data.status, now)
            )
        return {"status": data.status, "consultation_id": consultation_id}

    return router
