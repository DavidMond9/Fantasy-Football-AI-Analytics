"""One-way SQLite import. No writes to either source. Run from backend."""
import argparse
from contextlib import ExitStack, closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from dotenv import load_dotenv
import psycopg

from app.storage.pg import connect
from app.providers.storage import cache

MIGRATIONS = Path(__file__).resolve().parents[3] / "database/migrations"
WORKSPACE = {
    "accounts": "id,username,password_hash",
    "spaces": "id,owner,source,external_id,name,updated",
    "members": "space,account",
    "seasons": "space,year,external_id,payload",
    "messages": "id,space,account,created,question,answer",
}
NFL = {
    "nfl_week": "season,player,week,payload",
    "draft_stats": "season,week,player,stats,source",
    "refreshed": "season,updated",
}


def fingerprint(rows):
    # Order independent across SQLite and PostgreSQL collations. Primary keys are included.
    hashes = []
    for row in rows:
        data = json.dumps(list(row), ensure_ascii=False, separators=(",",":")).encode()
        hashes.append(hashlib.sha256(data).digest())
    return len(hashes), hashlib.sha256(b"".join(sorted(hashes))).digest()


def source(path, stack):
    if not path.is_file():
        raise ValueError(f"Missing SQLite file: {path.name}")
    db = stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)))
    db.execute("begin")
    if db.execute("pragma integrity_check").fetchone()[0] != "ok" or db.execute("pragma foreign_key_check").fetchone():
        raise ValueError(f"Integrity check failed: {path.name}")
    return db


def transfer(db, pg, tables):
    counts = {}
    for name, columns in tables.items():
        sql = f"select {columns} from {name}"
        if not db.execute("select 1 from sqlite_master where type='table' and name=?", (name,)).fetchone():
            if name == "draft_stats":
                continue
            raise ValueError(f"Missing table {name}")
        expected = fingerprint(db.execute(sql))
        if pg is not None:
            if not pg.execute(f"select 1 from {name} limit 1").fetchone():
                with pg.cursor() as cur, cur.copy(f"copy {name} ({columns}) from stdin") as stream:
                    for row in db.execute(sql):
                        stream.write_row(row)
            with pg.cursor(name="verify_"+name) as cur:
                cur.itersize = 3000
                cur.execute(sql)
                if fingerprint(cur) != expected:
                    raise ValueError(f"{name} differs at destination. No rows overwritten. Transaction rolled back.")
        counts[name] = expected[0]
        print(f"{name}: {expected[0]:,}", flush=True)
    return counts


def migrate(url=None, *, rollback=False, league=None, nfl=None):
    with ExitStack() as stack:
        app = source(league or Path(os.getenv("SQLITE_PATH") or "league.sqlite3"), stack)
        stats = source(nfl or cache(), stack)
        pg = stack.enter_context(connect(url)) if url else None
        if pg is not None:
            pg.execute("set local lock_timeout = '10s'")
            pg.execute("set local statement_timeout = '5min'")
            pg.execute("select pg_advisory_xact_lock(7281, 0)")
            if not pg.execute("select to_regclass('league_iq.accounts')").fetchone()[0]:
                pg.execute((MIGRATIONS/"0002_workspace.sql").read_text(encoding="utf8"))
            pg.execute((MIGRATIONS/"0003_nfl.sql").read_text(encoding="utf8"))
            pg.execute((MIGRATIONS/"0004_analytics.sql").read_text(encoding="utf8"))
            pg.execute((MIGRATIONS/"0005_model_usage.sql").read_text(encoding="utf8"))
            pg.execute("set local search_path to league_iq")
            for name in [*WORKSPACE, *NFL]:
                pg.execute(f"lock table {name} in share row exclusive mode")
        counts = transfer(app, pg, WORKSPACE)
        counts.update(transfer(stats, pg, NFL))
        if pg is not None:
            for table in ("team_records", "weekly_scores"):
                counts[table] = pg.execute(f"select count(*) from {table}").fetchone()[0]
                print(f"{table}: {counts[table]:,}")
            if rollback:
                pg.rollback()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Copy, verify and commit")
    mode.add_argument("--rehearse", action="store_true", help="Copy and verify, then roll back")
    args = parser.parse_args()
    load_dotenv(".env", interpolate=False)
    url = None
    if args.apply or args.rehearse:
        url = os.getenv("SUPABASE_MIGRATION_URL")
        if not url:
            parser.error("Set SUPABASE_MIGRATION_URL in backend/.env first")
    try:
        migrate(url, rollback=args.rehearse)
    except psycopg.Error as exc:
        raise SystemExit(f"Postgres failure ({type(exc).__name__}, {exc.sqlstate}). Check connection, role and schema.") from None
    except (ValueError, sqlite3.Error) as exc:
        raise SystemExit(str(exc)) from None
    print("Local check only." if not url else "Verified and rolled back." if args.rehearse else "Verified and committed.")


if __name__ == "__main__":
    main()
