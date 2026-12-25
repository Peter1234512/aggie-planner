"""Major-switch checklists and full-year schedules, including typed-in sections."""
import unittest

from httpx import ASGITransport, AsyncClient

from backend import api, switch, year
from backend.seed import CATALOG
from tests import department_times

DS, STA, CS, PSY = "data-science-bs", "statistics-bs", "computer-science-bs", "ecological-management-restoration-bs"


def attempt(course, grade, term="Fall 2026", status="completed"):
    return dict(course=course, grade=grade, term=term, status=status, units=4)


def plan(history=(), quarters=None):
    return dict(history=list(history), quarters=quarters or {}, exams=[], external=[], approvals=[])


SETTINGS = dict(summers=False, breaks=[], searchLimit=2000, tracks={}, current=DS, targets=[],
                year=CATALOG["year"], start="Winter 2027", graduation="Spring 2030", load=16,
                lockedCourses=[], lockedTerms=[])


def summary(p, target, current=DS):
    return switch.summary(CATALOG, p, current, target, SETTINGS)


class CourseState(unittest.TestCase):
    def test_states(self):
        p = plan([attempt("MAT 021A", "B"), attempt("STA 035A", "F"), attempt("ECS 032A", None, status="in_progress")],
                 {"Winter 2027": ["MAT 021B"]})
        self.assertEqual(switch.course_state("MAT 021A", p)["state"], "done")
        self.assertEqual(switch.course_state("STA 035A", p)["state"], "low")
        self.assertEqual(switch.course_state("ECS 032A", p)["state"], "in_progress")
        self.assertEqual(switch.course_state("MAT 021B", p), dict(state="planned", term="Winter 2027", grade=None))
        self.assertEqual(switch.course_state("MAT 021C", p)["state"], "needed")

    def test_planned_retake_after_low_grade(self):
        p = plan([attempt("STA 035A", "D")], {"Spring 2027": ["STA 035A"]})
        state = switch.course_state("STA 035A", p)
        self.assertEqual((state["state"], state["term"], state["retake"]), ("planned", "Spring 2027", True))

    def test_c_minus_passes_d_plus_does_not(self):
        self.assertEqual(switch.course_state("MAT 021A", plan([attempt("MAT 021A", "C-")]))["state"], "done")
        self.assertEqual(switch.course_state("MAT 021A", plan([attempt("MAT 021A", "D+")]))["state"], "low")


class Summary(unittest.TestCase):
    def test_modeled_major_lists_prep_gpa_and_dates(self):
        result = summary(plan([attempt("MAT 021A", "A")]), CS)
        self.assertTrue(result["modeled"])
        codes = [c["code"] for c in result["groups"][0]["courses"]]
        self.assertIn("MAT 021B", codes)
        self.assertIn("ECS 020", codes)
        self.assertEqual(result["groups"][0]["courses"][0]["state"], "done")
        minimums = {g["label"]: g["minimum"] for g in result["gpa"]}
        self.assertEqual(minimums["GPA in the prep classes"], 3)
        self.assertEqual(minimums["Overall UC Davis GPA"], 3)
        self.assertTrue(result["finish"])
        self.assertIn("apply", result["milestones"])

    def test_failed_prep_class_fails_the_gpa_check(self):
        result = summary(plan([attempt("MAT 021A", "A"), attempt("MAT 021B", "F")]), STA)
        prep = next(g for g in result["gpa"] if g["label"] == "GPA in the prep classes")
        self.assertFalse(prep["met"])
        self.assertIn("MAT 021B", prep["low"])

    def test_data_science_has_lottery_and_higher_gpa(self):
        result = summary(plan([attempt("MAT 021A", "A")]), DS, current=STA)
        self.assertTrue(result["lottery"])
        prep = next(g for g in result["gpa"] if g["label"] == "GPA in the prep classes")
        self.assertEqual(prep["minimum"], 3.2)

    def test_needed_classes_get_a_suggested_quarter(self):
        result = summary(plan(), STA)
        needed = [c for c in result["groups"][0]["courses"] if c["state"] == "needed"]
        self.assertTrue(needed)
        self.assertTrue(all(c.get("suggested") for c in needed))

    def test_other_majors_use_catalog_prep_lists(self):
        result = summary(plan([attempt("MAT 021A", "A")]), PSY)
        self.assertFalse(result["modeled"])
        self.assertTrue(result["groups"])
        self.assertTrue(all(g["pick"] == "ask" for g in result["groups"]))
        states = {c["code"]: c["state"] for g in result["groups"] for c in g["courses"]}
        self.assertEqual(states.get("MAT 021A"), "done")
        # Online variants hide behind their base course.
        self.assertNotIn("PSC 001V", states)
        self.assertEqual(result["gpa"], [])

    def test_staying_in_the_current_major(self):
        result = summary(plan(), DS)
        self.assertTrue(result["current"])
        self.assertEqual(result["groups"], [])


class Year(unittest.TestCase):
    def setUp(self):
        self.offerings = department_times.only()

    def test_academic_year(self):
        self.assertEqual(year.academic_year("Fall 2026"), ["Fall 2026", "Winter 2027", "Spring 2027"])
        self.assertEqual(year.academic_year("Fall 2026", True)[-1], "Summer 2027")
        self.assertEqual(year.year_of("Spring 2028"), "Fall 2027")
        self.assertEqual(year.year_of("Fall 2028"), "Fall 2028")
        with self.assertRaises(ValueError):
            year.academic_year("Winter 2027")

    def test_untimed_courses_do_not_block_the_quarter(self):
        result = year.build({"Winter 2027": ["MAT 021B", "STA 035A"]}, self.offerings, {}, [],
                            dict(later=3, gaps=3, days=3), {}, "Fall 2026")
        winter = result["terms"][1]
        self.assertEqual(winter["timed"], ["MAT 021B"])
        self.assertEqual(winter["untimed"], ["STA 035A"])
        self.assertEqual(winter["status"], "complete")
        self.assertTrue(winter["options"])
        self.assertEqual(result["terms"][0]["status"], "empty")

    def test_typed_in_sections_are_scheduled(self):
        custom = {"Winter 2027": {"STA 035A": [dict(id="A01", instructor="Pat Lee", meetings=[
            dict(kind="Lecture", days=[0, 2, 4], start=600, end=650, location="")])]}}
        result = year.build({"Winter 2027": ["MAT 021B", "STA 035A"]}, self.offerings, custom, [],
                            dict(later=3, gaps=3, days=3), {}, "Fall 2026")
        winter = result["terms"][1]
        self.assertEqual(winter["custom"], ["STA 035A"])
        self.assertEqual(winter["untimed"], [])
        bundle = next(b for b in winter["options"][0]["bundles"] if b["course"] == "STA 035A")
        self.assertEqual(bundle["instructor"], "Pat Lee")
        self.assertIn("Pat Lee", result["professors"])

    def test_conflicting_typed_in_section_is_infeasible(self):
        custom = {"Winter 2027": {"STA 035A": [dict(id="A01", meetings=[
            dict(kind="Lecture", days=[0], start=600, end=650)])]}}
        block = [dict(days=[0], start=540, end=720, label="Work")]
        result = year.build({"Winter 2027": ["STA 035A"]}, self.offerings, custom, block,
                            dict(later=3, gaps=3, days=3), {}, "Fall 2026")
        self.assertEqual(result["terms"][1]["status"], "infeasible")


class Endpoints(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.http = AsyncClient(transport=ASGITransport(app=api.app), base_url="http://test")

    async def asyncTearDown(self):
        await self.http.aclose()

    async def test_switch_endpoint(self):
        body = dict(plan=dict(history=[attempt("MAT 021A", "A")], quarters={}), current=DS, target=STA)
        response = await self.http.post("/api/switch", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["modeled"])
        bad = await self.http.post("/api/switch", json={**body, "target": "basket-weaving-bs"})
        self.assertEqual(bad.status_code, 422)

    async def test_year_endpoint_validates_sections(self):
        body = dict(quarters={"Winter 2027": ["STA 035A"]}, year="Fall 2026", custom={"Winter 2027": {
            "STA 035A": [dict(id="A01", meetings=[dict(days=[0, 2], start=600, end=650)])]}})
        response = await self.http.post("/api/year", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["terms"][1]["status"], "complete")
        backwards = {**body, "custom": {"Winter 2027": {"STA 035A": [dict(id="A01", meetings=[
            dict(days=[0], start=650, end=600)])]}}}
        self.assertEqual((await self.http.post("/api/year", json=backwards)).status_code, 422)
        weekend = {**body, "custom": {"Winter 2027": {"STA 035A": [dict(id="A01", meetings=[
            dict(days=[6], start=600, end=650)])]}}}
        self.assertEqual((await self.http.post("/api/year", json=weekend)).status_code, 422)
        winter = await self.http.post("/api/year", json={**body, "year": "Winter 2027"})
        self.assertEqual(winter.status_code, 422)
