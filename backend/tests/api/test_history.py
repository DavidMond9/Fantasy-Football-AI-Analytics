import unittest

import httpx

from app.providers.sleeper import preview


class HistoryTest(unittest.IsolatedAsyncioTestCase):
    async def test_linked_seasons(self):
        def respond(request):
            key = request.url.path.split("/")[-1]
            return httpx.Response(200, json={
                "league_id": key, "name": "Demo", "season": "202" + key,
                "total_rosters": 12, "previous_league_id": "5" if key == "6" else None
            })

        async with httpx.AsyncClient(
            base_url="https://example.org", transport=httpx.MockTransport(respond)
        ) as client:
            history = await preview("6", client)
            self.assertEqual([row["season"] for row in history], ["2026", "2025"])
