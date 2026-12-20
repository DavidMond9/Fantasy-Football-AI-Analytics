"""Install or verify the private league analytics views. Defaults to read-only verification."""
import argparse
from collections import Counter, defaultdict
import json
import os

from dotenv import load_dotenv
import psycopg

from app.commands.migrate import MIGRATIONS
from app.storage.pg import connect

SQL = MIGRATIONS / "0004_analytics.sql"
VIEWS = ("managers", "teams", "matchups", "lineups", "roster_history", "draft_picks",
         "keepers", "transactions", "trades", "trade_assets", "waivers")


class ValidationError(Exception):
    pass


def expected(rows):
    """Count independently from raw snapshots, retaining workspace and season boundaries."""
    counts = {key: Counter() for key in VIEWS}
    owners = defaultdict(set)
    for space, year, payload in rows:
        s = json.loads(payload)
        key = (space, year)
        owners[space].update(str(t["manager"]) for t in s["teams"] if t.get("manager") not in (None, ""))
        counts["teams"][key] = len(s["teams"])
        counts["matchups"][key] = len(s["games"])
        counts["lineups"][key] = sum(len(g.get(side) or []) for g in s["games"]
                                     for side in ("starters", "bench"))
        counts["roster_history"][key] = counts["lineups"][key]
        counts["draft_picks"][key] = len(s["picks"])
        counts["keepers"][key] = sum(bool(p.get("keeper")) for p in s["picks"])
        moves = s["transactions"]
        trades = [t for t in moves if t["type"] == "trade"]
        counts["transactions"][key] = len(moves)
        counts["trades"][key] = len(trades)
        counts["waivers"][key] = sum(t["type"] == "waiver" for t in moves)
        counts["trade_assets"][key] = sum(len(set(t.get("adds") or {}) | set(t.get("drops") or {}))
                                          + len(t.get("picks") or []) for t in trades)
    counts["managers"].update({(space, None): len(ids) for space, ids in owners.items()})
    return counts


def validate(db):
    counts = expected(db.execute("select space, year, payload from league_iq.seasons"))
    if not counts["teams"]:
        raise ValidationError("No seasons available for verification.")
    result = {}
    for name in VIEWS:
        year = "null::int" if name == "managers" else "year"
        # Referencing the whole row forces evaluation of casts that count(*) could skip.
        rows = db.execute(f"""select space, {year}, count(to_jsonb(v))
                              from league_iq.fantasy_{name} v group by 1, 2""")
        actual = Counter({(space, y): n for space, y, n in rows})
        if actual != counts[name]:
            raise ValidationError(f"Row count mismatch in fantasy_{name} by workspace or season.")
        result["fantasy_" + name] = actual.total()
    return result


def normalize(url, mode="verify"):
    if mode not in ("verify", "rehearse", "apply"):
        raise ValueError("Invalid normalization mode")
    with connect(url) as db:
        if mode == "verify":
            db.execute("set transaction isolation level repeatable read read only")
        else:
            db.execute("set transaction isolation level repeatable read")
        db.execute("set local lock_timeout = '10s'")
        db.execute("set local statement_timeout = '2min'")
        if mode != "verify":
            db.execute("select pg_advisory_xact_lock(7281, 0)")
            db.execute(SQL.read_text(encoding="utf8"))
        counts = validate(db)
        if mode == "rehearse":
            db.rollback()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rehearse", action="store_true", help="Install, verify and roll back")
    group.add_argument("--apply", action="store_true", help="Install, verify and commit")
    args = parser.parse_args()
    load_dotenv(".env", interpolate=False)
    url = os.getenv("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL to the PostgreSQL connection URI.")
    mode = "rehearse" if args.rehearse else "apply" if args.apply else "verify"
    try:
        result = normalize(url, mode)
    except ValidationError as exc:
        parser.error(str(exc))
    except psycopg.Error as exc:
        parser.error(f"PostgreSQL error {exc.sqlstate} ({type(exc).__name__}). Check schema and privileges.")
    except (ValueError, TypeError, OSError, KeyError, AttributeError) as exc:
        parser.error(f"Check connection settings, migration file and snapshot format ({type(exc).__name__}).")
    print(json.dumps({"mode": mode, "verified": result}, indent=2))


if __name__ == "__main__":
    main()
