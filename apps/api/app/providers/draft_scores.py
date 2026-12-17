"""Supplement missing roster scores using public Sleeper game stats and NFL schedules."""
import csv
import io
import json
import logging
import sqlite3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import httpx

from .nfl import BASE, cache, lookup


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
    with closing(sqlite3.connect(cache(),timeout=15)) as db, db:
        db.execute("""create table if not exists draft_stats(season int,week int,player text,
                   stats text,source text,primary key(season,week,player))""")
        db.executemany("insert or replace into draft_stats values(?,?,?,?,?)",entries)
    return len(entries)


def supplements(s):
    if not cache().exists() or str(s["id"])==str(s["year"]):
        return {}
    with closing(sqlite3.connect(cache().resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("select 1 from sqlite_master where name='draft_stats'").fetchone():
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

