"""Reconcile displayed scenario evidence, without querying the source database."""
from collections import Counter
from decimal import Decimal, DecimalException, ROUND_HALF_UP
import re


def _number(value):
    text = str(value)
    if not re.fullmatch(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", text):
        raise ValueError
    return Decimal(text.replace(",", ""))


def _require(condition):
    if not condition:
        raise ValueError


def _outcome(a, b):
    return "W" if a > b else "L" if a < b else "T"


def _trades(details):
    has_players = False
    for team in details:
        for side, field in (("received", "incoming"), ("sent", "outgoing")):
            subtotal = 0
            for player in team[side]:
                has_players = True
                starts = player["starts"]
                weeks = [s["week"] for s in starts]
                _require(len(set(weeks)) == len(weeks) and all(w > player["week"] for w in weeks))
                points = sum((_number(s["points"]) for s in starts), Decimal(0))
                _require(points.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) == _number(player["points"]))
                subtotal += _number(player["points"])
            _require(subtotal == _number(team[field]))
        _require(_number(team["incoming"]) - _number(team["outgoing"]) == _number(team["net"]))
    if not has_players:
        return "insufficient", "There are no traded players to check."
    return "verified", "Weekly starts add up to each player's total and both sides match the displayed net."


def _draft(tables, metrics):
    weeks = tables["Weekly decisions"]
    if not weeks:
        return "insufficient", "No weekly scores were available for the replay."
    actual = projected = complete = 0
    seen = set()
    for week, _, against, score, draft, gap, result in weeks:
        _require(week not in seen)
        seen.add(week)
        actual += _number(score)
        if draft is None:
            _require(gap is None and result == "Incomplete")
            continue
        complete += 1
        projected += _number(draft)
        _require(_number(draft) - _number(score) == _number(gap))
        before = _outcome(_number(score), _number(against))
        after = _outcome(_number(draft), _number(against))
        _require(result == f"{before} → {after}")
    _require(actual == _number(metrics["Actual PF"]))
    if "Draft-only scoring" in tables:
        _require(projected == sum(_number(row[-1]) for row in tables["Draft-only scoring"]))
    if complete < len(weeks):
        _require(all(metrics[k] in ("—", None) for k in ("Draft-only PF", "Difference")))
        return ("partial" if complete else "insufficient"), f"Only {complete} of {len(weeks)} weeks could be replayed."
    _require(projected == _number(metrics["Draft-only PF"]) and projected - actual == _number(metrics["Difference"]))
    if not tables.get("Draft-only scoring"):
        return "partial", "Weekly scores reconcile, but player totals are unavailable."
    return "estimated", "Weekly results and player totals reconcile. The lineup assumes hindsight."


def _gaps(players):
    gains = Counter()
    for team, week, _, _, _, usual, actual, gap in players:
        # Baselines can include half cents. Match the replay's rounding of the positive gap.
        expected = round(max(0, float(_number(usual)) - float(_number(actual))), 2)
        _require(_number(expected) == _number(gap))
        gains[team, week] += _number(gap)
    return gains


def _record(label):
    values = [int(n) for n in re.split("[–-]", label.split(" · ")[1])]
    _require(len(values) in (2, 3))
    return Counter(dict(zip("WLT", values)))


def _injury(tables, metrics):
    players = tables["Players behind the adjustment"]
    standings = tables["Regular-season standings"]
    if not players or not standings:
        return "insufficient", "Starter adjustments or standings are missing."
    gains = _gaps(players)
    names = [row[0] for row in standings]
    if len(set(names)) != len(names):
        return "partial", "Duplicate team names prevent matching individual adjustments."
    _require(all(team in names for team, _ in gains))
    changes = {name: Counter() for name in names}
    flips = 0
    matchups = tables["Matchups with changed scores"]
    for week, left, right, original, adjusted, label in matchups:
        _require(left in changes and right in changes and left != right)
        a, b = map(_number, original.split(" vs "))
        x, y = map(_number, adjusted.split(" vs "))
        _require(x - a == gains.pop((left, week), 0) and y - b == gains.pop((right, week), 0))
        changed = _outcome(a, b) != _outcome(x, y)
        _require(label == ("Changed" if changed else "Same"))
        flips += changed
        for team, before, after in ((left, _outcome(a, b), _outcome(x, y)),
                                    (right, _outcome(b, a), _outcome(y, x))):
            changes[team][before] -= 1
            changes[team][after] += 1
    _require(not any(gains.values()))
    _require(flips == metrics["Changed results"] and len(matchups) == metrics["Adjusted matchups"])
    totals = Counter()
    for team, *_, gap in players:
        totals[team] += _number(gap)
    games = 0
    for team, old, new, pf, replay, gain in standings:
        _require(_number(replay) - _number(pf) == _number(gain) == totals[team])
        before, after = _record(old), _record(new)
        games += sum(before.values())
        _require(all(after[k] - before[k] == changes[team][k] for k in "WLT"))
    _require(games == 2 * metrics["Scored matchups"])
    return "estimated", "Starter gaps reconcile with scores and record changes. Weekly notes cannot confirm an injury exit."


def _workload(table):
    if not table["rows"]:
        return "insufficient", "There are no workload comparisons to check."
    previous = None
    for _, _, _, _, _, prior, actual, delta, _ in table["rows"]:
        if str(delta).endswith(" pp"):
            _require(prior.endswith("%") and actual.endswith("%"))
            a, b, d = _number(prior[:-1]), _number(actual[:-1]), _number(delta[:-3])
            _require(0 <= a <= 100 and 0 <= b <= 100)
        else:
            a, b, d = map(_number, (prior, actual, delta))
            _require(min(a, b) >= 0)
        _require(abs(b - a - d) <= Decimal("0.0001") and d != 0)
        _require(previous is None or abs(d) <= previous)
        previous = abs(d)
        if "drops" in table["title"]:
            _require(d < 0)
        if "rises" in table["title"]:
            _require(d > 0)
    return "verified", "Displayed changes match the prior medians and current values in ranked order."


def _replay_chart(result, tables):
    chart = result.get("chart")
    if not chart:
        return
    if "Weekly decisions" in tables:
        rows = tables["Weekly decisions"]
        labels = [f"W{r[0]}" for r in rows]
        values = [[r[i] for r in rows] for i in (3, 4)]
    elif "Regular-season standings" in tables:
        rows = sorted(tables["Regular-season standings"], key=lambda r: -r[-1])
        labels = [r[0] for r in rows]
        values = [[r[-1] for r in rows]]
    else:
        return
    _require(chart["labels"] == labels and [s["values"] for s in chart["series"]] == values)


def check_scenario(result) -> tuple[str, str]:
    """Validate only claims supported by the supplied structured rows."""
    try:
        if result.get("trade_details"):
            return _trades(result["trade_details"])
        grids = result.get("tables") or []
        tables = {t["title"]: t["rows"] for t in grids}
        _replay_chart(result, tables)
        if "Weekly decisions" in tables:
            return _draft(tables, dict(result["metrics"]))
        if "Regular-season standings" in tables:
            return _injury(tables, dict(result["metrics"]))
        for table in grids:
            if "Prior median" in table["columns"] and "Change" in table["columns"]:
                return _workload(table)
        if result.get("adjustments") and result.get("evidence"):
            gains = _gaps(result["evidence"][0]["rows"])
            totals = Counter()
            for (team, _), gap in gains.items():
                totals[team] += gap
            _require(sum(gains.values()) == sum(_number(r[2]) for r in result["adjustments"]))
            _require(all(totals.pop(r["name"], None) == _number(r["value"]) for r in result["rows"]))
            _require(not totals)
            return "estimated", "Starter gaps match team totals. Injury-related losses remain estimates."
    except KeyError:
        return "partial", "Some supporting figures are missing, so reconciliation is incomplete."
    except (TypeError, ValueError, DecimalException, AttributeError, IndexError, OverflowError):
        return "failed", "The supporting scores or changes do not reconcile."
    return "insufficient", "There are no supporting calculation rows to check."
