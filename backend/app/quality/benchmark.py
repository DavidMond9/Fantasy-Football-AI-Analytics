"""Run python -m app.quality.benchmark for a deterministic offline chat baseline."""
import asyncio
from collections import Counter
from copy import deepcopy
import json
import os
from unittest.mock import patch

from app.ai.chat import answer
from app.fixtures.demo import sample

NAMES = ("Sunday Club", "Fourth & Long", "The Hounds", "Red Zone")


def player(team, suffix, points):
    key = f"{team}{suffix}"
    return dict(player=key, name="Player " + key, points=points)


def fixture():
    current = sample()[0]
    current["games"] = []
    # First-round picks 11 and 21 swap after week one. Each tuple holds
    # first-round, keeper and bench points. Week three is a playoff outlier.
    for week, scores in enumerate((
        [(50, 40, -2), (65, 35, 0), (30, 25, 6), (25, 30, 5)],
        [(10, 30, 5.25), (45, 35, 2), (40, 20, 0), (30, 40, 7)],
        [(100, 100, 100)] * 4,
    ), 1):
        for team, (first, keeper, bench) in enumerate(scores, 1):
            original = 3 - team if week > 1 and team <= 2 else team
            current["games"].append(dict(
                week=week, team=team, matchup=(team + 1) // 2, playoff=week == 3,
                points=first + keeper, starters=[player(original, 1, first), player(team, 3, keeper)],
                bench=[player(team, 2, bench)]))
    records = [(0, 2, 0, 130), (2, 0, 0, 180), (0, 1, 1, 115), (1, 0, 1, 125)]
    for team, record in zip(current["teams"], records, strict=True):
        team["wins"], team["losses"], team["ties"], team["points"] = record
    current["transactions"] = [
        dict(type="trade", week=1, id="a", teams=[1, 2], adds={"11": 2, "21": 1},
             drops={"11": 1, "21": 2}),
        dict(type="waiver", week=1, id="b", teams=[3]),
    ]
    old = deepcopy(current)
    old.update(year=2024, id="2024")
    a, b = old["teams"][:2]
    a["manager"], b["manager"] = b["manager"], a["manager"]
    a["name"], b["name"] = "Former A", "Former B"
    return [current, old]


# Independently hand-scored in NAMES order. Luck counts ties as half wins.
CASES = (
    ("luck", "Who was the unluckiest and why?", [.67, 0, 0, -.67]),
    ("follow_up", "Why?", [.67, 0, 0, -.67]),
    ("exclude_first", "Who scored the most without first-round picks?", [70, 70, 45, 70]),
    ("keepers", "Which team got the most points from keepers?", [70, 70, 45, 70]),
    ("peak", "Who had the highest scoring week?", [90, 100, 60, 70]),
    ("bench", "Rank teams by bench points.", [3.25, 2, 6, 12]),
    ("wins", "Rank teams by wins.", [0, 2, 0, 1]),
    ("trades", "Who made the most trades?", [1, 1, 0, 0]),
    ("trade_net", "Who gained the most net points from trades?",
     {"Fourth & Long": {"incoming": 45, "outgoing": 10, "net": 35}}),
    ("multi_wins", "Rank teams by wins.", [2, 2, 0, 2]),
    ("multi_peak", "Who had the highest scoring week?", [100, 100, 60, 70]),
    ("multi_bench", "Rank teams by bench points.", [5.25, 5.25, 12, 24]),
    ("custom", "Rank teams by total regular-season starter points.", [130, 180, 115, 125]),
)


def grade(case, expected, result):
    if case == "trade_net":
        rows = result.get("trade_details", [])
        actual = {r["team"]: {k: r[k] for k in ("incoming", "outgoing", "net")} for r in rows}
        values = [r["net"] for r in rows]
    else:
        rows = result["rows"]
        actual = {r["name"]: r["value"] for r in rows}
        values = [r["value"] for r in rows]
    if not rows:
        return dict(status="unsupported", reason=result.get("summary", "No numerical rows"))
    correct = actual == expected and len(rows) == len(expected) and values == sorted(values, reverse=True)
    return dict(status="correct" if correct else "incorrect", actual=actual, ranking=values)


async def benchmark():
    cases = []
    with patch.dict(os.environ, OPENAI_API_KEY="", DATABASE_URL=""), patch("app.analytics.impact.lookup", return_value={}):
        for case, question, targets in CASES:
            seasons = fixture()
            expected = targets if isinstance(targets, dict) else dict(zip(NAMES, targets, strict=True))
            previous = [CASES[0][1]] if case == "follow_up" else []
            scope = seasons if case.startswith("multi_") else None
            try:
                result = await answer(seasons[0], question, previous, scope)
                outcome = grade(case, expected, result)
            except Exception as exc:
                outcome = dict(status="error", error=type(exc).__name__)
            cases.append(dict(id=case, question=question, expected=expected, **outcome))
    counts = Counter(c["status"] for c in cases)
    return dict(mode="offline", fixture="two-week-demo-v1", total=len(cases),
                counts={s: counts[s] for s in ("correct", "incorrect", "unsupported", "error")},
                cases=cases)


if __name__ == "__main__":
    report = asyncio.run(benchmark())
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(int(bool(report["counts"]["incorrect"] or report["counts"]["error"])))
