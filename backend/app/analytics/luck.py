"""Schedule luck in head-to-head win equivalents."""
from collections import defaultdict
from fractions import Fraction

from app.analytics.impact import report


def schedule_luck(data, plan):
    if plan.week or plan.playoffs or plan.exclude_round:
        return dict(summary="Schedule luck uses the full regular season with actual starters.", rows=[])
    teams = {t["id"]: t["name"] for t in data["teams"]}
    weeks = defaultdict(list)
    for game in data["games"]:
        if not game["playoff"]:
            weeks[game["week"]].append(game)

    expected = defaultdict(Fraction)
    actual = defaultdict(Fraction)
    examples = defaultdict(list)
    count = 0

    def win(a, b):
        return Fraction(int(a > b) * 2 + int(a == b), 2)

    for week, games in sorted(weeks.items()):
        if not any(g["points"] for g in games):
            continue
        if len(games) != len(teams) or {g["team"] for g in games} != set(teams):
            return dict(summary=f"Week {week} is missing scores. Refresh the league and try again.", rows=[])
        for g in games:
            team, points = g["team"], g["points"]
            others = [o for o in games if o["team"] != team]
            opponents = [o for o in others if o["matchup"] == g["matchup"]]
            if g["matchup"] is None or len(opponents) != 1:
                return dict(summary=f"Week {week} lacks a full head-to-head schedule.", rows=[])
            opponent = opponents[0]
            actual[team] += win(points, opponent["points"])
            expected[team] += sum(win(points, o["points"]) for o in others) / len(others)
            if points < opponent["points"]:
                beaten = sum(points > o["points"] for o in others)
                examples[team].append((beaten, week, points, opponent["points"]))
        count += 1
    if not count:
        return dict(summary="No scored regular-season games yet.", rows=[])

    gap = {t: expected[t] - actual[t] for t in teams}
    order = sorted(teams, key=gap.get, reverse=True)
    rows = [dict(team=t, name=teams[t], value=round(float(gap[t]), 2)) for t in order]
    first = order[0]
    tied = [t for t in order if gap[t] == gap[first]]
    summary = "Every team matched its expected wins."
    if gap[first] > 0:
        names = ", ".join(teams[t] for t in tied)
        summary = f"{names} fell {float(gap[first]):.2f} wins short of expectation."
    text = (f"Across {count} regular-season weeks, {teams[first]} earned {float(actual[first]):g} "
            f"head-to-head wins. Their weekly scores would average {float(expected[first]):.2f} wins "
            "against a randomly selected opponent each week. Ties count as half a win. ")
    if examples[first]:
        beaten, week, score, against = max(examples[first])
        text += (f"In Week {week}, they lost {score:.2f} to {against:.2f} despite outscoring "
                 f"{beaten} of {len(teams)-1} possible opponents. ")
    text += "Positive values mean fewer wins than expected. Negative values mean more wins than expected."
    result = dict(summary=summary, explanation=text, rows=rows)
    context = report(data, first)
    if context:
        result["explanation"] += f"\n\nSeparate injury context for {teams[first]} · " + context["summary"]
        result["caveats"] = "These estimates do not change schedule luck or official scores. " + context["explanation"]
        result["evidence"] = context.get("evidence", [])
    return result
