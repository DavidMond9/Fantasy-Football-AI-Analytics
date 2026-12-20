"""Inspect original Sleeper evidence. Only --apply can add missing draft_stats rows."""
import argparse
from collections import Counter, defaultdict
import json

from dotenv import load_dotenv
import httpx

from app.quality.audit import snapshots, differs, SelectionError
from app.providers.draft_scores import missing_scores, candidate, insert_missing
from app.providers.nfl import lookup


def keepers(s, fetch):
    local = {(str(p["draft"]), p["pick"], p["player"]): p["keeper"] for p in s["picks"]}
    original = {}
    for draft in sorted({key[0] for key in local}):
        for row in fetch(f"draft/{draft}/picks") or []:
            flag = row.get("is_keeper")
            if type(flag) is bool or (type(flag) is int and flag in (0, 1)):
                original[draft, row["pick_no"], row["player_id"]] = bool(flag)
    matched = original.keys() & local.keys()
    return dict(imported=sum(local.values()), confirmed=sum(original[k] for k in matched),
                missing_or_unflagged=len(local) - len(matched),
                differing_flags=sum(original[k] != local[k] for k in matched),
                unmatched_source_flags=len(original) - len(matched),
                limit="Keeper limits and repeated players do not establish historical keeper status.")


def standings(s, fetch):
    results = []
    last = s["settings"].get("last_scored_leg")
    for team in s["teams"]:
        tid = team["id"]
        games = [g for g in s["games"] if g["team"] == tid and not g["playoff"]
                 and (last is None or g["week"] <= last)]
        if not games or any(g.get("points") is None for g in games) or team.get("points") is None:
            continue
        total = round(sum(g["points"] for g in games), 2)
        if not differs(team["points"], total):
            continue
        path = f"league/{s['id']}"
        roster = next((r["settings"] for r in fetch(path + "/rosters") or [] if r["roster_id"] == tid), {})
        live = (round(roster["fpts"] + (roster.get("fpts_decimal") or 0) / 100, 2)
                if roster.get("fpts") is not None else None)
        unavailable, overrides, changed = [], [], []
        points = []
        for game in games:
            w = game["week"]
            rows = fetch(f"{path}/matchups/{w}") or []
            row = next((r for r in rows if r["roster_id"] == tid), {})
            value = row.get("custom_points")
            if value is not None:
                overrides.append(w)
            else:
                value = row.get("points")
            if value is None:
                unavailable.append(w)
                continue
            points.append(value)
            if differs(value, game["points"]):
                changed.append(w)
        results.append(dict(roster=tid, stored_standings=team["points"], imported_matchups=total,
                            standings_minus_matchups=round(team["points"] - total, 2),
                            sleeper_standings=live, sleeper_matchups=None if unavailable else round(sum(points), 2),
                            override_weeks=overrides, changed_weeks=changed, unverified_weeks=unavailable))
    return results


def inspect_season(s, fetch, apply=False):
    year = s["year"]
    missing, conflicts = missing_scores(s)
    cache = lookup(year, {pid for _, pid in missing})
    grouped = defaultdict(list)
    for week, pid in sorted(missing):
        grouped[week].append(pid)
    entries, review = [], defaultdict(list)
    for week, ids in grouped.items():
        stats = fetch(f"stats/nfl/regular/{year}/{week}")
        for pid in ids:
            record = cache.get((pid, week), {})
            evidence = candidate(pid, stats, record, s.get("scoring"))
            if pid in conflicts:
                reason = "conflicting observed score"
            elif evidence:
                entries.append((year, week, pid, *evidence))
                continue
            elif not isinstance(stats, dict) or len(stats) < 100:
                reason = "incomplete weekly feed"
            elif record.get("roster_status") == "CUT":
                reason = "release alone does not verify zero"
            elif not record and pid not in stats:
                reason = "no roster or scoring record"
            else:
                reason = "insufficient scoring evidence"
            review[pid, reason].append(week)
    diagnostics = dict(keepers=keepers(s, fetch), standings_discrepancies=standings(s, fetch))
    return dict(missing_before=len(missing), eligible=len(entries),
                sources=dict(Counter(row[-1] for row in entries)),
                inserted=insert_missing(entries) if apply else 0,
                review=[dict(player_id=pid, reason=reason, weeks=weeks)
                        for (pid, reason), weeks in review.items()], **diagnostics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--space")
    selector.add_argument("--league-id")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(".env", interpolate=False)
    failures = []
    try:
        seasons = snapshots(args.space, args.league_id)
        with httpx.Client(base_url="https://api.sleeper.app/v1/", timeout=20) as client:
            def fetch(path):
                try:
                    response = client.get(path)
                    response.raise_for_status()
                    return response.json()
                except (httpx.HTTPError, ValueError) as exc:
                    failures.append(dict(endpoint=path.split("/")[0], error=type(exc).__name__))
                    return None

            reports = {s["year"]: inspect_season(s, fetch, args.apply) for s in seasons}
    except SelectionError as exc:
        parser.error(str(exc))
    except Exception as exc:
        parser.error(f"Repair failed ({type(exc).__name__}). Recheck configuration and rerun dry run.")
    print(json.dumps(dict(mode="apply" if args.apply else "dry_run", seasons=reports,
                          provider_failures=failures), indent=2, allow_nan=False))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
