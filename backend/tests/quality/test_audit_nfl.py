import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.quality.audit_nfl import audit_nfl
from app.providers.opportunities import FIELDS
from app.providers.storage import storage


class AuditNFLTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.sqlite3"
        env = patch.dict(os.environ, DATABASE_URL="", NFL_CACHE=str(self.path))
        env.start()
        self.addCleanup(env.stop)
        self.season = dict(id="private", year=2026, settings={"last_scored_leg": 6},
                           player_positions={"a": "QB", "b": "WR", "NE": "DEF"},
                           picks=[dict(player=p) for p in ("a", "b", "NE")],
                           scoring={"rec": 1},
                           games=[dict(week=w, matchup=1, playoff=w == 6, bench=[], starters=[
                               dict(player="a", points=0), dict(player="b", points=1 if w == 1 else None),
                               dict(player="NE", points=None)]) for w in range(1, 8)])

    def test_absent_cache_and_demo(self):
        result = audit_nfl([self.season, dict(id="2025", year=2025)])
        self.assertFalse(self.path.exists())
        self.assertEqual(result["2025"], {"status": "demo"})
        self.assertFalse(result["2026"]["cache_configured"])
        self.assertEqual(result["2026"]["draft_missing_scores"], 9)

    def test_read_only_coverage(self):
        row = dict(nfl_position="QB", snap_share=.5, offense_snaps=10, game_log=1,
                   **dict.fromkeys(FIELDS, 0))
        with storage(write=True) as db:
            db.bulk("nfl_week", [(2026, "a", w, json.dumps(row)) for w in range(1, 6)] +
                    [(2026, "b", 1, json.dumps(dict(snap_share=0, injury="knee")))])
            db.bulk("draft_stats", [(2026, 1, "b", '{"rec": 3}', "Weekly stats"),
                                    (2026, 2, "b", '{"rec": 2}', "Weekly stats"),
                                    (2026, 2, "NE", '{}', "Bye")])
        before = self.path.read_bytes()
        report = audit_nfl([self.season])["2026"]
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(report["draft_gaps_by_position"], {"DEF": 4, "WR": 4})
        self.assertEqual(report["draft_gaps_by_week"], {1: 1, 2: 1, 3: 2, 4: 2, 5: 2})
        for key, value in dict(starter_appearances=15, offensive_starters=10, matched_starters=6,
                               with_snap_share=6, with_game_log=5, with_injury_note=1,
                               eligible_four_game_baseline=1, with_opportunities=5,
                               draft_player_weeks=15, draft_observed=6, draft_supplemented=1,
                               draft_conflicting_players=1, draft_missing_scores=8).items():
            self.assertEqual(report[key], value, key)
