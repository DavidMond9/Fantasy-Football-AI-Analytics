import json
import os
import tempfile
import unittest
from unittest.mock import patch

from app.fixtures.demo import sample
from app.commands.draft_repair import inspect_season, keepers, standings
from app.providers.draft_scores import candidate, insert_missing, supplements
from app.providers.storage import storage


class DraftRepairTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, DATABASE_URL="", NFL_CACHE=temp.name + "/test.sqlite3")
        env.start()
        self.addCleanup(env.stop)
        self.s = sample()[0]
        self.s.update(id="12345", scoring={"rec": 1})
        self.stats = {str(i + 100): {"rec": 1} for i in range(100)}

    def test_dry_run_then_insert_once(self):
        game = self.s["games"][0]
        game["starters"] = []
        self.stats["11"] = {"rec": 4}
        with storage(write=True) as db:
            db.bulk("nfl_week", [(2026, "12", 1, json.dumps({"roster_status": "INA"})),
                                 (2026, "13", 1, json.dumps({"roster_status": "CUT"}))])

        def fetch(path):
            return self.stats if path.startswith("stats/") else []

        report = inspect_season(self.s, fetch)
        self.assertEqual(report["eligible"], 2)
        self.assertEqual(report["inserted"], 0)
        self.assertEqual(supplements(self.s), {})
        self.assertEqual(inspect_season(self.s, fetch, True)["inserted"], 2)
        again = inspect_season(self.s, fetch, True)
        self.assertEqual(again["inserted"], 0)
        self.assertEqual(again["missing_before"], 1)
        self.assertEqual(insert_missing([(2026, 1, "11", "{}", "Inactive")]), 0)
        self.assertEqual(supplements(self.s), {(1, "11"): (4, "Weekly stats"), (1, "12"): (0, "Inactive")})

    def test_no_speculative_zeros(self):
        for record in ({}, {"roster_status": "CUT"}, {"roster_status": "INA", "game_log": 1},
                       {"roster_status": "INA", "special_snaps": 1}):
            self.assertIsNone(candidate("11", self.stats, record, self.s["scoring"]))
        for raw in ({}, {"unknown": 1}, {"rec": "1"}, {"rec": float("nan")}):
            self.assertIsNone(candidate("11", {**self.stats, "11": raw}, {}, self.s["scoring"]))
        self.assertIsNone(candidate("11", {}, {"roster_status": "INA"}, self.s["scoring"]))

    def test_conflicting_player_blocked(self):
        self.s["games"][0]["starters"].pop(0)
        insert_missing([(2026, 2, "11", '{"rec":999}', "Weekly stats")])
        self.stats["11"] = {"rec": 4}
        report = inspect_season(self.s, lambda path: self.stats if path.startswith("stats/") else [], True)
        self.assertEqual(report["inserted"], 0)
        self.assertEqual(report["review"][0]["reason"], "conflicting observed score")

    def test_only_explicit_flags(self):
        rows = [dict(player_id="11", pick_no=1, is_keeper=True),
                dict(player_id="12", pick_no=5, is_keeper="false")]
        result = keepers(self.s, lambda path: rows)
        self.assertEqual(result["confirmed"], 1)
        self.assertEqual(result["differing_flags"], 1)
        self.assertEqual(result["missing_or_unflagged"], 11)

    def test_standings_are_diagnostic_only(self):
        team = self.s["teams"][0]
        team["points"] -= 1
        original = team["points"]

        def fetch(path):
            if path.endswith("/rosters"):
                return [{"roster_id": 1, "settings": {"fpts": original}}]
            week = int(path.rsplit("/", 1)[1])
            points = self.s["games"][week - 1]["points"]
            return [dict(roster_id=1, points=points, custom_points=points - 1 if week == 1 else None)]

        result, = standings(self.s, fetch)
        self.assertEqual(result["standings_minus_matchups"], -1)
        self.assertEqual(result["changed_weeks"], [1])
        self.assertEqual(result["override_weeks"], [1])
        self.assertEqual(team["points"], original)
