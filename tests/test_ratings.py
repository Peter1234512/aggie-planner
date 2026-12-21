import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from backend import ratings


def node(first, last, legacy, rating=4.2, count=30, again=80.0, school=ratings.SCHOOL_ID):
    return {"legacyId": legacy, "firstName": first, "lastName": last, "department": "Statistics",
            "avgRating": rating, "avgDifficulty": 3.1, "numRatings": count,
            "wouldTakeAgainPercent": again, "school": {"id": school, "name": "UC Davis"}}


class Fake:
    """A stand-in for the GraphQL endpoint that records every request."""

    def __init__(self, search=None, by_id=None, fail=False):
        self.search, self.by_id, self.fail, self.calls = search or {}, by_id or {}, fail, []

    def __call__(self, request):
        body = json.loads(request.content)
        self.calls.append(body)
        if self.fail:
            raise httpx.ConnectError("blocked")
        assert request.headers["Authorization"] == ratings.HEADERS["Authorization"]
        if "node(id:" in body["query"]:
            legacy = int(base64.b64decode(body["variables"]["id"]).decode().split("-")[1])
            return httpx.Response(200, json={"data": {"node": self.by_id.get(legacy)}})
        assert body["variables"]["school"] == ratings.SCHOOL_ID
        edges = [{"node": n} for n in self.search.get(body["variables"]["text"], [])]
        return httpx.Response(200, json={"data": {"newSearch": {"teachers": {"edges": edges}}}})


class RatingsTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"AGGIE_RATINGS": "on"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "ratings.json"
        ratings.reset_backoff()

    def tearDown(self):
        self.dir.cleanup()
        ratings.reset_backoff()

    def run_lookup(self, fake, names, now=1000.0):
        with httpx.Client(transport=httpx.MockTransport(fake)) as client:
            return ratings.lookup(names, client=client, now=now, path=self.path)

    def test_exact_unique_name_at_uc_davis_matches(self):
        fake = Fake(search={"Jane Roe": [node("Jane", "Roe", 111), node("Janet", "Roe", 112)]})
        result = self.run_lookup(fake, ["Jane Roe"])["Jane Roe"]
        self.assertEqual(result["status"], "found")
        self.assertEqual(result["rating"], 4.2)
        self.assertEqual(result["difficulty"], 3.1)
        self.assertEqual(result["again"], 80)
        self.assertEqual(result["url"], "https://www.ratemyprofessors.com/professor/111")

    def test_same_name_twice_is_never_guessed(self):
        fake = Fake(search={"Sam Lee": [node("Sam", "Lee", 1), node("Sam", "Lee", 2)]})
        result = self.run_lookup(fake, ["Sam Lee"])["Sam Lee"]
        self.assertEqual(result["status"], "uncertain")
        self.assertIsNone(result["rating"])
        self.assertIn("search/professors/1073", result["url"])

    def test_other_school_or_partial_name_does_not_match(self):
        fake = Fake(search={"Ann Kim": [node("Ann", "Kim", 5, school="U2Nob29sLTE="),
                                        node("Annie", "Kim", 6)]})
        self.assertEqual(self.run_lookup(fake, ["Ann Kim"])["Ann Kim"]["status"], "not_found")

    def test_curated_profile_uses_the_saved_id(self):
        name, legacy = next(iter(ratings.KNOWN.items()))
        first, last = name.split(" ", 1)
        fake = Fake(by_id={legacy: node(first, last, legacy, rating=3.9)})
        result = self.run_lookup(fake, [name])[name]
        self.assertEqual((result["status"], result["rating"]), ("found", 3.9))
        self.assertIn("node(id:", fake.calls[0]["query"])

    def test_uncertain_list_is_never_looked_up(self):
        name = next(iter(ratings.UNCERTAIN))
        fake = Fake()
        self.assertEqual(self.run_lookup(fake, [name])[name]["status"], "uncertain")
        self.assertEqual(fake.calls, [])

    def test_cache_is_used_then_expires(self):
        fake = Fake(search={"Jane Roe": [node("Jane", "Roe", 111)]})
        self.run_lookup(fake, ["Jane Roe"], now=1000.0)
        self.run_lookup(fake, ["Jane Roe"], now=1000.0 + 3600)
        self.assertEqual(len(fake.calls), 1)
        self.run_lookup(fake, ["Jane Roe"], now=1000.0 + ratings.FOUND_TTL + 1)
        self.assertEqual(len(fake.calls), 2)

    def test_network_trouble_keeps_old_answer_and_backs_off(self):
        good = Fake(search={"Jane Roe": [node("Jane", "Roe", 111)]})
        self.run_lookup(good, ["Jane Roe"], now=1000.0)
        down = Fake(fail=True)
        later = 1000.0 + ratings.FOUND_TTL + 1
        result = self.run_lookup(down, ["Jane Roe", "New Person"], now=later)
        self.assertEqual(result["Jane Roe"]["status"], "found")
        self.assertEqual(result["New Person"]["status"], "offline")
        calls = len(down.calls)
        self.run_lookup(down, ["New Person"], now=later + 60)
        self.assertEqual(len(down.calls), calls)  # Backing off: no new requests.

    def test_no_ratings_and_unknown_names(self):
        self.assertEqual(self.run_lookup(Fake(), ["TBA", "", "  "]), {})
        result = self.run_lookup(Fake(search={"Jo No": [node("Jo", "No", 9, count=0, again=-1)]}), ["Jo No"])
        self.assertEqual((result["Jo No"]["rating"], result["Jo No"]["again"]), (None, None))

    def test_turned_off_sends_nothing(self):
        fake = Fake()
        with mock.patch.dict(os.environ, {"AGGIE_RATINGS": "off"}):
            result = self.run_lookup(fake, ["Jane Roe"])
        self.assertEqual(result["Jane Roe"]["status"], "off")
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
