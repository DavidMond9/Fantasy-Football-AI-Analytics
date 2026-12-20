import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.quality.audit import season_report, snapshots, SelectionError
from app.fixtures.demo import sample


class AuditTests(unittest.TestCase):
    def test_reconcile(self):
        s = sample()[0]
        r = season_report(s)
        self.assertEqual(r["standings_records_differ"], 0)
        self.assertEqual(r["standings_points_differ"], 0)
        self.assertEqual(r["starter_totals_differ"], 0)
        self.assertNotIn(s["teams"][0]["name"], json.dumps(r))
        s["games"][0]["points"] += 2
        s["games"][1]["starters"][0]["points"] = None
        s["games"][2]["bench"] = [{"points": 0}, {"points": None}]
        s["settings"]["league_average_match"] = 1
        r = season_report(s)
        self.assertEqual(r["standings_points_differ"], 1)
        self.assertEqual(r["starter_totals_differ"], 1)
        self.assertEqual(r["starter_totals_unchecked"], 1)
        self.assertEqual(r["bench_scores_missing"], 1)
        self.assertIsNone(r["standings_records_differ"])

    def test_incomplete_schedule(self):
        s = sample()[0]
        s["settings"].update(last_scored_leg=5, playoff_week_start=5)
        s["games"][0] = s["games"][1]
        r = season_report(s)
        self.assertEqual(r["expected_team_weeks"], 16)
        self.assertEqual(r["weeks_with_missing_teams"], [1])
        self.assertEqual(r["duplicate_team_weeks"], 1)
        self.assertIsNone(r["standings_points_differ"])
        self.assertIsNone(r["standings_records_differ"])

    def test_single_workspace_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with patch.dict(os.environ, DATABASE_URL="", SQLITE_PATH=str(path)):
                with self.assertRaises(sqlite3.OperationalError):
                    snapshots()
                self.assertFalse(path.exists())
                db = sqlite3.connect(path)
                try:
                    db.executescript("""
                        create table spaces(id, external_id, source);
                        create table seasons(space, year, payload);
                        insert into spaces values ('a','1','sleeper'),('b','2','sleeper');
                        insert into seasons values ('a',2024,'{"year":2024}'),('b',2025,'{"year":2025}');
                    """)
                finally:
                    db.close()
                with self.assertRaises(SelectionError):
                    snapshots()
                self.assertEqual(snapshots(league_id="1"), [{"year": 2024}])
                self.assertEqual(snapshots(space="b"), [{"year": 2025}])
