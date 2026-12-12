"""Moderated SQLite content library for regional folklore.

Public clients can read published stories. Only authenticated administrators can
create, edit, publish, unpublish or remove catalogue entries.
"""
import os
import re
import sqlite3
import time
from pathlib import Path

from folk_myths import GENRES, STORIES

def _db_path(db_path=None):
    if db_path:
        return Path(db_path)
    root = Path(os.getenv("ASTRO_DATA_DIR", str(Path.home() / ".astrotrinity_ultra"))).expanduser()
    return Path(os.getenv("FOLK_MYTHS_DB_PATH", str(root / "folk_myths.db"))).expanduser()

def connect(db_path=None):
    path = _db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(str(path), timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def init_db(db_path=None):
    with connect(db_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS folk_stories (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, region TEXT NOT NULL,
            state TEXT NOT NULL, genre TEXT NOT NULL, description TEXT NOT NULL,
            title_bn TEXT NOT NULL DEFAULT '', title_hi TEXT NOT NULL DEFAULT '',
            description_bn TEXT NOT NULL DEFAULT '', description_hi TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft', created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )""")
        count = db.execute("SELECT COUNT(*) FROM folk_stories").fetchone()[0]
        if count == 0:
            now = int(time.time())
            for story in STORIES:
                region = story["region"]
                state = region.split("·")[0].strip().split(" and ")[0].strip()
                db.execute("""INSERT OR IGNORE INTO folk_stories
                    (id,title,region,state,genre,description,status,created_at,updated_at)
                    VALUES (?,?,?,?,?,?, 'published',?,?)""",
                    (story["id"], story["title"], region, state, story["genre"],
                     story["description"], now, now))

def _row(row):
    return dict(row) if row else None

def list_stories(search="", region="", state="", genre="", language="en",
                 page=1, page_size=5, include_drafts=False, db_path=None):
    init_db(db_path)
    try:
        page = max(1, int(page))
        page_size = max(1, min(50, int(page_size)))
    except (TypeError, ValueError):
        page, page_size = 1, 5
    clauses, values = [], []
    if not include_drafts:
        clauses.append("status='published'")
    if genre:
        clauses.append("genre=?"); values.append(genre)
    if region:
        clauses.append("region LIKE ?"); values.append("%" + region.strip() + "%")
    if state:
        clauses.append("state LIKE ?"); values.append("%" + state.strip() + "%")
    if search:
        clauses.append("(title LIKE ? OR region LIKE ? OR state LIKE ? OR description LIKE ?)")
        values.extend(["%" + search.strip() + "%"] * 4)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with connect(db_path) as db:
        total = db.execute("SELECT COUNT(*) FROM folk_stories" + where, values).fetchone()[0]
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        rows = db.execute("SELECT * FROM folk_stories" + where +
                          " ORDER BY title COLLATE NOCASE LIMIT ? OFFSET ?",
                          values + [page_size, (page-1)*page_size]).fetchall()
    items = [_row(row) for row in rows]
    for item in items:
        if language == "bn":
            item["display_title"] = item["title_bn"] or item["title"]
            item["display_description"] = item["description_bn"] or item["description"]
        elif language == "hi":
            item["display_title"] = item["title_hi"] or item["title"]
            item["display_description"] = item["description_hi"] or item["description"]
        else:
            item["display_title"] = item["title"]
            item["display_description"] = item["description"]
    return {"stories": items, "total": total, "page": page,
            "page_size": page_size, "pages": pages}

def get_story(story_id, include_drafts=False, db_path=None):
    init_db(db_path)
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM folk_stories WHERE id=?" +
                         ("" if include_drafts else " AND status='published'"),
                         (story_id,)).fetchone()
    return _row(row)

def save_story(data, story_id=None, db_path=None):
    init_db(db_path)
    item = dict(data or {})
    if story_id is None:
        story_id = str(item.get("id", "")).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", story_id or ""):
        raise ValueError("Story ID must use 2–64 lowercase letters, numbers or hyphens.")
    fields = {}
    for key, limit in (("title",120),("region",120),("state",80),("genre",80),
                       ("description",1200),("title_bn",120),("title_hi",120),
                       ("description_bn",1200),("description_hi",1200)):
        value = str(item.get(key, "") or "").strip()
        if key in ("title","region","state","genre","description") and not value:
            raise ValueError(key.replace("_"," ").title() + " is required.")
        if len(value) > limit:
            raise ValueError(key.replace("_"," ").title() + " is too long.")
        fields[key] = value
    if fields["genre"] not in GENRES:
        raise ValueError("Choose a supported folklore genre.")
    now = int(time.time())
    with connect(db_path) as db:
        exists = db.execute("SELECT id FROM folk_stories WHERE id=?", (story_id,)).fetchone()
        if exists:
            db.execute("""UPDATE folk_stories SET title=?,region=?,state=?,genre=?,description=?,
                title_bn=?,title_hi=?,description_bn=?,description_hi=?,updated_at=? WHERE id=?""",
                tuple(fields[k] for k in ("title","region","state","genre","description",
                    "title_bn","title_hi","description_bn","description_hi")) + (now,story_id))
        else:
            db.execute("""INSERT INTO folk_stories
                (id,title,region,state,genre,description,title_bn,title_hi,description_bn,
                 description_hi,status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,'draft',?,?)""",
                (story_id,) + tuple(fields[k] for k in ("title","region","state","genre",
                    "description","title_bn","title_hi","description_bn","description_hi")) + (now,now))
        return _row(db.execute("SELECT * FROM folk_stories WHERE id=?", (story_id,)).fetchone())

def set_story_status(story_id, status, db_path=None):
    if status not in ("published","draft"):
        raise ValueError("Status must be published or draft.")
    init_db(db_path)
    with connect(db_path) as db:
        cur = db.execute("UPDATE folk_stories SET status=?,updated_at=? WHERE id=?",
                         (status,int(time.time()),story_id))
        if not cur.rowcount:
            raise KeyError("Story not found.")
        return _row(db.execute("SELECT * FROM folk_stories WHERE id=?", (story_id,)).fetchone())

def delete_story(story_id, db_path=None):
    init_db(db_path)
    with connect(db_path) as db:
        cur = db.execute("DELETE FROM folk_stories WHERE id=?", (story_id,))
        return bool(cur.rowcount)

def create_folk_public_router():
    from fastapi import APIRouter, HTTPException, Query
    router = APIRouter(prefix="/folk", tags=["folk-library"])
    @router.get("/stories")
    def public_stories(search: str = "", region: str = "", state: str = "",
                       genre: str = "", language: str = "en",
                       page: int = Query(1, ge=1), page_size: int = Query(5, ge=1, le=50)):
        if language not in ("en","bn","hi"):
            raise HTTPException(status_code=422, detail="Language must be en, bn or hi.")
        return list_stories(search, region, state, genre, language, page, page_size)
    @router.get("/stories/{story_id}")
    def public_story(story_id: str, language: str = "en"):
        if language not in ("en","bn","hi"):
            raise HTTPException(status_code=422, detail="Language must be en, bn or hi.")
        item = get_story(story_id)
        if not item:
            raise HTTPException(status_code=404, detail="Story not found.")
        if language == "bn":
            item["display_title"] = item["title_bn"] or item["title"]
            item["display_description"] = item["description_bn"] or item["description"]
        elif language == "hi":
            item["display_title"] = item["title_hi"] or item["title"]
            item["display_description"] = item["description_hi"] or item["description"]
        else:
            item["display_title"] = item["title"]
            item["display_description"] = item["description"]
        return item
    return router

def create_folk_admin_router(validate_admin_session):
    from fastapi import APIRouter, Header, HTTPException
    from pydantic import BaseModel, Field
    router = APIRouter(prefix="/admin/folk", tags=["folk-library-admin"])
    def authorize(authorization):
        try:
            validate_admin_session(authorization)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
    class StoryInput(BaseModel):
        id: str = Field(min_length=2, max_length=64)
        title: str = Field(min_length=1, max_length=120)
        region: str = Field(min_length=1, max_length=120)
        state: str = Field(min_length=1, max_length=80)
        genre: str = Field(min_length=1, max_length=80)
        description: str = Field(min_length=1, max_length=1200)
        title_bn: str = Field(default="", max_length=120)
        title_hi: str = Field(default="", max_length=120)
        description_bn: str = Field(default="", max_length=1200)
        description_hi: str = Field(default="", max_length=1200)
    @router.get("/stories")
    def admin_stories(authorization: str = Header(default="")):
        authorize(authorization)
        return list_stories(page=1,page_size=50,include_drafts=True)
    @router.post("/stories", status_code=201)
    def create_story(data: StoryInput, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            if get_story(data.id, include_drafts=True):
                raise HTTPException(status_code=409, detail="Story ID already exists.")
            return save_story(data.dict())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    @router.put("/stories/{story_id}")
    def update_story(story_id: str, data: StoryInput, authorization: str = Header(default="")):
        authorize(authorization)
        if story_id != data.id:
            raise HTTPException(status_code=422, detail="Story ID cannot be changed.")
        try:
            if not get_story(story_id, include_drafts=True):
                raise HTTPException(status_code=404, detail="Story not found.")
            return save_story(data.dict(), story_id=story_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    @router.post("/stories/{story_id}/publish")
    def publish_story(story_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return set_story_status(story_id,"published")
        except KeyError:
            raise HTTPException(status_code=404, detail="Story not found.")
    @router.post("/stories/{story_id}/unpublish")
    def unpublish_story(story_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return set_story_status(story_id,"draft")
        except KeyError:
            raise HTTPException(status_code=404, detail="Story not found.")
    @router.delete("/stories/{story_id}")
    def remove_story(story_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        if not delete_story(story_id):
            raise HTTPException(status_code=404, detail="Story not found.")
        return {"status":"deleted"}
    return router
