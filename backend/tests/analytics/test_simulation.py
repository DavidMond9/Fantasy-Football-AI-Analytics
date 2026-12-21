import unittest
from unittest.mock import patch

from app.ai.chat import answer
from app.ai.tools import simple_tool
from app.analytics.simulation import PROMPT, simulate
from app.fixtures.demo import sample
from app.validation.review import review


class SimulationTests(unittest.IsolatedAsyncioTestCase):
    def test_all_paths_and_ties(self):
        season = sample()[0]
        season["settings"] = {"last_scored_leg": 2}
        for game in season["games"]:
            game["points"] = [100, 100, 80, 120][game["team"] - 1]
        result = dict(simulate([season]), calculation={"metric": "random_schedule"})
        # Two actual ties. Nine possible paths, only one with two outright wins.
        row = next(r for r in result["tables"][0]["rows"] if r[0] == "Sunday Club")
        self.assertEqual(row[1:], [1, 1, 0, 2, 11.11, 0])
        self.assertEqual(review(result, [season])["validation"]["status"], "verified")
        row[4] = 99
        self.assertNotIn("tables", review(result, [season]))

    def test_no_unrequested_filters(self):
        for question in ["Simulate random schedules for just the playoffs",
                         "Simulate schedules across 2024 and 2026 combined",
                         "Simulate random schedules without keepers"]:
            self.assertIsNone(simple_tool(question, []))

    @patch.dict("os.environ", OPENAI_API_KEY="mock-only")
    async def test_offline_scope_and_missing_scores(self):
        seasons = sample()
        previous = []
        with patch("app.ai.chat.investigate", side_effect=AssertionError("unexpected model call")):
            for question, years in [(PROMPT, [2026]), ("Simulate random schedules in 2024 and 2026", [2024, 2026]),
                                    ("What about 2025?", [2025])]:
                reply = await answer(seasons[0], question, previous, seasons)
                self.assertEqual(reply["years"], years)
                self.assertEqual(reply["validation"]["status"], "verified")
                self.assertEqual(len(reply["tables"]), 2 * len(years))
                previous.append(dict(reply, question=question))
            seasons[0]["games"].pop()
            reply = await answer(seasons[0], PROMPT, [], seasons)
            self.assertIn("incomplete", reply["summary"])
            self.assertNotIn("tables", reply)

