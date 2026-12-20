"""Opt in with a local PostgreSQL URI whose user can create disposable databases."""
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient

from app.ai.chat import PROMPTS
from app.main import app
from app.commands.migrate import migrate
from app.storage.pg import connect
from app.providers.storage import storage


class MigrationTest(unittest.TestCase):
    @unittest.skipUnless(os.getenv("LEAGUE_IQ_TEST_DATABASE_URL"), "local PostgreSQL URI required")
    def test_shared_workspace(self):
        admin = os.environ["LEAGUE_IQ_TEST_DATABASE_URL"]
        uri = urlsplit(admin)
        self.assertIn(uri.hostname, ("127.0.0.1", "localhost", "::1"))
        self.assertFalse(uri.query)
        name = "test_" + uuid4().hex
        with connect(admin) as pg, tempfile.TemporaryDirectory() as folder:
            pg.autocommit = True
            pg.execute(f"create database {name}")
            try:
                with patch.dict(os.environ, {
                    "DATABASE_URL": "", "SQLITE_PATH": folder + "/league.sqlite3",
                    "NFL_CACHE": folder + "/nfl.sqlite3", "SECURE_COOKIES": "0"
                }):
                    self.check_import(uri._replace(path="/" + name).geturl())
            finally:
                pg.execute(f"drop database {name}")

    def check_import(self, url):
        owner = {"username": "owner", "password": "sample-password"}
        headers = {"x-league-iq": "1"}
        with TestClient(app, headers=headers) as client:
            client.post("/auth/register", json=owner).raise_for_status()
            space = "/spaces/" + client.post("/imports", json={"league_id": "demo"}).json()["id"]
            client.post(space + "/chat", json={"question": next(iter(PROMPTS)), "year": 2026}).raise_for_status()
            cookie = client.cookies["iq"]
            invite = client.post(space + "/invite").json()
        with storage(write=True) as db:
            db.bulk("nfl_week", [(2026, "x", 1, "{}")])
            db.bulk("draft_stats", [(2026, 1, "x", "{}", "test")])
        migrate(url, rollback=True)
        with connect(url) as pg:
            self.assertIsNone(pg.execute("select to_regnamespace('league_iq')").fetchone()[0])
        self.assertEqual(migrate(url)["seasons"], 4)
        self.assertEqual(migrate(url)["messages"], 1)
        os.environ["DATABASE_URL"] = url
        from app.ai import usage
        with patch.dict(os.environ, AI_DAILY_CALL_LIMIT="1"):
            key = usage.reserve("fake", "test")
            usage.finish(key, "completed", 5, {"input_tokens": 40, "output_tokens": 10}, None)
            row = usage.report(usage.today())["models"][0]
            self.assertEqual((row["input_tokens"], row["mean_ms"]), (40, 5))
        with TestClient(app, headers=headers) as client:
            client.cookies.set("iq", cookie)
            self.assertEqual(client.get(space).status_code, 401)
            client.cookies.clear()
            client.post("/auth/login", json=owner).raise_for_status()
            self.assertEqual(len(client.get(space).json()["messages"]), 1)
            token = client.post(space + "/invite").json()
            client.delete("/session")
            client.post("/auth/register", json={**owner, "username": "friend"}).raise_for_status()
            self.assertEqual(client.get(space).status_code, 403)
            self.assertEqual(client.post("/join", json=invite).status_code, 400)
            client.post("/join", json=token).raise_for_status()
            self.assertEqual(client.get(space).json()["messages"], [])
            self.assertEqual(len(client.get(space).json()["years"]), 4)
        with storage(write=True) as db:
            db.bulk("draft_stats", [(2026, 1, "x", "{}", "updated")])
            db.bulk("nfl_week", [(2026, "x", 2, "{}")])
        with storage() as db:
            self.assertEqual(db.execute("select source from draft_stats").fetchone()[0], "updated")
            self.assertEqual(db.execute("select count(*) from nfl_week").fetchone()[0], 2)
        with self.assertRaisesRegex(ValueError, "accounts differs"):
            migrate(url)
