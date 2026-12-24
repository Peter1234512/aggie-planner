"""Accounts: one plan for each email, saved as the student works, and never mixed up or replaced without asking.

The SQL runs on SQLite here. Set TEST_DATABASE_URL to an empty test database to run it on a real Postgres:
its accounts, reminder_emails and shared_course_ratings tables are deleted.
"""
import json
import unittest
from unittest import mock

from backend import accounts, shared_ratings as shared
from planner_app import account, sharing, state
from tests.test_shared_ratings import REAL, AppCase, Table, connect_for_real

ANA, BEN = "ana@ucdavis.edu", "ben@ucdavis.edu"


class Tables(Table):
    def setUp(self):
        super().setUp()
        if REAL:
            with connect_for_real(REAL) as con:
                con.execute("DROP TABLE IF EXISTS accounts, reminder_emails")

    def con(self):
        con = self.open("test")
        accounts.set_up(con)
        shared.set_up(con)
        return con


class RowTest(Tables):
    def test_an_email_is_checked_and_tidied(self):
        for typed, email in (("  Ana@UCDavis.edu ", ANA), ("a.b+c@mail.example.co", "a.b+c@mail.example.co"),
                             ("ana@\u2060ucdavis.edu", ANA)):  # Copied from our own page.
            self.assertEqual(accounts.tidy(typed), email)
        for wrong in ("", None, "ana", "ana@", "@ucdavis.edu", "ana@ucdavis", "ana@@ucdavis.edu", "a b@ucdavis.edu", "ana@ucdavis..edu",
                      ".ana@ucdavis.edu", "a..b@ucdavis.edu", "ana@ucdavis.edu\nbcc:x@y.zz", "ana@ucdavis.edu, ben@ucdavis.edu", "<b>@ucdavis.edu",
                      "a" * 250 + "@ucdavis.edu"):
            self.assertEqual(accounts.tidy(wrong), "", wrong)

    def test_each_email_has_its_own_plan(self):
        con = self.con()
        self.assertEqual([accounts.sign_in(con, e)[1] for e in (ANA, BEN, ANA)], [True, True, False])
        self.assertEqual(accounts.save(con, ANA, 0, "Ana's plan", ""), 1)
        self.assertEqual(accounts.get(con, ANA)["plan"], "Ana's plan")
        self.assertEqual(accounts.get(con, BEN)["plan"], "")
        self.assertIsNone(accounts.get(con, "someone@ucdavis.edu"))
        accounts.delete(con, ANA)
        self.assertIsNone(accounts.get(con, ANA))
        self.assertEqual(accounts.get(con, BEN)["email"], BEN)

    def test_an_older_copy_never_replaces_a_newer_one(self):
        con = self.con()
        accounts.sign_in(con, ANA)
        self.assertEqual(accounts.save(con, ANA, 0, "first", ""), 1)
        self.assertIsNone(accounts.save(con, ANA, 0, "from an old tab", ""))
        self.assertEqual(accounts.get(con, ANA)["plan"], "first")

    def test_the_link_in_an_email_finds_only_that_account(self):
        con = self.con()
        codes = {accounts.sign_in(con, e)[0]["stop_code"]: e for e in (ANA, BEN)}
        self.assertEqual(len(codes), 2)
        self.assertEqual({accounts.by_stop_code(con, c)["email"] for c in codes}, {ANA, BEN})
        self.assertIsNone(accounts.by_stop_code(con, "guess"))
        self.assertEqual(accounts.hint(ANA), "a•••@ucdavis.edu")


class AccountCase(Tables, AppCase):
    def setUp(self):
        super().setUp()
        soon = mock.patch.object(account, "soon")
        self.soon = soon.start()
        self.addCleanup(soon.stop)

    def visitor(self, *history):
        """A new browser, with these classes already typed in."""
        at = self.start(history)
        if not history:
            at.session_state["profile"] = dict(state.DEFAULT_PROFILE)
            at.run()
        return at

    def sign_in(self, at, email):
        next(t for t in at.text_input if t.key == "w_account_email").set_value(email)
        self.click(at, "account_go")

    def click(self, at, key):
        next(b for b in at.button if b.key == key).click().run()
        self.assertFalse(at.exception)

    def saved(self, email):
        con = self.con()
        row = accounts.get(con, email)
        con.close()
        return row and [h["course"] for h in json.loads(row["plan"] or "{}").get("plan", {}).get("history", [])]

    def taken(self, at):
        return [h["course"] for h in at.session_state["plan"]["history"]]

    def add(self, at, *codes):
        plan = at.session_state["plan"]
        at.session_state["plan"] = {**plan, "history": plan["history"] + [dict(course=c, status="completed", grade="A", term="Spring 2026") for c in codes]}
        at.run()
        self.assertFalse(at.exception)

    def title(self, at):
        return at.title[0].value


class SignInTest(AccountCase):
    def test_signing_in_saves_the_plan_and_every_change_after(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, " Ana@ucdavis.edu")
        self.assertEqual(self.saved(ANA), ["MAT 021A"])
        self.assertIn("This is a new account, so check the spelling.", at.toast[0].value)
        self.add(at, "ECS 032A")
        self.assertEqual(self.saved(ANA), ["MAT 021A", "ECS 032A"])
        opened = len(self.opened)
        at.run()
        self.assertEqual(len(self.opened), opened)  # Nothing changed, so the database is left alone.

    def test_two_students_never_share_a_plan(self):
        ana, ben = self.visitor("MAT 021A"), self.visitor("ECN 001A")
        self.sign_in(ana, ANA)
        self.sign_in(ben, BEN)
        self.add(ana, "ECS 032A")
        self.add(ben, "ECN 001B")
        self.assertEqual((self.saved(ANA), self.saved(BEN)), (["MAT 021A", "ECS 032A"], ["ECN 001A", "ECN 001B"]))
        phone = self.visitor()
        self.sign_in(phone, BEN)
        self.assertEqual(self.taken(phone), ["ECN 001A", "ECN 001B"])

    def test_the_next_person_on_a_shared_computer_starts_clean(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.click(at, "account_out")
        self.assertIsNone(at.session_state["account"])
        self.assertFalse(state.DEFAULT_PROFILE["ready"] or at.session_state["profile"]["ready"] or self.taken(at))
        self.sign_in(at, BEN)
        self.assertEqual((self.saved(ANA), self.saved(BEN)), (["MAT 021A"], []))

    def test_a_wrong_email_says_so(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, "ana@ucdavis")
        self.assertIn("Type your full email", at.error[0].value)
        self.assertIsNone(at.session_state["account"])

    def test_too_many_sign_ins(self):
        at = self.visitor("MAT 021A")
        with mock.patch.object(account, "TRIES", 1):
            self.sign_in(at, "one@ucdavis.edu")
            self.click(at, "account_out")
            self.sign_in(at, "two@ucdavis.edu")
        self.assertIn("a lot of sign-ins", at.error[0].value)

    def test_it_says_anyone_can_open_it(self):
        self.assertIn("anyone who types your email can open your plan", "\n".join(c.value for c in self.visitor().caption))

    def test_no_bell_without_a_database(self):
        with mock.patch.dict("os.environ", {sharing.NAME: ""}):
            at = self.visitor("MAT 021A")
            self.assertFalse([t for t in at.text_input if t.key == "w_account_email"])


class ChoosingTest(AccountCase):
    def two_plans(self):
        first, second = self.visitor("MAT 021A"), self.visitor("ECN 001A")
        self.sign_in(first, ANA)
        self.sign_in(second, ANA)
        self.assertEqual(self.title(second), "Which plan do you want to keep?")
        self.assertEqual(self.saved(ANA), ["MAT 021A"])  # Nothing is replaced before they pick.
        return first, second

    def test_nothing_else_is_open_while_they_pick(self):
        _, at = self.two_plans()
        self.assertFalse([t for t in at.text_input if t.key == "w_account_email"])

    def test_open_the_saved_one(self):
        _, at = self.two_plans()
        self.click(at, "choose_theirs")
        self.assertEqual((self.taken(at), self.saved(ANA)), (["MAT 021A"], ["MAT 021A"]))

    def test_keep_this_one(self):
        _, at = self.two_plans()
        self.click(at, "choose_here")
        self.assertEqual((self.taken(at), self.saved(ANA)), (["ECN 001A"], ["ECN 001A"]))

    def test_the_same_plan_from_before_due_dates_was_removed_asks_nothing(self):
        self.sign_in(self.visitor("MAT 021A"), ANA)
        con = self.con()
        row = accounts.get(con, ANA)
        old = {**json.loads(row["plan"]), "due": {"items": [], "per_day": 2.0, "reset": None}}
        accounts.save(con, ANA, row["version"], json.dumps(old), row["share"])
        con.close()
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.assertFalse(at.session_state["choose"] if "choose" in at.session_state else None)
        self.assertEqual(at.session_state["account"]["email"], ANA)

    def test_pick_neither(self):
        _, at = self.two_plans()
        self.click(at, "choose_neither")
        self.assertIsNone(at.session_state["account"])
        self.assertEqual((self.taken(at), self.saved(ANA)), (["ECN 001A"], ["MAT 021A"]))

    def test_two_devices_at_once(self):
        first, second = self.visitor("MAT 021A"), self.visitor()
        self.sign_in(first, ANA)
        self.sign_in(second, ANA)
        self.add(first, "ECS 032A")
        self.add(second, "SOC 001")
        self.assertEqual(self.title(second), "Which plan do you want to keep?")
        self.assertEqual(self.saved(ANA), ["MAT 021A", "ECS 032A"])
        self.click(second, "choose_here")
        self.assertEqual(self.saved(ANA), ["MAT 021A", "SOC 001"])
        first.run()
        self.assertEqual(self.taken(first), ["MAT 021A", "ECS 032A"])  # Nothing changed there, so it isn't bothered yet.

    def test_the_same_plan_twice_asks_nothing(self):
        first, second = self.visitor("MAT 021A"), self.visitor("MAT 021A")
        self.sign_in(first, ANA)
        self.sign_in(second, ANA)
        self.assertEqual(second.session_state["account"]["email"], ANA)


class SampleTest(AccountCase):
    def test_the_sample_student_is_never_saved(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.press("Try a sample student")
        self.press("Show the sample")
        at.run()
        self.assertEqual(self.saved(ANA), ["MAT 021A"])
        self.assertFalse([b for b in at.button if b.key == "start_over_menu"])  # It would clear the account.
        self.click(at, "back_to_mine")
        self.assertEqual((self.taken(at), self.saved(ANA)), (["MAT 021A"], ["MAT 021A"]))

    def test_signing_in_from_the_sample(self):
        at = self.visitor()
        self.press("Try a sample student")
        self.assertTrue(at.session_state["profile"]["sample"])
        self.sign_in(at, ANA)
        self.assertFalse(at.session_state["profile"]["sample"])
        self.assertEqual((self.taken(at), self.saved(ANA)), ([], []))

    def test_start_over_clears_the_account_too(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.click(at, "start_over_menu")
        self.assertIn("and from your account", self.said())
        self.press("Yes, start over")
        self.assertEqual((self.saved(ANA), at.session_state["account"]["email"]), ([], ANA))


class DownTest(AccountCase):
    def test_nothing_is_lost_while_the_database_is_down(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.down = True
        self.add(at, "ECS 032A")
        self.assertIn(account.DOWN, self.said())
        self.assertIsNotNone(at.session_state["account"])
        self.click(at, "account_out")  # Signing out now would lose the change, so it asks.
        self.assertEqual(at.session_state["account"]["email"], ANA)
        self.assertIn("If you sign out now, you lose them.", self.said())
        self.down, sharing.BOX.down_until = False, 0
        at.run()
        self.assertEqual(self.saved(ANA), ["MAT 021A", "ECS 032A"])

    def test_signing_in_says_it_cannot(self):
        at = self.visitor("MAT 021A")
        self.down = True
        self.sign_in(at, ANA)
        self.assertIn("We couldn't reach the accounts", at.error[0].value)
        self.assertEqual(self.taken(at), ["MAT 021A"])


class RefreshTest(AccountCase):
    """What a browser that was signed in gets back after a refresh (device._restore)."""

    def refresh(self, kept, *history):
        at = self.visitor(*history)
        ss = {k: at.session_state[k] for k in ("profile", "plan", "kept", "locks", "week", "meta", "due", "ge_likes", "before", "revision", "restored")}
        with mock.patch.object(account.st, "session_state", _Session(ss)) as now:
            account.restore(json.dumps(kept) if isinstance(kept, dict) else kept)
        return now

    def account_with(self, *codes):
        at = self.visitor(*codes)
        self.sign_in(at, ANA)
        return at.session_state["account"]["version"]

    def test_the_accounts_newer_plan_opens(self):
        self.account_with("MAT 021A", "ECS 032A")
        now = self.refresh(dict(email=ANA, version=0, clean=True), "MAT 021A")
        self.assertEqual([h["course"] for h in now.plan["history"]], ["MAT 021A", "ECS 032A"])
        self.assertEqual(now.account["email"], ANA)

    def test_changes_that_never_reached_the_account_are_kept(self):
        version = self.account_with("MAT 021A")
        now = self.refresh(dict(email=ANA, version=version, clean=False), "MAT 021A", "ECS 032A")
        self.assertEqual([h["course"] for h in now.plan["history"]], ["MAT 021A", "ECS 032A"])
        self.assertIsNone(now.account["content"])  # So the next run saves them.

    def test_changes_in_both_places_ask(self):
        self.account_with("MAT 021A", "SOC 001")
        now = self.refresh(dict(email=ANA, version=0, clean=False), "MAT 021A", "ECS 032A")
        self.assertEqual(now.choose["why"], "changed")

    def test_a_deleted_account(self):
        self.con().close()
        now = self.refresh(dict(email=ANA, version=3, clean=True), "MAT 021A")
        self.assertIsNone(now.get("account"))
        self.assertEqual([h["course"] for h in now.plan["history"]], ["MAT 021A"])

    def test_the_database_is_down(self):
        at = self.visitor("MAT 021A")
        del at
        self.down = True
        now = self.refresh(dict(email=ANA, version=3, clean=False), "MAT 021A")
        self.assertEqual((now.account["email"], now.account["note"], now.account["content"]), (ANA, account.DOWN, None))

    def test_damaged_or_made_up_values(self):
        for bad in ("", None, "x", "[]", "{}", {"email": "not one", "version": 1, "clean": True}, {"email": ANA, "version": "x", "clean": True}):
            self.assertIsNone(self.refresh(bad, "MAT 021A").get("account"), bad)


class _Session(dict):
    """st.session_state outside the app."""
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class SharedRatingsTest(AccountCase):
    def test_a_student_counts_once_on_two_devices(self):
        first = self.start(("MAT 021A",))
        self.share()
        self.rate("MAT 021A", 4)
        self.sign_in(first, ANA)
        second = self.start(("MAT 021A",))
        self.share()
        self.rate("MAT 021A", 2)
        self.assertEqual(len(self.rows()), 2)
        self.sign_in(second, ANA)
        self.click(second, "choose_theirs")
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])
        self.assertEqual(sharing.everyone(), [("MAT 021A", "Spring 2026", 4, True, 1)])  # The page everyone sees, right away.
        self.assertEqual(second.session_state["share"]["id"], first.session_state["share"]["id"])

    def test_a_rating_is_listed_only_if_the_student_said_so(self):
        """Someone who agreed to averages only, on one device, still has only that after signing in on another."""
        first = self.start(("MAT 021A",))
        self.share()
        self.rate("MAT 021A", 4)
        first.session_state["share"] = {**first.session_state["share"], "open": False}
        first.run()
        self.sign_in(first, ANA)
        second = self.visitor()
        self.sign_in(second, ANA)
        self.assertEqual((second.session_state["share"]["open"], sharing.everyone()), (False, [("MAT 021A", "Spring 2026", 4, False, 1)]))

    def test_the_next_person_does_not_inherit_the_first_ones_ratings(self):
        at = self.start(("MAT 021A",))
        self.share()
        self.rate("MAT 021A", 4)
        self.sign_in(at, ANA)
        self.click(at, "account_out")
        self.assertEqual(at.session_state["share"], dict(id=None, **sharing.NOTHING))
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])  # Ana still shares hers.
        self.sign_in(at, ANA)
        self.go("ratings")
        self.assertTrue(self.toggle().value)


class DeleteTest(AccountCase):
    def test_deleting_removes_the_row_and_keeps_the_screen(self):
        at = self.visitor("MAT 021A")
        self.sign_in(at, ANA)
        self.click(at, "account_delete")
        self.click(at, "account_delete_yes")
        self.assertIsNone(self.saved(ANA))
        self.assertIsNone(at.session_state["account"])
        self.assertEqual(self.taken(at), ["MAT 021A"])

    def test_deleted_on_another_device(self):
        first, second = self.visitor("MAT 021A"), self.visitor()
        self.sign_in(first, ANA)
        self.sign_in(second, ANA)
        self.click(first, "account_delete")
        self.click(first, "account_delete_yes")
        self.add(second, "ECS 032A")
        self.assertIsNone(second.session_state["account"])
        self.assertEqual(self.taken(second), ["MAT 021A", "ECS 032A"])
        self.assertIsNone(self.saved(ANA))


if __name__ == "__main__":
    unittest.main()
