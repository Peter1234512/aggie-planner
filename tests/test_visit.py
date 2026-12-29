"""The visits that keep the live app awake: often enough, and red when the app doesn't open."""
import re
import unittest
from pathlib import Path

from scripts import visit

ROOT = Path(__file__).resolve().parents[1]


class Found:
    def __init__(self, text=None, press=None):
        self.text, self.press, self.first = text, press, self

    def count(self):
        return int(self.text is not None)

    def inner_text(self):
        return self.text

    def click(self):
        self.press()


class Page:
    """Streamlit's page: asleep until its button is pressed, then the app's title. Broken pages never show one."""
    def __init__(self, asleep=False, broken=False):
        self.asleep, self.broken, self.frames = asleep, broken, [self]

    def goto(self, address, **_):
        self.address = address

    def wait_for_timeout(self, _):
        pass

    def get_by_role(self, _, name):
        text = "Yes, get this app back up!"
        return Found(text if self.asleep and name.search(text) else None, lambda: setattr(self, "asleep", False))

    def locator(self, _):
        return Found(None if self.asleep or self.broken else "Home")


class VisitTest(unittest.TestCase):
    def test_awake_asleep_and_broken(self):
        self.assertEqual(visit.visit(Page(), visit.APP), ("Home", False))
        self.assertEqual(visit.visit(Page(asleep=True), visit.APP), ("Home", True))
        self.assertEqual(visit.visit(Page(broken=True), visit.APP, wait=.05), (None, False))

    def test_the_schedule(self):
        text = (ROOT / ".github" / "workflows" / "visit.yml").read_text(encoding="utf-8")
        hours = [int(h) for h in re.search(r'cron: "\d+ ([\d,]+) \* \* \*"', text)[1].split(",")]
        gaps = [(b - a) % 24 for a, b in zip(hours, hours[1:] + hours[:1])]
        self.assertLessEqual(max(gaps), 6)  # Streamlit waits 12, so one late or skipped visit is fine.
        self.assertIn("permissions:\n  contents: read\n", text)
        self.assertNotIn("secrets.", text)
        self.assertIn(visit.APP, (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
