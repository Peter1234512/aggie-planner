import gzip
import json
import unittest
from copy import deepcopy

from backend.sections import DATA, PROFESSORS, REAL_OFFERINGS, SECTION_STATS
from backend.solver import solve
from scripts.import_sections import math_time, parse_math

WINTER = REAL_OFFERINGS["Winter 2027"]


class SectionImportTests(unittest.TestCase):
    def test_entire_snapshot_matches_catalog_and_solver(self):
        with gzip.open(DATA / "ucdavis.index.v2.json.gz", "rt") as source:
            courses = json.load(source)["courses"]
        count, usable = 0, 0
        for term, rows in REAL_OFFERINGS.items():
            self.assertFalse(set(rows) - set(courses))
            crns = [b["crn"] for bundles in rows.values() for b in bundles]
            self.assertEqual(len(crns), len(set(crns)))
            self.assertEqual(SECTION_STATS["terms"][term]["bundles"], len(crns))
            count += len(crns)
            for code, bundles in rows.items():
                with self.subTest(term=term, code=code):
                    result = solve([code], rows, [], {})
                    expected = sum(b["status"] == "published" for b in bundles)
                    self.assertEqual(result["found"], expected)
                    usable += expected
                    for row in bundles:
                        self.assertRegex(row["crn"], r"^\d{5}$")
                        self.assertRegex(row["source"], r"^https://[\w.-]+\.ucdavis\.edu/")
                        if row["instructor"] != "TBA":
                            self.assertIn(row["instructor"], PROFESSORS)
        self.assertEqual((count, usable), (494, 481))

    def test_noon_evening_and_spelling_variations(self):
        self.assertEqual(math_time("MWF 1210-0100 PM"), ("MWF", 730, 780))
        self.assertEqual(math_time("TR 1030-1150 AM"), ("TR", 630, 710))
        self.assertEqual(math_time("T 8:10-9:00PM"), ("T", 1210, 1260))
        self.assertEqual(math_time("W 1150-0100 PM"), ("W", 710, 780))
        with self.assertRaises(ValueError):
            math_time("S 9:15-10:30AM")

    def test_import_skips_cancellations_and_keeps_all_linked_rows(self):
        def row(*values):
            return "<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>"
        document = (
            "<h2>Undergraduate Courses, Winter 2027</h2><table>"
            + row("CANCELED", "MAT-021B - A01", "", "Smith, Jane", "", "", "Room 1", "MWF 0900-0950 AM")
            + row("", "", "", "Room 2", "R 0410-0500 PM")
            + row("12345", "MAT-019B - B01", "", "Smith, Jane", "", "", "Room 1", "MWF 0900-0950 AM")
            + row("", "", "", "Room 3", "T 0510-0700 PM") + "</table>"
        )
        raw = parse_math(document, "Winter 2027")
        self.assertEqual(list(raw), ["MAT 019B"])
        item = raw["MAT 019B"][0]
        self.assertEqual((item["instructor"], item["id"]), ("Jane Smith", "B01"))
        self.assertEqual([m["kind"] for m in item["meetings"]], ["Lecture", "Lab"])
        with self.assertRaises(ValueError):
            parse_math(document, "Fall 2026")

    def test_profiles_have_direct_links_only_for_confirmed_identity(self):
        for name, record in PROFESSORS.items():
            if record["match"] == "matched":
                self.assertRegex(record["rmp"], r"^https://www\.ratemyprofessors\.com/professor/\d+$")
            else:
                self.assertIsNone(record["rmp"])
            for document in record["evidence"]:
                self.assertGreater(document["sampleSize"], 0)
                self.assertIn("ucdavis.edu/", document["source"])
                self.assertTrue(document["term"])
        self.assertEqual(PROFESSORS["Mattingly"]["match"], "uncertain")
        self.assertEqual(PROFESSORS["Jialin Wang"]["match"], "uncertain")
        self.assertNotIn("TBA", PROFESSORS)

    def test_incomplete_components_are_visible_but_never_scheduled(self):
        for term, code in [("Winter 2027", "EDU 100"), ("Fall 2026", "EEC 189L"),
                           ("Winter 2027", "ECS 189G")]:
            rows = REAL_OFFERINGS[term]
            self.assertTrue(rows[code])
            result = solve([code], rows, [], {})
            self.assertEqual(result["status"], "missing_data")
            self.assertFalse(result["schedules"])
        rows = deepcopy(WINTER["MAT 021B"][:1])
        rows[0]["status"] = "incomplete"
        self.assertFalse(solve(["A"], {"A": rows}, [], {})["schedules"])


class InstructorSchedulingTests(unittest.TestCase):
    def test_policy_sort_does_not_change_feasibility(self):
        standard = solve(["MAT 021B"], WINTER, [], {}, limit=1)
        ranked = solve(["MAT 021B"], WINTER, [], {}, limit=1, prefer_grading=True)
        self.assertEqual((standard["found"], ranked["found"]), (26, 26))
        self.assertEqual(standard["schedules"][0]["gradingCount"], 0)
        self.assertEqual(ranked["schedules"][0]["gradingCount"], 1)
        first = ranked["schedules"][0]["bundles"][0]
        self.assertEqual(first["instructor"], "Benjamin Morris")
        self.assertEqual(first["status"], "published")
        self.assertEqual(len(first["meetings"]), 2)
        self.assertIn("202701", first["source"])
        self.assertTrue(first["crn"].isdigit())
        self.assertFalse(any(b["grading"] for b in WINTER["MAT 108"]))
        self.assertEqual(PROFESSORS["Benjamin Morris"]["evidence"][0]["term"], "Fall 2019")

    def test_pinned_instructor_and_block_remain_mandatory(self):
        pin = {"MAT 021B": "Maria Trnkova"}
        ranked = solve(["MAT 021B"], WINTER, [], {}, instructors=pin, prefer_grading=True)
        self.assertEqual(ranked["found"], 6)
        self.assertTrue(all(s["bundles"][0]["instructor"] == pin["MAT 021B"]
                            for s in ranked["schedules"]))
        blocked = [{"label": "Work", "days": [0], "start": 540, "end": 590}]
        result = solve(["MAT 021B"], WINTER, blocked, {}, instructors=pin, prefer_grading=True)
        self.assertEqual(result["status"], "infeasible")
        self.assertFalse(result["schedules"])

    def test_missing_instructor_is_not_falsely_infeasible(self):
        result = solve(["MAT 021B"], WINTER, [], {}, instructors={"MAT 021B": "Unknown"})
        self.assertEqual(result["status"], "missing_data")
        self.assertIn("filter", result["messages"][0])
        for invalid in [{"MAT 021A": "Jane"}, {"MAT 021B": "TBA"}, {"MAT 021B": ""}]:
            with self.assertRaises(ValueError):
                solve(["MAT 021B"], WINTER, [], {}, instructors=invalid)
        with self.assertRaises(ValueError):
            solve(["MAT 021B"], WINTER, [], {}, prefer_grading="yes")

    def test_discussions_stay_with_their_own_lecture(self):
        course = "EDU 119"
        blocked = [{"label": "Tutoring", "days": [1], "start": 910, "end": 960}]
        result = solve([course], WINTER, blocked, {})
        self.assertEqual(result["found"], 1)
        bundle = result["schedules"][0]["bundles"][0]
        self.assertEqual(bundle["crn"], "39971")
        self.assertEqual([m["days"] for m in bundle["meetings"]], [[1, 3], [3]])
