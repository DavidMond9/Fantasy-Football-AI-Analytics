"""Measure additional four-game starter coverage without changing default injury estimates."""
import argparse
import json

from dotenv import load_dotenv

from app.quality.audit import SelectionError, snapshots
from app.quality.audit_nfl import OFFENSE
from app.analytics.impact import cross_season_metrics, metrics


def coverage(seasons):
    scoped = []
    for s in seasons:
        last = (s.get("settings") or {}).get("last_scored_leg")
        games = [g for g in s["games"] if not g.get("playoff") and (last is None or g["week"] <= last)]
        scoped.append({**s, "games": games})
    existing = {int(s["year"]): metrics(s) for s in scoped}
    history = cross_season_metrics(scoped, existing)
    results = {}
    for s in scoped:
        year = int(s["year"])
        positions = s.get("player_positions") or {}
        starters = [(p["player"], g["week"]) for g in s["games"] for p in g["starters"]]
        offensive = [k for k in starters
                     if (existing[year].get(k, {}).get("nfl_position") or positions.get(k[0])) in OFFENSE]
        pairs = [(existing[year].get(k, {}), history[year].get(k, {})) for k in offensive]
        baseline = [r.get("prior_games") == 4 and r.get("snap_drop") is not None for r, _ in pairs]
        eligible = [bool(h.get("cross_eligible")) for _, h in pairs]
        covered = [(r, h) for (r, h), ok in zip(pairs, eligible) if ok]
        workload = [h for _, h in pairs if h.get("usage_eligible")]
        results[str(year)] = dict(
            workload_eligible=len(workload),
            workload_only_due_to_scoring=len(workload) - len(covered),
            offensive_starters=len(pairs),
            current_season_eligible=sum(baseline),
            strict_season_only_eligible=sum(h["cross_previous_season_games"] == 0 for _, h in covered),
            cross_eligible=len(covered),
            added_using_previous_year=sum(h["cross_previous_season_games"] > 0 for _, h in covered),
            newly_eligible_vs_current=sum(b and not a for a, b in zip(baseline, eligible)),
            excluded_vs_current=sum(a and not b for a, b in zip(baseline, eligible)),
            net_change_vs_current=len(covered) - sum(baseline),
            snap_drops=sum(h["cross_snap_drop"] for _, h in covered),
            drops_with_weekly_note=sum(bool(h["cross_snap_drop"] and r.get("report_linked")) for r, h in covered),
            confirmed_exits=None,
            **{field + "_comparisons": sum(h["cross_" + field + "_delta"] is not None for h in workload)
               for field in ("targets", "carries", "target_share")},
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--space")
    selector.add_argument("--league-id")
    args = parser.parse_args()
    try:
        load_dotenv(".env", interpolate=False)
        results = coverage(snapshots(args.space, args.league_id))
    except SelectionError as exc:
        parser.error(str(exc))
    except Exception as exc:
        parser.error(f"Coverage read failed ({type(exc).__name__}). Check database and snapshot format.")
    print(json.dumps(dict(
        scope="Regular-season QB/RB/WR/TE starts. Prior games can include bench scores.",
        method="Compare the current app with four earlier positive-snap games with scores, same observed "
               "NFL team and position. Point estimates require matching scoring across adjacent years. "
               "Strict season-only applies these controls without carrying games across seasons.",
        limits="Weekly notes cannot confirm an in-game exit. Null means unavailable. Offseason role changes "
               "can affect comparability even without a team change.",
        seasons=results), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
