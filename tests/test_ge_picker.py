"""GE picker: ranked choices per area and what is still needed."""
import unittest

from httpx import ASGITransport, AsyncClient

from backend import api, ge_picker, routes
from backend.seed import CATALOG

DS = "data-science-bs"


def record(history=(), quarters=None):
    return dict(history=list(history), quarters=quarters or {}, exams=[], external=[], approvals=[],
                currentMajor=DS)


def picks(plan, area, term="Winter 2027", **kwargs):
    evaluation = routes.evaluate_selected(CATALOG, plan, DS)
    return ge_picker.options(CATALOG, plan, evaluation, area, term, **kwargs)


class Options(unittest.TestCase):
    def test_every_option_carries_the_area(self):
        for area in ge_picker.AREAS:
            with self.subTest(area=area):
                result = picks(record(), area)
                self.assertGreater(result["total"], 0)
                for row in result["options"]:
                    self.assertIn(area, [g["code"] for g in row["ge"]])

    def test_two_for_one_classes_come_first(self):
        rows = picks(record(), "AH")["options"]
        self.assertTrue(rows[0]["helps"])
        # Only core literacies can share units with a topical area.
        for row in rows:
            self.assertFalse({"SE", "SS"} & {h["code"] for h in row["helps"]})
        first_without = next((i for i, r in enumerate(rows) if not r["helps"]), len(rows))
        self.assertTrue(all(not r["helps"] for r in rows[first_without:]))

    def test_taken_and_planned_courses_are_hidden(self):
        plan = record([dict(course="ASA 001", status="completed", grade="A", term="Fall 2026")],
                      {"Spring 2027": ["CHI 010"]})
        codes = {r["course"] for r in picks(plan, "AH", limit=200)["options"]}
        self.assertNotIn("ASA 001", codes)
        self.assertNotIn("CHI 010", codes)

    def test_failed_course_can_be_picked_again(self):
        plan = record([dict(course="ASA 001", status="completed", grade="F", term="Fall 2026")])
        codes = {r["course"] for r in picks(plan, "AH", query="asa 001")["options"]}
        self.assertIn("ASA 001", codes)

    def test_search_matches_title_words(self):
        rows = picks(record(), "AH", query="music")["options"]
        self.assertTrue(rows)
        self.assertTrue(all("music" in (r["title"] + r["course"]).lower() for r in rows))

    def test_independent_study_numbers_come_last(self):
        # They still carry GE credit, so they stay pickable, after every regular class.
        rows = picks(record(), "SS", limit=None)["options"]
        regular = [r for r in rows if not r["special"]]
        self.assertTrue(all(ge_picker.SPECIAL.search(r["course"]) is None for r in regular))
        self.assertEqual(rows[:len(regular)], regular)
        self.assertTrue(any(ge_picker.SPECIAL.search(r["course"]) for r in rows[len(regular):]))

    def test_unknown_area(self):
        with self.assertRaises(ValueError):
            picks(record(), "XX")

    def test_needs_subtract_completed_and_planned(self):
        plan = record([dict(course="ASA 001", status="completed", grade="A", term="Fall 2026")],
                      {"Winter 2027": ["CHI 010"]})
        needs = ge_picker.needs(routes.evaluate_selected(CATALOG, plan, DS))
        self.assertEqual(needs["AH"]["target"], 12)
        self.assertEqual(needs["AH"]["done"] + needs["AH"]["planned"], 8)
        self.assertEqual(needs["AH"]["need"], 4)


class Endpoint(unittest.IsolatedAsyncioTestCase):
    async def test_ge_endpoint(self):
        body = dict(plan=dict(history=[], quarters={}), major=DS, area="SS", term="Winter 2027", limit=5)
        async with AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test") as http:
            response = await http.post("/api/ge", json=body)
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            self.assertEqual(len(data["options"]), 5)
            self.assertEqual(data["area"]["name"], "Social Sciences")
            self.assertTrue(any(a["code"] == "SS" for a in data["areas"]))
            bad = await http.post("/api/ge", json={**body, "term": "Fall 1999"})
            self.assertEqual(bad.status_code, 422)
