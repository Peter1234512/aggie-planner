"""Minors: the data, which classes count, the sharing limit, adding one to a plan, saving and the pages."""
import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import minors, units
from planner_app import engine
from scripts import check_minors

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
CATALOG = engine.CATALOG
DS, STATS, CS = "data-science-bs", "statistics-ab", "computer-science-bs"
SAMPLE = [(DS, "managerial-economics"), (CS, "chemistry"), (DS, "materials-science"), (CS, "energy-efficiency"),
          (DS, "electrical-engineering"), (CS, "nematology"), (DS, "viticulture-enology"), (CS, "oceanography"),
          (DS, "geology--paleobiology"), (CS, "animal-science--equine"), (DS, "biological-sciences"), (CS, "psychology"),
          (DS, "war-peace-studies"), (CS, "sexuality-studies"), (DS, "chinese"), (CS, "italian"), (DS, "art-studio"),
          (CS, "film-studies"), (DS, "medieval-early-modern-studies"), (CS, "physics")]
HISTORY = [dict(course=c, grade="B", term="Fall 2026", status="completed")
           for c in ("MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "ECS 032A", "ECS 032B", "ECS 017", "STA 035A", "STA 035B",
                     "STA 035C")]


def profile(major=DS, minor="mathematics", **more):
    return {**dict(major=major, minor=minor, tracks={}, graduation="Spring 2030", load=16, summers=False, ready=True), **more}


def plan(*planned, history=HISTORY):
    """One class a quarter from Fall 2027, so each can need the one before."""
    quarters = {t: [] for t in engine.TERMS}
    later = [t for t in engine.TERMS[engine.TERMS.index("Fall 2027"):] if not t.startswith("Summer")]
    for n, code in enumerate(planned):
        quarters[later[n]].append(code)
    return dict(history=[dict(h) for h in history], quarters=quarters)


def look(planned, major=DS, minor="mathematics", history=HISTORY):
    evaluation = engine.evaluate(plan(*planned, history=history), profile(major, minor))
    return evaluation["minor"], {r["id"]: r for r in evaluation["requirements"] if r["area"] == "minor"}


class DataTest(unittest.TestCase):
    def test_every_rule_has_a_source_and_a_status(self):
        checked = {minor: {key for key in ("share", "department", "gpa") if minors.MINORS[minor].get(key, {}).get("status") == "verified"}
                   for minor in minors.ids()}
        self.assertEqual(checked["mathematics"], {"share", "department", "gpa"})
        self.assertEqual(checked["business"], {"share", "gpa"})
        self.assertEqual(checked["computer-science"], set())
        for minor, entry in minors.MINORS.items():
            self.assertTrue(entry["source"].startswith("https://catalog.ucdavis.edu/departments-programs-degrees/"), minor)
            for major in CATALOG["majors"]:
                for key in ("share", "department", "gpa"):
                    rule = minors._rule(CATALOG, minor, major, key)
                    self.assertIn(rule["status"], ("verified", minors.REVIEW))
                    self.assertRegex(rule["source"], r"^https://[a-z.]+\.ucdavis\.edu/")
                    # Only what the minor's own page says counts as checked.
                    self.assertEqual(rule["status"] == "verified", key in checked[minor], (minor, key))

    def test_every_minor_is_on_the_catalogs_list(self):
        self.assertEqual(len(set(minors.DATA["catalog"])), 120)
        self.assertEqual({e["source"] for e in minors.MINORS.values()}, set(minors.DATA["catalog"]))
        self.assertEqual(len({e["label"].split(" (")[0] for e in minors.MINORS.values()}), 120)

    def test_every_listed_class_is_in_the_catalog(self):
        for minor, entry in minors.MINORS.items():
            slots = [*entry["slots"], *entry.get("areas", [])]
            listed = [c for slot in slots for c in slot.get("classes", [])]
            listed += [c for slot in slots for series in slot.get("series", []) for c in series]
            listed += [c for prep in entry["prep"] for option in prep["any"] for c in option]
            self.assertEqual([c for c in listed if c not in CATALOG["courses"]], [], minor)

    def test_same_department_majors_are_blocked(self):
        def allowed(major):
            return engine.minor_ids(major)

        for major, own in ((DS, "statistics"), (STATS, "statistics"), (CS, "computer-science"), ("economics-ab", "economics")):
            self.assertEqual({"computer-science", "economics", "mathematics", "statistics"} - set(allowed(major)), {own})
            self.assertIn("business", allowed(major))
        self.assertEqual(minors.blocked(CATALOG, "statistics", DS)["status"], minors.REVIEW)
        self.assertEqual(minors.blocked(CATALOG, "mathematics", "applied-mathematics-bs")["status"], "verified")


class CountingTest(unittest.TestCase):
    def test_classes_fill_the_minor(self):
        info, rows = look(["MAT 108", "MAT 115A", "MAT 115B"])
        self.assertEqual((info["slots"], info["done"], info["planned"]), (5, 0, 3))
        self.assertEqual(rows["minor-0"]["status"], "remaining")
        self.assertNotIn("MAT 108V", rows["minor-0"]["remaining"])  # The online version of a class you have.
        self.assertEqual(rows["minor-units"]["planned"], 12)
        done = [dict(course=c, grade="B", term="Fall 2026", status="completed") for c in ("MAT 108", "MAT 115A")]
        info, rows = look(["MAT 115B"], history=HISTORY + done)
        self.assertEqual((info["done"], info["planned"]), (2, 1))
        self.assertEqual(rows["gpa-minor"]["completed"], 3)

    def test_low_minor_gpa_is_still_open(self):
        done = [dict(course="MAT 108", grade="C-", term="Fall 2026", status="completed")]
        self.assertEqual(look([], history=HISTORY + done)[1]["gpa-minor"]["status"], "remaining")
        self.assertEqual(look([])[1]["gpa-minor"]["status"], "review")

    def test_only_one_class_counts_twice(self):
        # Data Science takes MAT 167 and 168, so the Math minor gets only one of them. MAT 108 is free.
        info, _ = look(["MAT 108", "MAT 167", "MAT 168"])
        self.assertEqual((info["shared"], info["over"], set(info["counted"])), (["MAT 167"], ["MAT 168"], {"MAT 108", "MAT 167"}))
        # The CS minor could use ECS 111, 116, 117 and 119, but the major takes all four.
        info, _ = look(["STA 108", "ECS 111", "ECS 116", "ECS 117", "ECS 119"], minor="computer-science")
        self.assertEqual((len(info["shared"]), info["done"] + info["planned"]), (1, 1))
        self.assertEqual(len(info["over"]), 3)
        self.assertEqual(set(info["shared"] + info["over"]), {"ECS 111", "ECS 116", "ECS 117", "ECS 119"})

    def test_a_series_needs_both_halves(self):
        self.assertEqual(look(["STA 130A"], CS, "statistics")[1]["minor-2"]["status"], "remaining")
        self.assertEqual(look(["STA 130A", "STA 130B"], CS, "statistics")[1]["minor-2"]["status"], "planned")

    def test_a_stand_in_prep_class_needs_the_department(self):
        rows = look([], minor="economics")[1]
        self.assertEqual(rows["minor-prep-2"]["status"], "review")
        self.assertIn("Ask the department", rows["minor-prep-2"]["detail"])
        without = [h for h in HISTORY if not h["course"].startswith("STA")]
        self.assertEqual(look([], minor="economics", history=without)[1]["minor-prep-2"]["status"], "remaining")
        self.assertEqual(look(["STA 013"], minor="economics", history=without)[1]["minor-prep-2"]["status"], "planned")

    def test_unchecked_sharing_rule_is_labeled(self):
        self.assertNotIn("minor-share", look(["MAT 108"])[1])
        row = look(["ECS 120"], minor="computer-science")[1]["minor-share"]
        self.assertEqual(row["status"], "review")
        self.assertTrue(row["source"].startswith("https://lettersandscience.ucdavis.edu/"))
        # A major this app doesn't have every rule for: it can't tell what's shared.
        self.assertIn("can't tell", look(["MAT 108"], "individual-ls-ab")[1]["minor-share"]["detail"])

    def test_no_minor_changes_nothing(self):
        evaluation = engine.evaluate(plan("MAT 108"), profile(minor=None))
        self.assertIsNone(evaluation.get("minor"))
        self.assertFalse([r for r in evaluation["requirements"] if r["area"] == "minor"])
        self.assertIsNone(units.minor(evaluation)["target"])
        self.assertEqual(units.minor(engine.evaluate(plan("MAT 108"), profile()))["target"], 20)


class PlanningTest(unittest.TestCase):
    def test_every_allowed_minor_fits_a_data_science_plan(self):
        for minor in ("business", "computer-science", "economics", "mathematics"):
            with self.subTest(minor=minor):
                found = engine.make_routes(plan(), profile(minor=minor))
                route = found["routes"][0]
                done = engine.evaluate(dict(plan(), quarters=route["quarters"]), profile(minor=minor))
                rows = [r for r in done["requirements"] if r["area"] == "minor"]
                self.assertEqual([r["label"] for r in rows if r["status"] == "remaining"], [])
                self.assertEqual(done["minor"]["planned"], 6 if minor == "business" else 5)
                self.assertLessEqual(len(done["minor"]["shared"]), 1)
                self.assertEqual([c for c in done["checks"] if c["status"] == "missing"], [])
                self.assertIn(f"{minors.name(minor)}: ", " ".join(route["reasons"].values()))

    def test_a_sample_of_minors_fits_or_says_what_is_missing(self):
        """scripts/check_minors.py runs every major with every minor. This is one of each kind of rule."""
        for major, minor in SAMPLE:
            with self.subTest(major=major, minor=minor):
                self.assertIsNone(minors.blocked(CATALOG, minor, major))
                found = check_minors.check((major, minor))
                self.assertTrue(found["route"], found.get("why"))
                self.assertEqual((found["unsaid"], found["problems"]), ([], []))

    def test_the_rest_of_the_units_plans_no_extra_class(self):
        self.assertLess(int(check_minors.check((CS, "geographic-studies"))["units"].split("/")[0]), 24)

    def test_a_class_that_cannot_be_planned_is_not_padded(self):
        """ANS 115 and 141 can't be planned after STA 35A. Other animal classes don't make up for them."""
        self.assertLess(int(check_minors.check((DS, "animal-science--equine"))["units"].split("/")[0]), 20)

    def test_one_class_covers_two_parts_of_a_prerequisite(self):
        """NUT 112 needs ABI 102 and 103, and ABI 103 takes ABI 102 or BIS 102. Both 102s would repeat each other."""
        found = check_minors.check(("electrical-engineering-bs", "community-nutrition"))
        self.assertEqual((found["missing"], found["problems"]), ([], []))

    def test_heritage_speaker_classes_are_never_picked(self):
        self.assertIn("CHN 006", check_minors.check((DS, "chinese"))["classes"])

    def test_adding_a_minor_keeps_what_you_picked(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample(minor=None)
            st.session_state.was = state.planned_term("EDU 185")
            st.session_state.found = engine.minor_plan(state.plan(), state.profile(), "computer-science", ["EDU 185"])

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        found = at.session_state.found
        self.assertIn("EDU 185", found["route"]["quarters"][at.session_state.was])
        self.assertEqual((found["finish"], found["missing"], found["problems"]), ("Spring 2030", [], []))
        self.assertTrue(any(c.startswith("ECS 1") for c in found["added"]))

    def test_switching_majors_keeps_minor_classes(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample()
            st.session_state.found = engine.switch_plan(state.plan(), state.profile(), "computer-science-bs")

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        found = at.session_state.found
        self.assertEqual((found["finish"], found["missing"]), ("Spring 2030", []))
        listed = {r["course"] for r in found["unneeded"] + found["only_ge"]}
        for code in ("MAT 108", "MAT 115A", "MAT 115B", "MAT 128A", "MAT 167"):
            self.assertNotIn(code, listed | set(found["removed"]))


class BusinessTest(unittest.TestCase):
    """24 units: MGT 11A and five of seven choices, two of which are "one or the other"."""

    def look(self, *planned, history=HISTORY, major=DS):
        return look(planned, major, "business", history)

    def test_or_means_one_of_the_two(self):
        for pair in (("MGT 114", "MGT 140"), ("MGT 116", "MGT 160")):
            done = [dict(course=c, grade="B", term="Fall 2026", status="completed") for c in ("MGT 011A", "MGT 120", *pair)]
            info, rows = self.look(history=HISTORY + done)
            self.assertEqual((info["done"], rows["minor-1"]["completed"]), (3, 2), pair)
            self.assertEqual(rows["minor-1"]["status"], "remaining")
        info, rows = self.look("MGT 011A", "MGT 011B", "MGT 114", "MGT 150", "MGT 151", "MGT 120", "MGT 170")
        self.assertEqual((info["planned"], rows["minor-units"]["planned"], rows["minor-units"]["status"]), (6, 24, "planned"))

    def test_two_classes_can_be_pass_no_pass(self):
        def history(*passed):
            return HISTORY + [dict(course=c, grade="P" if c in passed else "B", term="Fall 2026", status="completed")
                              for c in ("MGT 011A", "MGT 120", "MGT 150", "MGT 151")]

        self.assertEqual(self.look(history=history("MGT 011A", "MGT 120"))[0]["done"], 4)
        info = self.look(history=history("MGT 011A", "MGT 120", "MGT 150"))[0]
        self.assertEqual((info["done"], len(info["low"])), (3, 1))

    def test_plan_has_prerequisites_first(self):
        # STA 13 and 32 earn no credit after STA 35A, so the plan picks classes that don't need them.
        for major in (DS, CS):
            for history in ([], HISTORY):
                with self.subTest(major=major, history=len(history)):
                    who = profile(major, "business", graduation="Spring 2031")
                    route = engine.make_routes(plan(history=history), who)["routes"][0]
                    done = engine.evaluate(dict(plan(history=history), quarters=route["quarters"]), who)
                    when = {c: engine.TERMS.index(t) for t, q in route["quarters"].items() for c in q}
                    self.assertEqual(done["minor"]["units"]["planned"], 24)
                    self.assertLessEqual(len(done["minor"]["shared"]), 1)
                    self.assertEqual([c for c in done["checks"] if c["status"] == "missing"], [])
                    if "MGT 151" in when:
                        self.assertLess(when["MGT 150"], when["MGT 151"])
                    if "MGT 170" in when:
                        self.assertLess(max(when["MGT 011A"], when["MGT 011B"]), when["MGT 170"])
                    if "STA 035A" in when or history:
                        self.assertFalse({"STA 013", "STA 032", "MGT 116", "MGT 180"} & when.keys())


class FormatTest(unittest.TestCase):
    """The kinds of rules a minor can have, on a small made-up minor."""

    def look(self, planned, history=(), **entry):
        base = dict(minors.MINORS["business"], label="Made-up", units=8, share={}, gpa={}, notes=[], prep=[], ask=None)
        base.pop("pass")
        minor = "made-up-" + str(abs(hash(json.dumps(entry))))  # Pools are kept by name.
        with mock.patch.dict(minors.MINORS, {minor: {**base, **entry}}):
            history = [dict(course=c, grade=g, term="Fall 2026", status="completed") for c, g in history]
            return look(planned, minor=minor, history=history)

    def test_units_and_rest(self):
        # Eight units of electives: a 3-unit class and a 4-unit one leave one unit open.
        entry = dict(slots=[dict(label="eight units", units=8, classes=["MGT 120", "SAS 030", "MGT 150"])])
        row = self.look(["MGT 120"], **entry)[1]["minor-0"]
        self.assertEqual((row["status"], row["planned"], row["target"], row["inUnits"]), ("remaining", 4, 8, True))
        self.assertEqual(self.look(["MGT 120", "MGT 150"], **entry)[1]["minor-0"]["status"], "planned")
        entry = dict(slots=[dict(label="one", count=1, classes=["MGT 120"]), dict(label="the rest", rest=True, range=["MGT 100-199"])])
        rows = self.look(["MGT 120", "MGT 150"], **entry)[1]
        self.assertEqual([rows[k]["status"] for k in ("minor-0", "minor-1", "minor-units")], ["planned"] * 3)

    def test_caps(self):
        entry = dict(slots=[dict(label="two", count=2, classes=["MGT 011A", "MGT 011B", "MGT 120"])],
                     most=[dict(max=1, range=["* 001-099"])])
        self.assertEqual(self.look(["MGT 011A", "MGT 011B"], **entry)[0]["planned"], 1)
        self.assertEqual(self.look(["MGT 011A", "MGT 120"], **entry)[0]["planned"], 2)

    def test_letter_grades_and_a_lowest_grade(self):
        entry = dict(slots=[dict(label="two", count=2, classes=["MGT 120", "MGT 150"])], letter=True, floor=dict(grade="C-"))
        info = self.look([], history=[("MGT 120", "P"), ("MGT 150", "D")], **entry)[0]
        self.assertEqual((info["done"], sorted(info["low"])), (0, ["MGT 120", "MGT 150"]))
        self.assertEqual(self.look([], history=[("MGT 120", "C-")], **entry)[0]["done"], 1)

    def test_a_part_for_a_person_never_shows_as_complete(self):
        entry = dict(slots=[dict(label="two", count=2, classes=["MGT 120", "MGT 150"])], manual=[dict(label="an internship", text="Units change.")])
        rows = self.look([], history=[("MGT 120", "A"), ("MGT 150", "A")], **entry)[1]
        self.assertEqual((rows["minor-manual-0"]["status"], rows["minor-units"]["status"]), ("review", "review"))

    def test_a_class_that_ended_is_never_planned(self):
        entry = dict(slots=[dict(label="SPH 107V", count=1, classes=[], gone=["SPH 107V"])])
        row = self.look([], **entry)[1]["minor-0"]
        self.assertEqual((row["status"], row["remaining"]), ("review", []))
        self.assertIn("SPH 107V has ended", row["detail"])

    def test_who_can_not_have_it(self):
        with mock.patch.dict(minors.MINORS, {"business": dict(minors.MINORS["business"], only=dict(colleges=["College of Engineering"], text="Engineering only."))}):
            self.assertEqual(minors.blocked(CATALOG, "business", DS)["text"], "Engineering only.")
            self.assertIsNone(minors.blocked(CATALOG, "business", "electrical-engineering-bs"))


class SavingTest(unittest.TestCase):
    def script(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            out = {}
            state.init()
            state.load_sample()
            saved = json.loads(state.export_text())
            out["saved"] = saved["profile"]["minor"]
            out["again"] = state.import_text(json.dumps(saved)), state.profile()["minor"]
            for name, value in (("unknown", "basket-weaving"), ("list", ["mathematics"]), ("blocked", "statistics")):
                bad = json.loads(json.dumps(saved))
                bad["profile"]["minor"] = value
                out[name] = state.import_text(json.dumps(bad)), state.profile()["minor"]
            old = json.loads(json.dumps(saved))
            del old["profile"]["minor"]
            out["old"] = state.import_text(json.dumps(old)), state.profile()["minor"]

            state.load_sample()
            before = json.dumps(state.plan()["quarters"])
            out["drop"] = state.change_minor(None), state.profile()["minor"], json.dumps(state.plan()["quarters"]) == before
            text = state.export_text()
            out["undo"] = state.undo_switch(), state.profile()["minor"]
            state.import_text(text)
            out["undo saved"] = state.profile()["minor"], state.undo_switch(), state.profile()["minor"]
            out["no"] = state.change_minor("statistics"), state.profile()["minor"]
            out["major"] = state.switch_major("applied-mathematics-bs"), state.profile()["minor"], st.session_state.flash_info
            out["back"] = state.undo_switch(), state.profile()["minor"]
            st.session_state.out = out

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        return at.session_state.out

    def test_saving_import_undo_and_lost_minors(self):
        out = self.script()
        self.assertEqual(out["saved"], "mathematics")
        self.assertEqual(out["again"], (None, "mathematics"))
        for name in ("unknown", "list", "blocked"):
            self.assertTrue(out[name][0], name)
            self.assertEqual(out[name][1], "mathematics", name)
        self.assertEqual(out["old"], (None, None))
        self.assertEqual(out["drop"], (None, None, True))
        self.assertEqual(out["undo"], (None, "mathematics"))
        self.assertEqual(out["undo saved"], (None, None, "mathematics"))
        self.assertIn("outside your major's department", out["no"][0])
        self.assertEqual(out["major"][:2], (None, None))
        self.assertIn("We took the Mathematics minor off your plan", out["major"][2])
        self.assertEqual(out["back"], (None, "mathematics"))


class UpdateTest(unittest.TestCase):
    def test_loading_the_engine_again_drops_saved_answers(self):
        spec = importlib.util.spec_from_file_location("engine_again", engine.__file__)
        with mock.patch("streamlit.cache_data.clear") as clear:
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        clear.assert_called_once()


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, page):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(at.exception)
        return at

    def press(self, at, label):
        next(b for b in at.button if b.label == label).click().run()
        self.assertFalse(at.exception)

    def test_look_preview_add_and_undo(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        self.assertIn("Mathematics minor", [h.value for h in at.header])
        self.assertTrue(any("This minor is in your plan" in m.value for m in at.markdown))
        at.selectbox(key="w_minor_pick").set_value("computer-science").run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("**Graduation with this minor:** **Spring 2030**, on time", text)
        self.assertIn(":orange-badge[needs review]", text)
        self.press(at, "Add this minor to my plan")
        self.assertEqual(at.session_state.profile["minor"], "mathematics")  # A preview changes nothing.
        self.press(at, "Add it to my plan")
        self.assertEqual(at.session_state.profile["minor"], "computer-science")
        at.switch_page("app_pages/plan.py").run()
        self.assertTrue(any("You added a minor to this plan" in m.value for m in at.markdown))
        self.press(at, "Undo the minor")
        self.assertEqual(at.session_state.profile["minor"], "mathematics")

    def test_business_says_who_signs_up_first(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("business").run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("MGT 11A", text)
        self.assertIn("Only 2 classes can be P/NP", text)
        self.assertTrue(any("some students sign up first" in c.value for c in at.caption))

    def test_a_class_we_cannot_plan_says_so(self):
        """ESP 168A takes STA 13 or 100, which earn no credit after the sample student's STA 35A."""
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("environmental-policy-analysis-planning").run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("**ESP 168A** · still needed", text)
        self.assertIn("We couldn't plan all of this", text)
        self.assertIn("without the parts below that we couldn't plan", text)
        self.assertIn("**A basic political science class** · ask the department", text)
        self.assertTrue(any("STA 035A and STA 035B aren't on the catalog's list" in c.value.replace("\u00a0", " ") for c in at.caption))

    def test_prerequisites_the_minor_brings_are_named(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("russian").run()
        self.assertTrue(any("We would also add RUS 001" in c.value.replace("\u00a0", " ") for c in at.caption))

    def test_short_units_point_at_the_class_that_could_not_be_planned(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("animal-science--equine").run()
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("The units stay short because of the classes above", text)
        self.assertEqual(text.count("We couldn't plan all of this"), 2)

    def test_prep_that_is_partly_done_says_what_you_have(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("physics").run()
        self.assertIn("· still needed. You have MAT 021A", "\n".join(m.value for m in at.markdown).replace("\u00a0", " "))

    def test_a_minor_the_app_cannot_plan_never_shows_complete(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        at.selectbox(key="w_minor_pick").set_value("medieval-early-modern-studies").run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("ask the department", text)
        self.assertNotIn("cover this minor", text)
        self.assertNotIn("This minor is in your plan.", text)

    def test_how_close_lists_minors(self):
        at = self.open("plan")
        at.selectbox(key="w_goal_minor_popover").set_value(None).run()
        at.switch_page("app_pages/switch.py").run()
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        self.assertFalse(at.exception)
        close = next(m.value for m in at.markdown if "classes covered" in m.value).splitlines()
        self.assertIn("**Mathematics minor:**", close[0])  # The sample plan has Math classes in it.
        self.assertLessEqual(len(close), 8)

    def test_goals_offer_only_allowed_minors(self):
        at = self.open("plan")
        box = at.selectbox(key="w_goal_minor_popover")
        self.assertEqual(box.options, ["No minor", *(minors.name(m) for m in engine.minor_ids(DS))])
        self.assertNotIn("Statistics minor", box.options)
        self.assertTrue(any("Not listed: " in c.value and "Statistics" in c.value for c in at.caption))
        box.set_value(None).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.profile["minor"])

    def test_fill_the_gaps_makes_room_for_the_minor(self):
        at = self.open("plan")
        at.selectbox(key="w_goal_minor_popover").set_value("economics").run()
        self.press(at, "Fill the gaps for me")
        self.assertTrue(any("make room for your minor" in c.value for c in at.caption))
        self.press(at, "Use this plan")
        planned = {c for q in at.session_state.plan["quarters"].values() for c in q}
        self.assertLessEqual({"ECN 100A", "ECN 101"}, planned)
        self.assertTrue(any(s.value.startswith("On track: you finish in Spring 2030") for s in at.success))

    def test_comparing_majors_covers_the_minor(self):
        at = self.open("switch")
        at.selectbox(key="w_switch_target").select(CS).run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("5 of 5** classes covered", text)
        self.assertIn("The sharing rule stays the same", text)
        at.selectbox(key="w_switch_target").select("applied-mathematics-bs").run()
        self.assertIn("You couldn't keep it", "\n".join(m.value for m in at.markdown))

    def test_advisor_sheet_has_the_minor(self):
        at = self.open("advisor")
        self.assertIn("Mathematics minor", at.code[0].value)


if __name__ == "__main__":
    unittest.main()
