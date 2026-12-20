import unittest
from unittest.mock import patch

from app.analytics.scenarios import draft_replay, injury_replay
from app.validation.scenarios import check_scenario


def season():
    return dict(year=2026, teams=[dict(id=1, name="Blue"), dict(id=2, name="Red")],
                picks=[dict(team=1, player="p", name="A", keeper=True, draft="d")],
                player_positions={"p": "RB"}, positions=["RB"],
                games=[dict(week=1, team=t, points=t * 5, matchup=1, playoff=False, starters=[], bench=[])
                       for t in (1, 2)])


class ScenarioValidationTests(unittest.TestCase):
    def status(self, result):
        return check_scenario(result)[0]

    def test_trade_totals_and_starts(self):
        player = dict(week=1, starts=[dict(week=2, points=7.55), dict(week=3, points=-1)], points=6.55)
        entry = dict(received=[player], sent=[], incoming=6.55, outgoing=0, net=6.55)
        result = dict(trade_details=[entry])
        self.assertEqual(self.status(result), "verified")
        entry["net"] = 6.54
        self.assertEqual(self.status(result), "failed")
        entry["net"] = 6.55
        player["starts"][0]["week"] = 1
        self.assertEqual(self.status(result), "failed")

    @patch("app.analytics.scenarios.supplements")
    def test_draft_with_and_without_scores(self, scores):
        s = season()
        scores.return_value = {(1, "p"): (10, "Weekly stats")}
        result = draft_replay(s, s["teams"][0])
        self.assertEqual(self.status(result), "estimated")
        result["chart"]["series"][1]["values"][0] += 1
        self.assertEqual(self.status(result), "failed")
        result = draft_replay(s, s["teams"][0])
        result["tables"][0]["rows"][0][-1] = "L → W"
        self.assertEqual(self.status(result), "failed")
        result = draft_replay(s, s["teams"][0])
        result["metrics"][-1][1] = "99"
        self.assertEqual(self.status(result), "failed")
        scores.return_value = {}
        self.assertEqual(self.status(draft_replay(s, s["teams"][0])), "insufficient")
        s["games"].extend([{**g, "week": 2} for g in s["games"]])
        scores.return_value = {(1, "p"): (12, "Weekly stats")}
        self.assertEqual(self.status(draft_replay(s, s["teams"][0])), "partial")

    @patch("app.analytics.scenarios.report")
    def test_reconcile_both_sides_and_record(self, report):
        report.return_value = dict(summary="Estimate.", explanation="Method.", adjustments=[[1, 1, 8], [2, 1, 3]],
            evidence=[dict(columns=[], rows=[["Blue", 1, "A", "knee", "75% → 10%", 10, 2, 8],
                                             ["Red", 1, "B", "foot", "70% → 20%", 7, 4, 3]]),
                      dict(rows=[[1, "Blue", "Red", "5.00 vs 10.00", "13.00 vs 13.00", "Changed"]])])
        result = injury_replay(season())
        self.assertEqual(self.status(result), "estimated")
        result["tables"][0]["rows"][0][2] = "#1 · 1–0"
        self.assertEqual(self.status(result), "failed")
        result = injury_replay(season())
        result["tables"][1]["rows"][0][-1] = 7
        self.assertEqual(self.status(result), "failed")

    def test_share_delta_and_numeric_delta(self):
        for a, b, d in [("40%", "10%", "-30 pp"), ("4.5", "0", "-4.5")]:
            row = [2025, 1, "B", "RB", "Blue", a, b, d, 4]
            result = dict(tables=[dict(title="Largest drops", columns=["Prior median", "Change"], rows=[row])])
            self.assertEqual(self.status(result), "verified")
            row[-2] = "-0.1"
            self.assertEqual(self.status(result), "failed")
        self.assertEqual(self.status({}), "insufficient")
