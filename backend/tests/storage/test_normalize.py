import json
import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit
from uuid import uuid4

from app.fixtures.demo import sample
from app.commands.normalize import MIGRATIONS, ValidationError, expected, normalize, validate
from app.storage.pg import connect


def fixture():
    s = sample()[0]
    s["transactions"] = [
        dict(type="trade", week=1, id="a", adds={"11": 2}, drops={"11": 1, "12": 1},
             picks=[dict(season="2027", round=3, previous_owner_id=2, owner_id=1, roster_id=3)]),
        dict(type="waiver", week=2, id="b", adds={"22": 1}, drops=None, picks=None, bid=0),
        dict(type="free_agent", week=3, id="c"),
    ]
    s["games"][0]["bench"] = [dict(player="22", points=None)]
    return json.dumps(s)


class NormalizeTests(unittest.TestCase):
    def test_owner_scope_and_asset_counts(self):
        rows = [(space, year, fixture()) for space in ("a", "b") for year in (2025, 2026)]
        counts = expected(rows)
        self.assertEqual(counts["managers"].total(), 8)
        self.assertEqual(counts["lineups"]["a", 2026], 73)
        self.assertEqual(counts["trade_assets"]["a", 2026], 3)
        self.assertEqual(counts["waivers"].total(), 4)

    def test_wrong_workspace_fails_even_when_total_matches(self):
        db = MagicMock()
        db.execute.side_effect = [[("a", 2026, fixture())], [("b", None, 4)]]
        with self.assertRaisesRegex(ValidationError, "fantasy_managers"):
            validate(db)

    @patch("app.commands.normalize.connect")
    def test_verify_has_no_install(self, connect_mock):
        db = connect_mock.return_value.__enter__.return_value
        with patch("app.commands.normalize.validate", return_value={}):
            normalize("dummy")
        statements = [c.args[0].lower() for c in db.execute.call_args_list]
        self.assertIn("read only", statements[0])
        self.assertTrue(all(s.startswith("set ") for s in statements))

    @unittest.skipUnless(os.getenv("LEAGUE_IQ_TEST_DATABASE_URL"), "local PostgreSQL URI required")
    def test_live_views(self):
        admin = os.environ["LEAGUE_IQ_TEST_DATABASE_URL"]
        uri = urlsplit(admin)
        self.assertIn(uri.hostname, ("127.0.0.1", "localhost", "::1"))
        self.assertFalse(uri.query)
        name = "test_" + uuid4().hex
        with connect(admin) as pg:
            pg.autocommit = True
            pg.execute(f"create database {name}")
            try:
                self.check_views(uri._replace(path="/" + name).geturl())
            finally:
                pg.execute(f"drop database {name}")

    def check_views(self, url):
        with connect(url) as pg:
            for path in ("0002_workspace.sql", "0003_nfl.sql"):
                pg.execute((MIGRATIONS / path).read_text(encoding="utf8"))
            pg.execute("insert into league_iq.spaces values ('a',null,'demo','1','demo',0)")
            pg.execute("insert into league_iq.seasons values ('a',2026,'1',%s)", (fixture(),))
        normalize(url, "rehearse")
        with connect(url) as pg:
            self.assertIsNone(pg.execute("select to_regclass('league_iq.fantasy_teams')").fetchone()[0])
        counts = normalize(url, "apply")
        self.assertEqual(counts, normalize(url, "apply"))
        self.assertEqual(counts, normalize(url))
        with connect(url) as pg:
            self.assertEqual(pg.execute("""select from_roster_id, to_roster_id from
                league_iq.fantasy_trade_assets where player_id='11'""").fetchone(), (1, 2))
            self.assertEqual(pg.execute("""select original_roster_id, draft_year from
                league_iq.fantasy_trade_assets where asset_type='pick'""").fetchone(), (3, 2027))
            pg.execute("update league_iq.seasons set payload=%s", (json.dumps(sample()[0]),))
        self.assertEqual(normalize(url)["fantasy_trade_assets"], 0)
