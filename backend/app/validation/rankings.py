"""Cross-check ranking output against the selected snapshots without using the answer tools."""
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite


class CoverageError(Exception):
    """The source itself is too ambiguous to certify a ranking."""


def _number(value):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError
    return Fraction(str(value))


def _display(value):
    return round(float(value), 2)


def _draft(s, metric, rnd):
    picks = s["picks"]
    if (len({p["draft"] for p in picks}) != 1 or any(p.get("kind") == "auction" for p in picks)
            or len({p["player"] for p in picks}) != len(picks)):
        raise CoverageError("Draft records are incomplete or ambiguous.")
    if metric == "keeper_points":
        ids = {p["player"] for p in picks if p.get("keeper") is True}
        if not ids:
            raise CoverageError("Keeper flags are missing for a selected season.")
    else:
        ids = {p["player"] for p in picks if p["round"] == rnd}
        if not rnd or len(ids) != len(s["teams"]):
            raise CoverageError("The selected draft round is incomplete.")
    return ids


def _season(s, metric, rnd, parts, weekly):
    teams = {t["id"]: t for t in s["teams"]}
    if not teams or len(teams) != len(s["teams"]):
        raise CoverageError("Team records are missing or duplicated.")
    if metric == "wins":
        return {tid: _number(t["wins"]) for tid, t in teams.items()}
    if metric == "trades":
        trades = [t for t in s["transactions"] if t["type"] == "trade" and t.get("status", "complete") == "complete"]
        ids = [t["id"] for t in trades if t.get("id")]
        if len(ids) != len(set(ids)) or any(
                len(set(t.get("teams") or [])) < 2 or not set(t["teams"]) <= teams.keys() for t in trades):
            raise CoverageError("Trade participation could not be confirmed.")
        for tx in trades:
            for tid in tx["teams"]:
                partners = ", ".join(teams[p]["name"] for p in sorted(set(tx["teams"]) - {tid}))
                weekly[tid].append((tx["week"], partners))
        return {tid: sum(tid in tx["teams"] for tx in trades) for tid in teams}

    settings = s.get("settings") or {}
    regular = [g for g in s["games"] if not g["playoff"]]
    end = settings.get("last_scored_leg")
    if end is None:
        end = max((g["week"] for g in regular), default=0)
    weeks = range(settings.get("start_week") or 1, min(end + 1, settings.get("playoff_week_start") or 19))
    games = [g for g in regular if g["week"] in weeks]
    if not weeks or Counter((g["week"], g["team"]) for g in games) != Counter(
            (w, tid) for tid in teams for w in weeks):
        raise CoverageError("Some team scores are missing or duplicated.")
    scores, opponents = defaultdict(list), defaultdict(list)
    opponent_ids = defaultdict(set)
    for g in games:
        w = g["week"]
        points = _number(g["points"])
        scores[w].append(points)
        if g.get("matchup") is not None:
            opponents[w, g["matchup"]].append(points)
            opponent_ids[w, g["matchup"]].add(g["team"])
    for values in scores.values():
        if not any(values):
            raise CoverageError("A week has no confirmed scores.")
        values.sort()

    selected = _draft(s, metric, rnd) if metric in {"keeper_points", "exclude_round"} else set()
    totals = defaultdict(list)
    peaks = {}
    for g in games:
        week, tid, points = g["week"], g["team"], _number(g["points"])
        if metric in {"points_for", "best_week"}:
            value = points
            weekly[tid].append((week, _display(points)))
            if metric == "best_week" and (tid not in peaks or points > peaks[tid]["points"]):
                peaks[tid] = g
        elif metric in {"bench", "keeper_points", "exclude_round"}:
            group = g["bench" if metric == "bench" else "starters"]
            lineup = {p["player"]: _number(p["points"]) for p in group}
            if len(lineup) != len(group) or not all(lineup):
                raise CoverageError("The lineup contains missing or duplicate players.")
            value = sum(lineup.values())
            if metric != "bench":
                if not lineup or abs(value - points) > Fraction(1, 100):
                    raise CoverageError("Starter totals differ from matchup scores.")
                picked = sum(lineup.get(pid, 0) for pid in selected)
                value = picked if metric == "keeper_points" else value - picked
            include = set(lineup) & selected if metric == "keeper_points" else set(lineup) - selected
            for p in group:
                if p["player"] in include:
                    parts[tid][p["player"], p.get("name") or "Unknown"].append(lineup[p["player"]])
        elif metric in {"points_against", "expected_wins", "schedule_luck"}:
            pair = opponents[week, g.get("matchup")]
            if len(pair) != 2:
                raise CoverageError("Some opponents could not be confirmed.")
            other = sum(pair) - points
            value = other
            other_id, = opponent_ids[week, g["matchup"]] - {tid}
            detail = (week, teams[other_id]["name"], _display(points), _display(other))
            if metric != "points_against":
                # The average rank among tied scores gives the win share against all other teams.
                pool = scores[week]
                value = Fraction(bisect_left(pool, points) + bisect_right(pool, points) - 1, 2 * (len(pool) - 1))
                actual = Fraction(1, 2) if points == other else int(points > other)
                detail += (_display(value), _display(actual))
                if metric == "schedule_luck":
                    value -= actual
            weekly[tid].append(detail)
        else:
            raise CoverageError("This metric has no independent check.")
        totals[tid].append(value)
    combine = max if metric == "best_week" else sum
    for tid, game in peaks.items():
        for p in game.get("starters", []):
            if p.get("points") is not None:
                parts[tid][p["player"], p["name"]].append(_number(p["points"]))
    return {tid: combine(values) for tid, values in totals.items()}


def _reference(seasons, metric, rnd):
    history = defaultdict(list)
    names, ids = {}, {}
    contributions = defaultdict(list)
    weekly_details = defaultdict(list)
    for s in sorted(seasons, key=lambda s: s["year"]):
        parts = defaultdict(lambda: defaultdict(list))
        weekly = defaultdict(list)
        values = _season(s, metric, rnd, parts, weekly)
        for t in s["teams"]:
            key = t.get("manager") if len(seasons) > 1 else t["id"]
            if not key or (history[key] and history[key][-1][0] == s["year"]):
                raise CoverageError("Manager identities are missing or ambiguous.")
            for (_, name), entries in parts[t["id"]].items():
                contributions[key].append((s["year"], name, len(entries), _display(sum(entries))))
            for row in weekly[t["id"]]:
                if metric != "best_week" or row[1] == _display(values[t["id"]]):
                    weekly_details[key].append((s["year"], *row))
            names[key], ids[key] = t["name"], t["id"]
            history[key].append((s["year"], t["name"], values[t["id"]]))
    if len(set(names.values())) != len(names):
        raise CoverageError("Two teams share a name, so their results cannot be distinguished.")
    combine = max if metric == "best_week" else sum
    totals = {names[k]: (_display(combine(r[2] for r in rows)), len(rows), ids[k])
              for k, rows in history.items()}
    details = Counter((names[k], year, name, _display(value))
                      for k, rows in history.items() for year, name, value in rows)
    return (totals, details, {names[k]: rows for k, rows in contributions.items()},
            {names[k]: rows for k, rows in weekly_details.items()})


def _players(result, metric, expected, contributions):
    if metric not in {"bench", "exclude_round", "keeper_points", "best_week"}:
        return True
    shortcut = bool(result.get("rows"))
    if not shortcut and metric == "best_week":
        return True
    peak = max(v[0] for v in expected.values())
    leaders = {name for name, value in expected.items() if value[0] == peak}
    seen = set()
    tables = result.get("breakdowns", []) if shortcut else result["tables"][1:]
    for table in tables:
        if table["title"] == "Season breakdown":
            continue
        name = table["title"].rsplit(" · ", 1)[0]
        if name not in leaders or name in seen or table.get("verified", peak) != peak:
            return False
        seen.add(name)
        source = contributions.get(name, [])
        actual = Counter(map(tuple, table["rows"]))
        if actual != Counter(row[1:] if shortcut else row for row in source):
            return False
    return True


def _headline(summary, pairs):
    if not summary or summary.startswith(("All imported seasons ·", "Seasons with recorded keepers ·")):
        return True
    best = pairs[0][1]
    if summary == "Every team matched its expected wins.":
        return best == 0
    # Restrict parsing to the generated headline templates. Team names can contain numbers.
    for i, (_, value) in enumerate(pairs):
        if value != best:
            break
        prefix = ", ".join(name for name, _ in pairs[:i+1])
        if not summary.startswith(prefix + " "):
            continue
        match = re.match(r"(?: — | led with | fell | scored a league-high | had the highest weekly score at |"
                         r" recorded the most (?:wins|trades) \()(-?[\d,]+(?:\.\d+)?)\b", summary[len(prefix):])
        if match:
            return float(match[1].replace(",", "")) == best
    return False


def check_rankings(result, seasons, metric, round_number=None):
    """Return a status and a short explanation scoped to the numerical ranking."""
    rows, tables = result.get("rows") or [], result.get("tables") or []
    if not seasons or not (rows or tables):
        return "insufficient", "There are no ranking results to check."
    if result.get("years") is not None and sorted(result["years"]) != sorted(s["year"] for s in seasons):
        return "failed", "The ranking covers different seasons than requested."
    try:
        expected, details, contributions, weekly = _reference(seasons, metric, round_number)
    except CoverageError as exc:
        return "partial", str(exc)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return "partial", "Some source records are missing or invalid."

    failed = ("failed", "The ranking does not match the imported league records.")
    try:
        if rows:
            pairs = [(r["name"], r["value"]) for r in rows]
            if len(seasons) == 1 and any("team" in r and r["team"] != expected[r["name"]][2] for r in rows):
                return failed
        else:
            pairs = [(name, value) for name, value, count in tables[0]["rows"]]
            if any(count != expected[name][1] for name, _, count in tables[0]["rows"]):
                return failed
            if len(seasons) > 1 and Counter(map(tuple, tables[1]["rows"])) != details:
                return "failed", "The season breakdown does not match the team records."
        names, numbers = zip(*pairs)
        if (Counter(names) != Counter(expected.keys()) or list(numbers) != sorted(numbers, reverse=True)
                or any(_number(v) != _number(expected[n][0]) for n, v in pairs)):
            return failed
        if not rows and weekly:
            for grid in tables[1:]:
                if grid["title"] == "Season breakdown":
                    continue
                name = grid["title"].rsplit(" · ", 1)[0]
                if name not in weekly or Counter(map(tuple, grid["rows"])) != Counter(weekly[name]):
                    return "failed", "The weekly breakdown differs from the imported records."
        if not _players(result, metric, expected, contributions):
            return "failed", "The player breakdown differs from the imported lineups."
        if not _headline(result.get("summary"), pairs):
            return "failed", "The headline does not match the ranking."
        chart = result.get("chart")
        if chart and (chart["labels"] != list(names) or chart["series"][0]["values"] != list(numbers)):
            return "failed", "The chart differs from the ranking."
    except (KeyError, IndexError, ValueError, TypeError, ArithmeticError):
        return failed
    return "verified", f"Recalculated all {len(expected)} ranking totals from the imported records."
