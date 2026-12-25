"""The unit counter: done, planned and still needed for the major, GE and everything."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import units

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def row(key, area, target, done, planned, status="planned", counted=(), label=None):
    return dict(id=key, area=area, target=target, completed=done, planned=planned, status=status,
                counted=list(counted), label=label or key, source="https://catalog.ucdavis.edu/")


def evaluation(majors, ge, earned=20, progress=4, planned=100):
    return dict(requirements=majors + ge, breadth=dict(rows=ge),
                ledger=dict(earned=earned, inProgress=progress, planned=planned))


GE = [row("ge-topical", "ge", 52, 13, 20, counted=["MAT 021A", "SOC 001"]),
      row("ge-ah", "ge", 12, 0, 8, "remaining", label="Arts & humanities"), row("ge-se", "ge", 12, 8, 4),
      row("ge-ss", "ge", 12, 5, 8), row("ge-ql", "ge", 3, 3, 0, counted=["STA 013"]),
      row("ge-vl", "ge", 3, 0, 0, "remaining", label="Visual literacy")]
CALCULUS = row("required-0", "major", 3, 1, 2, label="Calculus")


class CountersTest(unittest.TestCase):
    def test_counters_with_done_planned_and_needed(self):
        found = units.counters(evaluation([CALCULUS, row("major-units", "major", 92, 8, 64)], GE))
        self.assertEqual([(c["id"], c["done"], c["planned"], c["need"], c["target"]) for c in found],
                         [("major", 8, 64, 20, 92), ("minor", 0, 0, 0, None), ("ge", 13, 20, 19, 52), ("all", 20, 104, 56, 180)])

    def test_extra_units_never_make_the_need_negative(self):
        found = units.counters(evaluation([row("major-units", "major", 92, 90, 10)],
                                          [row("ge-topical", "ge", 52, 40, 20)], earned=170, planned=30))
        self.assertEqual([c["need"] for c in found], [0, 0, 0, 0])

    def test_ge_names_what_is_open(self):
        ge = units.ge(evaluation([], GE))
        self.assertEqual(ge["open"], ["Arts & humanities", "Visual literacy"])
        self.assertIn("Big areas covered: 2 of 3. Skills covered: 1 of 2.", ge["notes"])

    def test_a_posted_transfer_certificate_covers_ge(self):
        ge = units.ge(evaluation([], [row("ge-cert", "ge", 1, 1, 0, "completed", label="Posted IGETC")]))
        self.assertEqual((ge["target"], ge["need"]), (0, 0))
        self.assertTrue(ge["notes"][0].startswith("Posted IGETC covers lower-division GE."))

    def test_enough_units_is_not_the_same_as_the_right_classes(self):
        missing = dict(CALCULUS, planned=1, status="remaining")
        enough = units.major(evaluation([missing, row("major-units", "major", 92, 50, 42)], GE))
        self.assertEqual(enough["notes"], ["Enough units, but these still need classes: Calculus."])
        short = units.major(evaluation([CALCULUS, row("major-units", "major", 92, 50, 38, "review")], GE))
        self.assertIn("Ask an advisor", short["notes"][0])
        both = units.major(evaluation([missing, row("major-units", "major", 92, 50, 38, "remaining")], GE))
        self.assertEqual(both["notes"], [])

    def test_all_four_places_always_show(self):
        found = {c["id"]: c for c in units.counters(evaluation([CALCULUS], GE))}
        self.assertEqual(list(found), ["major", "minor", "ge", "all"])
        self.assertEqual((found["major"]["target"], found["major"]["short"]), (None, "No unit total yet"))
        self.assertEqual((found["minor"]["target"], found["minor"]["short"]), (None, "No minor yet"))

    def test_a_minor_this_major_cannot_have_says_why(self):
        found = units.minor(dict(evaluation([CALCULUS], GE), minor=dict(name="Statistics minor", blocked=dict(text="Because."))))
        self.assertEqual((found["short"], found["notes"]), ("Not with your major", ["Your major can't have the Statistics minor. Because."]))

    def test_open_requirements_are_counted(self):
        missing = dict(CALCULUS, planned=1, status="remaining")
        found = units.counters(evaluation([missing, row("major-units", "major", 92, 50, 42)], GE))
        self.assertEqual([len(c["open"]) for c in found], [1, 0, 2, 0])

    def test_shared_classes_are_only_those_in_both_counters(self):
        data = evaluation([row("major-units", "major", 92, 8, 0, counted=["MAT 021A", "STA 013"])], GE)
        self.assertEqual(units.shared(data), ["MAT 021A"])  # STA 013 covers a skill, not the 52 units.


class PlanPageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def bar(self, at):
        """The bar's words: "With this plan Major 8 done + 84 planned of 92 ...". There's always exactly one."""
        found = [h.proto.body for h in at.get("html") if 'class="ubar' in h.proto.body]
        self.assertEqual(len(found), 1)
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", found[0])).strip()

    def expected(self, plan, profile):
        """The same words, straight from the plan check."""
        from planner_app import engine

        rows = units.counters(engine.evaluate(plan, profile))
        return " ".join(f"{r['name']} {r['done']:g} done + {r['planned']:g} planned of {r['target']:g}" if r["target"] else
                        f"{r['name']} {r['short']}" for r in rows)

    def test_the_bar_counts_the_plan_on_screen_in_every_state(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        press = lambda label: next(b for b in at.button if b.label == label).click().run()  # noqa: E731
        press("Try a sample student")
        ss = at.session_state
        ss["plan"] = dict(ss.plan, quarters={t: [] for t in ss.plan["quarters"]})
        ss["profile"] = dict(ss.profile, minor=None)
        at.switch_page("app_pages/plan.py").run()

        first = self.bar(at)  # No plan yet: the bar counts the one on screen, not zero.
        self.assertTrue(first.startswith("With this plan Major 8 done + 84 planned of 92 Minor No minor yet"), first)
        styles = at.segmented_control(key="w_route_style")
        self.assertGreater(len(styles.options), 1)
        press("Use this plan")
        self.assertFalse(at.exception)
        self.assertEqual(self.bar(at), "Your units " + self.expected(ss.plan, ss.profile))
        self.assertEqual(self.bar(at).removeprefix("Your units"), first.removeprefix("With this plan"))

        press("Remake my plan")
        self.assertTrue(self.bar(at).startswith("With this plan Major 8 done"))
        press("Cancel")
        self.assertTrue(self.bar(at).startswith("Your units"))

        gone = next(c for c in ss.plan["quarters"]["Fall 2028"] if c.startswith("STA") or c.startswith("ECS"))
        ss["plan"] = dict(ss.plan, quarters={t: [c for c in q if c != gone] for t, q in ss.plan["quarters"].items()})
        at.run()
        short = self.bar(at)
        self.assertIn("still open", short)
        self.assertIn("80 planned of 92", short)
        press("Fill the gaps for me")
        self.assertTrue(self.bar(at).startswith("With this plan Major 8 done + 84 planned of 92"), self.bar(at))

    def test_no_plan_fits_still_has_a_way_back(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        press = lambda label: next(b for b in at.button if b.label == label).click().run()  # noqa: E731
        press("Try a sample student")
        ss = at.session_state
        full = {t: [c for c in q if c not in ("EDU 154", "STA 137")] for t, q in ss.plan["quarters"].items()}
        full["Fall 2029"] = [*full["Fall 2029"], "EDU 154", "HIS 010A"]  # 24 units, more than a plan goes to by itself.
        ss["plan"] = dict(ss.plan, quarters=full)
        at.switch_page("app_pages/plan.py").run()
        press("Fill the gaps for me")
        self.assertTrue(any("We couldn't build a plan with these goals." in w.value for w in at.warning))
        self.assertTrue(self.bar(at).startswith("Your units"))
        press("Go back to my plan")
        self.assertIn("Remake my plan", [b.label for b in at.button])

    def test_the_bar_says_when_ge_is_covered_or_there_is_no_total(self):
        from planner_app import units as page

        covered = page._short(units.ge(evaluation([], [row("ge-cert", "ge", 1, 1, 0, "completed", label="Posted IGETC")])))
        self.assertIn(">Covered<", covered)
        self.assertIn(">No unit total yet<", page._short(units.major(evaluation([CALCULUS], GE))))

    def test_the_bar_is_not_read_out_after_every_change(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/plan.py").run()
        html = next(h.proto.body for h in at.get("html") if 'class="ubar' in h.proto.body)
        self.assertNotIn("aria-live", html)
        self.assertNotIn("role=\"status\"", html)

    def test_sample_student_card(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        self.assertIn("Your units", [h.value for h in at.header])
        html = "".join(h.proto.body for h in at.get("html") if 'class="unit ' in h.proto.body)
        self.assertEqual([html.count(f">{name}</p>") for name in ("Major", "Minor", "GE", "All together")], [1] * 4)
        text = "\n".join(m.value for m in at.markdown)
        for words in ("<b>8</b> of 92 units done", "<b>13</b> of 52 units done", "<b>13</b> of 180 units done",
                      "<b>84</b> planned", "<b>168</b> planned", "<b>0</b> of 20 units done", "<b>20</b> planned"):
            self.assertIn(words, html)
        for words in ("Big areas covered: 3 of 3. Skills covered: 8 of 8.", "statistics/data-science-bs/",
                      "count for both your major and GE. They show in both, but only once in All together."):
            self.assertIn(words, text)
        self.assertFalse([b for b in at.button if b.label == "Pick a minor"])

    def test_no_minor_yet_links_to_the_minors(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.session_state["profile"] = dict(at.session_state["profile"], minor=None)
        at.switch_page("app_pages/plan.py").run()
        self.assertTrue(any("No minor yet" in h.proto.body for h in at.get("html")))
        next(b for b in at.button if b.label == "Pick a minor").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Which minor are you thinking about?", [s.label for s in at.selectbox])

    def test_major_without_a_unit_total_says_so(self):
        def script():
            from unittest import mock

            from planner_app import engine, state, units

            state.init()
            state.load_sample()
            profile = dict(state.profile(), major="individual-ls-ab", tracks={})
            with mock.patch("streamlit.page_link"):  # This script has no pages to link to.
                units.bar(units.place(), engine.evaluate(state.plan(), profile), profile["major"])

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertTrue(any("We don't have the unit total for Individual Major in Letters & Science A.B. yet" in m.value
                            and "catalog.ucdavis.edu" in m.value for m in at.markdown))
        self.assertFalse(any("both your major and GE" in m.value for m in at.markdown))
        self.assertTrue(any("No unit total yet" in h.proto.body for h in at.get("html")))


if __name__ == "__main__":
    unittest.main()
