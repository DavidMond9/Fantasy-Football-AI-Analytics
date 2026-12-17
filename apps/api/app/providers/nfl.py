"""Shared public NFL data cache. No member, league or chat information."""
import csv
import gzip
import io
import json
import logging
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import httpx

from .opportunities import FIELDS, summarize

BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
FILES = ("weekly_rosters/roster_weekly", "snap_counts/snap_counts",
         "injuries/injuries", "stats_player/stats_player_week")
STATS = ("attempts", "passing_yards", "passing_tds", "passing_interceptions",
         "carries", "rushing_yards", "rushing_tds", "targets", "receptions",
         "receiving_yards", "receiving_tds", "target_share")


def cache():
    return Path(os.getenv("NFL_CACHE") or "nfl.sqlite3")


def fetch(path, year):
    url = f"{BASE}{path}_{year}.csv.gz"
    for attempt in range(3):
        try:
            response = httpx.get(url, timeout=35, follow_redirects=True)
            response.raise_for_status()
            return gzip.decompress(response.content)
        except httpx.HTTPError:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def rows(content, year):
    for row in csv.DictReader(io.TextIOWrapper(io.BytesIO(content), encoding="utf-8-sig")):
        if row["season"] == str(year) and (row.get("game_type") or row.get("season_type")) == "REG":
            yield {k: v if v not in ("", "NA") else None for k, v in row.items()}


def number(v):
    return None if v is None else float(v)


def combine(rosters, snaps, injuries, logs, plays=None):
    result = {}
    gsis, pfr = {}, {}
    for r in rosters:
        pid = r["sleeper_id"]
        if not pid or not pid.isdecimal():
            continue
        week = int(r["week"])
        key = (pid, week)
        if key in result and r["status"] in ("CUT", "TRD", "TRC"):
            continue
        result[key] = dict(nfl_team=r["team"], nfl_position=r["position"],
                           roster_status=r["status"], roster_code=r.get("status_description_abbr"))
        for index, identifier in ((gsis, r["gsis_id"]), (pfr, r["pfr_id"])):
            if identifier:
                idx = (identifier, week)
                index[idx] = key if index.get(idx, key) == key else None

    def match(row, index, field):
        key = index.get((row[field], int(row["week"])))
        return result.get(key)

    for r in snaps:
        rec = match(r, pfr, "pfr_player_id")
        if rec is not None:
            rec.update(nfl_team=r["team"], opponent=r["opponent"],
                       offense_snaps=number(r["offense_snaps"]), snap_share=number(r["offense_pct"]),
                       defense_snaps=number(r["defense_snaps"]), special_snaps=number(r["st_snaps"]))
    for r in injuries:
        rec = match(r, gsis, "gsis_id")
        if rec is not None:
            rec.update(report_status=r["report_status"], injury=r["report_primary_injury"],
                       secondary=r.get("report_secondary_injury"), practice=r.get("practice_status"),
                       practice_note=r.get("practice_primary_injury"))
    for r in logs:
        rec = match(r, gsis, "player_id")
        if rec is not None:
            rec.update({name: number(r.get(name)) for name in STATS})
            rec.update(nfl_team=r["team"], opponent=r.get("opponent_team"), game_log=1)
    if plays:
        opportunities, covered = summarize(plays)
        for (gsis_id, week), key in gsis.items():
            if key and (result[key]["nfl_team"], week) in covered:
                values = opportunities.get((gsis_id, week), {})
                result[key].update({name: values.get(name, 0) for name in FIELDS})
    return result


def sync(year, force=False):
    with closing(sqlite3.connect(cache(), timeout=15)) as db:
        db.execute("""create table if not exists nfl_week(
            season integer, player text, week integer, payload text, primary key(season,player,week))""")
        db.execute("create table if not exists refreshed(season integer primary key, updated integer)")
        stamp = db.execute("select updated from refreshed where season=?", (year,)).fetchone()
        if not force and stamp and time.time()-stamp[0] < 21600:
            return
        with ThreadPoolExecutor(max_workers=4) as pool:
            data = list(pool.map(lambda path: fetch(path, year), FILES))
        try:
            plays = fetch("pbp/play_by_play", year)
        except (httpx.HTTPError, OSError):
            logging.warning("No play-by-play feed for %s", year)
            plays = None
        records = combine(*(rows(blob, year) for blob in data), plays=plays)
        if not plays:
            for pid, week, prior in db.execute("select player,week,payload from nfl_week where season=?", (year,)):
                if (pid, week) in records:
                    records[pid, week].update({k:v for k,v in json.loads(prior).items() if k in FIELDS})
        if not records or not all(any(field in r for r in records.values())
                                  for field in ("game_log", "offense_snaps", "report_status")):
            raise ValueError(f"Incomplete NFL sources for {year}")
        with db:
            db.execute("delete from nfl_week where season=?", (year,))
            db.executemany("insert into nfl_week values(?,?,?,?)",
                           ((year, pid, week, json.dumps(row)) for (pid, week), row in records.items()))
            db.execute("insert or replace into refreshed values(?,?)", (year, int(time.time())))
        return len(records)


def refresh(years):
    for year in years:
        try:
            sync(year)
        except (httpx.HTTPError, ValueError, KeyError, OSError, sqlite3.Error, csv.Error):
            logging.warning("NFL refresh unavailable for %s. Keeping prior cache.", year)


def lookup(year, players):
    if not players or not cache().exists():
        return {}
    with closing(sqlite3.connect(cache().resolve().as_uri()+"?mode=ro", uri=True)) as db:
        ids = list(players)
        out = {}
        for start in range(0, len(ids), 500):
            batch = ids[start:start+500]
            marks = ",".join("?" for _ in batch)
            sql = f"select player,week,payload from nfl_week where season=? and player in ({marks})"
            for pid, week, payload in db.execute(sql, (year, *batch)):
                out[pid, week] = json.loads(payload)
        return out


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv(".env")
    for season in map(int, sys.argv[1:]):
        print(season, sync(season, force=True), flush=True)
