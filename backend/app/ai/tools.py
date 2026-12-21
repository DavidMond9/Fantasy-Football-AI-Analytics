"""Small, explicit calculation vocabulary shared by local and model-driven plans."""
import re

from app.analytics.simulation import simulate
from .calculations import calculate
from .workload import workload, LABELS

RANKINGS = {
    "points_against": "points against", "points_for": "points for",
    "expected_wins": "expected wins", "schedule_luck": "schedule luck",
    "bench": "bench points", "best_week": "highest scoring week",
    "keeper_points": "keeper points", "exclude_round": "points excluding a round",
    "wins": "wins", "trades": "trades",
}
NAMES = [*RANKINGS, *LABELS, "random_schedule"]
TOOL_FIELDS = {
    "metric": {"type": "string", "enum": ["", *NAMES]},
    "mode": {"type": "string", "enum": ["answer", "evidence"]},
    "round_number": {"type": "integer"},
    "position": {"type": "string", "enum": ["", "QB", "RB", "TE", "WR"]},
    "direction": {"type": "string", "enum": ["drop", "rise"]},
    "limit": {"type": "integer"},
}
TOOL_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": TOOL_FIELDS, "required": list(TOOL_FIELDS)}
TOOL_GUIDE = """On the first step specify a short plan of required outputs in plan (e.g. ["rank teams",
"show winner's players"]). Use output labels only. Keep track of outstanding outputs.
For a calculation step set sql empty and calculation.metric to a listed tool. Use mode answer only
when this tool alone answers the entire question. For multi-part requests use mode evidence,
then inspect the returned tables and continue. Otherwise set metric empty, mode evidence.
Default parameters: position "", direction drop, limit 10, round_number 0.
Rankings aggregate regular seasons by manager. points_against and points_for are totals.
schedule_luck ranks expected minus actual wins. wins uses standings. trades counts deals.
random_schedule simulates each selected season separately using independent uniform weekly
opponents and fixed scores. It reports win percentiles, perfect-season odds and actual minus
expected wins (negative = unlucky). No playoff odds, team filters or combined totals.
exclude_round removes one draft round without replacements (set round_number).
Workload metrics target_share, targets, carries, snap_share rank single starts with the
largest change vs the previous four eligible games, with prior season carryover. Position
can be empty or QB/RB/WR/TE. Limit 1-50. No other tool supports position or limit.
Use SQL for unsupported filters. Never silently drop a condition. Treat empty or failed
results as a reason to check coverage or change strategy. Never repeat a failed query.
"""


def run_tool(spec, seasons, years):
    metric = spec["metric"]
    if metric == "random_schedule":
        if spec.get("position") or spec.get("round_number"):
            raise ValueError("Schedule simulation cannot filter positions or rounds.")
        return simulate([s for s in seasons if s["year"] in years])
    if metric in LABELS:
        return workload(seasons, years, metric, spec.get("position") or None,
                        spec.get("direction", "drop"), spec.get("limit", 10))
    if metric not in RANKINGS or spec.get("position"):
        raise ValueError("Unsupported ranking or position filter. Use a scoped query.")
    selected = [s for s in seasons if s["year"] in years]
    return calculate(selected, metric, spec.get("round_number") or None)


def simple_tool(question, previous):
    """Only accept complete, unambiguous requests. Leave modifiers to the analyst."""
    text = " ".join(question.casefold().strip(" ?!.").split())
    time = r"(?:20\d\d(?:\s*(?:-|–|through|to|and|,)\s*20\d\d)*|all seasons|all[- ]time|(?:this|last|current) season|(?:past|last) (?:\d+|two|three|four) seasons)"
    text = re.sub(rf"^(?:in |for |across )?{time}[, ]+","",text)
    text = re.sub(rf" (?:in |for |across |from |during )?(?:the )?{time}(?: combined)?$", "", text)
    if "combined" not in question.casefold() and re.fullmatch(
            r"(?:simulate|randomize|shuffle|reshuffle) (?:the |our |each team's |every team's )?"
            r"(?:random |randomized )?(?:regular[- ]season )?schedules?"
            r"|(?:what if|what would happen if) (?:we |everyone |each team |every team )"
            r"(?:had|got) (?:a )?random schedules?", text):
        return {"metric": "random_schedule"}
    if re.search(r"regular[- ]season", text) and "trades" in text:
        return None
    text = text.replace("regular-season ", "").replace("regular season ", "")
    use = re.fullmatch(r"(?:show |rank )?(?:the )?(?:top (\d+) )?(?:largest|biggest) (drops?|declines?|increases?|rises?) in (snap share|target share|targets|carries)(?: (?:among|for) (?:starting )?(qbs?|rbs?|tes?|wrs?|wide receivers?|running backs?|tight ends?|quarterbacks?))?", text)
    if use:
        count, change, stat, pos = use.groups()
        positions = {"wide receiver": "WR", "running back": "RB", "tight end": "TE", "quarterback": "QB"}
        name = (pos or "").removesuffix("s")
        return dict(metric=stat.replace(" ", "_"), limit=int(count or 10),
                    direction="drop" if change.startswith(("drop", "decline")) else "rise",
                    position=positions.get(name, name.upper()))
    if previous and (re.fullmatch(time, text) or re.fullmatch(r"(?:what about|how about|and|now|same for|do the same|same|now use|instead)", text)):
        last = previous[-1]
        if isinstance(last, dict):
            return last.get("calculation") or simple_tool(last.get("question", ""), [])
    phrase = re.sub(r"^(?:rank (?:teams|managers|everyone) by |show (?:me )?(?:the )?|list (?:the )?|who (?:had|has|got|scored) the most )", "", text)
    phrase = re.sub(r"^(?:total |what about |how about )", "", phrase)
    phrase = re.sub(r"^20\d\d ", "", phrase)
    aliases = {v: k for k, v in RANKINGS.items() if k != "exclude_round"}
    aliases.update({"points scored against them": "points_against", "points scored": "points_for",
                    "points from keepers": "keeper_points", "who was the unluckiest": "schedule_luck",
                    "who made the most trades": "trades", "who had the highest scoring week": "best_week"})
    if phrase in aliases:
        return {"metric": aliases[phrase]}
    match = re.fullmatch(r"(?:points |starter points )?(?:without|excluding) (?:all )?(?:(first|second|third|\d+)(?:st|nd|rd|th)?[- ]round picks|round (\d+)(?: picks)?)", phrase)
    if match:
        value = match[1] or match[2]
        if len(value) > 5:
            return None
        return {"metric": "exclude_round", "round_number": {"first": 1, "second": 2, "third": 3}.get(value) or int(value)}
    return None


def tool_tables(result, evidence, years):
    """Bound what is sent back to the model. Keep native tables for direct answers."""
    for table in result.get("tables", [])[:3]:
        if not table.get("rows"):
            continue
        rows = [list(row) for row in table["rows"][:32]]
        evidence.append(dict(id=len(evidence)+1, years=years, purpose=table.get("title") or result["summary"],
                             columns=table["columns"], rows=rows, truncated=bool(table.get("truncated")
                             or len(table["rows"]) > len(rows)), method=result.get("explanation", "")[:500]))
