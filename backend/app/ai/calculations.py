"""Offline manager rankings over selected imported Sleeper seasons."""
from collections import defaultdict
from fractions import Fraction
from math import isfinite

LABELS = {
    "points_against": "Points against", "points_for": "Points for",
    "expected_wins": "Expected wins", "schedule_luck": "Wins short",
    "bench": "Bench points", "best_week": "Best weekly score",
    "keeper_points": "Keeper points", "exclude_round": "Remaining points",
    "wins": "Wins", "trades": "Trades",
}
METHOD = {
    "points_against": "Sum of each head-to-head opponent’s score.",
    "points_for": "Sum of weekly matchup scores including any adjustments. Standings totals may differ.",
    "expected_wins": "Each week counts the fraction of other teams outscored, with half credit for ties.",
    "schedule_luck": "Expected wins minus actual head-to-head wins. Expected wins use every possible weekly opponent. Ties count half. Positive gaps indicate bad schedule luck.",
    "bench": "All recorded bench points, regardless of lineup eligibility.",
    "best_week": "Highest single matchup score, including any adjustments.",
    "keeper_points": "Starter points from players marked as keepers, credited to whoever started them.",
    "wins": "Sleeper standings wins, including any league median wins.",
    "trades": "Completed trades across all imported weeks, counted once per participating team.",
}
ALL_PLAY = {"schedule_luck", "expected_wins"}
LINEUPS = {"keeper_points", "exclude_round", "bench"}


def number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Missing or invalid score.")
    return Fraction(str(value))


def display(value):
    return round(float(value), 2)


def grid(title, columns, rows):
    return dict(title=title, columns=columns, rows=rows, inline=True, truncated=False)


def weeks(season, teams):
    settings = season.get("settings") or {}
    start = settings.get("start_week") or 1
    end = settings.get("last_scored_leg")
    playoff = settings.get("playoff_week_start") or 19
    by_week = defaultdict(dict)
    for game in season["games"]:
        w = game["week"]
        if game["playoff"] or not start <= w < playoff or (end is not None and w > end):
            continue
        if game["team"] in by_week[w]:
            raise ValueError("Duplicate team-week.")
        by_week[w][game["team"]] = game
    last = max(by_week, default=0) if end is None else min(end, playoff - 1)
    if last < start:
        raise ValueError("No scored weeks.")
    for w in range(start, last + 1):
        group = by_week[w]
        if group.keys() != teams.keys() or not any(g.get("points") for g in group.values()):
            raise ValueError(f"Week {w} has incomplete scoring.")
        yield w, group, {t: number(g.get("points")) for t, g in group.items()}


def draft_filter(season, metric, round_number):
    picks = season.get("picks") or []
    if (len({p.get("draft") for p in picks}) != 1 or
            any(not p.get("draft") or p.get("kind") == "auction" or not p.get("player") for p in picks)
            or len({p["player"] for p in picks}) != len(picks)):
        raise ValueError("Need one unambiguous non-auction draft.")
    if metric == "keeper_points":
        selected = {p["player"] for p in picks if p.get("keeper") is True}
    else:
        selected = {p["player"] for p in picks if p.get("round") == round_number}
        if len(selected) != len(season["teams"]):
            raise ValueError("Incomplete draft round.")
    if not selected:
        raise ValueError("No matching picks recorded.")
    return selected


def season_values(s, teams, metric, round_number):
    values = dict.fromkeys(teams, Fraction())
    details = defaultdict(list)
    if metric == "wins":
        return {t: number(team.get("wins")) for t, team in teams.items()}, details
    if metric == "trades":
        seen = set()
        for tx in s["transactions"]:
            if tx["type"] != "trade" or tx.get("status", "complete") != "complete":
                continue
            members = set(tx.get("teams") or [])
            if len(members) < 2 or not members <= teams.keys() or (tx.get("id") and tx["id"] in seen):
                raise ValueError("Ambiguous trade participants or duplicate trade.")
            seen.add(tx.get("id"))
            for t in members:
                values[t] += 1
                partners = ", ".join(teams[p]["name"] for p in sorted(members - {t}))
                details[t].append([tx["week"], partners])
        return values, details

    selected = draft_filter(s, metric, round_number) if metric in {"exclude_round", "keeper_points"} else set()
    players = defaultdict(lambda: defaultdict(list))
    for w, group, scores in weeks(s, teams):
        for t, game in group.items():
            score = scores[t]
            if metric == "best_week":
                if not details[t] or score > values[t]:
                    values[t] = score
                    details[t] = [[w, display(score)]]
                elif score == values[t]:
                    details[t].append([w, display(score)])
                continue
            if metric in LINEUPS:
                lineup = game.get("bench" if metric == "bench" else "starters")
                if lineup is None or len({p.get("player") for p in lineup}) != len(lineup):
                    raise ValueError("Missing or duplicated lineup.")
                if metric != "bench" and (not lineup or abs(sum(number(p.get("points")) for p in lineup)
                                                             - score) > Fraction(1, 100)):
                    raise ValueError("Starter points do not reconcile.")
                for p in lineup:
                    if not p.get("player"):
                        raise ValueError("Missing player ID.")
                    if (p["player"] in selected) == (metric == "keeper_points"):
                        points = number(p.get("points"))
                        values[t] += points
                        players[t][p["player"], p.get("name") or "Unknown"].append(points)
                continue
            if metric == "points_for":
                values[t] += score
                details[t].append([w, display(score)])
                continue
            opponents = [other for other, g in group.items()
                         if other != t and game.get("matchup") is not None and g.get("matchup") == game["matchup"]]
            if len(opponents) != 1:
                raise ValueError("Incomplete head-to-head schedule.")
            opponent = opponents[0]
            against = scores[opponent]
            row = [w, teams[opponent]["name"], display(score), display(against)]
            if metric == "points_against":
                values[t] += against
            else:
                def outcome(other):
                    return Fraction(int(score > other) * 2 + int(score == other), 2)
                expected = sum(outcome(v) for k, v in scores.items() if k != t) / (len(scores) - 1)
                actual = outcome(against)
                values[t] += expected if metric == "expected_wins" else expected - actual
                row.extend([display(expected), display(actual)])
            details[t].append(row)
    for t, contributions in players.items():
        details[t] = sorted([[name, len(points), display(sum(points))]
                             for (_, name), points in contributions.items()], key=lambda r: -r[-1])
    return values, details


def calculate(seasons, metric, round_number=None):
    if not seasons or metric not in LABELS:
        raise ValueError("Unknown metric or empty season selection.")
    if metric == "exclude_round":
        if type(round_number) is not int or round_number < 1:
            raise ValueError("Choose a positive draft round.")
    elif round_number is not None:
        raise ValueError("Unexpected draft round.")
    years = sorted(s["year"] for s in seasons)
    if len(set(years)) != len(years):
        raise ValueError("Duplicate seasons.")
    totals, names = {}, {}
    by_manager = defaultdict(list)
    details = defaultdict(list)
    for s in sorted(seasons, key=lambda s: s["year"]):
        teams = {t["id"]: t for t in s["teams"]}
        managers = {t: team.get("manager") if len(years) > 1 else t for t, team in teams.items()}
        if (not teams or len(teams) != len(s["teams"]) or len(set(managers.values())) != len(teams)
                or (len(years) > 1 and not all(managers.values()))):
            raise ValueError("Missing or ambiguous manager identity.")
        values, evidence = season_values(s, teams, metric, round_number)
        for t, value in values.items():
            key = managers[t]
            names[key] = teams[t]["name"]
            by_manager[key].append([s["year"], names[key], display(value)])
            details[key].extend([[s["year"], *row] for row in evidence[t]])
            totals[key] = (max(value, totals.get(key, value)) if metric == "best_week"
                           else totals.get(key, 0) + value)
    ranking = sorted(totals, key=totals.get, reverse=True)
    leaders = [k for k in ranking if totals[k] == totals[ranking[0]]]
    label = LABELS[metric]
    title = f"Without round {round_number}" if metric == "exclude_round" else label
    rows = [[names[k], display(totals[k]), len(by_manager[k])] for k in ranking]
    tables = [grid(title, ["Team", label, "Seasons"], rows)]
    if len(years) > 1:
        tables.append(grid("Season breakdown", ["Latest team", "Season", "Team that year", label],
                           [[names[k], *row] for k in ranking for row in by_manager[k]]))
    columns = ["Season", "Week", "Opponent", "Scored", "Allowed"]
    if metric in ALL_PLAY:
        columns += ["Expected wins", "Actual wins"]
    elif metric in LINEUPS:
        columns = ["Season", "Player", "Weeks", "Points"]
    elif metric in {"best_week", "points_for"}:
        columns = ["Season", "Week", "Points"]
    elif metric == "trades":
        columns = ["Season", "Week", "Trade partners"]
    for k in leaders:
        if details[k]:
            tables.append(grid(names[k] + " · Breakdown", columns, details[k]))
    explanation = METHOD.get(metric, f"Starter points excluding round {round_number} picks even after trades. No substitutions.")
    if metric not in {"trades", "wins"}:
        explanation += " Regular-season weeks through the last imported score."
    if len(years) > 1:
        explanation += " Grouped by manager using their latest selected team name."
    leader_names = ", ".join(names[k] for k in leaders)
    amount = rows[0][1]
    summary = f"{leader_names} led with {amount:,.2f} {label.lower()}."
    if metric in {"trades", "wins"}:
        noun = metric if amount != 1 else metric[:-1]
        summary = f"{leader_names} recorded the most {metric} ({int(amount)} {noun})."
    elif metric == "schedule_luck":
        summary = (f"{leader_names} fell {amount:.2f} wins short of expectation."
                   if amount > 0 else "Every team matched its expected wins.")
    elif metric == "best_week":
        year, week, _ = max(details[leaders[0]], key=lambda row: row[-1])
        summary = f"{leader_names} had the highest weekly score at {amount:,.2f} points."
        if len(leaders) == 1:
            summary = f"{leader_names} scored a league-high {amount:,.2f} points in Week {week} of {year}."
    elif metric == "exclude_round":
        summary = f"{leader_names} led with {amount:,.2f} starter points after removing round {round_number} picks."
    return dict(summary=summary,
                years=years, tables=tables, rows=[], explanation=explanation,
                chart=dict(title=title, labels=[r[0] for r in rows],
                           series=[dict(name=label, values=[r[1] for r in rows])]))
