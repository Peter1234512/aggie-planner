"""Exercise the original SQLite format through the current HTTP entry points."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from backend import api
from backend.seed import DEMO
from tests.test_api import client


class WorkspaceMigrationTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "old.sqlite3"
        self.enterContext(patch.object(api, "DB", self.path))
        self.old = deepcopy(DEMO["draft"])
        self.old["plan"]["exceptions"] = []

    def install_original(self):
        self.original_json = json.dumps(self.old)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE draft_v1 (id INTEGER PRIMARY KEY, revision INTEGER, body TEXT)")
            db.execute("INSERT INTO draft_v1 VALUES (1, 17, ?)", (self.original_json,))

    def assert_original_untouched(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT revision,body FROM draft_v1 WHERE id=1").fetchone()
            self.assertEqual(row, (17, self.original_json))

    async def read(self, workspace="personal"):
        async with client() as browser:
            response = await browser.get("/api/bootstrap", params={"workspace": workspace})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_real_draft_and_revision_survive_without_replaying_fictional_times(self):
        self.old.update(demo=False, view="list", option=2)
        self.old["plan"]["history"][0]["grade"] = "B-"
        self.old["plan"]["exceptions"] = ["Check transcript equivalency"]
        self.old["schedule"]["blocked"][0]["label"] = "Work"
        self.install_original()
        restored = await self.read()
        draft = restored["draft"]
        self.assertEqual(restored["revision"], 17)
        self.assertFalse(restored["hasLegacy"] or draft["generated"] or draft["demo"])
        self.assertTrue(draft["confirmed"])
        self.assertIsNone(restored["result"])
        self.assertEqual(draft["option"], 0)
        self.assertEqual(draft["view"], "list")
        self.assertEqual(draft["plan"]["quarters"], self.old["plan"]["quarters"])
        self.assertEqual(draft["plan"]["history"][0]["grade"], "B-")
        self.assertEqual(draft["plan"]["exceptions"], self.old["plan"]["exceptions"])
        for key, value in self.old["schedule"].items():
            self.assertEqual(draft["schedule"][key], value)
        draft["plan"]["history"][0]["grade"] = "A"
        async with client() as browser:
            saved = await browser.put("/api/draft", json={"draft": draft, "revision": 17})
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json()["revision"], 18)
            stale = await browser.put("/api/draft", json={"draft": draft, "revision": 17})
            self.assertEqual(stale.status_code, 409)
        self.assertEqual((await self.read())["draft"], draft)
        self.assert_original_untouched()

    async def test_untouched_v1_demo_is_never_a_personal_history(self):
        self.install_original()
        fresh = await self.read()
        self.assertFalse(fresh["draft"]["confirmed"] or fresh["hasLegacy"])
        self.assertEqual(fresh["draft"]["plan"]["history"], [])
        self.assertEqual(fresh["revision"], 0)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT workspace FROM draft_v2").fetchall(), [("personal",)])
        self.assertGreater((await self.read("demo"))["evaluation"]["units"]["completed"], 0)
        self.assertEqual(await self.read(), fresh)
        self.assert_original_untouched()

    async def test_edited_demo_is_recoverable_and_both_resets_leave_it_intact(self):
        self.old["plan"]["history"][1]["grade"] = "C+"
        self.old["plan"]["exceptions"] = ["Review external credit"]
        self.install_original()
        fresh = await self.read()
        self.assertTrue(fresh["hasLegacy"])
        self.assertFalse(fresh["draft"]["confirmed"])
        saved = await self.read("legacy")
        self.assertEqual(saved["revision"], 17)
        self.assertEqual(saved["draft"]["plan"]["history"][1]["grade"], "C+")
        self.assertNotEqual(saved["draft"]["plan"], (await self.read("demo"))["draft"]["plan"])
        async with client() as browser:
            for demo in (True, False):
                result = await browser.post("/api/reset", json={"revision": 0, "demo": demo})
                self.assertEqual(result.status_code, 200)
        self.assertEqual(saved, await self.read("legacy"))
        self.assert_original_untouched()

    async def test_edited_demo_with_removed_history_remains_readable(self):
        self.old["plan"]["history"] = []
        self.old["option"] = 2
        self.install_original()
        self.assertTrue((await self.read())["hasLegacy"])
        recovered = await self.read("legacy")
        self.assertEqual(recovered["draft"]["plan"]["history"], [])
        self.assertEqual(recovered["draft"]["plan"]["quarters"], self.old["plan"]["quarters"])
        self.assertFalse(recovered["draft"]["generated"])
        self.assertIsNone(recovered["result"])
        self.assert_original_untouched()

    async def test_schedule_only_edits_are_recovered_separately(self):
        self.old["schedule"]["preferences"]["later"] = 0
        self.install_original()
        self.assertTrue((await self.read())["hasLegacy"])
        recovered = await self.read("legacy")
        self.assertEqual(recovered["draft"]["schedule"]["preferences"]["later"], 0)
        self.assertNotEqual((await self.read("demo"))["draft"]["schedule"]["preferences"]["later"], 0)
        self.assert_original_untouched()
