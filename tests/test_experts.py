"""Professor profiles from Aggie Experts. Every person, paper and grant here is made up, and nothing contacts the site."""
import json
import re
import unittest
from unittest import mock

import httpx

from backend import experts

LIST = [("Ae1_-xYz", "Sample, Robin § ASSOC PROF-AY, STATISTICS"), ("Be2BBBBB", "Sample, Riley § LECT-AY-1/9, Mathematics"),
        ("Ce3CCCCC", "Example, Jordan § Professor, Computer Science"), ("De4DDDDD", "Example, Jordan § Professor, Education, School of"),
        ("Ee5EEEEE", "Test Case, Casey § LECT IN SUMMER SESSION, Mathematics"), ("Fe6FFFFF", "Nodept, Sam"),
        ("Ge7GGGGG", "Exámple-Hyphen, José Luis § Assistant Professor, Statistics")]
ME, OTHER = "Ae1_-xYz", "Ce3CCCCC"


def hits(rows):
    return [{"@id": f"expert/{i}", "@type": "Expert", "name": n, "is-visible": True} for i, n in rows]


PEOPLE = [experts._person(h) for h in hits(LIST)]


def work(title, issued, authors, links=(), **more):
    return {"@type": ["ScholarlyArticle", "Work"], "title": title, "issued": issued, "type": "article-journal", "container-title": "Made-up Journal", **more,
            "author": [dict(given=g, family=f, rank=n) for n, (g, f) in enumerate(authors, 1)],
            "relatedBy": [{"relates": ["ark:/1/2", f"expert/{e}"], "rank": r, "is-visible": seen} for e, r, seen in links]}


def grant(title, start, end, funder=None, status="Completed", role="PrincipalInvestigatorRole"):
    return {"@type": ["Grant_Research", "Grant"], "name": f"{title} § {status} • {start} - {end} • Sample, Robin", "status": status,
            "assignedBy": {"@type": "FundingOrganization", **({"name": funder} if funder else {})},
            "dateTimeInterval": {"start": {"dateTime": f"{start}-07-01"}, "end": {"dateTime": f"{end}-06-30"}},
            "relatedBy": {"@type": [role, "GrantRole"], "inheres_in": f"expert/{ME}", "relates": [f"expert/{ME}"], "is-visible": True}}


def answer(**who):
    """One profile as the site sends it: some things alone, others in a list."""
    expert = {"@type": ["Expert", "Person"], "@id": f"expert/{ME}", "hasName": {"given": "Robin", "family": "Sample", "pronouns": "They/Them"},
              "orcidId": "0000-0001-2345-678X", "scopusId": ["123", "456"], "hasResearchArea": {"prefLabel": "Statistics"}, "overview": "I study <i>made-up</i> data &amp; more.",
              "identifier": [f"expert/{ME}", "ark:/87287/d7c08j/user/1", "mailto:robin@example.edu"],
              "contactInfo": [{"rank": 20, "hasURL": [{"@type": ["URL", "URL_laboratory"], "url": "https://lab.example.edu/"}, {"@type": "URL", "url": "https://scholar.google.com/citations?user=x"},
                                                      {"@type": "URL", "url": "javascript:alert(1)"}]},
                              {"rank": 1, "hasEmail": "mailto:robin@example.edu", "hasTitle": {"name": "ASSOC PROF-AY-B/E/E", "prefLabel": "Associate Professor"},
                               "hasOrganizationalUnit": {"name": "STATISTICS"}, "hasURL": {"@type": "URL", "url": "https://www.example.edu/~robin"}}], **who}
    graph = [expert, work("A <b>bold</b> result &amp; more", "2026-08-01", [("Jordan", "Example"), ("Robin", "Sample")], [(OTHER, 1, True), (ME, 2, True)], DOI="10.1/a(b)"),
             work("Known only by year", "2025-01-01", [("R", "Sample"), ("Rae", "Sampleton")], abstract="Not shown."),
             work("A hidden link", "2024-05", [("Jordan", "Example"), ("Robin", "Sample")], [("De4DDDDD", 1, False), (ME, 2, True)]),
             grant("Old work", 2010, 2014), grant("New work", 2025, 2028, "National Science Foundation", "Active"), grant("New work", 2025, 2028, "Another Agency", "Active")]
    return {"@id": f"expert/{ME}", "@graph": graph, "totals": {"works": 35, "grants": 3}, "modified-date": "2026-12-12T12:51:59Z"}


class Matching(unittest.TestCase):
    def who(self, name, subject):
        found = experts.match(name, subject, PEOPLE)
        return found["status"], found["why"], [p["id"] for p in found["people"]]

    def test_first_name_last_name_and_department(self):
        self.assertEqual(self.who("Robin Sample", "STA"), ("match", None, [ME]))
        self.assertEqual(self.who("Sample, Robin", "STA"), ("match", None, [ME]))
        self.assertEqual(self.who("Jordan Example", "ECS"), ("match", None, ["Ce3CCCCC"]))
        self.assertEqual(self.who("Jordan Example", "EDU"), ("match", None, ["De4DDDDD"]))
        self.assertEqual(self.who("Casey Test Case", "MAT"), ("match", None, ["Ee5EEEEE"]))
        self.assertEqual(self.who("Jose Exámple-Hyphen", "STA"), ("match", None, ["Ge7GGGGG"]))

    def test_part_of_a_name_is_only_likely(self):
        self.assertEqual(self.who("R. Sample", "STA"), ("likely", "name", [ME]))
        self.assertEqual(self.who("Sample", "MAT"), ("likely", "name", ["Be2BBBBB"]))
        self.assertEqual(self.who("Test Case", "MAT"), ("likely", "name", ["Ee5EEEEE"]))

    def test_another_department_is_only_likely(self):
        self.assertEqual(self.who("Robin Sample", "MAT"), ("likely", "department", [ME]))
        self.assertEqual(self.who("Robin Sample", "ZZZ"), ("likely", "department", [ME]))
        self.assertEqual(self.who("Sam Nodept", "STA"), ("likely", "department", ["Fe6FFFFF"]))

    def test_when_it_could_be_a_few_people_the_student_picks(self):
        self.assertEqual(self.who("Jordan Example", "MUS"), ("choose", None, ["Ce3CCCCC", "De4DDDDD"]))
        self.assertEqual(self.who("R. Sample", "MUS"), ("choose", None, [ME, "Be2BBBBB"]))
        self.assertEqual(self.who("Nodept", "STA"), ("choose", None, ["Fe6FFFFF"]))  # A last name in no department is never enough.

    def test_nobody_or_too_many(self):
        self.assertEqual(self.who("Pat Nobody", "STA"), ("none", None, []))
        self.assertEqual(self.who("Chris Sample", "STA"), ("none", None, []))  # Same last name, another first name.
        crowd = [dict(PEOPLE[0], id=f"crowd{n:03}", department="Music") for n in range(9)]
        self.assertEqual(experts.match("Sample", "STA", crowd)["status"], "many")

    def test_letters(self):
        self.assertEqual(experts.letters("Robin Sample"), ["R", "S"])  # Class lists can give two last names and no first name.
        self.assertEqual(experts.letters("Sample, Robin"), ["S"])
        self.assertEqual(experts.letters("Ángel Ñandú"), ["A", "N"])

    def test_every_department_rule_is_a_working_pattern(self):
        for subject, rule in experts.DEPARTMENTS.items():
            re.compile(rule)
            self.assertRegex(subject, r"^[A-Z]{3}$")


class Asking(unittest.TestCase):
    def ask(self, status=200, body=None, **kwargs):
        self.sent = []

        def reply(request):
            self.sent.append(request)
            return httpx.Response(status, json=body) if body is not None else httpx.Response(status, text="<html>")
        return httpx.MockTransport(reply)

    def test_only_a_letter_and_a_profile_id_are_sent(self):
        experts.people("S", self.ask(body=dict(total=2, hits=hits(LIST[:2]))))
        experts.profile(ME, self.ask(body=answer()))
        request, = self.sent
        self.assertEqual((request.method, request.url.path), ("POST", f"/api/expert/{ME}"))
        self.assertEqual(json.loads(request.content).keys(), {"expert", "works", "grants"})
        self.assertNotIn("search", str(request.url))

    def test_a_long_letter_is_read_to_the_end(self):
        with mock.patch.object(experts, "PAGE", 2):
            found = experts.people("S", self.ask(body=dict(total=3, hits=hits(LIST[:2]))))
        self.assertEqual((len(self.sent), len(found)), (2, 4))

    def test_no_profile_and_no_answer_are_different(self):
        self.assertIsNone(experts.profile(ME, self.ask(404, "not found")))
        self.assertIsNone(experts.profile("not an id"))
        for status, body in ((500, {}), (403, {}), (200, None), (200, {}), (200, [])):
            with self.subTest(status=status, body=body), self.assertRaises(experts.Unreachable):
                experts.profile(ME, self.ask(status, body))
        with self.assertRaises(experts.Unreachable):
            experts.people("S", self.ask(200, dict(changed=True)))

    def test_a_site_that_hangs(self):
        def hang(request):
            raise httpx.ReadTimeout("slow", request=request)
        with self.assertRaises(experts.Unreachable):
            experts.people("S", httpx.MockTransport(hang))


class Tidying(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = experts.tidy(answer())

    def test_who_they_are(self):
        p = self.p
        self.assertEqual((p["name"], p["pronouns"], p["roles"], p["areas"]), ("Robin Sample", "They/Them", [("Associate Professor", "Statistics")], ["Statistics"]))
        self.assertEqual(p["about"], "I study made-up data & more.")
        self.assertEqual((p["orcid"], p["scopus"], p["ark"], p["updated"]), ("0000-0001-2345-678X", ["123", "456"], "ark:/87287/d7c08j/user/1", "2026-12-12"))

    def test_only_web_links_and_no_email_or_abstract(self):
        self.assertEqual([x["label"] for x in self.p["links"]], ["example.edu", "Lab: lab.example.edu", "Google Scholar"])
        self.assertNotIn("javascript", str(self.p))
        self.assertNotIn("robin@", str(self.p))
        self.assertNotIn("Not shown", str(self.p))

    def test_papers(self):
        first, second, third = self.p["papers"]
        self.assertEqual((first["title"], first["when"], first["kind"], first["url"]), ("A bold result & more", "Aug 2026", "Journal article", "https://doi.org/10.1/a%28b%29"))
        self.assertEqual((second["when"], second["url"], third["when"]), ("2025", None, "May 2024"))
        self.assertEqual([a["me"] for a in first["authors"]], [False, True])
        self.assertEqual([a["me"] for a in second["authors"]], [True, False])  # By name, when the site gives no link.
        self.assertEqual(self.p["papers_total"], 35)

    def test_a_relative_with_the_same_last_name_is_not_the_professor(self):
        body = answer()
        body["@graph"][1] = work("Two of one name", "2026-08-01", [("Rory", "Sample"), ("Robin", "Sample")], [(ME, 2, True)])
        self.assertEqual([a["me"] for a in experts.tidy(body)["papers"][0]["authors"]], [False, True])

    def test_colleagues_leave_out_the_professor_and_hidden_links(self):
        self.assertEqual(experts.colleagues(self.p), [(OTHER, "Jordan Example")])

    def test_two_authors_in_one_entry(self):
        body = answer()
        body["@graph"][1]["author"] = [dict(given=["A", "B"], family=["One", "Two"], rank=1), dict(given="Robin", family="Sample", rank=2)]
        first = experts.tidy(body)["papers"][0]["authors"]
        self.assertEqual([(a["name"], a["id"]) for a in first], [("A One", None), ("B Two", None), ("Robin Sample", ME)])

    def test_grants(self):
        new, old = self.p["grants"]
        self.assertEqual(new, dict(title="New work", active=True, start=2025, end=2028, funders=["National Science Foundation", "Another Agency"], role="Principal investigator"))
        self.assertEqual((old["title"], old["active"], old["funders"]), ("Old work", False, []))
        self.assertEqual((self.p["active"], self.p["more_active"], self.p["grants_total"]), (1, False, 2))

    def test_an_almost_empty_profile(self):
        p = experts.tidy({"@id": f"expert/{ME}", "@graph": {"@type": "Expert", "label": "Sample, Robin"}})
        self.assertEqual((p["name"], p["roles"], p["papers"], p["grants"], p["links"]), ("Sample, Robin", [], [], [], []))

    def test_job_titles_in_plain_words(self):
        for raw, said in {"LECT-AY-1/9": "Lecturer", "LECT-AY-CONTINUING": "Continuing Lecturer", "LECT IN SUMMER SESSION": "Lecturer (summer session)",
                          "ASST PROF-AY-B/E/E": "Assistant Professor", "Hs Clin Prof": "Health Sciences Clinical Professor", "Professor & Chair": "Professor & Chair",
                          "ASSOC IN __ -AY-1/9-GSHIP": "Associate In", "Asst. Professor": "Assistant Professor", "": "",
                          "Martin Luther King Jr. Professor of Law": "Martin Luther King Jr. Professor of Law"}.items():
            self.assertEqual(experts.plain_title(raw), said)
        for raw, said in {"EDUCATION, School of": "School of Education", "ELECT & COMP ENGR": "Elect & Comp Engr", "BIOMEDICAL ENGINEERING (BME)": "Biomedical Engineering (BME)",
                          "Statistics": "Statistics", "SPANISH AND PORTUGUESE": "Spanish and Portuguese"}.items():
            self.assertEqual(experts.plain_department(raw), said)


if __name__ == "__main__":
    unittest.main()
