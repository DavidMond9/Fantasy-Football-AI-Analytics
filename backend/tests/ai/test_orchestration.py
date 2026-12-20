import os
import unittest
from unittest.mock import AsyncMock, patch

from app.ai.tools import simple_tool
from app.ai.chat import answer
from app.fixtures.demo import sample
from app.api.presentation import present


class OrchestrationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.seasons = sample()
        env = patch.dict(os.environ, OPENAI_API_KEY="mock-only", DATABASE_URL="")
        env.start()
        self.addCleanup(env.stop)

    async def ask(self, text, previous=None):
        return await answer(self.seasons[0], text, previous or [], self.seasons)

    async def test_rank_then_change_season_without_cost(self):
        with patch("app.ai.chat.investigate", side_effect=AssertionError("unexpected model call")):
            text = "Rank managers by points against across 2024 and 2026."
            one = await self.ask(text)
            self.assertEqual(one["years"], [2024, 2026])
            self.assertEqual(len(one["tables"][1]["rows"]), 8)
            self.assertNotIn("calculation", present(dict(one, question=text)))
            two = await self.ask("What about 2025?", [dict(one, question=text)])
            self.assertEqual(two["years"], [2025])
            self.assertEqual(two["calculation"]["metric"], "points_against")
            self.assertEqual(len(two["tables"][1]["rows"]), 6)
            missing = await self.ask("Rank teams by points against in 2022 and 2026")
            self.assertIn("2022", missing["summary"])
            self.assertFalse(missing["rows"])

    def test_conservative_matching(self):
        self.assertIsNone(simple_tool("Rank teams by wins in weeks 1 and 2", []))
        self.assertIsNone(simple_tool("Rank teams by regular season trades", []))
        self.assertEqual(simple_tool("Largest drops in target share among WRs in 2026", []),
                         dict(metric="target_share", direction="drop", position="WR", limit=10))
        self.assertEqual(simple_tool("Who scored the most without first-round picks in 2024?", []),
                         dict(metric="exclude_round", round_number=1))

    async def test_plan_uses_calc_then_sql(self):
        steps = [
            dict(years=[2026], plan=["rank"], calculation=dict(metric="points_for", mode="answer")),
            dict(years=[2024], calculation=dict(metric="points_against", mode="evidence")),
            dict(years=[2024], sql="select distinct season from games", purpose="Check scope"),
            dict(years=[2024], sql="", display=1, answer="See rankings", method="Summed opponents", caveats="")
        ]
        with patch("app.ai.analyst.step", new=AsyncMock(side_effect=steps)) as step:
            result = await self.ask("Rank 2024 opponents and verify the season")
        self.assertEqual(result["years"], [2024])
        self.assertEqual(result["evidence"][-1]["rows"], [[2024]])
        self.assertEqual(result["evidence"][0]["columns"][1], "Points against")
        self.assertEqual(step.call_args.args[2]["plan"], ["rank"])
        self.assertEqual(step.call_args.args[2]["errors"][0]["years"], [2024])

    async def test_retry_bad_tool_and_duplicate_statement(self):
        steps = [
            dict(calculation=dict(metric="exclude_round", mode="answer", round_number=99)),
            dict(sql="select * from private_data", purpose="Bad query"),
            dict(sql="select * from private_data", purpose="Repeated query"),
            dict(calculation=dict(metric="expected_wins", mode="answer")),
        ]
        with patch("app.ai.analyst.step", new=AsyncMock(side_effect=steps)) as step:
            result = await self.ask("Could you compare the expected records for 2026?")
        errors = step.call_args.args[2]["errors"]
        self.assertEqual(len(errors), 3)
        self.assertIn("Repeated", errors[-1]["error"])
        self.assertIn("chart", result)
        self.assertNotIn("private_data", str(result))

    async def test_no_claim_from_empty_result(self):
        steps = [dict(sql="select * from games where week=18", purpose="Week 18"),
                 dict(sql="", answer="fabrication", method="", caveats="")]
        with patch("app.ai.analyst.step", new=AsyncMock(side_effect=steps)):
            result = await self.ask("Any week 18 results in 2024?")
        self.assertNotIn("fabrication", str(result))
