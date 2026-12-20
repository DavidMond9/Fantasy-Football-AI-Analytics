"""Read-only counts using the same cached evidence as injury and draft replays."""
from collections import Counter

from app.analytics.impact import metrics
from app.providers.draft_scores import supplements
from app.providers.opportunities import FIELDS
from app.providers.storage import available

OFFENSE = {"QB", "RB", "WR", "TE"}


def _draft(season, games):
    """Unique drafted player-weeks, including keepers. Reject conflicting supplements per player."""
    picks = {p["player"] for p in season.get("picks", []) if p.get("player") not in (None, "", "0")}
    required = {(g["week"], pid) for g in games for pid in picks}
    observed = {(g["week"], p["player"]): p["points"] for g in games
                for p in g["starters"] + g["bench"] if p.get("points") is not None}
    extra = supplements(season) if required else {}
    conflicts = {key[1] for key in required.intersection(observed, extra)
                 if abs(observed[key] - extra[key][0]) > 0.011}
    gaps = required.difference(observed)
    filled = {key for key in gaps if key in extra and key[1] not in conflicts}
    positions = season.get("player_positions") or {}
    return dict(
        draft_player_weeks=len(required),
        draft_observed=len(required) - len(gaps),
        draft_supplemented=len(filled),
        draft_missing_scores=len(gaps - filled),
        draft_gaps_by_week=dict(sorted(Counter(w for w, _ in gaps - filled).items())),
        draft_gaps_by_position=dict(sorted(Counter(positions.get(pid) or "unknown"
                                                   for _, pid in gaps - filled).items())),
        draft_conflicting_players=len(conflicts),
        draft_missing_position=sum(not positions.get(pid) for _, pid in required),
    )


def _season(s):
    if str(s["id"]) == str(s["year"]):
        return {"status": "demo"}
    last = (s.get("settings") or {}).get("last_scored_leg")
    games = [g for g in s["games"] if not g.get("playoff") and (last is None or g["week"] <= last)]
    data = metrics({**s, "games": games})
    positions = s.get("player_positions") or {}
    starters = [(p["player"], g["week"]) for g in games for p in g["starters"]
                if p.get("player") not in (None, "", "0")]
    offense = [data.get(key, {}) for key in starters
               if (data.get(key, {}).get("nfl_position") or positions.get(key[0])) in OFFENSE]
    return dict(
        cache_configured=available(),
        starter_appearances=len(starters),
        matched_starters=sum(key in data for key in starters),
        offensive_starters=len(offense),
        matched_offensive_starters=sum(bool(r) for r in offense),
        with_snap_share=sum(r.get("snap_share") is not None for r in offense),
        with_game_log=sum(r.get("game_log") == 1 for r in offense),
        with_opportunities=sum(all(r.get(k) is not None for k in FIELDS) for r in offense),
        # Weekly notes are evidence only. Their absence does not establish health.
        with_injury_note=sum(r.get("report_linked") == 1 for r in offense),
        eligible_four_game_baseline=sum(r.get("prior_games") == 4 and r.get("snap_drop") is not None
                                        for r in offense),
        **_draft(s, [g for g in games if g.get("matchup") is not None]),
    )


def audit_nfl(seasons):
    """Aggregate one league. No refreshes, remote provider calls or player identifiers."""
    return {str(s["year"]): _season(s) for s in seasons}
