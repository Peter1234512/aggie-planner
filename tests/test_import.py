"""Snapshot invariants run offline. Import-parser checks use the optional lxml wheel."""

import gzip
import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.export_catalog_index import FULL, INDEX, export_index, facts, group_name, summary


class SnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(INDEX, "rt", encoding="utf-8") as source:
            cls.data = json.load(source)
        cls.courses = cls.data["courses"]
        cls.majors = cls.data["majors"]

    def test_indices_and_scope(self):
        cover, audit = self.data["coverage"], self.data["audit"]
        self.assertEqual(len(self.courses), 10372)
        self.assertEqual(len(self.majors), 125)
        self.assertEqual(cover["undergraduateCourses"], sum(c["undergraduate"] for c in self.courses.values()))
        self.assertEqual(cover["undergraduateCourses"], 5602)
        self.assertEqual(cover["degrees"], {"B.S.": 72, "A.B.": 51, "B.S./M.S.": 2})
        self.assertEqual(cover["subjects"], 230)
        self.assertEqual(audit["subjectDifference"], [])
        self.assertEqual(audit["degreeExplorer"] + len(audit["sitemapOnly"]), len(self.majors))
        self.assertEqual(audit["degreeSitemap"] + len(audit["explorerOnly"]), len(self.majors))
        self.assertEqual(len(audit["duplicateCodes"]), 14)
        self.assertEqual(audit["unresolvedCodes"], [])
        self.assertEqual(audit["courseLinks"], 14042)

    def test_distinct_variants_and_admission_warnings(self):
        self.assertEqual(self.majors["psychology-ab"]["degree"], "A.B.")
        self.assertEqual(self.majors["psychology-bs"]["degree"], "B.S.")
        for major in self.majors.values():
            self.assertTrue(major["title"] and major["college"])
            self.assertTrue(major["source"].startswith("https://catalog.ucdavis.edu/"))
            self.assertEqual(major["status"], "review")
        self.assertEqual(self.majors["individual-aes-bs"]["admissionStatus"], "closed")
        self.assertEqual(self.majors["ecological-management-restoration-bs"]["admissionStatus"], "closed")
        self.assertNotEqual(self.majors["individual-biological-sciences-bs"]["source"],
                            self.majors["biological-sciences-bs"]["source"])

    def test_references_are_traceable_and_do_not_certify_credit(self):
        self.assertTrue(any(g["major"] == "computer-science-bs" for g in self.courses["ECS 036C"]["groups"]))
        for key, major in self.majors.items():
            for group in major["groups"]:
                self.assertEqual(group["status"], "review")
                self.assertEqual(len(set(group["courses"])), len(group["courses"]))
                for course in group["courses"]:
                    self.assertIn({"major": key, "label": group["label"]}, self.courses[course]["groups"])
        for code, course in self.courses.items():
            self.assertEqual(course["year"], "2026–27")
            self.assertEqual(course["status"], "imported")
            self.assertTrue(course["source"].startswith("https://catalog.ucdavis.edu/courses-subject-code/"))
            self.assertGreaterEqual(course["units"], 0)
            self.assertGreaterEqual(course["maxUnits"], course["units"])
            self.assertEqual(course["variableUnits"], course["maxUnits"] != course["units"])
            for alias in course["aliases"]:
                self.assertIn(code, self.courses[alias]["aliases"])
            self.assertFalse(set(course.get("aliasReview", [])) & set(course["aliases"]))
        self.assertIn("BIS 027A", self.courses["MAT 027A"]["aliases"])
        self.assertIn("LDA 150", self.courses["ABT 150"]["aliasReview"])

    def test_course_versions_and_unavailable_data(self):
        ecs = self.courses["ECS 036C"]
        self.assertEqual(ecs["effectiveFrom"], "Winter 2027")
        self.assertIn("ECS 040", ecs["versions"][0]["prerequisiteText"])
        self.assertNotIn("ECS 040", ecs["prerequisiteText"])
        self.assertIn("ECS 036B", ecs["prerequisiteText"])
        self.assertEqual(self.courses["STA 012"]["unavailableFrom"], "Spring 2027")
        self.assertTrue(self.courses["AAS 199"]["variableUnits"])
        self.assertEqual(self.courses["WLD 041C"]["units"], 0)
        self.assertNotIn("offered", ecs)
        self.assertNotIn("prereq", ecs)


class PublicIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads(gzip.decompress(INDEX.read_bytes()))

    def test_public_summaries_are_references_only_even_for_nested_versions(self):
        self.assertEqual(self.index["format"], "facts-index")
        prereqs = credits = revisions = 0
        for course in self.index["courses"].values():
            prereqs += bool(course["prerequisiteText"])
            credits += bool(course.get("creditLimit"))
            revisions += len(course.get("versions", []))
            for v in (course, *course.get("versions", [])):
                if v["prerequisiteText"]:
                    self.assertTrue(v["prerequisiteText"].endswith("full prerequisite rule and alternatives in the catalog."))
                if v.get("creditLimit"):
                    self.assertTrue(v["creditLimit"].endswith("full credit restriction in the catalog before counting units."))
        self.assertEqual((prereqs, credits, revisions), (7374, 965, 1932))
        for major in self.index["majors"].values():
            labels = [group["label"] for group in major["groups"]]
            self.assertEqual(len(labels), len(set(labels)))
            self.assertTrue(all(label and ";" not in label and "…" not in label for label in labels))

    def test_summary_never_promotes_general_grades_or_omits_manual_review(self):
        self.assertEqual(summary(""), "")
        self.assertIn("placement", summary("Subject to placement."))
        self.assertTrue(summary("Special department condition."))
        conditions = summary("ABC 002, or XYZ 100B C- or better, with overall GPA of B or better.")
        self.assertIn("ABC 002", conditions)
        self.assertIn("XYZ 100B (≥ C-)", conditions)
        self.assertNotIn("≥ B", conditions)
        self.assertNotIn("≥", summary("XYZ 100B C- or better", credit=True))
        self.assertEqual(group_name("Statistics · Mathematics; choose this privately worded condition"),
                         "Statistics · Mathematics")
        private = "Do not forward this private source sentence."
        current = {"title": "Name", "prerequisiteText": private, "creditLimit": private, "description": private}
        public = facts({**current, "versions": [current]})
        self.assertNotIn(private, json.dumps(public))
        self.assertTrue(public["versions"][0]["prerequisiteText"])
        self.assertTrue(public["versions"][0]["creditLimit"])

    def test_public_bundle_loads_without_optional_import(self):
        from backend import seed
        with TemporaryDirectory() as tmp, patch.object(seed, "DATA", Path(tmp)):
            (Path(tmp) / INDEX.name).write_bytes(INDEX.read_bytes())
            base = INDEX.parent / "catalog.v1.json"
            (Path(tmp) / base.name).write_bytes(base.read_bytes())
            catalog = seed.load_catalog()
        self.assertEqual(catalog["coverage"], self.index["coverage"])
        self.assertEqual(catalog["courses"]["ECS 036C"]["prereq"]["all"][0]["course"], "ECS 036B")
        self.assertIn("review", catalog["courses"]["AAS 199"]["prereq"])

    def test_export_is_reproducible_and_preserves_review_flags(self):
        with self.assertRaises(ValueError):
            export_index(self.index)
        # Full catalog prose is optional. A release clone still exercises the
        # exporter on constructed data, the shipped schema and fallback loading.
        if FULL.is_file():
            source = json.loads(gzip.decompress(FULL.read_bytes()))
        else:
            key = "computer-science-bs"
            label = "Core; select the required number of courses"
            group = {"label": label, "courses": ["ABC 002"], "status": "review"}
            program = {**self.index["majors"][key], "groups": [group]}
            course = {
                "prerequisiteText": "ABC 001 C- or better.",
                "creditLimit": "Consult faculty before counting credit.",
                "versions": [{"prerequisiteText": ""}, {"prerequisiteText": "Permission."}],
                "groups": [{"major": key, "label": label}],
            }
            source = dict(version="test", year="2026–27", coverage={"courses": 1}, audit={}, sources={},
                          majors={key: program}, courses={"ABC 002": course})
        derived = export_index(source)
        for k in ("coverage", "audit", "sources"):
            self.assertEqual(source[k], derived[k])
        for code, original in source["courses"].items():
            record = derived["courses"][code]
            for i, j in zip([original, *original.get("versions", [])], [record, *record.get("versions", [])], strict=True):
                for field in ("creditLimit", "prerequisiteText"):
                    self.assertEqual(bool(i.get(field)), bool(j.get(field)), (code, field))
        if FULL.is_file():
            self.assertTrue(derived == self.index, "Regenerate the public index from the matching full import.")
        else:
            self.assertEqual(derived["majors"][key]["groups"][0]["label"], "Core")
            self.assertEqual(derived["courses"]["ABC 002"]["groups"][0]["label"], "Core")


@unittest.skipUnless(find_spec("lxml"), "Install the optional import dependency to exercise HTML parsing")
class ParserTest(unittest.TestCase):
    def test_term_boundary_and_variable_credits(self):
        from scripts.import_catalog import parse_subject
        page = """
        <div class="courseblock"><h3><span>ABC 003</span><span>— Test</span><span>(1-4 units)</span></h3>
        <div><p class="detail-prerequisite">Prerequisite(s): ABC&nbsp;001.</p></div>
        <ul><li>Cross Listing: DEF 004.</li></ul>
        <ul><li><h5>ABC 003 — Next year (4 units)</h5></li>
        <li>This course version is effective from, and including: Fall Quarter 2027.</li></ul></div>"""
        course = dict(parse_subject(page, "/courses-subject-code/abc/"))["ABC 003"]
        self.assertEqual(course["title"], "Test")
        self.assertEqual(course["prerequisiteText"], "ABC 001.")
        self.assertEqual(course["aliases"], ["DEF 004"])
        self.assertEqual((course["units"], course["maxUnits"], course["unitsText"]), (1, 4, "1–4"))
        self.assertEqual(len(course["versions"]), 2)

    def test_grade_criteria_are_not_inferred_from_course_mentions(self):
        from scripts.import_catalog import parse_major
        page = """
        <title>General Catalog - Example, Bachelor of Arts</title><span class="title-college">Example</span>
        <div id="requirementstextcontainer"><table class="sc_courselist"><tbody>
        <tr class="areaheader"><td>Core</td></tr>
        <tr><td class="codecol"><a href="/search/?P=ABC%20001">ABC 001</a> &amp;
        <a href="/search/?P=ABC%20001L">001L</a></td></tr>
        <tr><td>Excludes <a href="/search/?P=ABC%20002">ABC 002</a>.</td></tr>
        </tbody></table></div>"""
        audit = {"tables": 0, "courseLinks": 0, "contextLinks": 0, "unresolvedCodes": []}
        m = parse_major(page, "/departments-programs-degrees/school/example-ab/", {"ABC 001", "ABC 001L"}, audit)
        self.assertEqual(m["groups"], [{"label": "Core", "courses": ["ABC 001", "ABC 001L"], "status": "review"}])
        self.assertEqual(audit["contextLinks"], 1)

    def test_fetch_path_is_constrained_to_expected_public_pages(self):
        from scripts.import_catalog import cache_file
        for invalid in ("/search/?P=ABC", "/archive/", "//example.org/", "/courses-subject-code/../../x/"):
            with self.subTest(path=invalid), self.assertRaises(ValueError):
                cache_file(Path("."), invalid)
