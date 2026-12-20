import os
import unittest
from unittest.mock import AsyncMock, patch

from app.ai.calculations import calculate
from app.ai.chat import answer
from app.api.presentation import present
from app.fixtures.demo import sample
from app.validation.review import review


class ReviewTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.seasons = sample()
        env = patch.dict(os.environ, OPENAI_API_KEY="mock", DATABASE_URL="")
        env.start()
        self.addCleanup(env.stop)

    async def ask(self, *steps):
        with patch("app.ai.analyst.step", new=AsyncMock(side_effect=steps)) as step:
            response = await answer(self.seasons[0], "How many games in 2026?", [], self.seasons)
            return response, step

    async def test_model_corrects_once(self):
        rows = dict(sql="select count(*) as Games from games", purpose="Team weeks")
        bad = dict(sql="", display=1, answer="999 games", method="Counted team weeks.", caveats="")
        response, step = await self.ask(rows, bad, dict(bad, answer="24 games"))
        self.assertEqual(step.await_count, 3)
        self.assertEqual(response["validation"]["status"], "verified")
        self.assertTrue(step.call_args.args[2]["errors"])
        self.assertEqual(response["summary"], "24 games")

    async def test_contradiction_is_suppressed_after_repair(self):
        rows = dict(sql="select count(*) as Games from games", purpose="Team weeks")
        bad = dict(sql="", display=1, answer="999 games", method="Counted team weeks.", caveats="")
        response, step = await self.ask(rows, bad, bad)
        self.assertEqual(step.await_count, 3)
        self.assertEqual(response["validation"]["status"], "insufficient")
        self.assertNotIn("999", str(response))
        self.assertNotIn("evidence", response)

    def test_invalid_opponent_detail_removes_chart_and_tables(self):
        result = calculate(self.seasons, "points_against")
        result["calculation"] = {"metric": "points_against"}
        self.assertEqual(review(result, self.seasons)["validation"]["status"], "verified")
        result["tables"][-1]["rows"][0][2] = "Wrong opponent"
        clean = review(result, self.seasons)
        self.assertEqual(clean["validation"]["status"], "insufficient")
        self.assertNotIn("chart", clean)
        self.assertNotIn("tables", clean)

    def test_legacy_message_no_retroactive_credit(self):
        self.assertNotIn("validation", present(dict(summary="Earlier answer", rows=[])))
