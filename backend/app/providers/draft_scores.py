"""Supplement missing roster scores using public Sleeper game stats and NFL schedules."""
import csv
import io
import json
import logging
import sqlite3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from .storage import storage, available

import httpx

from .nfl import BASE, lookup


def refresh_scores(s):
    try:
        collect(s)
    except (httpx.HTTPError, ValueError, KeyError, sqlite3.Error, OSError):
        logging.warning("Draft-only analysis has limited data for %s", s["year"])


def collect(s):
    y = s["year"]
    weeks = sorted({g["week"] for g in s["games"] if not g["playoff"]
                    and g["week"] <= s["settings"].get("last_scored_leg", 18)})
    if not weeks:
        return
    schedule = httpx.get(BASE+"schedules/games.csv", follow_redirects=True, timeout=25)
    schedule.raise_for_status()
    playing = defaultdict(set)
    for game in csv.DictReader(io.StringIO(schedule.text)):
        if game["season"] == str(y) and game["game_type"] == "REG":
            playing[int(game["week"])].update([game["home_team"],game["away_team"]])
    ids = {p["player"] for p in s["picks"]}
    weekly = lookup(y,ids)

    def fetch(w):
        response = httpx.get(f"https://api.sleeper.app/v1/stats/nfl/regular/{y}/{w}",timeout=20)
        response.raise_for_status()
        return w,response.json()

    entries = []
    with ThreadPoolExecutor(4) as pool:
        for w, stats in pool.map(fetch,weeks):
            if not isinstance(stats,dict) or len(stats)<100:
                continue
            for pid in ids:
                record = weekly.get((pid,w),{})
                if stats.get(pid):
                    raw = stats[pid]
                    reason = "Weekly stats"
                elif record.get("roster_status")=="INA":
                    raw,reason = {}, "Inactive"
                else:
                    before = weekly.get((pid,w-1),{}).get("nfl_team")
                    after = weekly.get((pid,w+1),{}).get("nfl_team")
                    team = pid if pid.isalpha() else before if before==after else None
                    if not team or len(playing[w])<20 or team in playing[w] or not any(
                            team in teams for teams in playing.values()):
                        continue
                    raw,reason = {}, "Bye"
                entries.append((y,w,pid,json.dumps(raw),reason))
    with storage(write=True) as db:
        db.bulk("draft_stats", entries)
    return len(entries)


def supplements(s):
    if not available() or str(s["id"])==str(s["year"]):
        return {}
    with storage() as db:
        if not db.postgres and not db.execute("select 1 from sqlite_master where name='draft_stats'").fetchone():
            return {}
        records = db.execute("select week,player,stats,source from draft_stats where season=?", (s["year"],))
        rules = s.get("scoring") or {}
        if not rules:
            return {}
        result = {}
        for w,pid,stats,source in records:
            row = json.loads(stats)
            value = sum((row.get(k) or 0)*v for k,v in rules.items() if v)
            result[w,pid] = (round(value,2),source)
        return result


def missing_scores(season):
    """Return missing player-weeks and players disqualified by contradictory scores."""
    last = season["settings"].get("last_scored_leg")
    games = [g for g in season["games"] if not g["playoff"] and g.get("matchup") is not None
             and (last is None or g["week"] <= last)]
    observed = {(g["week"], p["player"]): p["points"] for g in games
                for p in g["starters"] + g["bench"] if p.get("points") is not None}
    required = {(g["week"], p["player"]) for g in games for p in season["picks"]
                if p.get("player") not in (None, "", "0")}
    extra = supplements(season)
    conflicts = {pid for w, pid in required.intersection(observed, extra)
                 if abs(observed[w, pid] - extra[w, pid][0]) > .011}
    missing = {(w, pid) for w, pid in required - observed.keys()
               if (w, pid) not in extra or pid in conflicts}
    return missing, conflicts


def candidate(pid, stats, record, rules):
    """Require positive evidence. A release, absent roster or absent box score cannot prove zero."""
    import math
    if not rules or not isinstance(stats, dict) or len(stats) < 100:
        return None
    if pid in stats:
        raw = stats[pid]
        if (not isinstance(raw, dict) or not any(k in raw and v for k, v in rules.items())
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in raw.values())
                or record.get("roster_status") == "INA"):
            return None
        return json.dumps(raw), "Weekly stats"
    if (record.get("roster_status") == "INA" and not record.get("game_log")
            and not any(record.get(k) for k in ("offense_snaps", "defense_snaps", "special_snaps"))):
        return "{}", "Inactive"
    return None


def insert_missing(entries):
    if not entries:
        return 0
    with storage(write=True) as db:
        return sum(db.execute(
            "insert into draft_stats(season,week,player,stats,source) values(?,?,?,?,?) "
            "on conflict(season,week,player) do nothing", row).rowcount for row in entries)
