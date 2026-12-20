"""One disposable analytical database per authorized question. No app DB connection."""
import json
import math
import sqlite3
import statistics
import time
from collections import defaultdict

from app.analytics.impact import SCHEMA, TEXT, NUM, metrics, cross_season_metrics

HISTORY = ("cross_prior_games", "cross_previous_season_games", "usage_eligible", "cross_eligible",
           "cross_usual_points", "cross_usual_share", "cross_snap_drop", "cross_shortfall",
           "cross_target_share_delta", "cross_carries_delta", "cross_targets_delta")

TABLES = {
    "nfl": SCHEMA + "".join(f", {field} real" for field in HISTORY),
    "teams": "season int, team int, manager text, name text, wins int, losses int, ties int, points_for real",
    "games": """season int, week int, team int, playoff int, opponent int, points real,
        against real, margin real, win real, expected_win real, lost_wins real, score_rank int,
        league_median real, bench_points real, lineup_verified int""",
    "lineups": """season int, week int, team int, playoff int, player text, name text,
        position text, slot text, started int, points real, draft_round int, drafted_by int, keeper int""",
    "picks": """season int, team int, player text, name text, position text, draft_round int,
        overall int, keeper int, draft_type text, draft text""",
    "moves": """season int, week int, move text, kind text, team int, action text,
        player text, name text, bid real""",
    "pick_moves": "season int, week int, move text, draft_year int, draft_round int, original_team int, from_team int, to_team int",
    "playoffs": "season int, round int, game int, team1 int, team2 int, winner int, loser int",
    "rules": "season int, rule text, value text",
    "all_play": "season int, week int, team int, vs int, margin real, win real",
}


def nfl_context(seasons):
    data = {s["year"]: metrics(s) for s in seasons}
    return data, cross_season_metrics(seasons, data)


def populate(db, seasons, context=None):
    data, history = context or nfl_context(seasons)
    managers = {}
    for table, fields in TABLES.items():
        db.execute(f"create table {table} ({fields})")

    def add(table, *values):
        marks = ",".join("?" for _ in values)
        db.execute(f"insert into {table} values ({marks})", values)

    names = {p["player"]: p["name"] for s in seasons for g in s["games"]
             for p in g["starters"] + g["bench"]}
    for s in sorted(seasons, key=lambda item: item["year"]):
        y = s["year"]
        for (player, week), record in data[y].items():
            prior = history[y].get((player, week), {})
            add("nfl", y, week, player, *(record.get(k) for k in TEXT + NUM),
                *(prior.get(k) for k in HISTORY))
        slots = s.get("positions") or []
        positions = s.get("player_positions", {})
        settings = s.get("settings", {})
        for key, value in (s.get("scoring") or {}).items():
            add("rules", y, "scoring." + key, str(value))
        add("rules", y, "slots", json.dumps(slots))
        for key in ("playoff_week_start", "league_average_match", "max_keepers", "last_scored_leg"):
            if key in settings:
                add("rules", y, key, str(settings[key]))
        for t in s["teams"]:
            owner = t.get("manager") or (y, t["id"])
            alias = managers.setdefault(owner, f"M{len(managers)+1}")
            add("teams", y, t["id"], alias, t["name"], t["wins"], t["losses"], t["ties"], t["points"])
        draft = defaultdict(list)
        for p in s["picks"]:
            key = p["player"]
            draft[key].append(p)
            names[key] = p["name"]
            add("picks", y, p["team"], key, p["name"], positions.get(key), p["round"],
                p["pick"], p["keeper"], p["kind"], p["draft"])
        weeks = defaultdict(list)
        for g in s["games"]:
            if g["week"] <= (settings.get("last_scored_leg") if settings.get("last_scored_leg") is not None else 18):
                weeks[g["week"]].append(g)
        for week, games in weeks.items():
            if not any(g["points"] for g in games):
                continue
            for g in games:
                team, score = g["team"], g["points"]
                others = [o for o in games if o["team"] != team]
                opponents = [o for o in others if o["matchup"] == g["matchup"] and g["matchup"] is not None]
                opp = opponents[0] if len(opponents) == 1 else {}
                outcomes = []
                win = margin = None
                for o in others:
                    diff = round(score-o["points"], 4)
                    result = 1 if diff > 0 else 0 if diff < 0 else 0.5
                    add("all_play", y, week, team, o["team"], diff, result)
                    outcomes.append(result)
                    if o is opp:
                        win, margin = result, diff
                expected = statistics.mean(outcomes) if outcomes and len(games) == len(s["teams"]) else None
                def total(rows):
                    if all(p["points"] is not None for p in rows):
                        return round(sum(p["points"] for p in rows), 4)
                raw = total(g["starters"])
                add("games", y, week, team, g["playoff"], opp.get("team"), score, opp.get("points"),
                    margin, win, expected, expected-win if expected is not None and win is not None else None,
                    1+outcomes.count(0), statistics.median(o["points"] for o in games), total(g["bench"]),
                    bool(g["starters"]) and raw is not None and abs(raw-score) < 0.011)
                for started, group in ((1, "starters"), (0, "bench")):
                    for i, p in enumerate(g[group]):
                        key = p["player"]
                        pick = draft[key][0] if len(draft[key]) == 1 else {}
                        slot = p.get("slot") or (slots[i] if started and i < len(slots)
                                and len(g["starters"]) == sum(x != "BN" for x in slots) else None)
                        add("lineups", y, week, team, g["playoff"], key, p["name"], positions.get(key),
                            slot if started else "BN", started, p["points"], pick.get("round"),
                            pick.get("team"), pick.get("keeper"))
        for tx in s["transactions"]:
            common = (y, tx["week"], tx["id"])
            for team in tx.get("teams") or []:
                add("moves", *common, tx["type"], team, "participant", None, None, tx.get("bid"))
            for action in ("adds", "drops"):
                for key, team in (tx.get(action) or {}).items():
                    add("moves", *common, tx["type"], team, action, key, names.get(key), tx.get("bid"))
            for p in tx.get("picks") or []:
                add("pick_moves", *common, p.get("season"), p.get("round"), p.get("roster_id"),
                    p.get("previous_owner_id"), p.get("owner_id"))
        for b in s.get("bracket") or []:
            add("playoffs", y, *(b.get(k) for k in ("r", "m", "t1", "t2", "w", "l")))
    db.execute("create unique index nfl_key on nfl(season,player,week)")
    db.execute("create index by_week on lineups(season,team,week)")
    db.execute("create index by_player on lineups(season,player)")
    db.execute("create index by_game on games(season,team,week)")
    db.commit()


FUNCTIONS = set("""abs avg cast ceil coalesce count date dense_rank first_value floor group_concat
    ifnull iif lag last_value lead length like lower ltrim max min nullif rank replace
    round row_number rtrim substr sum total trim upper percent_rank ntile instr sqrt pow""".split())


def authorize(op, arg, function, schema, source):
    if op in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if op == sqlite3.SQLITE_READ and arg in TABLES:
        return sqlite3.SQLITE_OK
    if op == sqlite3.SQLITE_FUNCTION and function in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def warehouse(seasons, context=None):
    db = sqlite3.connect(":memory:", cached_statements=0)
    populate(db, seasons, context)
    db.execute("pragma temp_store=memory")
    db.execute("pragma query_only=on")
    db.execute("pragma trusted_schema=off")
    for name, limit in (("LENGTH", 32768), ("SQL_LENGTH", 6000), ("COLUMN", 64),
                        ("EXPR_DEPTH", 40), ("COMPOUND_SELECT", 8), ("ATTACHED", 0),
                        ("VARIABLE_NUMBER", 0), ("LIKE_PATTERN_LENGTH", 120), ("VDBE_OP", 30000)):
        db.setlimit(getattr(sqlite3, "SQLITE_LIMIT_" + name), limit)
    db.set_authorizer(authorize)
    return db


def query(db, sql):
    if not sql.strip() or sql.split()[0].upper() not in ("WITH", "SELECT"):
        raise ValueError("Only SELECT or WITH queries are supported")
    deadline = time.monotonic() + 1.5
    db.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
    try:
        cursor = db.execute(sql)
        columns = [c[0][:64] for c in cursor.description]
        rows = []
        for row in cursor:
            if len(rows) == 32 or len(json.dumps(rows)) > 6000:
                return dict(columns=columns, rows=rows, truncated=True)
            rows.append([v[:125] if isinstance(v, str) else
                         v if isinstance(v, (int, type(None))) or isinstance(v, float) and math.isfinite(v)
                         else None for v in row])
        return dict(columns=columns, rows=rows, truncated=False)
    finally:
        db.set_progress_handler(None, 0)
