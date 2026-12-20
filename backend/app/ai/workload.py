"""Rank changes in offensive usage for regular-season fantasy starts."""
from math import isfinite

from app.analytics.impact import cross_season_metrics, metrics

LABELS = {"target_share": "target share", "targets": "targets",
          "carries": "carries", "snap_share": "offensive snap share"}
POSITIONS = {"QB", "RB", "WR", "TE"}


def _valid(value, share):
    if type(value) not in (int, float) or not isfinite(value) or value < 0:
        return False
    return value <= 1 if share else value % 1 == 0


def _format(value, share, change=False):
    unit = (" pp" if change else "%") if share else ""
    number = f"{value * 100 if share else value:.4f}".rstrip("0").rstrip(".")
    return ("+" if change and value > 0 else "") + number + unit


def _window(seasons, years, metric, share):
    scoped, data = [], {}
    needed = set(years) | {y - 1 for y in years}
    for s in seasons:
        year = int(s["year"])
        if year not in needed:
            continue
        last = (s.get("settings") or {}).get("last_scored_leg")
        games = [g for g in s["games"] if not g.get("playoff") and (last is None or g["week"] <= last)]
        snapshot = {**s, "games": games}
        scoped.append(snapshot)
        observations = data[year] = metrics(snapshot)
        for record in observations.values():
            if not _valid(record.get(metric), share):
                record[metric] = None
    if not set(years) <= data.keys():
        raise ValueError("One or more requested seasons are unavailable.")
    return scoped, data, cross_season_metrics(scoped, data)


def workload(seasons, years, metric, position=None, direction="drop", limit=10):
    """Compare starts with the median of four prior games, including bench appearances."""
    if (not isinstance(years, (list, tuple)) or not years
            or any(type(y) is not int for y in years) or len(set(years)) != len(years)
            or not isinstance(metric, str) or metric not in LABELS or direction not in ("drop", "rise")
            or (position is not None and (not isinstance(position, str) or position not in POSITIONS))
            or type(limit) is not int or not 1 <= limit <= 50):
        raise ValueError("Invalid workload scope, metric, direction, position or limit.")
    share = metric.endswith("_share")
    scoped, data, history = _window(seasons, years, metric, share)
    compared = total = 0
    matches = []
    for s in scoped:
        year = int(s["year"])
        if year not in years:
            continue
        names = {t["id"]: t["name"] for t in s.get("teams", [])}
        positions = s.get("player_positions") or {}
        seen = set()
        for g in s["games"]:
            for player in g["starters"]:
                pid, week = key = player["player"], g["week"]
                rec = data[year].get(key, {})
                pos = rec.get("nfl_position") or positions.get(pid)
                if pos not in POSITIONS or (position and pos != position):
                    continue
                if key in seen:
                    raise ValueError("Duplicate starter in the same player-week.")
                seen.add(key)
                total += 1
                baseline = history[year].get(key, {})
                now = rec.get(metric)
                if not baseline.get("usage_eligible") or now is None:
                    continue
                if metric == "snap_share":
                    delta = round(now - baseline["cross_usual_share"], 5)
                else:
                    delta = baseline.get(f"cross_{metric}_delta")
                if delta is None:
                    continue
                compared += 1
                if delta == 0 or (delta < 0) != (direction == "drop"):
                    continue
                matches.append((delta, year, week, player.get("name") or str(pid), pos,
                                names.get(g.get("team"), "Unknown"), now,
                                baseline["cross_previous_season_games"]))
    if not compared:
        raise ValueError("No eligible starter with four usable earlier games and complete workload data.")
    matches.sort(key=lambda item: (-abs(item[0]), item[1], item[2], item[3]))
    label = LABELS[metric]
    tables = []
    if matches:
        top, year, week, name, *_ = matches[0]
        tied = sum(item[0] == top for item in matches)
        amount = _format(abs(top), share, True).lstrip("+")
        if tied == 1:
            verb = "fell" if direction == "drop" else "rose"
            summary = f"{name}'s {label} {verb} by {amount} in Week {week} of {year}, the largest {direction}."
        else:
            summary = f"{tied} starts tied for the largest {direction} in {label} at {amount}."
        rows = [[year, week, name, pos, team, _format(now - delta, share), _format(now, share),
                 _format(delta, share, True), prior]
                for delta, year, week, name, pos, team, now, prior in matches[:limit]]
        tables.append(dict(title=f"Largest {direction}s in {label}", inline=True,
                           columns=["Year", "Week", "Starter", "Pos", "Fantasy team", "Prior median",
                                    "Actual", "Change", "Prior-year games"],
                           rows=rows, truncated=len(matches) > limit))
    else:
        summary = f"No {direction}s in {label} among {compared} comparable starts."
    explanation = (f"Compared {compared} of {total} identified {position or 'offensive'} starts. "
                   f"{len(matches)} showed a {direction}. Each baseline uses the four earlier qualifying "
                   "regular-season games with positive offensive snaps and known scores, including bench "
                   "games and the preceding year when NFL team and position match. "
                   "Missing measurements are excluded.")
    if share:
        explanation += " Changes are in percentage points (pp)."
    return dict(summary=summary, years=sorted(years), explanation=explanation, tables=tables, rows=[])
