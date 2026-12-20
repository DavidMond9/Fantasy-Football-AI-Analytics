import unittest
from unittest.mock import patch

from app.ai.workload import workload


def game(week, bench=False):
    player = dict(player="p", points=0, name="Starter")
    return dict(week=week, team=1, starters=[] if bench else [player], bench=[player] if bench else [])


def season(year, games):
    return dict(year=year, id="private", games=games, scoring={"rec": year},
                teams=[dict(id=1, name="Home")])


def record(share=.8, targets=4, carries=1):
    return dict(nfl_team="NYG", nfl_position="WR", snap_share=share, offense_snaps=20,
                targets=targets, carries=carries, target_share=share / 2)


class WorkloadTests(unittest.TestCase):
    def setUp(self):
        self.seasons = [season(2025, [game(w, True) for w in range(1, 5)]),
                        season(2026, [game(1), game(2), dict(game(3), playoff=True), game(4)])]
        self.seasons[1]["settings"] = {"last_scored_leg": 3}
        self.raw = {2025: {("p", w): record() for w in range(1, 5)},
                    2026: {("p", w): record(.2, 0, 5) for w in range(1, 5)}}
        lookup = patch("app.analytics.impact.lookup", side_effect=lambda year, players: self.raw[year])
        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)

    def test_shares_bench_and_ties(self):
        result = workload(self.seasons, [2026], "target_share", position="WR", limit=1)
        self.assertEqual(result["years"], [2026])
        self.assertIn("2 starts tied", result["summary"])
        table = result["tables"][0]
        self.assertTrue(table["truncated"])
        self.assertEqual(table["rows"], [[2026, 1, "Starter", "WR", "Home", "40%", "10%", "-30 pp", 4]])
        self.assertEqual(self.lookup.call_count, 2)
        snaps = workload(self.seasons, [2026], "snap_share")
        self.assertEqual(snaps["tables"][0]["rows"][1][-2:], ["-60 pp", 3])

    def test_counts_zero_and_direction(self):
        result = workload(self.seasons, [2026], "targets")
        self.assertEqual(result["tables"][0]["rows"][0][5:8], ["4", "0", "-4"])
        self.assertEqual(workload(self.seasons, [2026], "targets", direction="rise")["tables"], [])
        result = workload(self.seasons, [2026], "carries", direction="rise")
        self.assertEqual(result["tables"][0]["rows"][0][5:8], ["1", "5", "+4"])

    def test_missing_invalid_data_and_role_changes(self):
        for key, value in (("targets", None), ("targets", -1), ("targets", float("nan")),
                           ("nfl_team", "DEN"), ("nfl_position", "QB")):
            self.raw[2025]["p", 4] = {**record(), key: value}
            with self.assertRaises(ValueError):
                workload(self.seasons, [2026], "targets")

    def test_filters_and_invalid_requests(self):
        for options in ({"position": "TE"}, {"direction": "other"}, {"limit": 0}, {"limit": True}):
            with self.assertRaises(ValueError):
                workload(self.seasons, [2026], "targets", **options)
        for years in ([], [2024], [2026, 2026]):
            with self.assertRaises(ValueError):
                workload(self.seasons, years, "targets")
        with self.assertRaises(ValueError):
            workload(self.seasons, [2026], "yards")
