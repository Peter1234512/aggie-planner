"""Normalize a student record without discarding the individual attempts.

Each ledger entry contributes to exactly one total. A separate course index
carries subject and grade evidence, including zero incremental credit, for
the prerequisite and degree evaluators. No network or persistence dependencies.
"""
from collections import Counter
import json
from math import isfinite
from pathlib import Path
import re

from . import prereqs
from .degree import GRADES, NO_CREDIT, credit_units, term_rank
from .eligibility import retake_allowed

RULES = json.loads((Path(__file__).resolve().parents[1] / "data/credits.v3.json").read_text())
# The hand-checked limits, then the ones read from each class's catalog entry.
RULES["after"] = {**{c: row["credit"] for c, row in prereqs.data().items() if "credit" in row}, **RULES["after"]}
SOURCES = RULES["sources"]
LIMITS = RULES["limits"]
EXAM_YEARS = tuple(map(int, RULES["charts"]))
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))
VARIANTS = {code: set(group) for group in RULES["sameCourse"] for code in group}
CATALOG = RULES["catalog"]


def exam_options():
    """Supported names, in stable display order. The student supplies the exam year."""
    return list(RULES["exams"])


def _key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("&", "and").removeprefix("ap "))


EXAM_NAMES = {_key(name): name for name in exam_options()}
EXAM_NAMES.update({"ushistory": "United States History", "worldhistory": "World History: Modern",
                   "englishlanguage": "English Language and Composition",
                   "englishliterature": "English Literature and Composition",
                   "calculusabsubscore": "Calculus AB"})


def _title(course):
    """A title to compare: "Mythology" and "Mythology–Hybrid" are the same class."""
    return re.sub(r"(hybrid|online|virtual)$", "", re.sub(r"[^a-z]", "", (course.get("title") or "").lower().replace("&", "and")))


def _ap_rule(name, year):
    base = RULES["exams"].get(name)
    if not base or type(year) is not int or year not in EXAM_YEARS or year < base.get("first", 0):
        return None
    for patch in RULES["overrides"]:
        if patch["exam"] == name and year in patch["years"]:
            base = {**base, **patch}
    return base


def _pool(name, year, rule):
    if year == 2023 and name.startswith("Spanish"):
        return "Spanish"
    if year <= 2024 and ("Language and Culture" in name or name in
                         ("Spanish Literature and Culture", "Latin")):
        return "world languages"
    return rule.get("pool", name)


def _course_number(code):
    match = re.search(r"\b(\d{3})", code or "")
    return int(match[1]) if match else None


def _rank(record):
    return term_rank(record.get("term"))


def _valid_amount(amount):
    return type(amount) in (int, float) and isfinite(amount) and amount > 0


def _entry(label, category, amount, detail, source, *, status="earned", effective=CATALOG,
           course=None, term=None, **extra):
    return dict(label=label, category=category, units=amount, detail=detail, source=source,
                effective=effective, status=status, course=course, term=term, **extra)


class _Ledger:
    def __init__(self, catalog, plan, major_id):
        self.courses = catalog["courses"]
        self.plan = plan
        self.preferred = {c for group in catalog.get("majors", {}).get(major_id, {}).get("groups", [])
                          for c in group.get("courses", [])}
        self.entries = []
        self.messages = []
        self.history = {}
        self.prerequisite_only = {}
        self.awards = {}
        self.duplicates = set()
        self.ap_scores = {}
        self.ap_expected = set()
        self.blocked = {}
        self.gpa = {}
        self.attempts = Counter()
        self.repeated = 0
        self.totals = Counter()
        self.transfer_used = 0
        self.internship_used = 0
        self.study_by_term = Counter()
        self.enrolled = 0
        self.applied = set()
        self.by_term = Counter()
        self.projected = {}
        self.on_record = []
        self.seen_external = set()

    def record(self, entry):
        self.entries.append(entry)
        category = entry["category"]
        amount = entry["units"]
        term = entry.get("term")
        if term and category in ("planned", "ucd", "inProgress"):
            if term_rank(term) > term_rank("Summer 2027"):
                entry["effective"] = f"{CATALOG} rule projected to {term}"
            elif term_rank(term) < term_rank("Fall 2026"):
                entry["effective"] = f"Reported {term} work · historical restrictions unverified"
        self.totals[category] += amount
        if category == "planned":
            self.by_term[entry["term"]] += amount
            self.projected.setdefault(entry["course"], amount)
        if entry["status"] == "review":
            self.messages.append(entry["label"] + " · " + entry["detail"])
        if amount and category in ("ucd", "transfer", "exam", "inProgress"):
            self.on_record.append((term_rank(entry.get("term")), amount))

    def equivalents(self, code):
        return VARIANTS.get(code, {code}) | set(self.courses.get(code, {}).get("aliases", ()))

    def online_twin(self, code, other):
        """True for a class and its online or hybrid version: CGS 001 and CGS 001V, with the same title and units."""
        a, b = self.courses.get(code) or {}, self.courses.get(other) or {}
        plain = re.compile(r"(?<=[0-9A-Z])[VY]$")
        return (code != other and plain.sub("", code) == plain.sub("", other) and a.get("units") == b.get("units")
                and _title(a) == _title(b))

    def ap_exams(self):
        valid = []
        for item in self.plan.get("exams", []):
            submitted = item.get("name", "")
            name = EXAM_NAMES.get(_key(submitted), submitted)
            year, score = item.get("year"), item.get("score")
            rule = _ap_rule(name, year)
            source = RULES["charts"].get(str(year), SOURCES["archive"])
            row = _entry(f"AP {name} · {year or 'year missing'} · score {score or 'missing'}",
                         "exam", 0, "", source, effective=f"Exam year {year}" if year else "Unknown",
                         status="review", name=name, score=score, equivalents=[], alternatives=[])
            if not rule:
                row["detail"] = "Obtain the UC Davis chart for this exam and year. No supported award is on file."
            elif type(score) is not int or not 1 <= score <= 5:
                row["detail"] = "Enter the score on the official report from 1 through 5."
            elif rule.get("review"):
                # Listed so students can record it, but the award isn't verified yet.
                row.update(source=rule.get("source", SOURCES["ap"]), needsReview=True,
                           detail="Needs review: " + rule["note"])
            elif score < 3:
                row.update(status="excluded", detail="UC Davis awards AP units from score 3.")
            elif rule.get("elwrOnly") and item.get("posted") is not True:
                row["detail"] = "Confirm the score has posted to your UC Davis record. It counts for entry-level writing only."
            elif self.plan.get("admissionTerm") and term_rank(f"Spring {year}") > term_rank(self.plan["admissionTerm"]):
                row["detail"] = ("The exam is dated after reported UC admission. Confirm the test was taken "
                                 "before high school graduation and correct the exam year or admission term.")
            else:
                awards = rule.get("awards", {})
                keys = [int(k) for k in awards if int(k) <= score]
                options = [opt.split(" + ") for opt in awards.get(str(max(keys, default=0)), ())]
                # Choose one series. A list of alternatives is never a collection of awards.
                courses = max(options, default=[], key=lambda group: (
                    len(set(group) & self.preferred), all(c in self.courses for c in group), len(group)))
                # A score UC Davis hasn't posted yet is planned as expected credit.
                row.update(equivalents=courses, alternatives=options, expected=item.get("posted") is not True)
                valid.append((name, year, score, rule, row))
                continue
            self.record(row)

        # Prefer a student's best score for each exam, irrespective of input order.
        used, pools = set(), Counter()
        valid.sort(key=lambda v: (-v[2], -v[1], v[0]))
        for name, year, score, rule, row in valid:
            if name in used:
                row.update(status="excluded", detail="Repeated exam. Only one score contributes credit.")
                self.record(row)
                continue
            used.add(name)
            self.ap_scores[name] = score
            if rule.get("elwrOnly"):
                row.update(source=SOURCES["elwr"], effective=CATALOG, status="evidence",
                           detail="Posted score meets the pre-enrollment writing threshold. "
                                  "The AP unit chart lists no graduation units for this exam.")
                self.record(row)
                continue
            pool = _pool(name, year, rule)
            amount = min(rule["units"], LIMITS["examPool"] - pools[pool])
            courses = row["equivalents"]
            unchanged = set(courses) & self.awards.keys()
            if unchanged and pool not in ("calculus", "physics", "English"):
                amount = 0
            detail = []
            if amount < rule["units"]:
                detail.append("Duplicate exam content receives credit once." if unchanged and not pools[pool]
                              else f"The {pool} exams share an 8-unit maximum.")
            pools[pool] += amount
            if courses:
                detail.append("Course credit for " + " and ".join(courses) + ".")
                if len(row["alternatives"]) > 1:
                    detail.append("One chart option selected for this plan. Confirm the posted match among " +
                                  " or ".join(" + ".join(opt) for opt in row["alternatives"]) + ".")
                allowed = [c for opt in row["alternatives"] for c in opt
                           if (rule.get("duplicate") and c not in rule.get("except", ()))
                           or c in rule.get("duplicateFor", ())]
                detail.append("Duplicate coursework allowed for " + ", ".join(allowed) + "."
                              if allowed else "Duplicate coursework earns no additional units.")
                self.duplicates.update(allowed)
                for option in row["alternatives"]:
                    for code in option:
                        if code not in allowed:
                            self.blocked[code] = name
                for code in courses:
                    if code in self.courses:
                        self.awards.setdefault(code, row)
                    else:
                        detail.append(f"Confirm a current equivalent for historical code {code}.")
            else:
                detail.append("Graduation units only. The chart lists no direct course match.")
            if rule.get("department"):
                detail.append("Ask the language department to assess placement and course equivalency.")
            if name == "Calculus BC" and score == 3 and year >= 2024:
                detail.append("Enter a qualifying AB exam or BC exam’s AB subscore separately as Calculus AB.")
            detail.append("No UC GPA or GE credit. See the separate college composition check."
                          if name.startswith("English") else "No UC GPA or GE credit.")
            status = ("review" if rule.get("department") or any(c not in self.courses for c in courses)
                      else "earned" if amount else "excluded")
            if row["expected"] and status != "excluded":
                status = "expected" if status == "earned" else status
                detail.insert(0, "Expected credit: planned as if UC Davis has posted it. "
                                 "Confirm it posts to your record with an advisor.")
                self.ap_expected.add(name)
            row.update(units=amount, status=status, detail=" ".join(detail),
                       duplicateAllowed=allowed if courses else [])
            self.record(row)

        for code, award in self.awards.items():
            units = self.courses[code]["units"]
            self.history[code] = dict(course=code, status="completed", origin="exam", grade=None,
                                      units=units, term=None, earnedUnits=0, retake=False,
                                      repeatApproval=False, exam=award["name"], source=award["source"],
                                      expected=award.get("expected", False))
        # Course attribution and the actual number of exam units are separate.
        # E.g. ECS 032A has four units but the Computer Science A exam gives eight.
        for row in self.entries:
            remaining = row["units"]
            for code in row["equivalents"]:
                if code in self.history:
                    h = self.history[code]
                    given = min(remaining, h["units"] - h["earnedUnits"])
                    h["earnedUnits"] += given
                    remaining -= given

    def adjust(self, code, amount, term, *, origin="ucd"):
        """Apply signed-off directional exclusions before counting degree credit."""
        source = self.courses[code].get("source", SOURCES["limits"])
        others = self.equivalents(code)
        blocked = sorted(others & self.blocked.keys())
        if blocked:
            name = self.blocked[blocked[0]]
            chart = next(row["source"] for row in self.entries if row.get("name") == name)
            return 0, f"AP {name} already supplies this credit. No duplicate units.", chart
        matches = others & self.applied
        if matches:
            other = sorted(matches)[0]
            return 0, f"Already counted overlapping credit for {other}.", source
        twin = next((c for c in sorted(self.applied) if self.online_twin(code, c)), None)
        if twin:
            return 0, (f"Same class as {twin}, in person or online, so its units count once here. "
                       "The catalog doesn't say so for this class: ask an advisor."), source
        # A chart's permission to duplicate applies to the exact course, not a
        # different advanced course with its own restrictions on prior study.
        prior = self.applied | self.awards.keys()
        for cap, restrictions in RULES["after"].get(code, {}).items():
            overlap = prior.intersection(restrictions)
            if overlap and amount > float(cap):  # BIS 102 gives 1.5 units after BIS 105.
                other = sorted(overlap)[0]
                if term and term_rank(term) < term_rank("Fall 2026"):
                    return 0, (f"Confirm the {term} credit restriction after {other}. "
                               "Units withheld until the historical rule is verified."), source
                return int(cap) if float(cap).is_integer() else float(cap), f"After {other}, {code} earns at most {cap} units for overlapping material.", source
        if origin == "ucd" and code.split()[-1] in ("192", "194H", "199"):
            rank = term_rank(term)
            before = sum(u for t, u in self.on_record if t < rank)
            if term and before < LIMITS["advancedStudyStanding"]:
                return 0, "Verify at least 84 units completed before this quarter for advanced study.", SOURCES["limits"]
            if not term:
                return 0, "Supply the term and verify 84 prior units for this reported credit.", SOURCES["limits"]
        if code.split()[-1] in ("092", "192"):
            left = max(0, LIMITS["internship"] - self.internship_used)
            self.internship_used += min(left, amount)
            if left < amount:
                return left, "The university internship maximum is 15 units. Check the college maximum.", SOURCES["limits"]
        if origin == "ucd" and term and code.split()[-1] in ("099", "194H", "199"):
            left = max(0, LIMITS["studyPerTerm"] - self.study_by_term[term])
            self.study_by_term[term] += min(left, amount)
            if left < amount:
                return left, "Special study is limited to 5 units this quarter.", SOURCES["specialStudy"]
        # Flag a catalog restriction with an actual matching prior course
        # instead of pretending the free-text reference is an executable rule.
        if code not in RULES["after"]:
            text = self.courses[code].get("creditLimit") or ""
            related = prior.intersection(re.findall(r"\b[A-Z]{2,4} \d{3}[A-Z]*\b", text))
            if related:
                return 0, ("Check the exact credit restriction with " + ", ".join(sorted(related)) +
                           ". Units withheld pending confirmation."), source
        return amount, "", source

    def external(self):
        for record in sorted(self.plan.get("external", []), key=_rank):
            kind, amount = record.get("kind"), record.get("units")
            label = record.get("label", "").strip() or "Outside credit"
            code, term, grade = record.get("course"), record.get("term"), record.get("grade")
            is_ib = kind == "ib"
            category = "exam" if is_ib else "transfer"
            key = (kind, _key(label), term)
            row = _entry(label, category, 0, "", SOURCES["transfer"], status="review",
                         effective="Posted record", term=term, course=code, origin=kind)
            if record.get("posted") is not True:
                row["detail"] = "Supply the UC Davis posting or transfer evaluation. No units counted yet."
            elif not _valid_amount(amount) or kind not in ("ib", "other", "dual", "transfer"):
                row["detail"] = "Enter the type and positive quarter units posted by UC Davis."
            elif grade in NO_CREDIT:
                row.update(status="excluded", detail=f"Grade {grade} does not earn units.")
            elif key in self.seen_external:
                row["detail"] = "Possible duplicate posting. Confirm a distinct course or term."
            elif is_ib and (code in self.awards or any(
                    _key(name) == _key(re.sub(r"\b(IB|HL|SL)\b", "", label, flags=re.I).strip())
                    for name in self.ap_scores)):
                row["detail"] = "Potential AP/IB duplicate. Confirm the net award with the Registrar."
            else:
                self.seen_external.add(key)
                match = code if record.get("approved") is True and code in self.courses else None
                detail = []
                if match:
                    amount, reason, source = self.adjust(code, amount, term, origin=kind)
                    if reason:
                        row.update(source=source)
                        detail.append(reason)
                    detail.append(f"Posted {kind} equivalent for {code}.")
                else:
                    detail.append("Posted units only. Supply a department-approved UC Davis course equivalent for subject credit.")
                number = _course_number(match)
                if kind in ("transfer", "dual") and (number is None or number < 100):
                    # Unassigned amounts cannot establish an upper-division exception.
                    net = min(amount, LIMITS["nonUcLower"] - self.transfer_used)
                    if net < amount:
                        detail.append("105-unit non-UC lower-division cap. Confirm any upper-division units separately.")
                        row["source"] = SOURCES["transferCap"]
                    self.transfer_used += net
                    amount = net
                if is_ib:
                    detail.append("IB cannot satisfy GE or establish a letter grade.")
                if match and (amount or match not in self.history and "105-unit" in " ".join(detail)):
                    self.applied.add(match)
                    self.history[match] = dict(course=match, term=term, origin=kind, status="completed",
                                               grade=None if is_ib else grade, units=record["units"],
                                               earnedUnits=amount, repeatApproval=False, retake=False,
                                               source=SOURCES["transfer"])
                review = not match or amount != record["units"]
                row.update(units=amount, detail=" ".join(detail), status="review" if review else "earned")
            self.record(row)

    def coursework(self):
        # A withdrawal after a completed attempt does not erase the earlier
        # grade. Within a term, retain the student's input order for ties.
        raw = self.plan.get("history", [])
        for position, attempt in sorted(enumerate(raw), key=lambda pair: (
                pair[1].get("status") == "in_progress", _rank(pair[1]), pair[0])):
            code, grade, term = attempt["course"], attempt.get("grade"), attempt.get("term")
            course = self.courses.get(code)
            studying = attempt.get("status") == "in_progress"
            category = "inProgress" if studying else "ucd"
            label = " · ".join(filter(None, [code, term, "in progress" if studying else grade or "grade missing"]))
            row = _entry(label, category, 0, "", SOURCES["grades"], status="review",
                         course=code, term=term, attemptId=attempt.get("id"), grade=grade,
                         gradePostedTerm=attempt.get("gradePostedTerm"))
            if not course or attempt.get("origin", "ucd") != "ucd":
                row["detail"] = "Confirm the course code. Enter outside credit separately with its UC Davis posting."
                self.record(row)
                continue
            amount, warning = credit_units(course, attempt.get("units"))
            prior = self.history.get(code)
            if prior and prior["origin"] == "exam" and code in self.duplicates:
                prior = None
            if grade == "W" and not studying:
                row.update(status="excluded", detail="Withdrawal. No units or GPA points.")
                if not prior:
                    self.history[code] = {**attempt, "origin": "ucd", "units": amount, "earnedUnits": 0,
                                          "retake": True, "repeatApproval": False}
                self.record(row)
                continue
            if not studying and grade not in GRADES and grade not in (None, "", "I", "NP", "P"):
                row["detail"] = "Confirm the grade symbol before counting credit."
                self.record(row)
                continue
            if prior and (prior["origin"] != "ucd" or prior["status"] != "completed"
                          or not retake_allowed(prior.get("grade"))):
                row["detail"] = ("AP credit already awarded. The exam chart excludes additional course units."
                                 if prior["origin"] == "exam" else
                                 "Duplicate course or unapproved repeat. Verify the repeat exception and posted units.")
                if prior["origin"] == "exam":
                    row["source"] = prior["source"]
                self.record(row)
                continue
            repeating = bool(prior and prior.get("grade") != "W")
            if repeating and prior.get("grade") in GRADES and grade in ("P", "NP"):
                row["detail"] = "A letter-graded attempt cannot be repeated P/NP. Verify the official grade."
                self.record(row)
                continue
            if repeating and self.attempts[code] >= 2 and not any(
                    a["kind"] == "restriction" and a["course"] == code and a.get("term") in (None, term)
                    for a in self.plan.get("approvals", [])):
                row["detail"] = "Supply dean approval for an additional repeat before relying on this attempt."
                self.record(row)
                continue

            notes = [warning] if warning else []
            if repeating and (not term or not prior.get("term") or _rank(prior) == _rank(attempt)):
                notes.append("Check attempt order and posting dates. Tied or missing terms use entry order.")
            previous_earned = prior["earnedUnits"] if repeating else 0
            if studying:
                self.enrolled += amount
            if not studying and grade in NO_CREDIT:
                net = 0
                if grade == "I":
                    notes.append("Resolve the incomplete with the instructor. No units until a final grade posts.")
                else:
                    row.update(status="excluded", detail=f"No credit for {grade}.")
            elif previous_earned:
                net = 0
                row.update(status="in_progress" if studying else "earned",
                           detail="Repeat. This course contributes degree units only once.")
            else:
                net, reason, source = self.adjust(code, amount, term)
                row.update(source=source, status="in_progress" if studying else "earned",
                           detail="Conditional on completion." if studying else "UC Davis degree credit.")
                if reason:
                    notes.append(reason)
                if not net and amount and reason:
                    # A directional unit exclusion does not erase a posted grade.
                    # Do not promote it to a second major, GE or GPA award.
                    if (not studying and grade in GRADES and grade not in NO_CREDIT
                            and self.applied.intersection(RULES["after"].get(code, {}).get("0", []))):
                        self.prerequisite_only[code] = dict(grade=grade, term=term,
                                                             gradePostedTerm=attempt.get("gradePostedTerm"))
                        reason += " The reported grade can still establish a prerequisite."
                    row.update(status="review", detail=reason)
                    self.record(row)
                    continue
            if not amount:
                notes.append("Confirm zero-credit coursework with advising.")
            if not studying and not grade:
                notes.append("Completion reported. Enter the posted grade for letter-grade and GPA checks.")
            if grade in ("D+", "D", "D-"):
                row["detail"] = "Earns units. Check each minimum grade and repeat eligibility."
            if grade == "P":
                row["detail"] = "Pass earns units without UC GPA points. Check letter-grade requirements."
            if net:
                self.applied.add(code)
            if not studying and grade != "I":
                self.attempts[code] += 1
            if not studying and grade in POINTS:
                if repeating:
                    self.repeated += amount
                    if self.repeated <= LIMITS["repeatReplacement"]:
                        for key in [key for key in self.gpa if key[0] == code]:
                            del self.gpa[key]
                        row["detail"] += " Latest letter grade used within the 16-unit replacement limit."
                    else:
                        row["detail"] += " Both grades remain in GPA beyond the 16-unit replacement limit."
                self.gpa[(code, position)] = dict(course=code, grade=grade, units=amount, term=term,
                                                   gradePostedTerm=attempt.get("gradePostedTerm"))
            if repeating and grade in NO_CREDIT and previous_earned:
                notes.append("Confirm the prior passing units and repeat annotation on the official transcript.")
            if notes:
                row.update(detail=" ".join([row["detail"], *notes]).strip(), status="review")
            row.update(units=net)
            self.record(row)
            self.history[code] = {
                **attempt, "grade": None if studying else grade, "origin": "ucd", "term": term,
                "units": amount, "earnedUnits": previous_earned + (0 if studying else net),
                "inProgressUnits": net if studying else 0, "progressUnits": net if studying else 0,
                "retake": not studying and retake_allowed(grade),
                "repeatApproval": self.attempts[code] >= 2, "source": row["source"],
                "previousGrade": prior.get("grade") if prior else None,
                "previousTerm": prior.get("term") if prior else None,
            }

    def projections(self):
        prior_plan = set()
        for term in sorted(self.plan.get("quarters", {}), key=term_rank):
            for code in self.plan["quarters"][term]:
                course = self.courses.get(code)
                row = _entry(f"{code} · {term}", "planned", 0, "", SOURCES["limits"],
                             course=code, term=term, status="review")
                previous = self.history.get(code)
                if not course:
                    row["detail"] = "Unknown course. Confirm catalog credit."
                elif code in prior_plan:
                    row["detail"] = "Repeated in the plan. Units were counted in an earlier quarter."
                elif previous and previous.get("retake") and previous.get("earnedUnits"):
                    row.update(status="planned", detail="Retake for a stronger grade. Units already earned.",
                               source=SOURCES["grades"])
                else:
                    net, detail, source = self.adjust(code, course["units"], term)
                    if net:
                        self.applied.add(code)
                        self.on_record.append((term_rank(term), net))
                    if course.get("variableUnits"):
                        detail = (detail + " Verify planned variable units.").strip()
                    row.update(units=net, status="review" if detail else "planned", source=source,
                               detail=detail or "Projected degree credit if completed successfully.")
                self.record(row)
                prior_plan.add(code)

    def result(self):
        earned = self.totals["ucd"] + self.totals["transfer"] + self.totals["exam"]
        progress, planned = self.totals["inProgress"], self.totals["planned"]
        gpa_attempts = list(self.gpa.values())
        points = sum(POINTS[g["grade"]] * g["units"] for g in gpa_attempts)
        graded = sum(g["units"] for g in gpa_attempts)
        unassigned = max(0, earned - sum(r["earnedUnits"] for r in self.history.values()))
        ledger = dict(version=RULES["version"], earned=earned, ucd=self.totals["ucd"],
                      transfer=self.totals["transfer"], exam=self.totals["exam"],
                      extraUnits=unassigned, inProgress=progress, enrolled=self.enrolled,
                      planned=planned, remaining=max(0, 180 - earned - progress - planned),
                      plannedByTerm=dict(self.by_term), entries=self.entries, messages=self.messages,
                      gpa=round(points / graded, 5) if graded else None, gpaAttempts=gpa_attempts,
                      repeatUnits=self.repeated, examCourses=sorted(self.awards),
                      expectedExam=sum(e["units"] for e in self.entries if e["status"] == "expected"))
        # This waiver is specific to the documented calculus continuation.
        # It supplies no letter grade for an unrelated course, switch or GPA.
        waived = {}
        for code in ("MAT 017A", "MAT 019A", "MAT 021A"):
            if code in self.awards:
                waived[code[:-1] + "B"] = [code]
        normalized = dict(self.plan, history=list(self.history.values()), apCredit=self.ap_scores,
                          apExpected=sorted(self.ap_expected),
                          prerequisiteOnly=self.prerequisite_only,
                          examCourses=sorted(self.awards), examPrereqs=waived,
                          examDuplicateAllowed=sorted(self.duplicates), projectedCredit=self.projected)
        return normalized, ledger


OVERLAPS = [
    {"EEC 173A", "ECS 152A"}, {"BIS 027A", "MAT 027A"}, {"BIS 027B", "MAT 027B"},
    {"ENG 017", "ENG 017V"}, {"ECS 032A", "ECS 032AV"}, {"MAT 022A", "MAT 067"},
    {"ECS 032B", "ECS 036B"}, {"ECS 032C", "ECS 036C"},
    {"STA 035A", "STA 032"}, {"STA 035A", "STA 100"},
    {"ECS 117", "ECS 122A"}, {"ECS 116", "ECS 165A"}, {"ECS 116", "ECS 165B"},
]
CHEMISTRY = {"CHE 002A": ("CHE 004A", "CHE 004B"), "CHE 004A": ("CHE 002A",)}  # The other general chemistry series, for less credit.
COVERING = {code: (*RULES["after"].get(code, {}).get("0", ()), *(c for group in OVERLAPS if code in group for c in sorted(group - {code})),
                   *CHEMISTRY.get(code, ())) for code in {*RULES["after"], *CHEMISTRY, *(c for group in OVERLAPS for c in group)}}

SPOILED = {}  # {class: the ones that give less credit after it}
for _code, _caps in RULES["after"].items():
    for _other in {c for cap in _caps.values() for c in cap}:
        SPOILED.setdefault(_other, []).append(_code)


def covers(code, have):
    """A class in `have` that covers this one, so taking it too adds nothing or overlaps. None when there isn't one."""
    return next((c for c in COVERING.get(code, ()) if c in have), None)


def stands_in(code, have, beside=()):
    """A class in `have` that covers this one, when the department could take it instead. None when it can't.

    beside: every option of the choice this is part of. When one names that class's series, the catalog has said what it needs.
    """
    return next((c for c in COVERING.get(code, ()) if c in have and not any(
        named[:7] == c[:7] for option in beside for named in prereqs.refs(option))), None)


def no_credit(code, have):
    """A class in `have` that leaves this one with no credit when it's taken first, or None."""
    return next((c for c in RULES["after"].get(code, {}).get("0", ()) if c in have), None)


def less_credit(code, have):
    """A class in `have` that leaves this one with fewer units when it's taken first, or None."""
    return next((c for cap in RULES["after"].get(code, {}).values() for c in cap if c in have), None)


def normalize(catalog, plan, major_id=None):
    """Return a fresh normalized plan and fully itemized net quarter-unit ledger."""
    ledger = _Ledger(catalog, plan, major_id)
    ledger.ap_exams()
    ledger.external()
    ledger.coursework()
    ledger.projections()
    return ledger.result()
