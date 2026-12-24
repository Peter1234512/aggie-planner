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


def due(title="Midterm 1", day="2027-01-22", **more):
    return dict(dict(id=title, kind="exam", course="MAT 021B", title=title, due=day, hours=6, done=False, steps_done=[]), **more)


def saved(*items, **more):
    return dict(dict(due=dict(items=list(items), per_day=2.0)), **more)


class SayTest(unittest.TestCase):
    def said(self, *items, today=TODAY, **more):
        return [(r["date"].isoformat(), r["what"]) for r in reminders.coming(saved(*items, **more), today)]

    def test_when_to_start_and_the_day_before(self):
        self.assertEqual(self.said(due()), [("2027-01-18", "Start MAT 021B Midterm 1"), ("2027-01-21", "MAT 021B Midterm 1 is tomorrow")])

    def test_finished_started_and_late_work(self):
        self.assertEqual(self.said(due(done=True)), [])
        self.assertEqual(self.said(due(steps_done=[0])), [("2027-01-21", "MAT 021B Midterm 1 is tomorrow")])
        self.assertEqual(self.said(due(day="2027-01-02")), [])
        self.assertEqual(self.said(due(day="2027-01-07")), [("2027-01-06", "MAT 021B Midterm 1 is tomorrow")])

    def test_one_day_of_work_is_one_reminder(self):
        self.assertEqual(self.said(due("Form", kind="other", hours=1, course="")), [("2027-01-21", "Form is due tomorrow")])

    def test_nothing_further_than_four_weeks(self):
        self.assertEqual(self.said(due(day="2027-03-15")), [])

    def test_the_last_day_to_add_a_class(self):
        last = watch.last_add_day("Winter 2027")
        found = reminders.coming(saved(plan=dict(quarters={"Winter 2027": ["MAT 021B"]}),
                                       week=dict(watch=dict(items=[dict(term="Winter 2027", course="STA 035B", crns=[])]))), TODAY)
        self.assertEqual([r["date"] for r in found], [last - dt.timedelta(days=1)])
        self.assertIn("Confirm it with the registrar.", found[0]["more"])
        self.assertIn("You're still watching STA 035B.", found[0]["more"])
        self.assertEqual(self.said(plan=dict(quarters={"Winter 2027": []})), [])

    def test_an_empty_or_new_account(self):
        self.assertEqual(reminders.coming({}, TODAY), [])
        self.assertEqual(reminders.emails(dict(plan="", reminders=True, stop_code="x"), TODAY, APP), {})


class WriteTest(unittest.TestCase):
    def emails(self, plan, on=True):
        return reminders.emails(dict(plan=json.dumps(plan), reminders=on, stop_code="secret-code"), TODAY, APP)

    def test_one_email_a_day_with_everything_in_it(self):
        found = self.emails(saved(due(), due("Paper", "2027-01-22", kind="project", course="UWP 001")))
        self.assertIn("2027-01-21", found)
        message = found["2027-01-21"][1]
        self.assertEqual(message["subject"], "MAT 021B Midterm 1 is tomorrow (+1 more)")
        for part in (message["text"], message["html"]):
            self.assertIn("UWP 001 Paper is due tomorrow", part)
            self.assertIn(f"{APP}/?stop=secret-code", part)
        self.assertEqual(message["headers"], {"List-Unsubscribe": f"<{APP}/?stop=secret-code>"})

    def test_a_title_cannot_add_html_or_a_header(self):
        message = next(iter(self.emails(saved(due('<img src=x onerror="a()">\r\nBcc: x@y.zz'))).values()))[1]
        self.assertNotIn("<img", message["html"])
        self.assertNotRegex(message["subject"], r"[\r\n]")

    def test_off_or_the_sample_student_means_no_email(self):
        self.assertEqual(self.emails(saved(due()), on=False), {})
        self.assertEqual(self.emails(saved(due(), profile=dict(sample=True))), {})

    def test_the_same_plan_says_the_same_thing_tomorrow(self):
        row = dict(plan=json.dumps(saved(due())), reminders=True, stop_code="secret-code")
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

    def plan(self, *items, email=ANA, today=TODAY):
        if email not in self.version:
            accounts.sign_in(self.db, email)
            self.version[email] = 0
        self.version[email] = accounts.save(self.db, email, self.version[email], json.dumps(saved(*items)), "")
        self.refresh(email, today)

    def refresh(self, email=ANA, today=TODAY):
        with self.resend.mail() as post:
            reminders.refresh(self.db, email, post, APP, today)

    def test_emails_follow_the_plan(self):
        self.plan(due())
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])
        calls = len(self.resend.calls)
        self.refresh()
        self.assertEqual(len(self.resend.calls), calls)  # Nothing changed.
        self.plan(due(day="2027-01-25"))
        self.assertEqual(self.resend.days(), ["2027-01-21", "2027-01-24"])
        self.assertIn("Start", next(b for b in self.resend.waiting.values() if b["scheduled_at"].startswith("2027-01-21"))["subject"])
        self.plan(due(day="2027-01-25", done=True))
        self.assertEqual(self.resend.days(), [])
        self.assertFalse([said for said, _ in accounts.waiting(self.db, ANA).values() if said])

    def test_each_student_gets_only_their_own(self):
        self.plan(due())
        self.plan(due("Essay", "2027-01-15", course="UWP 001"), email=BEN)
        self.plan()
        self.assertEqual(self.resend.days(), [])
        self.assertTrue(self.resend.days(BEN))
        self.assertTrue(all(b["to"] == [BEN] and "UWP 001" in b["text"] for b in self.resend.waiting.values()))

    def test_later_days_are_added_on_the_next_visit(self):
        self.plan(due(day="2027-02-10"))
        self.assertEqual(self.resend.days(), [])
        self.refresh(today=dt.date(2027, 1, 20))
        self.assertEqual(self.resend.days(), ["2027-02-06", "2027-02-09"])

    def test_an_email_that_went_out_is_forgotten_not_canceled(self):
        self.plan(due())
        calls = len(self.resend.calls)
        self.refresh(today=dt.date(2027, 1, 19))
        self.assertEqual(len(self.resend.calls), calls)
        self.assertEqual(list(accounts.waiting(self.db, ANA)), ["2027-01-21"])

    def test_turning_it_off_cancels_everything(self):
        self.plan(due())
        accounts.set_reminders(self.db, ANA, False)
        self.refresh()
        self.assertEqual(self.resend.days(), [])
        calls = len(self.resend.calls)
        self.refresh()
        self.assertEqual(len(self.resend.calls), calls)  # Canceled once is enough.
        for _ in range(2):
            accounts.set_reminders(self.db, ANA, True)
            self.refresh()
            self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])
            accounts.set_reminders(self.db, ANA, False)
            self.refresh()
            self.assertEqual(self.resend.days(), [])

    def test_changing_a_date_and_changing_it_back(self):
        for day, days in (("2027-01-22", ["2027-01-18", "2027-01-21"]), ("2027-01-25", ["2027-01-21", "2027-01-24"])) * 2:
            self.plan(due(day=day))
            self.assertEqual(self.resend.days(), days)

    def test_a_lost_answer_does_not_send_twice(self):
        accounts.sign_in(self.db, ANA)
        accounts.save(self.db, ANA, 0, json.dumps(saved(due())), "")
        with mock.patch.object(accounts, "note_waiting", side_effect=OSError), self.assertRaises(OSError):
            self.refresh()
        self.refresh()
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])

    def test_a_full_quota_stops_and_the_next_visit_finishes(self):
        accounts.sign_in(self.db, ANA)
        accounts.save(self.db, ANA, 0, json.dumps(saved(due())), "")
        with self.resend.mail() as post, self.assertRaises(mail.Full):
            real, sent = post.schedule, []

            def one_then_full(*args):
                if sent:
                    self.resend.answers = [FULL]
                sent.append(args)
                return real(*args)

            with mock.patch.object(post, "schedule", one_then_full):
                reminders.refresh(self.db, ANA, post, APP, TODAY)
        self.assertEqual(self.resend.days(), ["2027-01-18"])  # The soonest one made it.
        self.refresh()
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])

    def test_a_busy_or_broken_resend_is_tried_again(self):
        self.resend.answers = [httpx.Response(429, json={"name": "rate_limit_exceeded"}), httpx.Response(500)]
        self.plan(due())
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])

    def test_a_wrong_key_is_not_tried_again(self):
        self.resend.answers = [httpx.Response(401, json={})]
        with self.assertRaises(httpx.HTTPStatusError):
            self.plan(due())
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
        accounts.save(con, ANA, 0, json.dumps(saved(due())), "")
        with mock.patch.dict("os.environ", {sharing.NAME: "postgresql://x@y/z", "RESEND_API_KEY": "re_test", "REMINDERS_FROM": "a@example.com"}), \
                mock.patch.object(mail, "Mail", lambda *_: resend.mail()), \
                mock.patch.object(watch, "now", lambda: dt.datetime.combine(TODAY, dt.time(12))):
            account.soon(ANA, 0)
            account.BOX.timers.pop(ANA).join(10)
        self.assertEqual(resend.days(), ["2027-01-18", "2027-01-21"])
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
        at.session_state["due"] = dict(items=[due()], per_day=2.0, reset=None)
        self.sign_in(at, email)
        return at

    def turn(self, at, on):
        next(t for t in at.toggle if t.key == "w_reminders").set_value(on).run()
        self.assertFalse(at.exception)

    def test_signing_in_schedules_the_emails(self):
        at = self.signed_in()
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])
        self.assertIn("Start MAT 021B Midterm 1", self.said().replace("\\", "").replace("\u2060", ""))
        self.assertTrue(next(t for t in at.toggle if t.key == "w_reminders").value)

    def test_the_switch(self):
        at = self.signed_in()
        self.turn(at, False)
        self.assertEqual(self.resend.days(), [])
        self.turn(at, True)
        self.assertEqual(self.resend.days(), ["2027-01-18", "2027-01-21"])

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
