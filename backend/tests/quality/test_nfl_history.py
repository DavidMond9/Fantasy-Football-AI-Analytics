import unittest
from unittest.mock import patch

from app.analytics.impact import cross_season_metrics, metrics
from app.quality.nfl_history import coverage


def season(year, points):
    games = [dict(week=i, starters=[dict(player="p", points=score)], bench=[])
             for i, score in enumerate(points, 1)]
    return dict(id="league", year=year, games=games, scoring={"rec": 1})


def row(**values):
    return dict(dict(nfl_position="WR", nfl_team="NYG", snap_share=.8, offense_snaps=45,
                     targets=5, carries=0, target_share=.25), **values)


class NFLHistoryTests(unittest.TestCase):
    def setUp(self):
        self.old = season(2025, [10, 15, 17, 20])
        self.new = season(2026, [2, 100])
        self.cache = {2025: {("p", i): row() for i in range(1, 5)},
                      2026: {("p", 1): row(injury="Knee", snap_share=.1, targets=2,
                                          target_share=.1, carries=None), ("p", 2): row()}}
        lookup = patch("app.analytics.impact.lookup", side_effect=lambda year, players: self.cache[year])
        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)

    def test_carry_bench_without_future_leakage(self):
        g = self.old["games"][0]
        g["bench"], g["starters"] = g["starters"], []
        existing = {s["year"]: metrics(s) for s in [self.old, self.new]}
        results = cross_season_metrics([self.new, self.old], existing)
        self.assertEqual(self.lookup.call_count, 2)
        r = results[2026]["p", 1]
        self.assertEqual(r["cross_previous_season_games"], 4)
        self.assertEqual(r["cross_usual_points"], 16)
        self.assertEqual(r["cross_shortfall"], 14)
        self.assertIsNone(r["confirmed_exit"])
        self.assertEqual(r["cross_targets_delta"], -3)
        self.assertAlmostEqual(r["cross_target_share_delta"], -.15)
        self.assertIsNone(r["cross_carries_delta"])
        self.assertNotIn("cross_shortfall", existing[2026]["p", 1])
        self.assertEqual(existing[2026]["p", 1]["prior_games"], 0)
        summary = coverage([self.old, self.new])["2026"]
        self.assertEqual(summary["current_season_eligible"], 0)
        self.assertEqual(summary["newly_eligible_vs_current"], 2)
        self.assertEqual(summary["drops_with_weekly_note"], 1)
        self.assertIsNone(summary["confirmed_exits"])

    def test_require_adjacent_year_and_same_scoring(self):
        for rules in ({}, None, {"rec": .5}):
            self.new["scoring"] = rules
            self.assertEqual(coverage([self.old, self.new])["2026"]["cross_eligible"], 0)
            r = cross_season_metrics([self.old, self.new])[2026]["p", 1]
            self.assertEqual(r["usage_eligible"], 1)
            self.assertEqual(r["cross_targets_delta"], -3)
            self.assertIsNone(r["cross_usual_points"])
            self.assertIsNone(r["cross_shortfall"])
        self.new["scoring"] = self.old["scoring"]
        self.new["year"] = 2027
        self.cache[2027] = self.cache[2026]
        self.assertEqual(coverage([self.old, self.new])["2027"]["cross_eligible"], 0)

    def test_observed_team_or_position_change_resets_history(self):
        for changed in (row(nfl_team="DAL"), row(nfl_position="TE"), row(nfl_team=None)):
            self.cache[2025]["p", 3] = changed
            summary = coverage([self.old, self.new])["2026"]
            self.assertEqual(summary["cross_eligible"], 0)
            self.assertEqual(summary["workload_eligible"], 0)

    def test_unscored_weeks_playoffs_missing_scores_and_zero_snaps(self):
        self.old["settings"] = {"last_scored_leg": 3}
        self.old["games"][2]["playoff"] = True
        self.old["games"][1]["starters"][0]["points"] = None
        self.cache[2025]["p", 1] = row(offense_snaps=0)
        self.assertEqual(cross_season_metrics([self.old, self.new])[2026]["p", 1]["cross_prior_games"], 0)

    def test_no_carry_from_two_years_ago(self):
        self.new["games"] = self.new["games"][:1]
        self.cache[2027] = {("p", 1): row()}
        data = cross_season_metrics([self.old, self.new, season(2027, [0])])
        self.assertEqual(data[2027]["p", 1]["cross_prior_games"], 1)
