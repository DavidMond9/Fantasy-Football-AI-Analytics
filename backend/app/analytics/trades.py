"""Reconcile net trade scoring against actual post-trade starts."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import re

from app.ai.warehouse import warehouse
from contextlib import closing


def cents(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ledger(db):
    clubs = {(y, t): (manager, name) for y, t, manager, name in db.execute(
        "select season,team,manager,name from teams order by season")}
    names = {manager: name for manager, name in clubs.values()}
    sides = defaultdict(lambda: {"received": [], "sent": []})
    # Follow each acquisition until the next departure. Count a player-week once,
    # including a start made before a subsequent trade in that same scoring week.
    rows = db.execute("""
        with legs as (
          select distinct a.season, a.week, a.player, a.name, a.team, d.team sender,
                 (select min(x.week) from moves x where x.season=a.season and x.player=a.player
                    and x.team=a.team and x.action='drops' and x.week>a.week) departure
          from moves a join moves d using(season,week,move,player)
          where a.kind='trade' and a.action='adds' and d.action='drops' and a.team<>d.team
        ), starts as (
          select l.* from lineups l join games g using(season,week,team)
          where g.lineup_verified=1 and l.playoff=0 and l.started=1 and l.points is not null
        )
        select x.season,x.week,x.player,coalesce(x.name,s.name,x.player),x.team,x.sender,s.week,s.points
        from legs x left join starts s on s.season=x.season and s.player=x.player and s.team=x.team
          and s.week>x.week and (x.departure is null or s.week<=x.departure)
        order by x.season,x.week,s.week
    """)
    transfers = {}
    credited = set()
    for year, week, pid, player, receiver, sender, played, points in rows:
        key = (year, week, pid, receiver, sender)
        entry = transfers.setdefault(key, dict(player=player, year=year, week=week, starts=[]))
        if played is not None and (year, played, pid) not in credited:
            credited.add((year, played, pid))
            entry["starts"].append(dict(week=played, points=points))
    for (year, _, _, receiver, sender), entry in transfers.items():
        incoming, to_name = clubs[year, receiver]
        outgoing, from_name = clubs[year, sender]
        total = sum(Decimal(str(g["points"])) for g in entry["starts"])
        entry["points"] = cents(total) / 100
        sides[incoming]["received"].append(dict(entry, partner=from_name))
        sides[outgoing]["sent"].append(dict(entry, partner=to_name))
    ranking = []
    for manager, group in sides.items():
        amounts = {}
        for side, players in group.items():
            players.sort(key=lambda p: -p["points"])
            amounts[side] = sum(cents(p["points"]) for p in players)
        ranking.append(dict(team=names[manager], **group,
                            incoming=amounts["received"]/100, outgoing=amounts["sent"]/100,
                            net=(amounts["received"]-amounts["sent"])/100))
    return sorted(ranking, key=lambda r: -r["net"])


def trade_answer(db, years):
    ranking = ledger(db)
    if not ranking:
        return dict(summary="No player trades were recorded for these seasons.", rows=[], years=years)
    leaders = [r for r in ranking if r["net"] == ranking[0]["net"]]
    label = ", ".join(r["team"] for r in leaders)
    return dict(summary=f"{label} led the league in net trade points.", years=years,
                rows=[], trade_details=leaders, explanation="Only verified regular-season starts after the trade week count. "
                "Sent players earn points for their new team. Picks and bench points are excluded.")


def saved_trade(message):
    return (not message.get("trade_details") and
            re.search(r"\bnet\b", message["question"], re.I) and
            "trade" in message["question"].lower() and
            any(e["id"] == message.get("display") and e["columns"] == ["Team", "Points from players received", "Points from players sent", "Net points"]
                for e in message.get("evidence", [])))


def restore(message, seasons, cache):
    """Never attach current player stats to an old answer unless all amounts reconcile."""
    years = tuple(sorted(message.get("years") or [message.get("year")]))
    if years not in cache:
        with closing(warehouse([s for s in seasons if s["year"] in years])) as db:
            cache[years] = ledger(db)
    evidence = next(e for e in message["evidence"] if e["id"] == message.get("display"))
    details = []
    for name, plus, minus, net in evidence["rows"]:
        if None in (plus, minus, net):
            return
        matches = [r for r in cache[years] if r["team"] == name and
                   [cents(r[k]) for k in ("incoming", "outgoing", "net")] ==
                   [cents(plus), cents(minus), cents(net)]]
        if len(matches) != 1:
            message["caveats"] = "The current lineups don’t match this saved total. Ask again for updated results."
            return
        details.append(matches[0])
    message["trade_details"] = details
