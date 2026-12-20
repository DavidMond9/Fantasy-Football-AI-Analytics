"""Read-only coverage report for one imported Sleeper workspace. Run from backend."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from dotenv import load_dotenv


class SelectionError(Exception):
    pass


def snapshots(space=None, league_id=None):
    url = os.getenv("DATABASE_URL")
    sql = """select s.space, s.payload from seasons s join spaces w on s.space=w.id
             where w.source='sleeper'"""
    args = ()
    if space:
        sql += " and w.id=?"
        args = (space,)
    elif league_id:
        sql += " and w.external_id=?"
        args = (league_id,)
    sql += " order by s.year"
    if url:
        from app.storage.pg import connect
        with connect(url) as db:
            db.execute("set transaction read only")
            db.execute("set local search_path to league_iq")
            rows = db.execute(sql.replace("?", "%s"), args).fetchall()
    else:
        path = Path(os.getenv("SQLITE_PATH") or "league.sqlite3")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(sql, args).fetchall()
    if not rows:
        raise SelectionError("No matching imported Sleeper seasons. Check database and selector.")
    if len({row[0] for row in rows}) > 1:
        raise SelectionError("Multiple workspaces matched. Supply --space or a unique --league-id.")
    return [json.loads(row[1]) for row in rows]


def differs(a, b):
    return abs(a - b) > 0.010001  # allow one cent of rounding


def season_report(s):
    teams = s["teams"]
    ids = {t["id"] for t in teams}
    settings = s.get("settings") or {}
    first = settings.get("start_week") or 1
    playoff = settings.get("playoff_week_start") or (18 if s["year"] < 2021 else 19)
    regular = [g for g in s["games"] if not g["playoff"]]
    last = settings.get("last_scored_leg")
    if last is None:
        last = max((g["week"] for g in regular), default=0)
    weeks = range(first, min(playoff - 1, last) + 1)
    games = [g for g in regular if g["week"] in weeks]
    expected = {(w, t) for w in weeks for t in ids}
    actual = Counter((g["week"], g["team"]) for g in games)
    missing = expected - actual.keys()
    matchups = defaultdict(list)
    totals = Counter()
    starters, bench = [], []
    unchecked = mismatches = 0
    for game in games:
        matchups[game["week"], game.get("matchup")].append(game)
        lineup = game.get("starters") or []
        starters.extend(lineup)
        bench.extend(game.get("bench") or [])
        if game.get("points") is not None:
            totals[game["team"]] += game["points"]
        if not lineup or game.get("points") is None or any(p.get("points") is None for p in lineup):
            unchecked += 1
        elif differs(sum(p["points"] for p in lineup), game["points"]):
            mismatches += 1

    records = defaultdict(Counter)
    unpaired = 0
    for (_, matchup), pair in matchups.items():
        if (matchup is None or len(pair) != 2 or pair[0]["team"] == pair[1]["team"]
                or any(g.get("points") is None for g in pair)):
            unpaired += len(pair)
            continue
        for a, b in (pair, reversed(pair)):
            margin = a["points"] - b["points"]
            records[a["team"]]["wins" if margin > 0 else "losses" if margin < 0 else "ties"] += 1

    complete = bool(expected) and actual == Counter(expected) and all(
        g.get("points") is not None for g in games)
    pf_diff = record_diff = None
    if complete and all(t.get("points") is not None for t in teams):
        pf_diff = sum(differs(t["points"], totals[t["id"]]) for t in teams)
    if complete and not unpaired and not settings.get("league_average_match"):
        record_diff = sum(any(t.get(k) != records[t["id"]][k] for k in ("wins", "losses", "ties"))
                          for t in teams)

    picks = s.get("picks") or []
    moves = s.get("transactions") or []
    assigned = sum(p.get("team") in ids and bool(p.get("player")) for p in picks)
    missing_scores = sum(p.get("points") is None for p in bench)
    actions = []
    if not complete or unpaired:
        actions.append("Check missing weeks, byes, duplicate rows and unpaired games before replaying matchups.")
    if mismatches or unchecked or pf_diff or record_diff:
        actions.append("Compare Sleeper standings, overrides and starter totals before attributing points.")
    if missing_scores:
        actions.append("Resolve missing bench scores before calculating optimal lineups.")
    if not picks or assigned != len(picks):
        actions.append("Verify draft imports and pick ownership before draft analysis.")
    if not s.get("scoring") or not s.get("positions"):
        actions.append("Check league scoring rules and lineup slots before simulations.")
    if any(not t.get("manager") for t in teams):
        actions.append("Resolve missing manager IDs before combining team histories.")
    return dict(
        teams=len(teams), teams_without_manager=sum(not t.get("manager") for t in teams),
        scored_weeks=list(weeks), week_limit_source="provider" if settings.get("last_scored_leg") is not None else "observed",
        expected_team_weeks=len(expected), team_weeks=len(games), missing_team_weeks=len(missing),
        weeks_with_missing_teams=sorted({w for w, _ in missing}),
        duplicate_team_weeks=len(games) - len(actual), unknown_team_weeks=len(actual.keys() - expected),
        unpaired_or_unscored_team_weeks=unpaired, playoff_rows=len(s["games"]) - len(regular),
        starter_appearances=len(starters), starter_scores_missing=sum(p.get("points") is None for p in starters),
        starter_slots_missing=sum(not p.get("slot") for p in starters),
        bench_appearances=len(bench), bench_scores_missing=missing_scores,
        starter_totals_unchecked=unchecked, starter_totals_differ=mismatches,
        standings_points_differ=pf_diff, standings_records_differ=record_diff,
        largest_points_difference=round(max(abs(t["points"] - totals[t["id"]]) for t in teams), 3)
        if pf_diff is not None else None,
        draft_picks=len(picks), unresolved_picks=len(picks) - assigned,
        keeper_picks=sum(bool(p.get("keeper")) for p in picks),
        transactions=len(moves), trades=sum(m.get("type") == "trade" for m in moves),
        scoring_rules=len(s.get("scoring") or {}), roster_slots=len(s.get("positions") or []),
        review=actions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--space", help="Workspace ID")
    mode.add_argument("--league-id", help="Latest imported Sleeper ID")
    mode.add_argument("--demo", action="store_true", help="Fictional snapshots only, no database access")
    args = parser.parse_args()
    stage = "Snapshot read"
    try:
        if args.demo:
            from app.fixtures.demo import sample
            seasons = sample()
        else:
            load_dotenv(".env", interpolate=False)
            seasons = snapshots(args.space, args.league_id)
        stage = "Season reconciliation"
        reports = {str(s["year"]): season_report(s) for s in seasons}
        nfl = {}
        if not args.demo:
            stage = "NFL cache read"
            from app.quality.audit_nfl import audit_nfl
            nfl = audit_nfl(seasons)
    except SelectionError as exc:
        parser.error(str(exc))
    except Exception as exc:
        parser.error(f"{stage} failed ({type(exc).__name__}). Check the connection, schema and snapshot format.")
    print(json.dumps(dict(
        source="demo" if args.demo else "postgres" if os.getenv("DATABASE_URL") else "sqlite",
        scope="Regular season through last scored week. Draft and transaction counts cover all imported rows.",
        limits="Null comparisons were skipped. Differences may include manual adjustments. Counts alone cannot confirm completeness.",
        seasons=reports, nfl=nfl), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
