"""The schedule email: what it says, that it's sent once after signing up, and that asking again works. Nothing real is sent."""
import datetime as dt
import json
import re
import threading
import unittest
from unittest import mock

import httpx

from backend import accounts, mail, watch
from planner_app import account, schedule_email, sharing
from tests.test_accounts import ANA, BEN, AccountCase, Tables

TODAY = dt.date(2027, 1, 6)  # A Wednesday, in the first week of Winter 2027.
APP = "https://planner.example.com"
Mail = mail.Mail  # The real one, which some tests put a stand-in over.
MONTHS = r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.? \d"


def saved(quarters, profile=None, **week):
    return json.dumps(dict(profile=profile or {}, plan=dict(quarters=quarters), week=week))


PLAN = saved({"Fall 2026": ["SOC 001"], "Winter 2027": ["MAT 021B", "STA 035B", "ECS 032B"], "Fall 2027": ["MAT 022A"]})


class WriteTest(unittest.TestCase):
    def write(self, plan, today=TODAY):
        return schedule_email.write(plan, APP, f"{APP}/?stop=secret-code", today)

    def test_every_quarter_ahead_with_the_times_we_know(self):
        rows = schedule_email.quarters(json.loads(PLAN), TODAY)
        self.assertEqual([(r["term"], [c["code"] for c in r["classes"]]) for r in rows],
                         [("Winter 2027", ["MAT 021B", "STA 035B", "ECS 032B"]), ("Fall 2027", ["MAT 022A"])])  # Fall 2026 is over.
        math, stats, untimed = rows[0]["classes"]
        self.assertEqual(math["title"], "Calculus")
        self.assertRegex(math["times"][0], r"^Lecture Mon, Wed, Fri \d+(:\d\d)?[ap]m–\d+(:\d\d)?[ap]m, [A-Z]+ \d+$")
        self.assertNotIn("Room not listed", " ".join(stats["times"]))
        self.assertEqual(untimed["times"], ["No times yet"])
        self.assertEqual((rows[1]["note"], rows[1]["classes"][0]["times"]), ("", []))
        self.assertGreater(rows[0]["units"], 8)

    def test_what_the_email_says(self):
        message = self.write(PLAN)
        self.assertEqual(message["subject"], "Your course schedule")
        for part in (message["text"], message["html"]):
            for wanted in ("Winter 2027", "MAT 021B", "Calculus", "Lecture Mon, Wed, Fri", "Fall 2027", "MAT 022A", "confirm your plan with an advisor",
                           f"{APP}/schedule", f"{APP}/?stop=secret-code"):
                self.assertIn(wanted, part)
        self.assertEqual(message["headers"], {"List-Unsubscribe": f"<{APP}/?stop=secret-code>"})
        self.assertNotIn("scheduled_at", message)

    def test_no_dates_or_deadlines(self):
        message = self.write(PLAN)
        for part in (message["subject"], message["text"], message["html"]):
            self.assertIsNone(re.search(MONTHS, part))
            self.assertNotIn("last day", part)

    def test_the_option_picked_on_weekly_schedule(self):
        times = {json.dumps(schedule_email.quarters(json.loads(saved({"Winter 2027": ["MAT 021B", "STA 035B"]}, picks={"Winter 2027": n})), TODAY)[0]["classes"])
                 for n in range(3)}
        self.assertEqual(len(times), 3)

    def test_typed_in_times_and_classes_that_overlap(self):
        same = [dict(id="A01", meetings=[dict(kind="Lecture", days=[0, 2], start=600, end=650)])]
        custom = {"Fall 2027": {"MAT 022A": same}}
        row = schedule_email.quarters(json.loads(saved({"Fall 2027": ["MAT 022A"]}, custom=custom)), TODAY)[0]
        self.assertEqual(row["classes"][0]["times"], ["Lecture Mon, Wed 10am–10:50am"])
        custom["Fall 2027"]["ECN 001A"] = same
        row = schedule_email.quarters(json.loads(saved({"Fall 2027": ["MAT 022A", "ECN 001A"]}, custom=custom)), TODAY)[0]
        self.assertIn("These classes overlap", row["note"])
        self.assertEqual([c["times"] for c in row["classes"]], [[], []])

    def test_typed_words_cannot_add_html(self):
        custom = {"Fall 2027": {"MAT 022A": [dict(id="A01", meetings=[dict(kind="<img src=x>", days=[0], start=600, end=650)])]}}
        message = self.write(saved({"Fall 2027": ["MAT 022A"]}, custom=custom))
        self.assertNotIn("<img", message["html"])
        self.assertIn("&lt;img", message["html"])

    def test_nothing_to_send(self):
        for plan in ("", "{}", saved({}), saved({"Winter 2027": []}), saved({"Fall 2026": ["SOC 001"]}), saved({"Winter 2027": ["MAT 021B"]}, dict(sample=True))):
            self.assertIsNone(self.write(plan), plan)


class Resend:
    """A stand-in for Resend: remembers what was sent, and can run out or break."""

    def __init__(self):
        self.sent, self.calls, self.once, self.answers = [], 0, {}, []

    def __call__(self, request):
        self.calls += 1
        if self.answers:
            return self.answers.pop(0)
        key, body = request.headers["Idempotency-Key"], json.loads(request.content)
        if key in self.once and self.once[key][1] != body:
            return httpx.Response(409, json={"name": "invalid_idempotent_request"})
        if key not in self.once:
            self.once[key] = f"id-{len(self.once)}", body
            self.sent.append(body)
        return httpx.Response(200, json={"id": self.once[key][0]})

    def mail(self):
        return Mail("re_test", "Planner <hello@example.com>", transport=httpx.MockTransport(self), sleep=lambda _: None)

    def to(self, email=ANA):
        return [b["text"] for b in self.sent if b["to"] == [email]]


FULL = httpx.Response(429, json={"name": "daily_quota_exceeded", "message": "You have reached your daily email sending quota."})
KEYS = {"RESEND_API_KEY": "re_test", "REMINDERS_FROM": "Planner <hello@example.com>", "APP_URL": APP}


class Sending:
    """Adds the stand-in for Resend, on a fixed day, to a test case with a database."""

    def setUp(self):
        super().setUp()
        self.resend = Resend()
        for patch in (mock.patch.dict("os.environ", KEYS), mock.patch.object(mail, "Mail", lambda *_: self.resend.mail()),
                      mock.patch.object(account, "BOX", account._Box()),
                      mock.patch.object(watch, "now", lambda: dt.datetime.combine(TODAY, dt.time(12)))):
            patch.start()
            self.addCleanup(patch.stop)


class SendTest(Sending, Tables):
    def setUp(self):
        super().setUp()
        address = mock.patch.dict("os.environ", {sharing.NAME: "postgresql://x@y/z"})
        address.start()
        self.addCleanup(address.stop)
        self.db, self.version = self.con(), {}

    def plan(self, plan=PLAN, email=ANA):
        accounts.sign_in(self.db, email)
        self.version[email] = accounts.save(self.db, email, self.version.get(email, 0), plan, "")

    def send(self, email=ANA, again=False):
        return account._send(email, account.sender(), sharing.url(), account.app_url(), again)

    def test_once_after_signing_up(self):
        self.plan(saved({}))
        self.assertIsNone(self.send())
        self.assertEqual(self.resend.to(), [])  # Nothing planned yet, so it waits for a plan.
        self.plan()
        self.assertIsNone(self.send())
        self.assertIn("MAT 021B", self.resend.to()[0])
        self.plan(saved({"Fall 2027": ["MAT 022A"]}))
        self.assertIsNone(self.send())
        self.assertEqual(len(self.resend.to()), 1)

    def test_asking_again_sends_it_again(self):
        self.plan()
        self.send()
        for _ in range(2):  # The same schedule twice is fine too.
            self.assertIsNone(self.send(again=True))
        self.assertEqual(len(self.resend.to()), 3)
        self.plan(saved({"Fall 2027": ["MAT 022A"]}))
        self.send(again=True)
        self.assertNotIn("MAT 021B", self.resend.to()[-1])
        self.plan(saved({}))
        self.assertEqual(self.send(again=True), account.NOTHING)

    def test_a_limit_for_each_address(self):
        self.plan()
        self.plan(email=BEN)
        self.assertEqual([self.send(again=True) for _ in range(account.MOST + 2)], [None] * account.MOST + [account.ENOUGH] * 2)
        self.assertEqual(len(self.resend.to()), account.MOST)
        self.assertIsNone(self.send(BEN))

    def test_each_student_gets_only_their_own(self):
        self.plan()
        self.plan(saved({"Fall 2027": ["ECN 001A"]}), BEN)
        self.send(BEN)
        self.send()
        self.assertEqual([("ECN 001A" in t, "MAT 021B" in t) for t in self.resend.to(BEN) + self.resend.to()], [(True, False), (False, True)])

    def test_an_account_from_before_gets_one(self):
        self.plan()
        self.db.execute("INSERT INTO reminder_emails (email, day, said, resend_id) VALUES (%s, '2027-01-14', 'old', 'old-id')", (ANA,))
        self.db.commit()
        self.send()
        self.assertEqual(len(self.resend.to()), 1)

    def test_no_email_when_they_are_off(self):
        self.plan()
        accounts.set_emails(self.db, ANA, False)
        self.send()
        self.assertEqual(self.send(again=True), account.OFF)
        self.assertEqual(self.resend.calls, 0)

    def test_a_lost_answer_does_not_send_twice(self):
        self.plan()
        with mock.patch.object(accounts, "note_sent", side_effect=OSError):
            self.assertEqual(self.send(), account.UNSENT)
        self.assertIsNone(self.send())
        self.assertEqual(len(self.resend.to()), 1)

    def test_a_full_quota_is_tried_on_the_next_visit(self):
        self.plan()
        self.resend.answers = [FULL]
        self.assertEqual(self.send(), account.FULL)
        self.assertIsNone(self.send())
        self.assertEqual(len(self.resend.to()), 1)

    def test_a_busy_resend_is_tried_again_and_a_wrong_key_is_not(self):
        self.plan()
        self.resend.answers = [httpx.Response(429, json={"name": "rate_limit_exceeded"}), httpx.Response(500)]
        self.assertIsNone(self.send())
        calls, self.resend.answers = self.resend.calls, [httpx.Response(401, json={})]
        self.assertEqual(self.send(again=True), account.UNSENT)
        self.assertEqual(self.resend.calls, calls + 1)

    def test_ten_changes_are_one_email(self):
        ran, done = [], threading.Event()
        with mock.patch.object(account, "_send", lambda *a: (ran.append(a[0]), done.set())), mock.patch.object(account, "WAIT", 0.3):
            for _ in range(10):
                account.soon(ANA)
            self.assertEqual(ran, [])
            self.assertTrue(done.wait(5))
            account.BOX.timers.pop(ANA).join(5)
        self.assertEqual(ran, [ANA])

    def test_the_timer_sends_it_and_then_rests(self):
        self.plan()
        account.soon(ANA, 0)
        account.BOX.timers.pop(ANA).join(10)
        self.assertEqual(len(self.resend.to()), 1)
        account.soon(ANA, 0)
        self.assertEqual(account.BOX.timers, {})


class BellTest(Sending, AccountCase):
    """The panel, the button and the link in an email."""

    def setUp(self):
        super().setUp()
        self.waits = []
        self.soon.side_effect = lambda email, wait=None: (self.waits.append(wait), account._send(email, account.sender(), sharing.url(), account.app_url()))

    def signed_in(self, email=ANA, quarters=None):
        at = self.visitor("MAT 021A")
        at.session_state["plan"] = {**at.session_state["plan"], "quarters": {"Winter 2027": ["MAT 021B"]} if quarters is None else quarters}
        self.sign_in(at, email)
        return at

    def text(self):
        return self.said().replace("\\", "").replace("\u2060", "")

    def keys(self, at):
        return {b.key for b in at.button}

    def test_signing_up_sends_the_schedule_right_away(self):
        at = self.signed_in()
        self.assertEqual((len(self.resend.to()), self.waits), (1, [0]))
        self.assertIn("We're emailing your schedule to", at.toast[0].value)
        self.assertIn(f"We send your schedule to {ANA} once", self.text())
        self.assertNotRegex(self.text(), "last day to add|Coming up")

    def test_signing_up_first_and_planning_later(self):
        at = self.signed_in(quarters={})
        self.assertEqual(self.resend.sent, [])
        self.assertNotIn("emailing", at.toast[0].value)
        self.assertIn("Add classes to your graduation plan", self.text())
        self.assertNotIn("email_me", self.keys(at))
        at.session_state["plan"] = {**at.session_state["plan"], "quarters": {"Winter 2027": ["MAT 021B"]}}
        at.run()
        self.assertEqual((len(self.resend.to()), self.waits[-1]), (1, None))

    def test_the_button_sends_what_is_on_the_screen(self):
        at = self.signed_in()
        at.session_state["plan"] = {**at.session_state["plan"], "quarters": {"Fall 2027": ["MAT 022A"]}}
        self.click(at, "email_me")
        self.assertIn("MAT 022A", self.resend.to()[-1])
        self.assertEqual(len(self.resend.to()), 2)
        self.assertIn("Sent!", at.success[0].value)

    def test_signing_in_again_does_not_send_it_again(self):
        self.signed_in()
        self.sign_in(self.visitor(), ANA)
        self.assertEqual(len(self.resend.to()), 1)

    def test_signing_up_again_after_deleting(self):
        at = self.signed_in()
        self.click(at, "account_delete")
        self.click(at, "account_delete_yes")
        self.assertIsNone(self.saved(ANA))
        self.signed_in()
        self.assertEqual(len(self.resend.to()), 2)

    def test_the_link_in_the_email_stops_them_without_signing_in(self):
        ana = self.signed_in()
        con = self.con()
        code = accounts.get(con, ANA)["stop_code"]
        con.close()
        at = self.visitor()
        at.query_params["stop"] = code
        at.run()
        self.assertEqual(self.title(at), "Emails from the planner")
        self.assertNotIn(ANA, self.text())
        self.assertIn("stop_emails", self.keys(at))  # Opening the link isn't enough: some mail programs open links by themselves.
        self.click(at, "stop_emails")
        self.assertIn("are off", at.success[0].value)
        self.click(ana, "email_me")
        self.assertEqual(len(self.resend.to()), 1)
        self.click(at, "start_emails")
        self.click(ana, "email_me")
        self.assertEqual(len(self.resend.to()), 2)

    def test_a_made_up_link(self):
        at = self.visitor()
        at.query_params["stop"] = "made-up"
        at.run()
        self.assertFalse(at.exception or self.keys(at) & {"stop_emails", "start_emails"})

    def test_a_full_quota_is_said(self):
        self.resend.answers = [FULL]
        at = self.signed_in()
        at.run()
        self.assertIn(account.FULL, self.text())
        self.resend.answers = [FULL]
        self.click(at, "email_me")
        self.assertIn(account.FULL, self.text())

    def test_before_email_is_set_up(self):
        with mock.patch.dict("os.environ", {"RESEND_API_KEY": ""}):
            at = self.signed_in()
            self.assertNotIn("email_me", self.keys(at))
            self.assertNotRegex(self.text(), "[Ss]chedule (to|by)")
        self.assertEqual(self.resend.calls, 0)


if __name__ == "__main__":
    unittest.main()
