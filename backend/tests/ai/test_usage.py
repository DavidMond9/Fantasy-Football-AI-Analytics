import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app.storage import db
from app.ai import usage
from app.ai.analyst import step


class UsageTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = patch.dict(os.environ, DATABASE_URL="", SQLITE_PATH=folder.name + "/usage.sqlite3",
                            OPENAI_API_KEY="test", AI_DAILY_CALL_LIMIT="2",
                            AI_RATES_PER_MILLION='{"test":[2,0.5,10]}')
        config.start()
        self.addCleanup(config.stop)
        db.init()
        self.calls = 0

    def reply(self, request):
        self.calls += 1
        return httpx.Response(200, json=dict(status="completed", usage=dict(
            input_tokens=1000, input_tokens_details=dict(cached_tokens=200), output_tokens=100),
            output=[dict(type="message", content=[dict(type="output_text", text='{"sql":""}')])]))

    async def test_calls_grouped_and_no_content_stored(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.reply)) as client:
            for _ in range(2):
                self.assertEqual(await step(client, "test", {"question": "private"}, "id"), {"sql": ""})
            with self.assertRaises(HTTPException) as exc:
                await step(client, "test", {}, "id")
        self.assertEqual(exc.exception.status_code, 429)
        self.assertEqual(self.calls, 2)
        model = usage.report(usage.today())["models"][0]
        self.assertEqual(model["questions"], 1)
        self.assertEqual(model["cached_tokens"], 400)
        self.assertEqual(model["estimated_usd_priced_calls_only"], .0054)
        with db.database() as q:
            self.assertNotIn("private", json.dumps([dict(r) for r in q("select * from model_usage")]))

    async def test_concurrent_limit(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.reply)) as client:
            results = await asyncio.gather(*(step(client, "other", {}, str(i)) for i in range(5)),
                                           return_exceptions=True)
        self.assertEqual(self.calls, 2)
        self.assertEqual(sum(isinstance(r, HTTPException) and r.status_code == 429 for r in results), 3)
        self.assertIsNone(usage.report(usage.today())["models"][0]["estimated_usd_priced_calls_only"])

    async def test_failure_and_disable(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
            with self.assertRaises(httpx.HTTPStatusError):
                await step(client, "test", {}, "id")
            for bad, expected in (("0", 429), ("bad", 503)):
                with patch.dict(os.environ, AI_DAILY_CALL_LIMIT=bad), self.assertRaises(HTTPException) as exc:
                    await step(client, "test", {}, "id")
                self.assertEqual(exc.exception.status_code, expected)
        row = usage.report(usage.today())["models"][0]
        self.assertEqual((row["calls"], row["completed"], row["pending"], row["priced_calls"]), (1,0,0,0))
