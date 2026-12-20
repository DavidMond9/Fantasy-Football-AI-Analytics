import os
import unittest
from unittest.mock import patch

from app.quality.benchmark import benchmark, grade


class BenchmarkTest(unittest.IsolatedAsyncioTestCase):
    async def test_offline_and_reproducible(self):
        with patch.dict(os.environ, OPENAI_API_KEY="unused", DATABASE_URL="unused"), \
                patch("app.ai.chat.investigate") as remote, patch("app.storage.pg.connect") as database:
            report = await benchmark()
            self.assertEqual(report, await benchmark())
            remote.assert_not_called()
            database.assert_not_called()
            self.assertEqual(os.environ["OPENAI_API_KEY"], "unused")
            self.assertEqual(report["counts"], dict(correct=12, incorrect=0, unsupported=1, error=0))
            self.assertEqual([r["id"] for r in report["cases"] if r["status"] == "unsupported"], ["custom"])

    async def test_errors_are_separate(self):
        with patch("app.quality.benchmark.answer", side_effect=ValueError("private")):
            report = await benchmark()
            self.assertEqual(report["counts"]["error"], report["total"])
            self.assertNotIn("private", str(report))

    def test_wrong_order_duplicate_and_wrong_score(self):
        a, b = dict(name="A", value=2), dict(name="B", value=1)
        for rows in ([b, a], [a, a, b], [a, dict(b, value=0)]):
            result = grade("wins", {"A": 2, "B": 1}, dict(rows=rows))
            self.assertEqual(result["status"], "incorrect")
