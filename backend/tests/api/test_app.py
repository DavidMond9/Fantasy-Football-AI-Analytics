import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.providers.importer import season
from app.analytics.rankings import calculate, Plan
from app.ai.chat import PROMPTS, answer
from app.fixtures.demo import sample



class WorkspaceTest(unittest.TestCase):
    def test_rankings_follow_up_and_saved_history(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "DATABASE_URL": "", "SQLITE_PATH": folder + "/test.sqlite3", "SECURE_COOKIES": "0",
            "OPENAI_API_KEY": "mock-only"
        }), patch("app.ai.chat.investigate", side_effect=AssertionError("unexpected model call")), \
                TestClient(app, headers={"x-league-iq": "1"}) as client:
            client.post("/auth/register", json={"username": "owner", "password": "sample-password"}).raise_for_status()
            league = client.post("/imports", json={"league_id": "demo"}).json()
            url = "/spaces/" + league["id"]
            questions = ["Rank managers by points against across 2024 and 2026.", "What about 2025?"]
            replies = []
            for question, years in zip(questions, [[2024, 2026], [2025]], strict=True):
                response = client.post(url + "/chat", json={"question": question})
                response.raise_for_status()
                reply = response.json()
                self.assertEqual(reply["years"], years)
                self.assertEqual(reply["validation"]["status"], "verified")
                self.assertEqual(len(reply["chart"]["labels"]), 4)
                self.assertEqual(reply["tables"][0]["columns"][1], "Points against")
                self.assertNotIn("calculation", reply)
                self.assertNotIn("evidence", reply)
                replies.append(reply)
            self.assertEqual(client.get(url).json()["messages"], replies)

    def test_membership_and_chat(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "DATABASE_URL": "", "SQLITE_PATH": folder + "/test.sqlite3", "SECURE_COOKIES": "0"
        }), TestClient(app, headers={"x-league-iq":"1"}) as client:
            def register(name):
                res = client.post("/auth/register", json={"username":name,"password":"sample-password"})
                self.assertEqual(res.status_code, 200, res.text)

            register("owner")
            def load():
                return client.post("/imports", json={"league_id":"demo"}).json()["id"]
            space = load()
            self.assertEqual(load(), space)
            url = "/spaces/" + space
            self.assertEqual(len(client.get(url).json()["years"]), 4)
            res = client.post(url + "/chat", json={"question":next(iter(PROMPTS)), "year":2026})
            self.assertEqual(len(res.json()["rows"]), 4)
            self.assertEqual(len(client.get(url).json()["messages"]), 1)
            with patch("app.api.spaces.answer", return_value=dict(summary="Compared", rows=[], years=[2023, 2025])) as chat:
                client.post(url + "/chat", json={"question": "Compare 2023 and 2025"})
                self.assertEqual(len(chat.call_args.args[3]), 4)
                client.post(url + "/chat", json={"question": "How about 2024?"})
                self.assertEqual(chat.call_args.args[2][-1]["years"], [2023, 2025])
            messages = client.get(url + "?year=2024").json()["messages"]
            self.assertEqual(len(messages), 3)
            self.assertEqual(messages[0]["years"], [2026])
            token = client.post(url + "/invite").json()
            client.delete("/session")
            self.assertEqual(client.get(url).status_code, 401)
            register("friend")
            self.assertEqual(client.get(url).status_code, 403)
            self.assertEqual(client.post("/join", json=token).status_code, 200)
            self.assertEqual(client.post("/join", json=token).status_code, 400)
            self.assertEqual(client.post(url + "/invite").status_code, 403)
            self.assertEqual(client.get(url).json()["messages"], [])


class ImportTest(unittest.IsolatedAsyncioTestCase):
    async def test_luck_and_explanation(self):
        data = sample()[0]
        data["games"] = [dict(week=1, team=i+1, matchup=i//2+1, points=p, playoff=False)
                         for i, p in enumerate([90, 100, 55, 55])]
        data["games"].append(dict(week=2, playoff=True))
        result = await answer(data, "i dont understand", ["who was the unluckiest and explain why"])
        self.assertEqual(result["rows"][0]["team"], 1)
        self.assertEqual(result["rows"][0]["value"], 0.67)
        self.assertIn("2 of 3", result["explanation"])
        self.assertEqual(result["rows"][-1]["value"], -0.33)

    async def test_structured_chat_and_manager_history(self):
        seasons = sample()
        seasons[-1]["teams"][0]["name"] = "Former name"
        plan = Plan(metric="points", exclude_round=1, week=None, playoffs=False)
        from app.analytics.rankings import across_seasons
        with patch.dict(os.environ, {"OPENAI_API_KEY":"fake"}):
            result = across_seasons(seasons, plan)
            self.assertEqual(len(result["rows"]), 4)
            self.assertNotIn("Former name", str(result))

            self.assertEqual(sum(r["value"] for r in result["rows"]),
                sum(p["points"] for s in seasons for g in s["games"] for p in g["starters"][1:]))

    async def test_starter_on_different_team(self):
        def respond(request):
            routes = {
                "/league/1":{"sport":"nfl","settings":{},"status":"in_season"},
                "/league/1/rosters":[{"owner_id":"u","roster_id":2}],
                "/league/1/drafts":[{"draft_id":"9","type":"snake"}],
                "/draft/9/picks":[{"player_id":"a","roster_id":1,"pick_no":1,"round":1}],
                "/league/1/matchups/1":[{"roster_id":2,"points":31,"starters":["a","b"],
                    "players":["a","b","c"],"players_points":{"a":20,"b":11,"c":33}}],
            }
            return httpx.Response(200, json=routes.get(request.url.path[3:], []))

        async with httpx.AsyncClient(base_url="https://example.org",transport=httpx.MockTransport(respond)) as c:
            data = await season(c,dict(id="1",season="2026",name="Test"),{},
                                dict(season="2026",week=1,season_type="regular"))
        plan = Plan(metric="points", exclude_round=1, week=None, playoffs=False)
        self.assertEqual(calculate(data,plan)["rows"][0]["value"],11)
        data["games"][0]["points"] = 35
        self.assertEqual(calculate(data,plan)["rows"],[])
