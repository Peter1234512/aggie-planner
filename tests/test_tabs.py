"""The plan open in two tabs of one browser: a change in one shows in the other, and an old copy is never saved over a newer one."""
import json
import re
import shutil
import subprocess
import unittest
from unittest import mock

from backend import accounts
from planner_app import account, device, state
from tests.test_accounts import ANA, BEN, AccountCase, _Session
from tests.test_phone import PhoneTest, sample

KEPT = ("profile", "plan", "kept", "locks", "week", "meta", "due", "ge_likes", "before", "revision", "restored")
# A browser with two tabs. Each has its own copy of the page's code, and hears about what the other one saves.
BROWSER = """
const store = {}
const tabs = []
const storage = tab => ({
  getItem: k => k in store ? store[k] : null,
  setItem: (k, v) => { store[k] = v; tell(tab) },
  removeItem: k => { if (k in store) { delete store[k]; tell(tab) } },
})
const tell = from => tabs.forEach(t => { if (t !== from) t.heard.forEach(f => f()) })
let jobs = []
const run = () => { while (jobs.length) { const now = jobs; jobs = []; now.forEach(j => j.f()) } }
function open() {
  const tab = { heard: new Set(), got: [], note: {} }
  tabs.push(tab)
  const listen = { addEventListener: (_, f) => tab.heard.add(f), removeEventListener: (_, f) => tab.heard.delete(f) }
  tab.code = new Function("window", "document", "setTimeout", "clearTimeout", CODE + "; return show")(
    { localStorage: storage(tab), ...listen }, listen, f => { const j = { f }; jobs.push(j); return j }, j => { jobs = jobs.filter(x => x !== j) })
  tab.element = { querySelector: () => tab.note }
  tab.send = data => tab.code({ data, parentElement: tab.element, setTriggerValue: (name, v) => tab.got.push([name, v]) })
  tab.show = (plan, who = "", more = {}) => tab.send({ mode: "write", value: JSON.stringify(plan), empty: false, share: "", account: who && JSON.stringify({ email: who, version: 1, clean: true }), ...more })
  tab.send({ mode: "read" })
  tab.show(plan(), "", { empty: true })  // Every tab here opens before there's a plan.
  return tab
}
const plan = (...codes) => ({ app: "x", saved: "2026-12-25", plan: codes })
const kept = () => store["aggie-course-planner/v1"] ? JSON.parse(store["aggie-course-planner/v1"]).plan.join(" ") : null
const heard = tab => tab.got.filter(([n]) => n === "changed").map(([, v]) => v.plan ? JSON.parse(v.plan).plan.join(" ") : null)
const out = {}
"""


@unittest.skipUnless(shutil.which("node"), "needs Node")
class BrowserTest(unittest.TestCase):
    def run_js(self, steps):
        code = device._JS.replace("export default function", "const show = function")
        self.assertNotIn("export", code)
        done = subprocess.run(["node", "-e", f"const CODE = {json.dumps(code)};\n{BROWSER}{steps}\nconsole.log(JSON.stringify(out))"],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_other_tab_hears_each_change_once(self):
        out = self.run_js("""
const a = open(), b = open()
a.show(plan("MAT 021A")); run(); out.first = heard(b)
b.show(plan("MAT 021A")); run()                       // It shows the new plan.
a.show({ ...plan("MAT 021A"), saved: "2026-12-26" }); run()  // Only the date changed.
a.show(plan("MAT 021A", "SOC 001")); run(); out.b = heard(b); out.a = heard(a); out.kept = kept()""")
        self.assertEqual(out, {"first": ["MAT 021A"], "b": ["MAT 021A", "MAT 021A SOC 001"], "a": [], "kept": "MAT 021A SOC 001"})

    def test_a_tab_that_is_behind_never_saves_over_the_newer_plan(self):
        out = self.run_js("""
const a = open(), b = open()
a.show(plan("one")); run(); b.show(plan("one")); run()
a.show(plan("two")); run(); a.show(plan("three"))     // The second change comes before the other tab shows the first.
b.show(plan("two")); out.kept = kept(); run(); out.b = heard(b)
b.show(plan("two")); out.still = kept()               // Drawn again, like on a new page.
b.show(plan("three")); run(); b.show(plan("four")); run(); out.own = kept(); out.a = heard(a)""")
        self.assertEqual(out, {"kept": "three", "b": ["one", "two", "three"], "still": "three", "own": "four", "a": ["four"]})

    def test_starting_over_and_signing_in_are_heard_too(self):
        out = self.run_js(f"""
const a = open(), b = open()
a.show(plan("one")); run(); b.show(plan("one")); run()
a.show(plan("one"), "{ANA}"); run(); out.account = b.got.at(-1)[1].account
b.show(plan("one"), "{ANA}"); run()
a.show(plan(), "", {{ empty: true }}); run(); out.b = heard(b); out.kept = kept()
b.show(plan("one"), "{ANA}"); out.back = kept()""")
        self.assertEqual(json.loads(out.pop("account"))["email"], ANA)
        self.assertEqual(out, {"b": ["one", "one", None], "kept": None, "back": None})


class FollowTest(AccountCase):
    """What a tab does with a plan that changed in another one (device._follow)."""

    def tab(self, *history, email=None):
        at = self.visitor(*history)
        if email:
            self.sign_in(at, email)
        ss = {k: at.session_state[k] for k in KEPT} | {"account": at.session_state["account"] if email else None, "share": dict(id=None)}
        return json.loads(json.dumps(ss))

    def follow(self, here, there, account_text=None, **more):
        """`here` after `there` changed the plan. Both are what a tab holds."""
        with mock.patch.object(state.st, "session_state", _Session(there)):
            text = state.export_text() if state.has_data() else ""
            who = account.kept() if account_text is None else account_text
        now = _Session({**here, device.KEY: {"changed": {"plan": text, "share": "", "account": who}}, "w_week_term_Fall 2026": "Spring 2027", "w_x": 1, **more})
        with mock.patch.object(state.st, "session_state", now):
            device._follow()
            now.same = account.is_shown(text) if text else not state.has_data()
        return now

    def taken(self, ss):
        return [h["course"] for h in ss["plan"]["history"]]

    def test_the_new_plan_shows_and_the_quarter_stays_picked(self):
        now = self.follow(self.tab("MAT 021A"), self.tab("MAT 021A", "SOC 001"))
        self.assertEqual((self.taken(now), now.same), (["MAT 021A", "SOC 001"], True))
        self.assertIn("another tab", now["device_note"])
        self.assertEqual((now.get("w_week_term_Fall 2026"), now.get("w_x")), ("Spring 2027", None))

    def test_nothing_happens_when_this_tab_already_shows_it(self):
        now = self.follow(self.tab("MAT 021A"), self.tab("MAT 021A"))
        self.assertEqual((now.get("device_note"), now.get("w_x")), (None, 1))

    def test_starting_over(self):
        self.assertEqual(self.taken(self.follow(self.tab("MAT 021A"), self.tab())), [])

    def test_a_question_that_is_waiting_comes_first(self):
        for more in (dict(choose={"why": "changed"}), dict(unopened="x"), dict(restored=False)):
            self.assertEqual(self.taken(self.follow(self.tab("MAT 021A"), self.tab("SOC 001"), **more)), ["MAT 021A"])

    def test_the_same_account_saves_once(self):
        here = self.tab("MAT 021A", email=ANA)
        there = self.tab("MAT 021A", "SOC 001")
        saved = accounts.save(self.con(), ANA, here["account"]["version"], self.text(there), "")
        there["account"] = {**here["account"], "version": saved, "content": None}
        now = self.follow(here, there)
        self.assertEqual(self.taken(now), ["MAT 021A", "SOC 001"])
        with mock.patch.object(state.st, "session_state", now):
            account.sync()
        self.assertEqual((now["account"]["version"], now["account"]["note"], now.get("choose")), (saved, None, None))

    def test_a_tab_behind_the_account_is_not_followed(self):
        here = self.tab("MAT 021A", email=ANA)
        there = self.tab("SOC 001") | {"account": {**here["account"], "version": here["account"]["version"] - 1}}
        self.assertEqual(self.taken(self.follow(here, there)), ["MAT 021A"])

    def test_another_persons_plan_never_goes_to_this_account(self):
        here, there = self.tab("MAT 021A", email=ANA), self.tab("SOC 001", email=BEN)
        now = self.follow(here, there)
        self.assertEqual((now["account"]["email"], self.taken(now)), (BEN, ["SOC 001"]))
        with mock.patch.object(state.st, "session_state", now):
            account.sync()
        self.assertEqual([h["course"] for h in json.loads(accounts.get(self.con(), ANA)["plan"])["plan"]["history"]], ["MAT 021A"])

    def test_signing_out_in_one_tab_signs_out_the_other(self):
        now = self.follow(self.tab("MAT 021A", email=ANA), self.tab())
        self.assertEqual((now["account"], self.taken(now)), (None, []))

    def text(self, there):
        with mock.patch.object(state.st, "session_state", _Session(there)):
            return state.export_text()


class ListTest(PhoneTest):
    """Get class times always lists the classes in the plan as it is now."""

    def test_the_list_follows_the_plan(self):
        at = sample("schedule")
        for codes in (["MAT 021B", "SOC 002"], ["SOC 002"], ["CHE 002A", "SOC 002", "PSC 001"]):
            with self.subTest(codes=codes):
                plan = json.loads(json.dumps(at.session_state["plan"]))
                plan["quarters"]["Winter 2027"] = codes
                at.session_state["plan"] = plan
                at.run()
                self.assertFalse(at.exception)
                box = next(e for e in at.expander if e.label.startswith("Get class times for "))
                self.assertEqual(box.code[0].value.split(", "), codes)
                self.assertEqual(set(re.findall(r"[A-Z]{3} \d{3}[A-Z]?", box.label)), set(codes))
                self.assertFalse(any("holding" in c.value for c in box.caption))

    def test_a_class_that_only_holds_a_ge_spot_is_said(self):
        at = sample("schedule")
        plan = json.loads(json.dumps(at.session_state["plan"]))
        plan["quarters"]["Winter 2027"] = ["MAT 021B", "SOC 002"]
        at.session_state["plan"] = plan
        at.session_state["meta"] = {**at.session_state["meta"], "slots": {"SOC 002": ["SS"]}}
        at.run()
        box = next(e for e in at.expander if e.label.startswith("Get class times for "))
        self.assertTrue(any("SOC 002 is only holding a GE spot" in c.value for c in box.caption))


if __name__ == "__main__":
    unittest.main()
