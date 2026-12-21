"""Check random schedule odds independently using cumulative schedule counts."""
from collections import Counter
from fractions import Fraction

from app.ai.calculations import display, weeks

_COLUMNS = ["Team", "Actual wins", "Expected wins", "10th pct wins", "90th pct wins",
            "Perfect season %", "Win gap"]


def _row(team, name, schedule):
    actual = 0
    opponents = len(schedule[0][2]) - 1
    cumulative = [1]  # Number of schedules at or below each half-win threshold.
    for _, games, points in schedule:
        matchup = games[team]["matchup"]
        rivals = [t for t in games if t != team and games[t]["matchup"] == matchup]
        if matchup is None or len(rivals) != 1:
            raise ValueError("Incomplete head-to-head schedule.")
        outcomes = {t: int(score <= points[team]) + int(score < points[team])
                    for t, score in points.items() if t != team}
        actual += outcomes[rivals[0]]
        padded = [0, 0, *cumulative, cumulative[-1], cumulative[-1]]
        cumulative = [sum(padded[i + 2 - result] for result in outcomes.values())
                      for i in range(len(cumulative) + 2)]

    count = opponents ** len(schedule)
    expected = Fraction(sum(count - c for c in cumulative), 2 * count)
    actual = Fraction(actual, 2)
    perfect = Fraction(100 * (count - cumulative[-2]), count)

    def quantile(tenths):
        return next(i / 2 for i, c in enumerate(cumulative) if 10 * c >= tenths * count)

    gap = actual - expected
    return gap, (name, display(actual), display(expected), quantile(1), quantile(9),
                 display(perfect), display(gap))


def _matches(table, season):
    teams = {t["id"]: t["name"] for t in season["teams"]}
    if len(teams) < 2 or len(teams) != len(season["teams"]):
        return False
    if (table["title"] != f"{season['year']} · Random schedules" or table["columns"] != _COLUMNS
            or table.get("truncated") or len(table["rows"]) != len(teams)):
        return False
    schedule = list(weeks(season, teams))
    expected = sorted(_row(t, name, schedule) for t, name in teams.items())
    # Exact gaps enforce order, but equal gaps can be displayed in any order.
    reported = []
    for (gap, _), row in zip(expected, table["rows"]):
        if not row or any(type(v) not in (int, float) for v in row[1:]):
            return False
        reported.append((gap, tuple(row)))
    return Counter(expected) == Counter(reported)


def check_simulation(answer, seasons):
    tables = answer.get("tables")
    if not seasons or not tables:
        return "insufficient", "No schedule results were available to check."
    try:
        ordered = sorted(seasons, key=lambda s: s["year"])
        if len(tables) >= len(ordered) and all(_matches(tables[i], s) for i, s in enumerate(ordered)):
            return "verified", "Checked win totals, ranges and perfect-season odds against weekly scores."
    except (KeyError, TypeError, ValueError, IndexError, OverflowError):
        pass
    return "failed", "The schedule results did not match the imported matchups."
