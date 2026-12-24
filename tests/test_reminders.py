"""Reminder emails: what they say, when they go out, and that Resend always matches the plan. Nothing real is sent."""
import datetime as dt
import json
import threading
import unittest
from unittest import mock

import httpx

from backend import accounts, mail, reminders, watch
from planner_app import account, sharing
from tests.test_accounts import ANA, BEN, AccountCase, Tables

TODAY = dt.date(2027, 1, 6)  # A Wednesday, in the first week of Winter 2027.
APP = "https://planner.example.com"
Mail = mail.Mail  # The real one, which some tests put a stand-in over.


EVE, LATER = "2027-01-14", "2027-04-08"  # The days before the last day to add a class in Winter and in Spring 2027.


def saved(*terms, watching=(), **more):
    """A plan with a class in each of these quarters."""
    return dict(plan=dict(quarters={t: ["MAT 021B"] for t in terms}),
                week=dict(watch=dict(items=[dict(term="Winter 2027", course=c, crns=[]) for c in watching])), **more)


WINTER = saved("Winter 2027")


def far(test):
    """Look far enough ahead to have two emails waiting: Winter's and Spring's."""
    real = reminders.coming
    patch = mock.patch.object(reminders, "coming", lambda plan, today: real(plan, today, 120))
    patch.start()
    test.addCleanup(patch.stop)


class SayTest(unittest.TestCase):
    def days(self, plan, today=TODAY):
        return [r["date"].isoformat() for r in reminders.coming(plan, today)]

    def test_the_last_day_to_add_a_class(self):
        last = watch.last_add_day("Winter 2027")
        found = reminders.coming(saved("Winter 2027", watching=["STA 035B"]), TODAY)
        self.assertEqual([(r["date"], r["what"]) for r in found], [(last - dt.timedelta(days=1), "Tomorrow is the last day to add a Winter 2027 class")])
        self.assertIn("Confirm it with the registrar.", found[0]["more"])
        self.assertIn("You're still watching STA 035B.", found[0]["more"])
        self.assertNotIn("watching", reminders.coming(WINTER, TODAY)[0]["more"])

    def test_only_quarters_the_student_planned_or_watches(self):
        self.assertEqual(self.days(dict(plan=dict(quarters={"Winter 2027": []}))), [])
        self.assertEqual(self.days(saved(watching=["STA 035B"])), [EVE])

    def test_nothing_past_or_further_than_four_weeks(self):
        both = saved("Winter 2027", "Spring 2027")
        self.assertEqual(self.days(both), [EVE])
        self.assertEqual(self.days(both, dt.date.fromisoformat(EVE)), [EVE])
        self.assertEqual(self.days(both, dt.date(2027, 1, 15)), [])

    def test_due_dates_from_an_older_plan_say_nothing(self):
        old = dict(items=[dict(id="a", kind="exam", course="MAT 021B", title="Midterm 1", due="2027-01-22", hours=6, done=False, steps_done=[])])
        self.assertEqual(reminders.coming(dict(due=old), TODAY), [])

    def test_an_empty_or_new_account(self):
        self.assertEqual(reminders.coming({}, TODAY), [])
        self.assertEqual(reminders.emails(dict(plan="", reminders=True, stop_code="x"), TODAY, APP), {})


class WriteTest(unittest.TestCase):
    def emails(self, plan, on=True):
        return reminders.emails(dict(plan=json.dumps(plan), reminders=on, stop_code="secret-code"), TODAY, APP)

    def test_what_the_email_says(self):
        found = self.emails(saved("Winter 2027", watching=["STA 035B"]))
        self.assertEqual(list(found), [EVE])
        message = found[EVE][1]
        self.assertEqual(message["subject"], "Tomorrow is the last day to add a Winter 2027 class")
        for part in (message["text"], message["html"]):
            self.assertIn("Confirm it with the registrar.", part)
            self.assertIn("STA 035B", part)
            self.assertIn(reminders.CALENDAR, part)
            self.assertIn(f"{APP}/schedule", part)
            self.assertIn(f"{APP}/?stop=secret-code", part)
        self.assertEqual(message["headers"], {"List-Unsubscribe": f"<{APP}/?stop=secret-code>"})

    def test_a_course_name_cannot_add_html(self):
        message = self.emails(saved("Winter 2027", watching=['<img src=x onerror="a()">']))[EVE][1]
        self.assertNotIn("<img", message["html"])
        self.assertIn("&lt;img", message["html"])

    def test_off_or_the_sample_student_means_no_email(self):
        self.assertEqual(self.emails(WINTER, on=False), {})
        self.assertEqual(self.emails(saved("Winter 2027", profile=dict(sample=True))), {})

    def test_the_same_plan_says_the_same_thing_tomorrow(self):
        row = dict(plan=json.dumps(WINTER), reminders=True, stop_code="secret-code")
        later = reminders.emails(row, TODAY + dt.timedelta(days=5), APP)
        self.assertEqual({d: s for d, (s, _) in reminders.emails(row, TODAY, APP).items()}, {d: s for d, (s, _) in later.items()})

    def test_eight_in_the_morning_in_davis(self):
        self.assertEqual(reminders._at("2027-01-21").isoformat(), "2027-01-21T08:00:00-08:00")
        self.assertEqual(reminders._at("2027-04-21").isoformat(), "2027-04-21T08:00:00-07:00")


class Resend:
    """A stand-in for Resend: remembers what's waiting, and can run out or break."""

    def __init__(self):
        self.waiting, self.calls, self.once, self.answers = {}, [], {}, []

    def __call__(self, request):
        self.calls.append((request.method, request.url.path))
        if self.answers:
            return self.answers.pop(0)
        if request.url.path.endswith("/cancel"):
            found = self.waiting.pop(request.url.path.split("/")[2], None)
            return httpx.Response(200 if found else 422, json={})
        key, body = request.headers["Idempotency-Key"], json.loads(request.content)
        if key in self.once and self.once[key][1] != body:
            return httpx.Response(409, json={"name": "invalid_idempotent_request"})
        if key not in self.once:
            self.once[key] = f"id-{len(self.once)}", body
            self.waiting[self.once[key][0]] = body
        return httpx.Response(200, json={"id": self.once[key][0]})  # Like the real one, even if that email was canceled.

    def mail(self):
        self.slept = []
        return Mail("re_test", "Planner <reminders@example.com>", transport=httpx.MockTransport(self), sleep=self.slept.append)

    def days(self, email=ANA):
        return sorted(b["scheduled_at"][:10] for b in self.waiting.values() if b["to"] == [email])


FULL = httpx.Response(429, json={"name": "daily_quota_exceeded", "message": "You have reached your daily email sending quota."})


class RefreshTest(Tables):
    def setUp(self):
        super().setUp()
        self.db, self.resend = self.con(), Resend()
        self.version = {}

    def plan(self, plan, email=ANA, today=TODAY):
        if email not in self.version:
            accounts.sign_in(self.db, email)
            self.version[email] = 0
        self.version[email] = accounts.save(self.db, email, self.version[email], json.dumps(plan), "")
        self.refresh(email, today)

    def refresh(self, email=ANA, today=TODAY):
        with self.resend.mail() as post:
            reminders.refresh(self.db, email, post, APP, today)

    def said(self):
        return [b["text"] for b in self.resend.waiting.values()]

    def test_emails_follow_the_plan(self):
        far(self)
        self.plan(WINTER)
        self.assertEqual(self.resend.days(), [EVE])
        calls = len(self.resend.calls)
        self.refresh()
        self.assertEqual(len(self.resend.calls), calls)  # Nothing changed.
        self.plan(saved("Winter 2027", watching=["STA 035B"]))
        self.assertEqual(self.resend.days(), [EVE])  # Replaced, not doubled.
        self.assertIn("STA 035B", self.said()[0])
        self.plan(saved("Spring 2027"))
        self.assertEqual(self.resend.days(), [LATER])
        self.plan(saved())
        self.assertEqual(self.resend.days(), [])
        self.assertFalse([said for said, _ in accounts.waiting(self.db, ANA).values() if said])

    def test_each_student_gets_only_their_own(self):
        self.plan(saved("Winter 2027", watching=["STA 035B"]))
        self.plan(saved("Winter 2027", watching=["UWP 001"]), email=BEN)
        self.plan(saved())
        self.assertEqual(self.resend.days(), [])
        self.assertTrue(self.resend.days(BEN))
        self.assertTrue(all(b["to"] == [BEN] and "UWP 001" in b["text"] for b in self.resend.waiting.values()))

    def test_later_days_are_added_on_the_next_visit(self):
        self.plan(saved("Spring 2027"))
        self.assertEqual(self.resend.days(), [])
        self.refresh(today=dt.date(2027, 3, 20))
        self.assertEqual(self.resend.days(), [LATER])

    def test_an_email_that_went_out_is_forgotten_not_canceled(self):
        far(self)
        self.plan(saved("Winter 2027", "Spring 2027"))
        calls = len(self.resend.calls)
        self.refresh(today=dt.date(2027, 1, 15))
        self.assertEqual(len(self.resend.calls), calls)
        self.assertEqual(list(accounts.waiting(self.db, ANA)), [LATER])

    def test_turning_it_off_cancels_everything(self):
        self.plan(WINTER)
        accounts.set_reminders(self.db, ANA, False)
        self.refresh()
        self.assertEqual(self.resend.days(), [])
        calls = len(self.resend.calls)
        self.refresh()
        self.assertEqual(len(self.resend.calls), calls)  # Canceled once is enough.
        for _ in range(2):
            accounts.set_reminders(self.db, ANA, True)
            self.refresh()
            self.assertEqual(self.resend.days(), [EVE])
            accounts.set_reminders(self.db, ANA, False)
            self.refresh()
            self.assertEqual(self.resend.days(), [])

    def test_changing_the_plan_and_changing_it_back(self):
        for watching in ((), ("STA 035B",)) * 2:
            self.plan(saved("Winter 2027", watching=watching))
            self.assertEqual((self.resend.days(), "STA 035B" in self.said()[0]), ([EVE], bool(watching)))

    def test_a_lost_answer_does_not_send_twice(self):
        accounts.sign_in(self.db, ANA)
        accounts.save(self.db, ANA, 0, json.dumps(WINTER), "")
        with mock.patch.object(accounts, "note_waiting", side_effect=OSError), self.assertRaises(OSError):
            self.refresh()
        self.refresh()
        self.assertEqual(self.resend.days(), [EVE])

    def test_a_full_quota_stops_and_the_next_visit_finishes(self):
        far(self)
        accounts.sign_in(self.db, ANA)
        accounts.save(self.db, ANA, 0, json.dumps(saved("Winter 2027", "Spring 2027")), "")
        with self.resend.mail() as post, self.assertRaises(mail.Full):
            real, sent = post.schedule, []

            def one_then_full(*args):
                if sent:
                    self.resend.answers = [FULL]
                sent.append(args)
                return real(*args)

            with mock.patch.object(post, "schedule", one_then_full):
                reminders.refresh(self.db, ANA, post, APP, TODAY)
        self.assertEqual(self.resend.days(), [EVE])  # The soonest one made it.
        self.refresh()
        self.assertEqual(self.resend.days(), [EVE, LATER])

    def test_a_busy_or_broken_resend_is_tried_again(self):
        self.resend.answers = [httpx.Response(429, json={"name": "rate_limit_exceeded"}), httpx.Response(500)]
        self.plan(WINTER)
        self.assertEqual(self.resend.days(), [EVE])

    def test_a_wrong_key_is_not_tried_again(self):
        self.resend.answers = [httpx.Response(401, json={})]
        with self.assertRaises(httpx.HTTPStatusError):
            self.plan(WINTER)
        self.assertEqual(len(self.resend.calls), 1)


class TimerTest(Tables):
    """The wait before Resend hears about a change, with the real timer."""

    def test_ten_changes_are_one_update(self):
        ran, done = [], threading.Event()
        with mock.patch.dict("os.environ", {sharing.NAME: "postgresql://x@y/z", "RESEND_API_KEY": "re_test", "REMINDERS_FROM": "a@example.com"}), \
                mock.patch.object(account, "_refresh", lambda *a: (ran.append(a[0]), done.set())), mock.patch.object(account, "WAIT", 0.3):
            for _ in range(10):
                account.soon(ANA)
            self.assertEqual(ran, [])
            self.assertTrue(done.wait(5))
            account.BOX.timers.pop(ANA).join(5)
        self.assertEqual(ran, [ANA])

    def test_it_reaches_resend_and_the_database(self):
        con, resend = self.con(), Resend()
        accounts.sign_in(con, ANA)
        accounts.save(con, ANA, 0, json.dumps(WINTER), "")
        with mock.patch.dict("os.environ", {sharing.NAME: "postgresql://x@y/z", "RESEND_API_KEY": "re_test", "REMINDERS_FROM": "a@example.com"}), \
                mock.patch.object(mail, "Mail", lambda *_: resend.mail()), \
                mock.patch.object(watch, "now", lambda: dt.datetime.combine(TODAY, dt.time(12))):
            account.soon(ANA, 0)
            account.BOX.timers.pop(ANA).join(10)
        self.assertEqual(resend.days(), [EVE])
        self.assertIsNone(account.BOX.trouble.pop(ANA))


class BellTest(AccountCase):
    """The panel, the switch and the link in an email, with the stand-in for Resend behind them."""

    def setUp(self):
        super().setUp()
        self.resend = Resend()
        for patch in (mock.patch.dict("os.environ", {"RESEND_API_KEY": "re_test", "REMINDERS_FROM": "Planner <reminders@example.com>", "APP_URL": APP}),
                      mock.patch.object(mail, "Mail", lambda *_: self.resend.mail()),
                      mock.patch.object(watch, "now", lambda: dt.datetime.combine(TODAY, dt.time(12)))):
            patch.start()
            self.addCleanup(patch.stop)
        self.soon.side_effect = lambda email, wait=None: account._refresh(email, account.sender(), sharing.url(), account.app_url())
        self.addCleanup(account.BOX.trouble.clear)

    def signed_in(self, email=ANA):
        at = self.visitor("MAT 021A")
        at.session_state["plan"] = {**at.session_state["plan"], "quarters": {"Winter 2027": ["MAT 021B"]}}
        self.sign_in(at, email)
        return at

    def turn(self, at, on):
        next(t for t in at.toggle if t.key == "w_reminders").set_value(on).run()
        self.assertFalse(at.exception)

    def test_signing_in_schedules_the_emails(self):
        at = self.signed_in()
        self.assertEqual(self.resend.days(), [EVE])
        said = self.said().replace("\\", "").replace("\u2060", "")
        self.assertIn("Tomorrow is the last day to add a Winter 2027 class. That's Fri, Jan 15,", said)
        self.assertIn("Confirm it with the registrar.", said)
        self.assertTrue(next(t for t in at.toggle if t.key == "w_reminders").value)

    def test_the_switch(self):
        at = self.signed_in()
        self.turn(at, False)
        self.assertEqual(self.resend.days(), [])
        self.turn(at, True)
        self.assertEqual(self.resend.days(), [EVE])

    def test_the_link_in_the_email_stops_them_without_signing_in(self):
        self.signed_in()
        self.signed_in(BEN)
        con = self.con()
        code = accounts.get(con, ANA)["stop_code"]
        con.close()
        at = self.visitor()
        at.query_params["stop"] = code
        at.run()
        self.assertEqual(self.title(at), "Reminder emails")
        self.assertTrue(self.resend.days())  # Opening the link isn't enough: some mail programs open links by themselves.
        self.assertNotIn(ANA, self.said().replace("\\", "").replace("\u2060", ""))
        self.click(at, "stop_emails")
        self.assertEqual(self.resend.days(), [])
        self.assertTrue(self.resend.days(BEN))
        self.assertIn("are off", at.success[0].value)

    def test_a_made_up_link(self):
        at = self.visitor()
        at.query_params["stop"] = "made-up"
        at.run()
        self.assertFalse(at.exception or [b for b in at.button if b.key == "stop_emails"])

    def test_deleting_the_account_cancels_the_emails(self):
        at = self.signed_in()
        self.click(at, "account_delete")
        self.click(at, "account_delete_yes")
        self.assertEqual((self.resend.days(), self.saved(ANA)), ([], None))

    def test_a_full_quota_is_said(self):
        self.resend.answers = [FULL]
        self.signed_in().run()
        self.assertIn(account.FULL, self.said())

    def test_resend_being_down_keeps_the_account(self):
        at = self.signed_in()
        self.resend.answers = [httpx.Response(401, json={})]
        self.click(at, "account_delete")
        self.click(at, "account_delete_yes")
        self.assertEqual(self.saved(ANA), ["MAT 021A"])  # Deleting now would leave emails nobody could stop.

    def test_before_email_is_set_up(self):
        with mock.patch.dict("os.environ", {"RESEND_API_KEY": ""}):
            at = self.signed_in()
            self.assertFalse([t for t in at.toggle if t.key == "w_reminders"])
            self.assertIn("aren't switched on yet", self.said())
        self.assertEqual(self.resend.calls, [])


if __name__ == "__main__":
    unittest.main()
