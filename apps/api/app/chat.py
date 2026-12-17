import os
from contextlib import closing

from .trades import trade_answer
from .warehouse import warehouse

from .analytics import Plan, calculate, across_seasons
from .analyst import investigate
from .impact import report
from .scenarios import scenario

PROMPTS = {
    "Who was the unluckiest and why?": ("luck", None),
    "Which starters had snap drops and injury reports?": ("impact", None),
    "Who scored the most without first-round picks?": ("points", 1),
    "Which team got the most points from keepers?": ("keeper_points", None),
    "Who had the highest scoring week?": ("best_week", None),
    "Rank teams by bench points.": ("bench", None),
    "Rank teams by wins.": ("wins", None),
    "Who gained the most net points from trades?": ("trade_net", None),
    "Who made the most trades?": ("trades", None),
}

METHOD = {
    "points": "Sum actual regular-season starter points after removing everyone drafted in round one, including traded players. No substitutes are added.",
    "keeper_points": "Sum points only when players marked as keepers started in the regular season. Seasons without keeper flags are omitted.",
    "bench": "Add the weekly points of players who did not start. This does not account for positional eligibility.",
    "best_week": "Compare each team's highest recorded regular-season score, including commissioner adjustments.",
    "wins": "Use the wins reported in Sleeper standings, which can include league median games.",
    "trades": "Count completed trade transactions once per participating roster across the imported weeks.",
}


async def answer(data, question, previous, seasons=None, deep=False):
    replay = scenario(question, seasons or [data])
    if replay is not None:
        return replay
    ready = bool(os.getenv("OPENAI_API_KEY"))
    if ready and (deep or question not in PROMPTS or
                  (seasons and PROMPTS[question][0] in ("luck", "impact"))):
        return await investigate(seasons or [data], question, previous, deep)
    if question not in PROMPTS:
        last = previous[-1] if previous else ""
        if isinstance(last, dict):
            last = last["question"]
        if question.lower().strip(" .?!") in {"i dont understand", "i don't understand", "explain", "why"} and "luck" in last.lower():
            question = next(iter(PROMPTS))
        else:
            return dict(summary="Choose a suggested question or configure OPENAI_API_KEY for analysis.", rows=[])
    metric, excluded = PROMPTS[question]
    if metric == "trade_net":
        with closing(warehouse([data])) as db:
            return trade_answer(db, [data["year"]])
    if metric == "impact":
        if seasons:
            return dict(summary="Choose one season for this report.", rows=[])
        return report(data) or dict(summary="No eligible NFL snap history for this season yet.", rows=[])
    plan = Plan(metric=metric, exclude_round=excluded, week=None, playoffs=False)
    result = across_seasons(seasons, plan) if seasons else calculate(data, plan)
    if result["rows"] and metric in METHOD:
        result["explanation"] = METHOD[metric]
    return dict(**result, source="Built-in calculation")
