import asyncio
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from desk import flow, store
from desk.app import app, sample
from desk.flow import Notice


def notice(**kw):
    return Notice(**(sample("notices")[0] | kw))


class Rules(unittest.TestCase):
    def row(self, n):
        s = {"items": [n]}
        return flow.deadlines(s | flow.positions(s))["rows"][0]

    def test_exact_deadline(self):
        self.assertIn(
            "EXPIRED", self.row(notice(cutoff="2026-12-14T11:00:00+01:00"))["flags"]
        )

    def test_two_hours(self):
        self.assertEqual(
            self.row(notice(cutoff="2026-12-14T12:00Z"))["flags"], ["URGENT"]
        )

    def test_future(self):
        self.assertEqual(
            self.row(notice(cutoff="2026-12-14T12:01Z"))["flags"], ["CLEAR"]
        )

    def test_no_instruction(self):
        self.assertTrue(self.row(notice(election=None))["blocked"])

    def test_many(self):
        self.assertEqual(
            self.row(notice(eligible=1, revision=2, options=["CASH"]))["flags"],
            ["STALE", "QUANTITY", "OPTION", "URGENT"],
        )

    def test_bad_input(self):
        for kw in [
            dict(eligible=True),
            dict(eligible=0),
            dict(cutoff="2026-12-14T12:00"),
            dict(options=["CASH", "CASH"]),
            dict(state="Ready"),
        ]:
            with self.assertRaises(ValidationError):
                notice(**kw)

    def test_mcp_fallback(self):
        with patch.object(
            flow, "retrieve", AsyncMock(return_value={"URGENT": "wrong"})
        ):
            result = asyncio.run(flow.analyze([notice()]))[0]
            self.assertEqual(result["source"], "Local fallback")
            self.assertEqual(result["controls"][0][0], "CA-06")

    def test_llm_boundary(self):
        for value, expected in [
            ('{"index":1}', "Ollama"),
            ('{"index":-1}', "Model unavailable · rules"),
            ("fail", "Model unavailable · rules"),
        ]:
            mock = Mock()
            mock.json.return_value = {"response": value}
            with (
                patch.dict(os.environ, BEACON_MODEL="demo"),
                patch.object(
                    flow.httpx.AsyncClient, "post", AsyncMock(return_value=mock)
                ) as call,
                patch.object(
                    flow,
                    "retrieve",
                    AsyncMock(
                        return_value={c: flow.BOOK[c] for c in ["STALE", "URGENT"]}
                    ),
                ),
            ):
                r = asyncio.run(flow.analyze([notice(revision=2)], True))[0]
                self.assertEqual(r["origin"], expected)
                self.assertTrue(r["blocked"])
                self.assertNotIn("Baltic", str(call.call_args))


class Desk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ,
            BEACON_DATABASE_URL=os.getenv("BEACON_TEST_URL", ""),
            BEACON_FILE=tmp.name + "/test.db",
        )
        env.start()
        cls.addClassCleanup(env.stop)
        store.init()
        if store.latest():
            raise RuntimeError("Use a fresh disposable test database")
        cls.client = TestClient(app, base_url="http://127.0.0.1:8010").__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)

    def test_mcp(self):
        items = self.client.get("/api/cases").json()["items"]
        self.assertEqual(len(items), 6)
        self.assertTrue(all(i["source"] == "MCP stdio" for i in items))

    def test_forbidden(self):
        self.assertEqual(
            self.client.get(
                "/api/cases", headers={"Origin": "http://example.org"}
            ).status_code,
            403,
        )

    def test_unknown(self):
        self.assertEqual(self.client.get("/api/cases/CA-9999").status_code, 404)

    def test_review_block(self):
        url = "/api/cases/CA-4102/review"
        body = dict(version=1, note="Overdue election", state="Ready")
        self.assertEqual(self.client.post(url, json=body).status_code, 409)
        self.assertEqual(
            self.client.post(url, json=body | {"state": "Escalated"}).status_code, 200
        )

    def test_short_note(self):
        self.assertEqual(
            self.client.post(
                "/api/cases/CA-4103/review",
                json=dict(version=1, note="  ", state="Escalated"),
            ).status_code,
            422,
        )

    def test_race(self):
        def vote(i):
            try:
                store.decide("CA-4105", 1, "Ready", "Review complete")
            except store.Conflict:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(vote, range(2))), 1)
        self.assertEqual(len(store.history("CA-4105")), 2)

    def test_revision(self):
        path = "/api/cases/CA-4101"
        body = dict(version=1, state="Ready", note="Terms checked")
        self.assertEqual(self.client.post(path + "/review", json=body).status_code, 200)
        data = self.client.post(
            "/api/notices", json={"notice": sample("amendment")}
        ).json()
        self.assertEqual(data["state"], "Pending")
        self.assertTrue(data["blocked"])
        self.assertEqual(data["flags"], ["EXPIRED", "STALE"])
        self.assertEqual(store.ingest(data), data)
        self.assertEqual(self.client.post(path + "/review", json=body).status_code, 409)
        with self.assertRaises(store.Conflict):
            store.ingest(data | {"notice": sample("notices")[0]})
        with self.assertRaises(store.Conflict):
            store.ingest(data | {"notice": dict(data["notice"], eligible=1)})
        self.assertEqual(
            [x["state"] for x in self.client.get(path).json()],
            ["Pending", "Ready", "Pending"],
        )
