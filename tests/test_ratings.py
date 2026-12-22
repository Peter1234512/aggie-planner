"""RateMyProfessors links: a hand-checked profile, otherwise a UC Davis search. Link out only.

RateMyProfessors' terms forbid scraping, so nothing here fetches, stores or
shows a rating. These tests guard that, and that every subject gets a link.
"""
import json
import unittest
from pathlib import Path

from backend import ratings, sections

ROOT = Path(__file__).resolve().parents[1]
SEARCH = "https://www.ratemyprofessors.com/search/professors/1073?q="
INDEX = json.loads((ROOT / "data" / "professors.v2.json").read_text(encoding="utf-8"))


class Links(unittest.TestCase):
    def test_confirmed_match_links_to_the_profile(self):
        # Checked by hand in data/professors.v2.json: Benjamin Morris, Mathematics, 808206.
        self.assertEqual(INDEX["profileIds"]["Benjamin Morris"], 808206)
        link = ratings.link("Benjamin Morris", "MAT")
        self.assertEqual(link["status"], "profile")
        self.assertEqual(link["url"], "https://www.ratemyprofessors.com/professor/808206")
        self.assertEqual(link["label"], "RateMyProfessors profile")
        # Spacing, case and accents don't matter; the department still does.
        self.assertEqual(ratings.link("  benjamin   MORRIS ", "MAT")["status"], "profile")
        self.assertEqual(ratings.link("Marina Radulaski", "EEC")["url"],
                         "https://www.ratemyprofessors.com/professor/2625718")

    def test_unknown_name_gets_a_uc_davis_search(self):
        link = ratings.link("Jane Q. Roe", "STA")
        self.assertEqual(link["status"], "search")
        self.assertEqual(link["url"], SEARCH + "Jane%20Q.%20Roe")
        self.assertEqual(link["label"], "Search RateMyProfessors")

    def test_a_surname_alone_is_never_confirmed(self):
        for name in ("Morris", "B. Morris", "Morris, B", "B Morris", "Morris, B."):
            with self.subTest(name=name):
                link = ratings.link(name, "MAT")
                self.assertEqual(link["status"], "search")
                self.assertEqual(link["url"], SEARCH + ratings.quote(name))
                self.assertIn("last name", link["note"])

    def test_uncertain_and_other_department_names_search(self):
        name = INDEX["uncertain"][0]
        self.assertEqual(ratings.link(name, "MAT")["status"], "search")
        # The checked profile is a math instructor; in another subject it may be someone else.
        other = ratings.link("Benjamin Morris", "HIS")
        self.assertEqual(other["status"], "search")
        self.assertIn("Mathematics", other["note"])
        # Without a subject (a name search), the checked profile is offered, saying whose it is.
        self.assertEqual(ratings.link("Benjamin Morris")["status"], "profile")
        self.assertIn("Mathematics", ratings.link("Benjamin Morris")["note"])

    def test_nobody_listed_gets_no_link(self):
        for name in ("TBA", "Staff", "", "  ", None, "unassigned"):
            with self.subTest(name=name):
                self.assertEqual(ratings.link(name, "MAT")["status"], "none")
                self.assertIsNone(ratings.link(name, "MAT")["url"])

    def test_subjects_outside_the_old_eight(self):
        # MSA, RST, MAT, EDU, ECS, EEC, ENG and ECI were the only subjects before. Any subject works now.
        for subject in ("STA", "VEN", "HIS", "PHY", "UWP", "SOC", "CHE", "ARE"):
            with self.subTest(subject=subject):
                link = ratings.link("Alex Kim", subject)
                self.assertEqual((link["status"], link["url"]), ("search", SEARCH + "Alex%20Kim"))
                row = sections.profile("Alex Kim", subject, "https://example.ucdavis.edu/", INDEX)
                self.assertEqual(row["link"]["url"], SEARCH + "Alex%20Kim")
                self.assertEqual(row["department"], subject)
                self.assertIsNone(row["rmp"])

    def test_links_keeps_order_and_drops_repeats(self):
        out = ratings.links(["Benjamin Morris", "Jane Roe", "Benjamin Morris", ""], "MAT")
        self.assertEqual(list(out), ["Benjamin Morris", "Jane Roe"])


class LinkOutOnly(unittest.TestCase):
    def test_no_scraping_and_no_ratings(self):
        source = (ROOT / "backend" / "ratings.py").read_text(encoding="utf-8")
        for banned in ("graphql", "httpx", "avgRating", "requests."):
            self.assertNotIn(banned, source)
        link = ratings.link("Benjamin Morris", "MAT")
        self.assertEqual(set(link), {"name", "status", "url", "label", "note"})

    def test_every_published_instructor_has_one_link(self):
        for name, prof in sections.PROFESSORS.items():
            with self.subTest(name=name):
                link = prof["link"]
                self.assertTrue(link["url"].startswith("https://www.ratemyprofessors.com/"))
                self.assertEqual(link["status"] == "profile", prof["match"] == "matched")
                if prof["match"] == "matched":
                    self.assertEqual(prof["rmp"], link["url"])
        # The documented counts: 46 checked profiles, 29 uncertain, 11 without a verified match.
        counts = {m: sum(p["match"] == m for p in sections.PROFESSORS.values())
                  for m in ("matched", "uncertain", "unverified")}
        self.assertEqual(counts, {"matched": 46, "uncertain": 29, "unverified": 11})

    def test_api_returns_links(self):
        from fastapi.testclient import TestClient

        from backend.api import app
        client = TestClient(app)
        body = client.post("/api/rmp", json={"names": ["Benjamin Morris", "Morris"], "subject": "MAT"}).json()
        self.assertEqual(body["Benjamin Morris"]["status"], "profile")
        self.assertEqual(body["Morris"]["status"], "search")
        self.assertEqual(client.post("/api/rmp", json={"names": ["x" * 81]}).status_code, 422)
        self.assertEqual(client.post("/api/ratings", json={"names": ["Benjamin Morris"]}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
