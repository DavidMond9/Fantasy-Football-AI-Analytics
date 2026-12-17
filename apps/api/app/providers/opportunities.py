"""Fantasy opportunities from nflverse REG plays. Count passer and target separately."""
import csv
import io
from collections import defaultdict, Counter

FIELDS = ("red_zone_targets", "red_zone_carries", "red_zone_passes",
          "inside5_targets", "inside5_carries", "inside5_passes",
          "red_zone_catches", "red_zone_receiving_tds", "red_zone_rushing_tds",
          "red_zone_passing_tds", "q4_targets", "q4_carries", "rushes_20plus", "catches_20plus")


def summarize(blob):
    reader = csv.reader(io.TextIOWrapper(io.BytesIO(blob), encoding="utf-8-sig"))
    idx = {name: i for i, name in enumerate(next(reader))}
    output = defaultdict(Counter)
    covered = set()
    for row in reader:
        def field(key):
            return row[idx[key]]
        if field("season_type") != "REG" or field("play_type") == "no_play":
            continue
        week = int(field("week"))
        if field("posteam"):
            covered.add((field("posteam"), week))
        if any(field(flag) in ("1", "1.0") for flag in
               ("two_point_attempt", "qb_kneel", "qb_spike", "sack")):
            continue
        try:
            distance = float(field("yardline_100"))
        except ValueError:
            continue
        for role, player, attempt, td in (
            ("carries", "rusher", "rush_attempt", "rushing"),
            ("targets", "receiver", "pass_attempt", "receiving"),
            ("passes", "passer", "pass_attempt", "passing"),
        ):
            key = field(player + "_player_id")
            if key in ("", "NA") or field(attempt) not in ("1", "1.0"):
                continue
            stats = output[key, week]
            if distance <= 20:
                stats["red_zone_" + role] += 1
                if distance <= 5:
                    stats["inside5_" + role] += 1
                if role == "targets" and field("complete_pass") in ("1", "1.0"):
                    stats["red_zone_catches"] += 1
                if field("rush_touchdown" if role == "carries" else "pass_touchdown") in ("1", "1.0"):
                    stats["red_zone_" + td + "_tds"] += 1
            if role != "passes":
                if field("qtr") in ("4", "4.0"):
                    stats["q4_" + role] += 1
                yards = field(td + "_yards")
                if yards not in ("", "NA") and float(yards) >= 20:
                    stats["rushes_20plus" if role == "carries" else "catches_20plus"] += 1
    return output, covered

