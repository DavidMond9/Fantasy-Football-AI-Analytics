"""Sleeper transport and normalization. No database or chat dependencies."""
import asyncio
import time

import httpx

from .sleeper import preview

_limit = asyncio.Semaphore(5)
_players = {}
_positions = {}
_updated = 0
_lock = asyncio.Lock()


async def get(client, path):
    for attempt in range(3):
        async with _limit:
            try:
                result = await client.get("/v1/" + path)
                if result.status_code not in (429, 502, 503, 504) or attempt == 2:
                    result.raise_for_status()
                    return result.json()
            except httpx.TransportError:
                if attempt == 2:
                    raise
        await asyncio.sleep(2 ** attempt)


async def players(client):
    global _players, _updated
    async with _lock:
        if time.time() - _updated > 86400:
            data = await get(client, "players/nfl")
            _positions.clear()
            _positions.update({key: row.get("position") for key, row in data.items()})
            _players = {key: row.get("full_name") or key for key, row in data.items()}
            _updated = time.time()
        return _players


async def season(client, info, names, state):
    root = "league/" + info["id"]
    league, users, rosters, drafts, bracket, traded = await asyncio.gather(
        *(get(client, root + path) for path in
          ("", "/users", "/rosters", "/drafts", "/winners_bracket", "/traded_picks")))
    if league.get("sport") != "nfl":
        raise ValueError("Only NFL leagues are supported")
    settings = league["settings"]
    year = int(info["season"])
    first_playoff = settings.get("playoff_week_start") or (18 if year < 2021 else 19)
    last = 17 if year < 2021 else 18
    if league["status"] in ("pre_draft", "drafting"):
        last = 0
    elif str(year) == state["season"] and state["season_type"] == "regular":
        last = min(last, state["week"])
    owners = {u["user_id"]: u for u in users}
    teams = []
    for r in rosters:
        u = owners.get(r["owner_id"], {})
        s = r.get("settings") or {}
        teams.append(dict(id=r["roster_id"], manager=r["owner_id"],
                          name=(u.get("metadata") or {}).get("team_name") or u.get("display_name")
                          or f"Team {r['roster_id']}", wins=s.get("wins", 0), losses=s.get("losses", 0),
                          ties=s.get("ties", 0), points=round(s.get("fpts", 0)+s.get("fpts_decimal", 0)/100, 2),
                          roster=r.get("players") or []))
    picks, games, transactions = [], [], []
    for draft in drafts:
        if draft.get("status") == "pre_draft":
            continue
        for p in await get(client, "draft/" + draft["draft_id"] + "/picks") or []:
            key = p["player_id"]
            picks.append(dict(player=key, name=names.get(key, key), team=p.get("roster_id"),
                              round=p["round"], pick=p["pick_no"], keeper=bool(p.get("is_keeper")),
                              draft=draft["draft_id"], kind=draft.get("type")))
    slots = league.get("roster_positions") or []
    start = settings.get("start_week") or 1
    paths = [("matchups", w) for w in range(start, last + 1)]
    paths += [("transactions", w) for w in range(1, max(last, 1)+1)]
    batches = await asyncio.gather(*(get(client, f"{root}/{kind}/{week}") for kind, week in paths))
    for (kind, week), rows in zip(paths, batches):
        for row in rows or []:
            if kind == "transactions":
                if row.get("status") == "complete":
                    transactions.append(dict(week=week, type=row["type"], teams=row.get("roster_ids"),
                                             adds=row.get("adds"), drops=row.get("drops"),
                                             picks=row.get("draft_picks"), id=row["transaction_id"],
                                             bid=(row.get("settings") or {}).get("waiver_bid")))
                continue
            if row.get("points") is None:
                continue
            starters = row.get("starters") or []
            scores = row.get("players_points") or {}
            values = row.get("starters_points") or []
            lineup = []
            for i, key in enumerate(starters):
                if key and key != "0":
                    lineup.append(dict(player=key, name=names.get(key, key),
                                       slot=slots[i] if i < len(slots) else None,
                                       points=values[i] if i < len(values) else scores.get(key)))
            override = row.get("custom_points")
            games.append(dict(team=row["roster_id"], week=week, matchup=row.get("matchup_id"),
                              playoff=week >= first_playoff, points=override if override is not None else row["points"],
                              starters=lineup, bench=[dict(player=k, name=names.get(k,k), points=scores.get(k))
                              for k in row.get("players") or [] if k not in starters]))
    keys = {p["player"] for g in games for p in g["starters"] + g["bench"]}
    keys.update(p["player"] for p in picks)
    return dict(player_positions={k: _positions.get(k) for k in keys}, year=year, id=info["id"], name=info["name"], teams=teams, picks=picks, games=games,
                transactions=transactions, bracket=bracket, traded=traded, settings=settings,
                scoring=league.get("scoring_settings"), positions=league.get("roster_positions"))


async def download(league_id):
    async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=30) as client:
        history = await preview(league_id, client)
        names, state = await asyncio.gather(players(client), get(client, "state/nfl"))
        return [await season(client, item, names, state) for item in history]
