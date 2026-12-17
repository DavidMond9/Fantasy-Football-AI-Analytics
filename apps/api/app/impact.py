"""Per-week evidence and a descriptive baseline, never an official score correction."""
from collections import defaultdict
from statistics import median

from .providers.nfl import STATS, lookup
from .providers.opportunities import FIELDS

TEXT = ("nfl_team", "nfl_position", "opponent", "roster_status", "roster_code",
        "report_status", "injury", "secondary", "practice", "practice_note")
NUM = ("offense_snaps", "snap_share", "defense_snaps", "special_snaps", "game_log", *STATS, *FIELDS,
       "prior_games", "usual_share", "usual_points", "snap_drop", "report_linked", "shortfall")
SCHEMA = "season int, week int, player text, " + ", ".join(
    [k+" text" for k in TEXT] + [k+" real" for k in NUM])


def injury_note(value):
    if not value:
        return False
    return not any(term in value.lower() for term in
                   ("not injury", "non-injury", "not-injury", "rest", "personal", "suspension", "illness"))


def annotate(rec, history, points):
    """History contains earlier positive-snap games with known league points, even on bench."""
    rec = dict(rec)
    prior = history[-4:]
    rec["prior_games"] = len(prior)
    share = rec.get("snap_share")
    if len(prior) >= 3 and rec.get("nfl_position") in ("QB", "RB", "WR", "TE"):
        usual = median(x[0] for x in prior)
        baseline = median(x[1] for x in prior)
        rec.update(usual_share=usual, usual_points=round(baseline, 3))
        if share is not None and share > 0 and (rec.get("offense_snaps") or 0) > 0:
            drop = usual >= 0.40 and share <= usual / 2 and usual - share >= 0.25 - 1e-8
            rec["snap_drop"] = int(drop)
            if points is not None and drop:
                rec["shortfall"] = round(max(0, baseline - points), 2)
    rec["report_linked"] = int(any(injury_note(rec.get(k)) for k in ("injury", "secondary", "practice_note")))
    return rec


def metrics(s):
    if str(s["id"]) == str(s["year"]):  # fictional demo
        return {}
    points = {}
    last = s.get("settings", {}).get("last_scored_leg")
    for g in s["games"]:
        if last is not None and g["week"] > last:
            continue
        for p in g["starters"] + g["bench"]:
            points[p["player"], g["week"]] = p["points"]
    raw = lookup(s["year"], {k[0] for k in points})
    history = defaultdict(list)
    result = {}
    for key in sorted(points):
        if key not in raw:
            continue
        player, week = key
        row = annotate(raw[key], history[player], points[key])
        result[key] = row
        if (row.get("snap_share") or 0) > 0 and points[key] is not None:
            history[player].append((row["snap_share"], points[key]))
    return result


METHOD = ("A snap drop means a QB, RB, WR or TE played positive offensive snaps at half or less "
          "of their normal share, down at least 25 percentage points from a baseline of at least 40%. "
          "The baseline uses the median of the last 3–4 positive-snap games with league scoring this season. "
          "The shortfall is the positive gap between that scoring median and the actual score. "
          "A same-week injury or practice note adds context but does not establish why usage changed. "
          "Missing snaps, byes and zero-snap absences are excluded from this estimate.")


def report(s, focus=None, minimum=3):
    data = metrics(s)
    if not data:
        return None
    names = {t["id"]: t["name"] for t in s["teams"]}
    totals = defaultdict(float)
    evidence = []
    adjustments = defaultdict(float)
    drops = 0
    monitored = 0
    for g in s["games"]:
        if g["playoff"] or (focus is not None and g["team"] != focus):
            continue
        for p in g.get("starters", []):
            rec = data.get((p["player"], g["week"]), {})
            if rec.get("prior_games", 0) < minimum:
                continue
            if rec.get("snap_drop") is not None:
                monitored += 1
            if rec.get("snap_drop") != 1 or rec.get("shortfall") is None:
                continue
            drops += 1
            if not rec["report_linked"]:
                continue
            totals[g["team"]] += rec["shortfall"]
            adjustments[g["week"], g["team"]] += rec["shortfall"]
            note = next(rec[k] for k in ("injury","secondary","practice_note") if injury_note(rec.get(k)))
            evidence.append([names[g["team"]], g["week"], p["name"], note,
                             f"{rec['usual_share']:.0%} → {rec['snap_share']:.0%}",
                             rec["usual_points"], p["points"], rec["shortfall"]])
    if not monitored:
        return None
    ranking = sorted([dict(name=names[t], value=round(v, 2)) for t,v in totals.items()],
                     key=lambda row: -row["value"])
    result = dict(rows=ranking, summary=f"{len(evidence)} of {drops} sharp starter snap drops "
                  f"had a same-week injury note across {monitored} eligible starts.",
                  explanation=METHOD.replace("3–4", "4") if minimum == 4 else METHOD, source="nflverse + Sleeper · Regular season")
    result["adjustments"] = [[team, week, round(value,2)] for (week, team),value in adjustments.items()]
    if evidence:
        result["evidence"] = [dict(id=1, purpose="Starter snap drops with injury notes",
            columns=["Team","Week","Player","Note","Snap share","Typical pts","Actual pts","Gap"],
            rows=sorted(evidence, key=lambda r:-r[-1]), truncated=False)]
        leaders = ", ".join(r["name"] for r in ranking if r["value"] == ranking[0]["value"])
        result["summary"] += f" {leaders} had a total gap of {ranking[0]['value']:.2f} points."
        if focus is None:
            comparison = simulate(s, adjustments, names)
            if comparison:
                result["evidence"].append(comparison)
                changes = sum(row[-1] == "Changed" for row in comparison["rows"])
                result["explanation"] += (f" In a what-if that adds these shortfalls to both sides, "
                    f"{changes} of {len(comparison['rows'])} affected matchups change result. "
                    "Official scores stay unchanged.")
    return result


def simulate(s, adjustments, names):
    pairs = defaultdict(list)
    for game in s["games"]:
        if not game["playoff"] and game.get("matchup") is not None:
            pairs[game["week"], game["matchup"]].append(game)
    results = []
    for (week, _), pair in sorted(pairs.items()):
        if len(pair) != 2:
            continue
        left, right = pair
        a, b = left["team"], right["team"]
        x, y = left["points"], right["points"]
        u = round(x + adjustments.get((week, a), 0), 2)
        v = round(y + adjustments.get((week, b), 0), 2)
        if x == u and y == v:
            continue
        changed = (x > y, x == y) != (u > v, u == v)
        results.append([week, names[a], names[b], f"{x:.2f} vs {y:.2f}",
                        f"{u:.2f} vs {v:.2f}", "Changed" if changed else "Same"])
    if results:
        return dict(id=2, purpose="Both teams adjusted using the same scoring baseline",
                    columns=["Week", "Team A", "Team B", "Official", "What-if", "Result"],
                    rows=results, truncated=False)
