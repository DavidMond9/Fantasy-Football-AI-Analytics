"""Deterministic metrics over one normalized season."""
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: Literal["points", "keeper_points", "bench", "best_week", "wins", "trades", "luck", "unsupported"]
    exclude_round: int | None = Field(ge=1, le=100)
    week: int | None = Field(ge=1, le=18)
    playoffs: bool


def calculate(data, plan):
    metric = plan.metric
    if metric == "luck":
        from app.analytics.luck import schedule_luck
        return schedule_luck(data, plan)
    draft = plan.exclude_round or metric == "keeper_points"
    if (metric == "unsupported" or (plan.exclude_round and metric != "points")
            or (metric in ("trades", "wins") and (plan.week or plan.playoffs))):
        return {"summary": "I can’t calculate that specific request yet. I can compare teams by schedule luck, starter or bench points, draft round, keeper scoring, best week, wins or trades. Try “Who lost the most wins to their schedule?”", "rows": []}
    picks = data["picks"]
    if draft and (len({p["draft"] for p in picks}) != 1 or any(p["kind"] == "auction" for p in picks)):
        return {"summary": "I need one non-auction draft to identify these players reliably.", "rows": []}
    if draft and not any(p["round"] == plan.exclude_round if plan.exclude_round else p["keeper"] for p in picks):
        return {"summary": "No matching draft picks were recorded. Check the draft and keeper flags.", "rows": []}
    selected = {p["player"] for p in picks if (p["round"] == plan.exclude_round if plan.exclude_round else p["keeper"])}
    scores = defaultdict(float)
    contributions = defaultdict(list)
    if metric == "wins":
        scores.update({t["id"]: t["wins"] for t in data["teams"]})
    elif metric == "trades":
        for t in data["teams"]:
            scores[t["id"]] = sum(x["type"] == "trade" and t["id"] in (x["teams"] or [])
                                  for x in data["transactions"])
    else:
        for g in data["games"]:
            if (g["playoff"] and not plan.playoffs) or (plan.week and plan.week != g["week"]):
                continue
            key = g["team"]
            value = g["points"]
            if draft or metric == "bench":
                lineup = g["bench" if metric == "bench" else "starters"]
                if any(p["points"] is None for p in lineup) or (draft and (
                        not lineup or abs(sum(p["points"] for p in lineup) - value) > 0.011)):
                    return {"summary": f"Week {g['week']} has incomplete or adjusted scoring. I can’t verify this ranking.", "rows": []}
                value = sum(p["points"] for p in lineup if not draft or
                            ((p["player"] in selected) == (metric == "keeper_points")))
            if draft or metric in ("bench", "best_week"):
                if metric == "best_week":
                    lineup = g["starters"]
                    if key not in scores or value > scores[key]:
                        contributions[key] = [(g["week"], lineup)]
                else:
                    included = [p for p in lineup if not draft or
                                ((p["player"] in selected) == (metric == "keeper_points"))]
                    contributions[key].append((g["week"], included))
            scores[key] = max(scores.get(key, value), value) if metric == "best_week" else scores[key] + value
    rows = sorted([{"team": t["id"], "name": t["name"], "value": round(scores[t["id"]], 2)}
                   for t in data["teams"] if t["id"] in scores], key=lambda r: -r["value"])
    if not rows:
        return {"summary": "No matching weeks were imported.", "rows": []}
    label = {"points": "starter points", "keeper_points": "keeper starter points", "bench": "bench points",
             "best_week": "highest weekly score", "wins": "standings wins", "trades": "recorded trades"}[metric]
    scope = "" if metric in ("wins", "trades") else (" · Including playoffs" if plan.playoffs else " · Regular season")
    if plan.week:
        scope += f" · Week {plan.week}"
    if plan.exclude_round:
        scope += f" · Round {plan.exclude_round} removed, no substitutions"
    winners = ", ".join(r["name"] for r in rows if r["value"] == rows[0]["value"])
    result = {"summary": f"{winners} — {rows[0]['value']:g} {label}{scope}", "rows": rows, "metric": label + scope}
    if contributions:
        result["breakdowns"] = []
        for row in rows:
            if row["value"] != rows[0]["value"]:
                break
            weeks = contributions[row["team"]]
            groups = defaultdict(list)
            for week, lineup in weeks:
                for p in lineup:
                    groups[p["player"]].append(p)
            if not groups or any(p["points"] is None for group in groups.values() for p in group):
                continue
            parts = sorted([[group[0]["name"], len(group), round(sum(p["points"] for p in group), 2)]
                            for group in groups.values()], key=lambda p: -p[2])
            if abs(sum(p[2] for p in parts)-row["value"]) >= 0.005:
                result["validation_note"] = "Player totals differ from the official score."
                continue
            title = row["name"] + (f" · Week {weeks[0][0]}" if metric == "best_week" else " · Player contributions")
            result["breakdowns"].append(dict(title=title, inline=True, verified=row["value"],
                columns=["Player", "Bench weeks" if metric == "bench" else "Starts", "Points"],
                rows=parts, truncated=False))
    return result


def across_seasons(seasons, plan):
    if plan.metric == "luck":
        return {"summary": "Choose one season to measure schedule luck against that season’s opponents.", "rows": []}
    totals, names = {}, {}
    for data in sorted(seasons, key=lambda s: s["year"]):
        result = calculate(data, plan)
        if not result["rows"]:
            if plan.metric == "keeper_points" and not any(p["keeper"] for p in data["picks"]):
                continue
            return {"summary": f"{data['year']} · {result['summary']}", "rows": []}
        managers = {t["id"]: t["manager"] or f"{data['year']}-{t['id']}" for t in data["teams"]}
        for row in result["rows"]:
            key = managers[row["team"]]
            names[key] = row["name"]
            value = row["value"]
            totals[key] = (max(value, totals.get(key, value)) if plan.metric == "best_week"
                           else totals.get(key, 0) + value)
        metric = result["metric"]
    if not totals:
        return {"summary": "No keeper flags available.", "rows": []}
    rows = sorted([dict(name=names[k], value=round(v, 2)) for k, v in totals.items()],
                  key=lambda row: -row["value"])
    note = "Seasons with recorded keepers" if plan.metric == "keeper_points" else "All imported seasons"
    return {"summary": f"{note} · {metric} · By manager, latest team name", "rows": rows}
