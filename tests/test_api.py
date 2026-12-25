"""Exercise both workspaces and real HTTP validation without touching local student data."""
from copy import deepcopy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from backend import api, majors
from backend.routes import CS, CSE, covered
from backend.seed import CATALOG, DEMO, OFFERINGS, SECTIONS
from backend.solver import solve


def client():
    return AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")


def goals(**changes):
    return {**dict(current=CS, targets=[CSE], year=CATALOG["year"], start="Winter 2027",
                   graduation="Spring 2030", load=16, lockedCourses=[], lockedTerms=[]), **changes}


def history(code="MAT 021A", **changes):
    return {**dict(course=code, status="completed", grade="A-", term="Fall 2026", units=4), **changes}


class ApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(api, "DB", Path(temp.name) / "test.sqlite3"))
        self.client = await self.enterAsyncContext(client())
        self.initial = await self.bootstrap()

    async def bootstrap(self, workspace="personal"):
        async with client() as new_tab:
            response = await new_tab.get("/api/bootstrap", params={"workspace": workspace})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def save(self, draft, revision, workspace="personal"):
        response = await self.client.put("/api/draft", params={"workspace": workspace},
                                         json={"revision": revision, "draft": draft})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_fresh_personal_workspace_has_no_student_or_recommendations(self):
        snapshot = self.initial
        draft = snapshot["draft"]
        self.assertEqual((snapshot["workspace"], snapshot["revision"]), ("personal", 0))
        self.assertFalse(snapshot["hasLegacy"])
        self.assertFalse(draft["demo"] or draft["confirmed"] or draft["generated"])
        self.assertEqual(draft["screen"], "courses")
        self.assertFalse(draft["plan"]["history"])
        self.assertFalse(any(draft["plan"]["quarters"].values()))
        self.assertFalse(draft["schedule"]["courses"])
        self.assertIsNone(draft["settings"])
        self.assertIsNone(draft["selected"])
        self.assertIsNone(snapshot["recommendations"])
        self.assertIsNone(snapshot["result"])
        self.assertNotIn("catalog", snapshot)
        self.assertEqual((await self.client.get("/api/bootstrap?workspace=legacy")).status_code, 404)
        self.assertEqual((await self.client.get("/api/bootstrap?workspace=bad")).status_code, 422)

    async def test_full_catalog_is_independent_of_opt_in_demo(self):
        response = await self.client.get("/api/catalog")
        self.assertEqual(response.status_code, 200)
        catalog = response.json()
        self.assertFalse(catalog["demo"])
        self.assertEqual(len(catalog["courses"]), catalog["coverage"]["courses"])
        self.assertEqual(len(catalog["majors"]), catalog["coverage"]["majors"])
        self.assertEqual(set(catalog["supported"]), set(covered()))
        self.assertIn("MAT 021B", catalog["available"]["Winter 2027"])
        self.assertEqual(catalog["sections"], catalog["published"])
        self.assertTrue(catalog["courses"]["MAT 021B"]["prerequisiteText"])
        self.assertTrue(catalog["courses"]["AAS 199"]["variableUnits"])
        self.assertIn("psychology-ab", catalog["majors"])
        self.assertEqual(catalog["professors"]["Mattingly"]["match"], "uncertain")
        self.assertIsNone(catalog["professors"]["Mattingly"]["rmp"])
        demo = (await self.client.get("/api/catalog?demo=true")).json()
        self.assertTrue(demo["demo"])
        self.assertEqual(demo["sections"], OFFERINGS)
        self.assertEqual(demo["published"], catalog["published"])
        self.assertEqual(self.initial, await self.bootstrap())

    async def test_demo_selection_rank_move_persist_reload(self):
        sample = await self.bootstrap("demo")
        draft = sample["draft"]
        self.assertEqual(sample["revision"], 0)
        self.assertEqual(len(sample["result"]["schedules"]), 3)
        self.assertEqual(sample["result"]["found"], 14)
        request = draft["schedule"]
        request["courses"].append("PHI 012")
        results = (await self.client.post("/api/schedules?demo=true", json=request)).json()
        self.assertGreater(results["found"], 0)
        self.assertEqual(results["status"], "complete")
        self.assertEqual(results, (await self.client.post("/api/schedules?demo=true", json=request)).json())
        quarters = draft["plan"]["quarters"]
        quarters["Fall 2027"].append(quarters["Fall 2026"].pop(0))
        draft["screen"] = "degree"
        saved = await self.save(draft, 0, "demo")
        evaluation = saved["evaluation"]
        self.assertEqual(evaluation["units"]["by_term"]["Fall 2026"], 12)
        self.assertTrue(any(i["status"] == "review" and i["course"] == "ECS 122A"
                            and "earlier quarter" in i["message"] for i in evaluation["issues"]))
        restored = await self.bootstrap("demo")
        self.assertEqual(restored["draft"], draft)
        self.assertEqual(restored["result"], results)
        self.assertEqual(restored["revision"], 1)
        self.assertEqual(self.initial, await self.bootstrap())
        stale = await self.client.post("/api/reset", json={"revision": 0, "demo": True})
        self.assertEqual(stale.status_code, 409)

    async def test_demo_reset_preserves_personal_data_and_revision(self):
        personal = self.initial["draft"]
        personal.update(confirmed=True)
        personal["plan"]["history"] = [history(), history("AAS 099", grade=None, units=2.5)]
        saved = await self.save(personal, 0)
        self.assertEqual(saved["evaluation"]["units"]["completed"], 6.5)
        sample = await self.bootstrap("demo")
        edited = deepcopy(sample["draft"])
        edited["plan"]["history"].pop()
        await self.save(edited, 0, "demo")
        reset = await self.client.post("/api/reset", json={"revision": 1, "demo": True})
        self.assertEqual(reset.json()["draft"], sample["draft"])
        self.assertEqual(reset.json()["result"], sample["result"])
        self.assertEqual((await self.bootstrap())["draft"], saved["draft"])
        for target, wrong in (("personal", edited), ("demo", personal)):
            response = await self.client.put("/api/draft?workspace=" + target,
                                             json={"revision": 1, "draft": wrong})
            self.assertEqual(response.status_code, 422)
        reset_personal = await self.client.post("/api/reset", json={"revision": 1, "demo": False})
        self.assertFalse(reset_personal.json()["draft"]["confirmed"])
        self.assertEqual(reset_personal.json()["evaluation"]["units"]["completed"], 0)
        self.assertIsNone(reset_personal.json()["result"])
        self.assertEqual((await self.bootstrap("demo"))["revision"], 2)
        stale = await self.client.put("/api/draft", json={"revision": 1, "draft": personal})
        self.assertEqual(stale.status_code, 409)

    async def test_no_courses_confirmation_is_required_and_persistent(self):
        draft = self.initial["draft"]
        draft["settings"] = goals()
        response = await self.client.put("/api/draft", json={"revision": 0, "draft": draft})
        self.assertEqual(response.status_code, 422)
        request = {"plan": draft["plan"], "settings": draft["settings"], "confirmed": False}
        self.assertEqual((await self.client.post("/api/routes", json=request)).status_code, 422)
        draft["confirmed"] = True
        saved = await self.save(draft, 0)
        self.assertTrue(saved["recommendations"]["routes"])
        self.assertEqual(saved["evaluation"]["units"]["completed"], 0)
        self.assertFalse(any(saved["draft"]["plan"]["quarters"].values()))
        self.assertEqual((await self.bootstrap())["draft"], saved["draft"])

    async def test_save_history_compare_apply_edit_lock_regenerate_then_schedule(self):
        draft = self.initial["draft"]
        draft["confirmed"] = True
        draft["plan"]["history"] = [history()]
        first = await self.save(draft, 0)
        self.assertIsNone(first["recommendations"])
        draft.update(settings=goals(targets=[CSE, "individual-ls-bs"]), screen="degree")
        options = await self.save(draft, 1)
        result = options["recommendations"]
        direct = await self.client.post("/api/routes", json={k: draft[k] for k in ("settings", "plan", "confirmed")})
        self.assertEqual(direct.json(), result)
        current, target, other = result["comparisons"]
        self.assertEqual(current["petition"][0]["id"], "stay")
        self.assertEqual(target["carry"], ["MAT 021A"])
        self.assertEqual(target["petition"][0]["status"], "remaining")
        self.assertEqual({r["area"] for r in target["degree"]}, {"major", "ge", "college", "university"})
        self.assertFalse(other["supported"])
        self.assertFalse(any(r["major"] == other["id"] for r in result["routes"]))
        self.assertTrue(any("review" in s for s in other["messages"]))
        self.assertIsNone(options["draft"]["selected"])
        route = next(r for r in result["routes"] if r["major"] == CSE and "MAT 021B" in r["quarters"]["Winter 2027"])
        self.assertTrue(route["petitionTerm"] and route["finishTerm"])
        self.assertTrue(any("unverified" in s for s in route["messages"]))
        selected = {k: route[k] for k in ("id", "label", "major", "reasons", "swaps", "slots")}
        draft["selected"] = selected
        draft["plan"]["quarters"] = deepcopy(route["quarters"])
        applied = await self.save(draft, 2)
        comparison = applied["recommendations"]["comparisons"][1]
        self.assertEqual(comparison["carry"], ["MAT 021A"])
        self.assertEqual(comparison["petition"][0]["status"], "planned")
        self.assertEqual(comparison["petition"][0]["completed"], 1)
        self.assertGreater(comparison["petition"][0]["planned"], 0)
        self.assertEqual(applied["evaluation"]["units"]["completed"], 4)
        self.assertGreater(applied["evaluation"]["units"]["planned"], 0)
        draft["plan"]["quarters"]["Spring 2027"].append("PHI 012")
        draft["settings"].update(load=18, lockedCourses=["PHI 012"], lockedTerms=["Winter 2027"])
        revised = await self.save(draft, 3)
        self.assertTrue(revised["recommendations"]["routes"])
        for candidate in revised["recommendations"]["routes"]:
            self.assertIn("PHI 012", candidate["quarters"]["Spring 2027"])
            self.assertEqual(candidate["quarters"]["Winter 2027"], route["quarters"]["Winter 2027"])
        self.assertEqual(revised["draft"]["selected"], selected)
        self.assertEqual(revised["draft"]["plan"]["quarters"], draft["plan"]["quarters"])
        draft.update(screen="schedule", generated=True)
        draft["schedule"].update(courses=["MAT 021B"], preferGrading=True)
        scheduled = await self.save(draft, 4)
        self.assertEqual(scheduled["result"]["found"], 26)
        best = scheduled["result"]["schedules"][0]["bundles"][0]
        self.assertTrue(best["grading"])
        self.assertEqual(best["status"], "published")
        self.assertEqual({m["kind"] for m in best["meetings"]}, {"Lecture", "Discussion"})
        self.assertIn("ucdavis.edu", best["source"])
        restored = await self.bootstrap()
        self.assertEqual(restored["draft"], scheduled["draft"])
        self.assertEqual(restored["draft"]["selected"], selected)
        self.assertEqual(restored["result"], scheduled["result"])
        self.assertEqual(restored["recommendations"], scheduled["recommendations"])

    async def test_personal_prerequisites_and_instructor_filters_cannot_be_bypassed(self):
        draft = self.initial["draft"]
        draft.update(confirmed=True, generated=True)
        draft["schedule"].update(courses=["MAT 021B"], preferGrading=True)
        raw = await self.client.post("/api/schedules", json=draft["schedule"])
        self.assertEqual(raw.json()["status"], "prerequisites")
        for rev, record in enumerate(([history(grade=None)], [history(grade="D")],
                                      [history("MAT 021B")], [history(term="Spring 2027")])):
            draft["plan"]["history"] = record
            blocked = (await self.save(draft, rev))["result"]
            self.assertEqual(blocked["status"], "prerequisites")
            self.assertFalse(blocked["schedules"])
        draft["plan"]["history"] = [history(status="in_progress", grade=None)]
        conditional = await self.save(draft, 4)
        self.assertTrue(conditional["result"]["conditional"])
        self.assertIn("in progress", " ".join(conditional["result"]["messages"]))
        self.assertEqual(conditional["evaluation"]["units"]["completed"], 0)
        draft["plan"]["history"] = [history(grade="C-")]
        draft["schedule"].update(instructors={"MAT 021B": "Maria Trnkova"})
        passing = (await self.save(draft, 5))["result"]
        self.assertFalse(passing["conditional"])
        self.assertEqual(passing["found"], 6)
        self.assertTrue(all(s["bundles"][0]["instructor"] == "Maria Trnkova" for s in passing["schedules"]))
        draft["schedule"]["blocked"] = [dict(label="Work", days=[0], start=540, end=590)]
        self.assertEqual((await self.save(draft, 6))["result"]["status"], "infeasible")

    async def test_reject_invalid_settings_history_and_locks_without_mutating_draft(self):
        draft = {**self.initial["draft"], "confirmed": True, "settings": goals()}
        for update in (dict(year="2024–25"), dict(start="Fall 2029", graduation="Spring 2029"),
                       dict(current="unknown"), dict(targets=[CS]), dict(load=25), dict(lockedTerms=["Fall 2111"]),
                       dict(lockedCourses=["MAT 021B"])):
            invalid = {**draft, "settings": goals(**update)}
            response = await self.client.put("/api/draft", json={"revision": 0, "draft": invalid})
            self.assertEqual(response.status_code, 422, update)
        for entries in ([history(grade="Z")], [history(status="in_progress")], [history(units=-1)],
                        [history(term="Term 2026")], [history(), history()], [history("UNKNOWN")]):
            plan = {**draft["plan"], "history": entries}
            self.assertEqual((await self.client.post("/api/evaluate", json=plan)).status_code, 422, entries)
        self.assertEqual(self.initial, await self.bootstrap())

    async def test_validation_and_uncertainty(self):
        sample = await self.bootstrap("demo")
        schedule = sample["draft"]["schedule"]
        for delta in ({"courses": []}, {"courses": ["UNKNOWN"]}, {"courses": ["ECS 020"] * 2},
                      {"term": "Wrong"}, {"blocked": [dict(days=[6], start=20, end=30, label="X")]},
                      {"preferences": dict(later=6, days=1, gaps=0)}, {"limit": 99999},
                      {"instructors": {"FOO 999": "Unknown"}}, {"instructors": {"ECS 036C": "TBA"}}):
            response = await self.client.post("/api/schedules?demo=true", json={**schedule, **delta})
            self.assertEqual(response.status_code, 422)
        for only in ("ECS 120", "PHY 009B"):
            response = await self.client.post("/api/schedules?demo=true", json={**schedule, "courses": [only]})
            self.assertEqual(response.json()["status"], "missing_data")
        schedule["blocked"] = [dict(days=list(range(5)), start=0, end=1440, label="Away")]
        response = await self.client.post("/api/schedules?demo=true", json=schedule)
        self.assertEqual(response.json()["status"], "infeasible")
        plan = sample["draft"]["plan"]
        response = await self.client.post("/api/evaluate", json=plan)
        self.assertEqual(response.json(), sample["evaluation"])
        plan["quarters"]["Fall 2027"] = ["MAT 021A"]
        self.assertEqual((await self.client.post("/api/evaluate", json=plan)).status_code, 422)

    def test_fixture_integrity_and_handoff(self):
        self.assertEqual(CATALOG["year"], SECTIONS["year"])
        self.assertFalse([i for i in self.initial["evaluation"]["issues"] if i["term"] == "Catalog"])
        for row in [*CATALOG["courses"].values(), *CATALOG["rules"]]:
            self.assertTrue(row["source"].startswith("https://catalog.ucdavis.edu/"))
            self.assertEqual(row["year"], CATALOG["year"])
            self.assertTrue(row["status"])
        for term, offerings in OFFERINGS.items():
            self.assertIn(term, CATALOG["terms"])
            for course in offerings:
                self.assertIn(course, CATALOG["courses"])
                solve([course], offerings, [], {})
            demo = DEMO["draft"]
            courses = demo["plan"]["quarters"][term]
            self.assertGreater(solve(courses, offerings, demo["schedule"]["blocked"], {})["found"], 0)


class SnapshotCoverageTest(unittest.TestCase):
    def test_all_model_labels_and_timed_sections_have_explicit_evidence(self):
        import json
        catalog = json.loads(api.catalog_bytes(False))
        self.assertEqual(set(catalog["modelLabels"]), set(catalog["supported"]))
        self.assertIn("Foundations", catalog["modelLabels"]["data-science-bs"])
        self.assertIn("Applied Statistics", catalog["modelLabels"]["statistics-bs"])
        timed = {code for courses in catalog["published"].values() for code, rows in courses.items()
                 if any(row["status"] == "published" for row in rows)}
        self.assertEqual(len(timed), 73)
        review = {code for code in timed if "review" in (catalog["courses"][code]["prereq"] or {})}
        self.assertEqual(review, {"MAT 017A", "MAT 019A", "MAT 021A", "ECI 189C", "STA 013"})
        for code in timed:
            row = catalog["courses"][code]
            if row["prerequisiteText"]:
                self.assertIsNotNone(row["prereq"])

    def test_every_major_exposes_comparison_and_only_modeled_ones_offer_routes(self):
        plan = api.empty_draft()["plan"]
        # tests/test_all_majors.py plans the rest.
        for major in (*(m for m in CATALOG["majors"] if m not in api.routes.covered()), *majors.REVIEWED, "history-ab", "business-bs"):
            result = api.routes.generate(CATALOG, plan, goals(current=major, targets=[]))
            item = result["comparisons"][0]
            self.assertTrue(item["petition"], major)
            self.assertEqual({r["area"] for r in item["degree"]}, {"major", "ge", "college", "university"})
            self.assertEqual(bool(result["routes"]), major in api.routes.covered(), major)
