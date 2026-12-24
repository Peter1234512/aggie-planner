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
        for name in ("Morris", "B. Morris", "Morris, B", "B Morris", "Morris, B.", "Morris B"):
            with self.subTest(name=name):
                link = ratings.link(name, "MAT")
                self.assertEqual(link["status"], "search")
                self.assertEqual(link["url"], SEARCH + "Morris")
                self.assertIn("last name", link["note"])

    def test_an_initial_with_two_last_names_is_still_only_an_initial(self):
        for name in ("J. Roe Diaz", "Roe Diaz, J", "Roe Diaz, J."):
            with self.subTest(name=name):
                self.assertTrue(ratings.surname_only(name))
                self.assertEqual(ratings.last_name(name), "Roe Diaz")
                self.assertEqual(ratings.link(name, "STA")["url"], SEARCH + "Roe%20Diaz")
        for name in ("Jane Q. Roe", "Roe, Jane", "J. Q. Roe"):
            self.assertEqual((name, ratings.last_name(name)), (name, "Roe"))
        self.assertFalse(ratings.surname_only("Jane Q. Roe"))
        self.assertTrue(ratings.surname_only("J. Q. Roe"))

    def test_a_likely_page_says_to_check_it(self):
        for name in ("A. Farris", "Farris, A"):  # The app's way and Schedule Builder's.
            link = ratings.link(name, "STA")
            self.assertEqual((link["status"], link["label"]), ("likely", "Andrew Farris on RateMyProfessors"))
            self.assertIn("Needs review", link["note"])
            self.assertIn("Check it's the same person", link["note"])
        self.assertIn("listed under Mathematics", ratings.link("L. Cui", "STA")["note"])
        # The page was found for Statistics. The same initial elsewhere is anyone's guess.
        self.assertEqual(ratings.link("A. Farris", "HIS")["status"], "search")
        for names in INDEX["likely"].values():
            for name, page in names.items():
                self.assertEqual(set(page), {"name", "id", "listed"})
                self.assertEqual(page["name"][0], name[0])
                self.assertIn(page["name"].split()[-1], name)

    def test_more_than_one_page_gets_a_search(self):
        for name in ("A. Kim", "M. Pouokam", "X. Tai", "Z. Quan"):
            self.assertEqual(ratings.link(name, "STA")["status"], "search")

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
        # The documented counts: 46 checked profiles, 47 uncertain, 11 without a verified match.
        counts = {m: sum(p["match"] == m for p in sections.PROFESSORS.values())
                  for m in ("matched", "uncertain", "unverified")}
        self.assertEqual(counts, {"matched": 46, "uncertain": 47, "unverified": 11})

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
