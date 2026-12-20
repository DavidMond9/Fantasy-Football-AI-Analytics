import unittest

from app.ai.calculations import calculate, LABELS
from app.analytics import rankings
from app.fixtures.demo import sample
from app.validation.rankings import check_rankings


class ValidateRankingsTest(unittest.TestCase):
    def setUp(self):
        self.seasons = sample()[:2]
        old = self.seasons[-1]["teams"]
        old[0]["manager"], old[1]["manager"] = old[1]["manager"], old[0]["manager"]
        old[0]["name"] = "Former team"
        self.seasons[0]["transactions"] = [dict(type="trade", week=3, teams=[1, 2, 3], id="trade1")]

    def test_check_every_tool_and_reject_wrong_total(self):
        for metric in LABELS:
            with self.subTest(metric=metric):
                rnd = 1 if metric == "exclude_round" else None
                answer = calculate(self.seasons, metric, rnd)
                self.assertEqual(check_rankings(answer, self.seasons, metric, rnd)[0], "verified")
                answer["tables"][0]["rows"][0][1] += .01
                answer["chart"]["series"][0]["values"][0] += .01
                self.assertEqual(check_rankings(answer, self.seasons, metric, rnd)[0], "failed")

    def test_shortcut_rows(self):
        for metric in ("wins", "trades", "bench", "best_week", "keeper_points", "points"):
            rnd = 1 if metric == "points" else None
            plan = rankings.Plan(metric=metric, week=None, exclude_round=rnd, playoffs=False)
            result = rankings.calculate(self.seasons[0], plan)
            label = "exclude_round" if rnd else metric
            self.assertEqual(check_rankings(result, self.seasons[:1], label, rnd)[0], "verified")
            result["rows"].pop()
            self.assertEqual(check_rankings(result, self.seasons[:1], label, rnd)[0], "failed")

    def test_verify_ties(self):
        season = self.seasons[0]
        season["games"] = [dict(week=1, playoff=False, matchup=i // 2, team=i+1, points=p)
                           for i, p in enumerate((90, 100, 55, 55))]
        answer = calculate([season], "schedule_luck")
        self.assertEqual(check_rankings(answer, [season], "schedule_luck")[0], "verified")
        season["games"].pop()
        self.assertEqual(check_rankings(answer, [season], "schedule_luck")[0], "partial")

    def test_bad_chart_and_breakdown(self):
        answer = calculate(self.seasons, "wins")
        answer["chart"]["series"][0]["values"][0] += 1
        self.assertEqual(check_rankings(answer, self.seasons, "wins")[0], "failed")
        answer.pop("chart")
        answer["tables"][1]["rows"][1][-1] += 1
        self.assertEqual(check_rankings(answer, self.seasons, "wins")[0], "failed")

    def test_uncertain_and_unavailable(self):
        self.assertEqual(check_rankings({"rows": []}, self.seasons, "wins")[0], "insufficient")
        answer = calculate(self.seasons, "wins")
        self.seasons[0]["teams"][0]["manager"] = None
        self.assertEqual(check_rankings(answer, self.seasons, "wins")[0], "partial")

    def test_cross_season_shortcuts(self):
        for metric in ("bench", "trades", "wins", "keeper_points", "best_week", "points"):
            rnd = 1 if metric == "points" else None
            plan = rankings.Plan(metric=metric, week=None, exclude_round=rnd, playoffs=False)
            result = rankings.across_seasons(self.seasons, plan)
            label = "exclude_round" if rnd else metric
            self.assertEqual(check_rankings(result, self.seasons, label, rnd)[0], "verified")

    def test_shortcut_luck_and_altered_headline(self):
        from unittest.mock import patch
        plan = rankings.Plan(metric="luck", week=None, exclude_round=None, playoffs=False)
        with patch("app.analytics.luck.report", return_value=None):
            answer = rankings.calculate(self.seasons[0], plan)
        self.assertEqual(check_rankings(answer, self.seasons[:1], "schedule_luck")[0], "verified")
        answer["summary"] = answer["rows"][0]["name"] + " fell 123.00 wins short of expectation."
        self.assertEqual(check_rankings(answer, self.seasons[:1], "schedule_luck")[0], "failed")

    def test_player_substitution_with_same_total(self):
        answer = calculate(self.seasons, "keeper_points")
        answer["tables"][2]["rows"][0][1] = "Different player"
        self.assertEqual(check_rankings(answer, self.seasons, "keeper_points")[0], "failed")
        plan = rankings.Plan(metric="keeper_points", week=None, exclude_round=None, playoffs=False)
        answer = rankings.calculate(self.seasons[0], plan)
        answer["breakdowns"][0]["rows"][0][1] += 1
        self.assertEqual(check_rankings(answer, self.seasons[:1], "keeper_points")[0], "failed")
