"""Compact fantasy-facing answers for new and previously saved messages."""
import re

LABELS = {"place": "#", "rank": "#", "team_names": "Team", "team_name": "Team",
          "player_name": "Player", "points_against": "Points against", "points_for": "Points for",
          "matchups": "Games", "manager_name": "Manager", "name": "Name"}
HIDDEN = {"first_to_second_gap", "seasons_played", "manager_id", "team_id", "player_id",
          "roster_id", "regular_season_coverage", "manager_alias", "external_id"}


def compact(text):
    return re.sub(r"\s*\[\d+\]", "", text or "").replace("**", "").strip()


def table(e):
    indices, columns = [], []
    for i, col in enumerate(e["columns"]):
        key = col.lower().replace(" ", "_")
        if key in HIDDEN or (key in ("manager", "alias") and all(
                re.fullmatch(r"M\d+", str(row[i])) for row in e["rows"])):
            continue
        indices.append(i)
        columns.append(LABELS.get(key, col.replace("_", " ").capitalize() if "_" in col else col))
    rows = []
    for raw in e["rows"]:
        values = []
        for i in indices:
            value = raw[i]
            if e["columns"][i] == "team_names" and isinstance(value, str):
                names = re.findall(r"(20\d\d):\s*(.*?)(?=,\s*20\d\d:|$)", value)
                if names:
                    value = max(names)[1].strip()
            values.append(value)
        rows.append(values)
    return dict(columns=columns, rows=rows, truncated=e.get("truncated", False))


def present(message):
    evidence = message.get("evidence", [])
    data = {k: v for k, v in message.items() if k not in ("evidence", "source")}
    for field in ("summary", "explanation", "caveats"):
        if field in data:
            data[field] = compact(data[field])
    if message.get("rows"):
        q = message["question"].lower()
        label = ("Wins short" if "luck" in q else "Points gap" if "snap drops" in q
                 else "Wins" if "by wins" in q else "Trades" if "trades" in q else "Points")
        data["metric_label"] = label
        data["tables"] = [dict(**table(e), title=e["purpose"]) for e in evidence]
    elif evidence:
        target = message.get("display")
        if target is None:
            target = next((e["id"] for e in reversed(evidence) if e["rows"]), 0)
        selected = next((e for e in evidence if e["id"] == target), None)
        if selected:
            grid = table(selected)
            if grid["columns"] and grid["rows"]:
                data["tables"] = [grid]
            if {"team_names","regular_season_coverage","points_against","place"}.issubset(selected["columns"]) and grid["rows"]:
                data["summary"] = "Most points scored against"
                years = sorted(set(re.findall(r"20\d\d", str(selected["rows"][0][selected["columns"].index("team_names")]))))
                span = f"{years[0]}–{years[-1]}" if len(years) > 1 else "".join(years)
                data["caveats"] = " · ".join(filter(None, ["Regular season", span, "Latest team names"]))
                data["explanation"] = "Opponent scores added across each manager’s regular-season matchups."
    return data
