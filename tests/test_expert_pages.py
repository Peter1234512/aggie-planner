"""The pop-up with a professor's research, and the name buttons that open it. Made-up people; nothing contacts Aggie Experts."""
import unittest
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import experts
from planner_app import experts as page

try:
    from tests.test_experts import ME, OTHER, PEOPLE, answer
    from tests.test_phone import PhoneTest, button, sample
except ModuleNotFoundError:  # Run from inside tests/.
    from test_experts import ME, OTHER, PEOPLE, answer
    from test_phone import PhoneTest, button, sample


def pop_up():
    import streamlit as st

    from planner_app import experts as page
    st.session_state.setdefault(page.VIEW, [dict(name="Robin Sample", subject="STA")])
    page.body()


class PopUp(unittest.TestCase):
    def setUp(self):
        self.asked = []
        for name, reply in (("people", self.people), ("profile", self.profile)):
            patch = mock.patch.object(experts, name, reply)
            patch.start()
            self.addCleanup(patch.stop)
        page._people.clear()
        page._profile.clear()
        self.addCleanup(page._people.clear)
        self.addCleanup(page._profile.clear)
        self.down = False

    def people(self, letter):
        self.asked.append(letter)
        if self.down:
            raise experts.Unreachable("down")
        return [p for p in PEOPLE if p["family"][0] == letter]

    def profile(self, expert):
        self.asked.append(expert)
        return experts.tidy(answer()) if expert in (ME, OTHER) else None

    def show(self, name="Robin Sample", subject="STA"):
        at = AppTest.from_function(pop_up)
        at.session_state[page.VIEW] = [dict(name=name, subject=subject)]
        at.run()
        self.assertFalse(at.exception)
        return at

    def text(self, at):
        return " ".join(str(e.value) for kind in (at.header, at.subheader, at.markdown, at.caption, at.info, at.warning) for e in kind) + " ".join(h.proto.body for h in at.get("html"))

    def test_a_profile(self):
        said = self.text(self.show())
        for part in ("Robin Sample", "Associate Professor", "A bold result &amp; more", "The 3 newest of 35", "1 active now. 2 grants", "National Science Foundation"):
            self.assertIn(part, said)
        self.assertNotIn("needs review", said)

    def test_a_likely_match_says_so(self):
        self.assertIn("Likely match, check it's them", self.text(self.show("R. Sample")))
        self.assertIn("couldn't confirm that their department", self.text(self.show("Robin Sample", "MAT")))

    def test_no_profile(self):
        self.assertIn("No Aggie Experts research profile found for Pat Nobody", self.text(self.show("Pat Nobody")))
        self.assertIn("No Aggie Experts research profile found for Riley Sample", self.text(self.show("Riley Sample", "MAT")))  # Listed, then taken down.

    def test_the_site_is_down_then_back(self):
        self.down = True
        at = self.show()
        self.assertIn("We couldn't reach Aggie Experts", self.text(at))
        self.down = False
        button(at, "Try again").click().run()
        self.assertIn("A bold result", self.text(at))

    def test_a_second_press_does_not_ask_again(self):
        self.show()
        asked = list(self.asked)
        self.show()
        self.assertEqual(self.asked, asked)
        self.assertEqual(asked, ["R", "S", ME])

    def test_open_a_co_author_and_come_back(self):
        at = self.show()
        button(at, "Jordan Example").click().run()
        self.assertEqual(at.session_state[page.VIEW][-1]["id"], OTHER)
        button(at, "Back").click().run()
        self.assertEqual(len(at.session_state[page.VIEW]), 1)

    def test_pick_who_it_is(self):
        at = self.show("R. Sample", "MUS")
        self.assertIn("We're not sure who this is", self.text(at))
        button(at, "Robin Sample").click().run()
        self.assertIn("A bold result", self.text(at))

    def test_text_from_the_site_cannot_change_the_page(self):
        body = answer()
        body["@graph"][1]["title"] = 'x"><img src=x onerror=alert(1)> 2 < 3'
        body["@graph"][1]["container-title"] = "<script>alert(1)</script>"
        with mock.patch.object(experts, "profile", lambda _: experts.tidy(body)):
            said = self.text(self.show())
        self.assertNotIn("<img", said)
        self.assertNotIn("<script", said)
        self.assertIn("2 &lt; 3", said)


class OnThePages(PhoneTest):
    """Names are buttons. Nothing is asked until one is pressed."""

    def setUp(self):
        super().setUp()
        self.asked = []

        def people(letter):
            self.asked.append(letter)
            return []
        patch = mock.patch.object(experts, "people", people)
        patch.start()
        self.addCleanup(patch.stop)
        page._people.clear()
        self.addCleanup(page._people.clear)

    def names(self, at):
        return [b for b in at.button if (b.key or "").startswith("expert_")]

    def test_weekly_schedule(self):
        at = sample("schedule")
        self.assertFalse(at.exception)
        self.assertTrue({k.key.split("_")[1] for k in self.names(at)} >= {"week", "mine"})
        self.assertEqual(self.asked, [])
        first = self.names(at)[0]
        first.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(self.asked)
        self.assertTrue(any(f"No Aggie Experts research profile found for {first.label}" in i.value for i in at.info))

    def test_look_up(self):
        at = sample("lookup")
        at.segmented_control(key="w_lookup_kind").set_value("Professors").run()
        at.text_input(key="w_lookup_prof_query").set_value("polonik").run()
        self.assertEqual([b.label for b in self.names(at)], ["See papers and grants"])
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
