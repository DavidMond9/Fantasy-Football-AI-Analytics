"""NFL cache access. SQLite for local development, private Postgres tables when configured."""
from contextlib import contextmanager, closing
import os
from pathlib import Path
import sqlite3


def cache():
    return Path(os.getenv("NFL_CACHE") or "nfl.sqlite3")


def available():
    return bool(os.getenv("DATABASE_URL")) or cache().exists()


@contextmanager
def storage(write=False):
    url = os.getenv("DATABASE_URL")
    if url:
        from app.storage.pg import connect
        with connect(url) as db:
            db.execute("set local search_path to league_iq")
            yield Store(db, True)
    else:
        path = cache()
        target = path if write else path.resolve().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(target, timeout=15, uri=not write)) as db, db:
            if write:
                db.execute("""create table if not exists nfl_week(
                    season integer, player text, week integer, payload text, primary key(season,player,week))""")
                db.execute("create table if not exists refreshed(season integer primary key, updated integer)")
                db.execute("""create table if not exists draft_stats(season int,week int,player text,
                            stats text,source text,primary key(season,week,player))""")
            yield Store(db, False)


class Store:
    def __init__(self, db, postgres):
        self.db = db
        self.postgres = postgres

    def execute(self, sql, params=()):
        return self.db.execute(sql.replace("?", "%s") if self.postgres else sql, params)

    def bulk(self, table, rows):
        if table not in ("nfl_week", "draft_stats"):
            raise ValueError("Unexpected cache table")
        if not self.postgres:
            marks = "?,?,?,?" if table == "nfl_week" else "?,?,?,?,?"
            self.db.executemany(f"insert or replace into {table} values({marks})", rows)
            return
        with self.db.cursor() as cur:
            if table == "draft_stats":
                cur.execute("create temporary table batch (like league_iq.draft_stats) on commit drop")
            target = "batch" if table == "draft_stats" else "nfl_week"
            with cur.copy(f"copy {target} from stdin") as stream:
                for row in rows:
                    stream.write_row(row)
            if table == "draft_stats":
                cur.execute("""insert into draft_stats select * from batch on conflict(season,week,player)
                               do update set stats=excluded.stats,source=excluded.source""")

