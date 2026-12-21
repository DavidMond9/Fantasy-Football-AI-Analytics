"""One validation boundary for answers before persistence or delivery."""
from .evidence import check_evidence
from .rankings import check_rankings
from .scenarios import check_scenario
from .simulation import check_simulation


def assess(answer, seasons, shortcut=None):
    spec = answer.get("calculation") or {}
    metric = spec.get("metric")
    rnd = spec.get("round_number") or None
    if answer.get("trade_details") or answer.get("replay") or "adjustments" in answer:
        return check_scenario(answer)
    if metric in {"targets", "carries", "target_share", "snap_share"}:
        return check_scenario(answer)
    if not metric and shortcut and answer.get("rows"):
        metric, rnd = shortcut
        metric = {"luck": "schedule_luck", "points": "exclude_round"}.get(metric, metric)
    if metric:
        years = answer.get("years")
        selected = [s for s in seasons if years is None or s["year"] in years]
        if metric == "random_schedule":
            return check_simulation(answer, selected)
        return check_rankings(answer, selected, metric, rnd)
    if answer.get("evidence"):
        return check_evidence(answer)
    return "insufficient", "There were no matching scores to cross-check."


def review(answer, seasons, shortcut=None):
    status, reason = assess(answer, seasons, shortcut)
    if status == "failed":
        # A contradictory answer must not enter history, follow-up context or a chart.
        answer = dict(summary="I couldn't reconcile the numbers for this answer.",
                      rows=[], years=answer.get("years", []))
        status = "insufficient"
    elif answer.get("validation_note") and status == "verified":
        status, reason = "partial", answer["validation_note"]
    return dict(answer, validation={"status": status, "reason": reason})
