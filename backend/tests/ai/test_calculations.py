import json
import unittest

from app.ai.calculations import calculate
from app.quality.benchmark import fixture, NAMES


class CalculationTest(unittest.TestCase):
    def test_single_season(self):
        cases = {
            "points_for": [130, 180, 115, 125],
            "points_against": [180, 130, 125, 115],
            "expected_wins": [.67, 2, .5, .83],
            "schedule_luck": [.67, 0, 0, -.67],
            "bench": [3.25, 2, 6, 12],
            "best_week": [90, 100, 60, 70],
            "keeper_points": [70, 70, 45, 70],
            "exclude_round": [70, 70, 45, 70],
            "wins": [0, 2, 0, 1],
            "trades": [1, 1, 0, 0],
        }
        for metric, scores in cases.items():
            with self.subTest(metric=metric):
                answer = calculate(fixture()[:1], metric, 1 if metric == "exclude_round" else None)
                json.dumps(answer, allow_nan=False)
                rows = answer["tables"][0]["rows"]
                self.assertEqual({r[0]: r[1] for r in rows}, dict(zip(NAMES, scores)))
                self.assertEqual([r[1] for r in rows], sorted(scores, reverse=True))

    def test_manager_moves_and_season_totals(self):
        for metric, expected in [("points_against", 310), ("best_week", 100), ("bench", 5.25)]:
            result = calculate(fixture(), metric)
            self.assertEqual(result["years"], [2024, 2026])
            self.assertIn(["Sunday Club", expected, 2], result["tables"][0]["rows"])

    def test_tied_leaders_contributions(self):
        answer = calculate(fixture()[:1], "exclude_round", 1)
        self.assertEqual(len(answer["tables"]), 4)
        for table in answer["tables"][1:]:
            self.assertEqual(sum(r[-1] for r in table["rows"]), 70)

    def test_reject_incomplete_data(self):
        for metric, change in [
            ("points_against", lambda s: s["games"][0].update(matchup=None)),
            ("expected_wins", lambda s: s["games"].pop(1)),
            ("best_week", lambda s: s["games"].append(s["games"][0])),
            ("bench", lambda s: s["games"][0]["bench"][0].update(points=None)),
            ("keeper_points", lambda s: s["games"][0].update(points=1)),
            ("wins", lambda s: s["teams"][0].update(manager=None)),
            ("trades", lambda s: s["transactions"].append(s["transactions"][0])),
        ]:
            with self.subTest(metric=metric):
                seasons = fixture()
                change(seasons[0])
                with self.assertRaises(ValueError):
                    calculate(seasons, metric)

    def test_missing_round_and_unsupported_metric(self):
        for metric, draft_round in [("exclude_round", None), ("exclude_round", 77),
                                    ("wins", 2), ("mystery", None)]:
            with self.assertRaises(ValueError):
                calculate(fixture(), metric, draft_round)
