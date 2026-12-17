import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException


@contextmanager
def database():
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg
        from psycopg.rows import dict_row
        db = psycopg.connect(url, row_factory=dict_row)
        db.execute("set search_path to league_iq")
    else:
        db = sqlite3.connect(os.getenv("SQLITE_PATH", "league.sqlite3"), timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("pragma foreign_keys=on")
    try:
        with db:
            yield lambda sql, *params: db.execute(sql.replace("?", "%s") if url else sql, params)
    finally:
        db.close()


def init():
    if not os.getenv("DATABASE_URL"):
        path = Path(__file__).resolve().parents[3] / "supabase/migrations/0002_workspace.sql"
        with database() as query:
            for statement in path.read_text().split(";"):
                if statement.strip().startswith("create table"):
                    query(statement.replace("create table", "create table if not exists"))
                if statement.strip().startswith("create index"):
                    query(statement.replace("create index", "create index if not exists"))


def access(q, user, space, admin=False):
    row = q("select s.* from spaces s join members m on s.id=m.space where s.id=? and m.account=?",
            space, user).fetchone()
    if not row or (admin and row["owner"] != user):
        raise HTTPException(403, "Workspace access denied")
    return dict(row)
