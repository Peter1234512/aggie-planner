"""The counters on Pick GEs: all 12 types, checked against breadth.evaluate, and about how many classes are left."""
import copy
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import breadth, ge_picker, majors, routes
from backend.seed import CATALOG
from planner_app import engine, state

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
DS = "data-science-bs"
PROFILE = {**state.DEFAULT_PROFILE, "ready": True, "minor": "mathematics"}
TYPES = ["Arts & Humanities", "Science & Engineering", "Social Sciences", "English Composition", "Writing Experience",
         "Oral Skills", "Visual Literacy", "American Cultures & History", "Domestic Diversity", "World Cultures",
         "Quantitative Literacy", "Scientific Literacy"]
TARGETS = [12, 12, 12, 8, 6, 3, 3, 3, 3, 3, 3, 3]


def sample():
    """(the sample student before a plan, the same student with the recommended plan, the plan's GE spots)"""
    before = {**state.empty_plan(), "history": copy.deepcopy(state.SAMPLE_HISTORY)}
    found = engine.make_routes(before, PROFILE)
    best = next(r for r in found["routes"] if r["id"] == found["comparison"]["recommended"])
    after = copy.deepcopy(before)
    after["quarters"].update({t: list(q) for t, q in best["quarters"].items()})
    return before, after, best["slots"]


class CountersTest(unittest.TestCase):
    def rows(self, plan):
        """The same plan checked by breadth.evaluate itself, not by the counters."""
        normalized, _ = routes._normalized(CATALOG, {**plan, "currentMajor": DS, "minor": "mathematics"}, DS)
        return {r["id"]: r for r in breadth.evaluate(CATALOG, normalized, DS)["rows"]}

    def test_all_twelve_types_match_breadth_before_and_after_a_plan(self):
        for plan in sample()[:2]:
            counts = ge_picker.counters(engine.evaluate(plan, PROFILE))
            kinds, rows = counts["areas"] + counts["skills"], self.rows(plan)
            self.assertEqual([k["name"] for k in kinds], TYPES)
            self.assertEqual([k["target"] for k in kinds], TARGETS)
            for kind in [counts["total"], *kinds]:
                english = kind["code"] == "ENGLISH"
                parts = [rows[i] for i in (("writing-lower", "writing-upper") if english else ("ge-" + kind["code"].lower(),))]
                with self.subTest(kind=kind["name"]):
                    self.assertEqual(kind["target"], sum(r["target"] for r in parts))
                    self.assertEqual(kind["done"], sum(r["completed"] for r in parts))
                    self.assertEqual(kind["planned"], sum(r["planned"] for r in parts))
                    self.assertEqual(kind["need"], max(0, kind["target"] - kind["done"] - kind["planned"]))
                    self.assertEqual(sorted(kind["counted"]), sorted(c for r in parts for c in r["counted"]))

    def test_the_number_of_classes_comes_from_the_planner_not_the_counters(self):
        before, after, slots = sample()
        counts = ge_picker.counters(engine.evaluate(before, PROFILE))
        self.assertEqual(sum(k["classes"] for k in counts["areas"] + counts["skills"]), 15)
        self.assertEqual(engine.ge_left(before, PROFILE), len(slots) + 2)  # The GE spots and two writing classes.
        self.assertEqual(engine.ge_left(before, PROFILE), 8)
        self.assertEqual(engine.ge_left(after, PROFILE), 0)
        without = copy.deepcopy(after)
        without["quarters"] = {t: [c for c in q if c not in slots] for t, q in after["quarters"].items()}
        self.assertEqual(engine.ge_left(without, PROFILE), 4)

    def test_every_major_gets_a_number(self):
        for major in (*majors.REVIEWED, "history-ab", "business-bs", "neurobiology-bs"):
            left = engine.ge_left(state.empty_plan(), {**state.DEFAULT_PROFILE, "major": major, "tracks": {}})
            self.assertTrue(5 <= left <= 12, (major, left))
        # History, politics and economics classes for this major already cover most of GE.
        self.assertEqual(engine.ge_left(state.empty_plan(), {**state.DEFAULT_PROFILE, "major": "international-relations-ab", "tracks": {}}), 2)

    def test_a_class_fills_only_what_it_was_counted_for(self):
        counts = ge_picker.counters(engine.evaluate(sample()[1], PROFILE))
        self.assertGreater(len(breadth.designations("ASA 001", "Fall 2027")), 5)
        used = [k["name"] for k in counts["areas"] + counts["skills"] if "ASA 001" in k["counted"]]
        self.assertLessEqual(len(used), 2)

    def test_a_posted_transfer_certificate_leaves_nothing_to_count(self):
        plan = {**state.empty_plan(), "certification": "igetc", "certificationPosted": True, "pathway": "transfer",
                "currentMajor": DS}
        counts = ge_picker.counters(routes.evaluate_selected(CATALOG, plan, DS))
        self.assertEqual((counts["cert"], counts["total"], counts["areas"], counts["skills"]), ("Posted IGETC", None, [], []))

    def test_enough_units_can_still_need_an_advisor(self):
        row = dict(target=3, completed=0, planned=3, status="review", counted=["ASA 001"], source="s")
        found = ge_picker._count("OL", "Oral Skills", "", [row])
        self.assertEqual((found["need"], found["classes"], found["confirm"]), (0, 0, True))


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in self.at.button if b.label == "Try a sample student").click().run()
        self.at.session_state["w_ge_counts_open"] = True
        self.at.switch_page("app_pages/ge.py").run()

    def meters(self):
        return [h.proto.body for h in self.at.get("html") if 'class="unit unit-ge"' in h.proto.body]

    def names(self):
        return [b.label for b in self.at.button if (b.key or "").startswith("ge_type_")]

    def test_every_type_stays_visible_when_covered(self):
        self.assertFalse(self.at.exception)
        self.assertEqual(self.names(), [t for t in TYPES if t != "English Composition"])
        self.assertEqual([(b.proto.label, "catalog.ucdavis.edu" in b.proto.url) for b in self.at.get("link_button")],
                         [("English Composition", True)])
        self.assertEqual(len(self.meters()), 13)
        self.assertTrue(all("<b>0</b> still needed" in m for m in self.meters()))
        self.assertTrue(any("Every GE is covered." in m.value for m in self.at.markdown))
        self.assertTrue(any("guess from this year's catalog" in m.value for m in self.at.markdown))

    def test_before_a_plan_it_says_about_how_many(self):
        plan = dict(self.at.session_state["plan"])
        self.at.session_state["plan"] = {**state.empty_plan(), "history": plan["history"]}
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertTrue(any("You still need about **8 GE classes**" in m.value for m in self.at.markdown))
        self.assertEqual(len(self.meters()), 13)
        said = "".join(self.meters())
        for words in ("<b>13</b> of 52 units done", "<b>12</b> still needed", "About 3 more classes", "<b>8</b> still needed",
                      "So far: ECS\u00a0032A, MAT\u00a0021A", "No classes yet", "Filled by SOC\u00a0001"):
            self.assertIn(words, said)

    def test_pressing_a_counter_shows_its_classes(self):
        self.at.text_input(key="w_ge_query").set_value("wine").run()
        self.at.button(key="ge_type_WC").click().run()
        self.assertFalse(self.at.exception)
        self.assertEqual(self.at.session_state["w_ge_area"], "WC")
        self.assertEqual(self.at.text_input(key="w_ge_query").value, "")
        found = [h.proto.body for h in self.at.get("html") if "Can replace" in h.proto.body]
        self.assertTrue(found and all("World Cultures" in row for row in found))

    def test_the_counters_open_on_a_press(self):
        self.at.session_state["w_ge_counts_open"] = False
        self.at.run()
        self.assertEqual((self.meters(), self.names()), ([], []))

    def test_your_units_links_here(self):
        self.at.switch_page("app_pages/plan.py").run()
        self.assertIn("See every type of GE", [p.proto.label for p in self.at.get("page_link")])


if __name__ == "__main__":
    unittest.main()
