import os
from contextlib import closing

from app.ai.scope import resolve_scope
from app.validation.review import review
from app.ai.tools import simple_tool, run_tool
from app.analytics.trades import trade_answer
from app.ai.warehouse import warehouse

from app.analytics.rankings import Plan, calculate, across_seasons
from app.ai.analyst import investigate
from app.analytics.impact import report
from app.analytics.scenarios import scenario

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
    result = await _answer(data, question, previous, seasons, deep)
    return review(result, seasons or [data], PROMPTS.get(question))


async def _answer(data, question, previous, seasons, deep):
    available = seasons or [data]
    years = resolve_scope(question, previous, available) if question not in PROMPTS else None
    imported = {s["year"] for s in available}
    if years is not None and (not years or set(years) - imported):
        missing = ", ".join(map(str, sorted(set(years) - imported)))
        return dict(summary=(f"No imported data for {missing}." if missing else "No seasons selected."),
                    explanation="Available seasons include " + ", ".join(map(str, sorted(imported))) + ".",
                    years=[], rows=[])
    selected = [s for s in available if not years or s["year"] in years]
    replay = scenario(question, selected)
    if replay is not None:
        return replay
    ready = bool(os.getenv("OPENAI_API_KEY"))
    if question not in PROMPTS and not deep:
        spec = simple_tool(question, previous)
        if spec:
            try:
                return dict(run_tool(spec, available, years or [max(imported)]), calculation=spec)
            except ValueError as exc:
                if not ready or spec["metric"] == "random_schedule":
                    return dict(summary=str(exc), rows=[], years=years or [max(imported)])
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
    if metric == "luck":
        result["calculation"] = {"metric": "schedule_luck"}
    return dict(**result, source="Built-in calculation")
