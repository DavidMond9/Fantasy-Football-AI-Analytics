"""Exact random-opponent simulations. Count schedules in half-win units."""
from fractions import Fraction

from app.ai.calculations import display, grid, weeks

PROMPT = "Simulate random schedules this season."
COLUMNS = ["Team", "Actual wins", "Expected wins", "10th pct wins", "90th pct wins",
           "Perfect season %", "Win gap"]


def distribution(outcomes):
    """Count paths to each possible record without enumerating every schedule."""
    counts = [1]
    for losses, ties, wins in outcomes:
        next_counts = [0] * (len(counts) + 2)
        for units, count in enumerate(counts):
            for gain, choices in enumerate((losses, ties, wins)):
                next_counts[units + gain] += count * choices
        counts = next_counts
    return counts


def percentile(counts, pct):
    threshold = sum(counts) * pct
    cumulative = 0
    for units, count in enumerate(counts):
        cumulative += count
        if cumulative * 100 >= threshold:
            return units / 2
    raise ValueError("Invalid win distribution.")


def season_report(season):
    teams = {t["id"]: t["name"] for t in season["teams"]}
    if len(teams) < 2 or len(teams) != len(season["teams"]):
        raise ValueError("Need distinct teams for a schedule simulation.")
    outcomes = {t: [] for t in teams}
    actual = dict.fromkeys(teams, 0)
    details = []
    for week, games, scores in weeks(season, teams):
        for team, score in scores.items():
            matchup = games[team].get("matchup")
            rivals = [t for t in teams if t != team and games[t].get("matchup") == matchup]
            if matchup is None or len(rivals) != 1:
                raise ValueError(f"Week {week} needs complete head-to-head matchups.")
            rival = rivals[0]
            units = 2 if score > scores[rival] else int(score == scores[rival])
            actual[team] += units
            wins = sum(score > v for v in scores.values())
            ties = sum(score == v for v in scores.values()) - 1
            losses = len(teams) - 1 - wins - ties
            outcomes[team].append((losses, ties, wins))
            details.append([week, teams[team], display(score), teams[rival], display(scores[rival]),
                            ["L", "T", "W"][units], f"{wins}-{losses}-{ties}"])

    records = []
    for team, results in outcomes.items():
        counts = distribution(results)
        total = sum(counts)
        expected = Fraction(sum(i * n for i, n in enumerate(counts)), 2 * total)
        gap = Fraction(actual[team], 2) - expected
        records.append((gap, [teams[team], actual[team] / 2, display(expected),
                              percentile(counts, 10), percentile(counts, 90),
                              display(Fraction(100 * counts[-1], total)), display(gap)]))
    records.sort(key=lambda item: item[0])
    year = season["year"]
    lowest = records[0][0]
    names = ", ".join(row[0] for gap, row in records if gap == lowest)
    shortfall = "1 win" if lowest == -1 else f"{float(-lowest):.2f} wins"
    summary = (f"{year} · {names} fell furthest below expectation ({shortfall})."
               if lowest else f"{year} · Every team matched its expected wins.")
    return (summary, grid(f"{year} · Random schedules", COLUMNS, [r for _, r in records]),
            grid(f"{year} · Weekly matchups", ["Week", "Team", "Score", "Opponent",
                 "Opponent score", "Result", "All-play W-L-T"], details))


def simulate(seasons):
    if not seasons:
        raise ValueError("Choose an imported season.")
    reports = []
    for season in sorted(seasons, key=lambda s: s["year"]):
        try:
            reports.append(season_report(season))
        except ValueError as exc:
            raise ValueError(f"{season['year']} · {exc}") from exc
    summaries, rankings, matchups = zip(*reports)
    for year, ranking, detail in zip(sorted(s["year"] for s in seasons), rankings, matchups):
        ranking["simulation_year"] = detail["simulation_year"] = year
        detail["inline"] = False
    return dict(years=sorted(s["year"] for s in seasons), rows=[], summary=summaries[0],
                insights=list(summaries[1:]), tables=[*rankings, *matchups],
                explanation="Keep each regular-season score and draw a random opponent each week. "
                "Every other team is equally likely, including repeat opponents. "
                "The simulation counts every possible path. Ties earn half a win. "
                "Win gap is actual minus expected wins. Negative means a tougher schedule. "
                "The 10th and 90th percentiles show the low and high ends of typical outcomes. "
                "All-play shows each week's record against the entire field.",
                caveats="Head-to-head only. Perfect season means winning every included week outright. "
                "Percentages are rounded to two decimals. These scenarios use historical scores.")
