from contextlib import closing
import os
import sqlite3
import unittest
from unittest.mock import AsyncMock, patch

from app.ai.chat import answer
from app.fixtures.demo import sample
from app.ai.warehouse import query, warehouse


class AnalystTest(unittest.IsolatedAsyncioTestCase):
    def test_isolation_and_limits(self):
        with closing(warehouse(sample()[:1])) as db:
            for statement in ("delete from games", "attach 'x' as x", "pragma table_list",
                              "select * from accounts", "select * from sqlite_master",
                              "select load_extension('x')", "select * from pragma_table_info('games')",
                              "select 1; drop table games", "with x as (select 1) delete from games"):
                with self.assertRaises((ValueError, sqlite3.Error)):
                    query(db, statement)
            self.assertEqual(query(db, "select distinct season from teams")["rows"], [[2026]])
            self.assertTrue(query(db, "select * from lineups")["truncated"])
            self.assertEqual(query(db, "select sum(win) from all_play")["rows"], [[36.0]])

    async def test_retry_and_evidence(self):
        steps = [
            dict(sql="select * from sessions", purpose="invalid"),
            dict(sql="select count(*) as n from games", purpose="Count weekly rows"),
            dict(sql="select sum(lineup_verified) from games", purpose="Check scoring"),
            dict(sql="", answer="24", method="Counted games [1] and checked scores [2].", caveats="")
        ]
        with patch.dict(os.environ, OPENAI_API_KEY="fake"), patch(
                "app.ai.analyst.step", new=AsyncMock(side_effect=steps)) as call:
            result = await answer(sample()[0], "How many games reconciled?", [], deep=True)
            self.assertEqual(call.await_count, 4)
            self.assertIn("astra", result["source"])
            self.assertEqual([e["rows"] for e in result["evidence"]], [[[24]], [[24]]])
            self.assertNotIn("sessions", str(result))

    async def test_nonconsecutive_seasons_limit_queries(self):
        years = [2023, 2025]
        steps = [
            dict(sql="select distinct season from teams order by season", years=years, purpose="Verify scope"),
            dict(sql="", years=years, answer="Two years", method="", caveats="", display=1),
        ]
        with patch.dict(os.environ, OPENAI_API_KEY="fake"), patch(
                "app.ai.analyst.step", new=AsyncMock(side_effect=steps)):
            result = await answer(sample()[0], "Compare 2023 and 2025", [], sample())
        self.assertEqual(result["years"], years)
        self.assertEqual(result["evidence"][0]["rows"], [[2023], [2025]])

    async def test_no_unverified_claims(self):
        with patch.dict(os.environ, OPENAI_API_KEY="fake"), patch(
                "app.ai.analyst.step", new=AsyncMock(return_value=dict(sql="", answer="invented"))):
            result = await answer(sample()[0], "Who won?", [])
            self.assertNotIn("invented", result["summary"])
