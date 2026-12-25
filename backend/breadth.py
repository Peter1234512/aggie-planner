"""UC Davis 2026–27 breadth, composition, college and campus degree checks.

Input is the credit evaluator's deduplicated plan. This module allocates credit
without changing the unit ledger, prerequisite evidence or original plan.
"""

from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
from typing import NamedTuple

from .choices import LANGUAGES
from .credits import POINTS

with gzip.open(Path(__file__).resolve().parents[1] / "data" / "ge.v3.json.gz", "rt") as f:
    DATA = json.load(f)
COURSES = DATA["courses"]
YEAR = DATA["year"]
EFFECTIVE = "2026–27 General Catalog"
BASE = "https://catalog.ucdavis.edu/undergraduate-education/"
U = BASE + "university-degree-requirements/"
G = U + "general-education-ge-requirements/"
R = U + "senior-residence-requirements/"
EL = U + "entry-level-writing/"
AHI = U + "american-history-institutions-requirement/"
SCH = U + "scholarship-requirement/"
C = BASE + "college-degree-requirements/"
LS, ENG = "College of Letters & Science", "College of Engineering"
AG, BIO = "College of Agricultural & Environmental Sciences", "College of Biological Sciences"
COLLEGES = {LS: C + "letters-science/", ENG: C + "engineering/",
            AG: C + "agricultural-environmental-sciences/", BIO: C + "biological-sciences/"}
CS = "computer-science-bs"
IG = "https://lettersandscience.ucdavis.edu/degree-requirements/igetc"
AP_WRITING = "https://writingcenter.ucdavis.edu/english-composition-pathway"
AP = "https://catalog.ucdavis.edu/academic-information-policies-regulations/academic-credit/advanced-placement-ap-examinations/"
TOP = ("AH", "SE", "SS")
CORE = ("WE", "OL", "VL", "ACGH", "DD", "WC", "QL", "SL")
NAMES = dict(AH="Arts & humanities", SE="Science & engineering", SS="Social sciences",
             WE="Writing experience", OL="Oral skills or additional writing", VL="Visual literacy",
             ACGH="American cultures, governance & history", DD="Domestic diversity",
             WC="World cultures", QL="Quantitative literacy", SL="Scientific literacy")
CORE_TARGETS = (6, 3, 3, 3, 3, 3, 3, 3)
ENGLISH = ("English Language and Composition", "English Literature and Composition")
LOWER = {"UWP 001", "UWP 001Y", "UWP 001V", "ENL 003", "ENL 003V", "COM 001", "COM 002",
         "COM 003", "COM 004", "NAS 005", "NAS 005V"}
ELWR = {"UWP 007", "UWP 007Y", "UWP 007V", "UWP 007M"}
PAIR = {"UWP 001A": {"UWP 001", "UWP 001Y", "UWP 001V"},
        "ENL 003A": {"ENL 003", "ENL 003V"}, "NAS 005A": {"NAS 005", "NAS 005V"}}
PASS = set("D- D D+ C- C C+ B- B B+ A- A A+ P".split())
COMPOSITION = PASS - {"D-", "D", "D+"}


def _expand(spec):
    return {f"{subject} {n}" for subject, numbers in spec.items() for n in numbers.split()}


HISTORY = _expand({
    "AAS": "010 100", "ASA": "001 002", "CHI": "010", "ECN": "111A 111AV 111AY 111B",
    "HIS": "017A 017B 072A 072B 170A 170B 170C 171A 171B 174A 174B 174C 176A 176B 177A 177B 179 180AN 180BN 183A 183B",
    "NAS": "001 010 116 130A 130B 130C", "POL": "001 001Y 005 100 102 104 105 106 108 109 113 130 131 160 163",
})
NATURAL = set("AST BIS CHE DSC EPS EVE GEL MAT MIC MCB NPB PHY PLB STA".split())
NATURAL_CODES = _expand({
    "APC": "100", "ANT": "001 001Y 013 015 054 151 152 153 154A 154BN 154C 154CL 155 156A 156B 157 158 159 160 180 182",
    "AVS": "013", "CHA": "101 101L", "CGS": "107", "CMN": "150V",
    "ENG": "006 010 035 102", "BIM": "126", "EEC": "170 173A",
    "ECS": ("012 017 020 032A 032B 032C 034 036A 036B 036C 050 111 113 115 116 117 119 120 122A 122B 124 127 129 "
            "130 132 140A 140B 142 145 150 152A 152B 152C 153 154A 154B 158 160 161 162 163 164 165A 165B "
            "170 171 172 173 174 175 177 178 191 193A 193B"),
    "ENT": "010 100 153", "ERS": "131", "ESP": "100 121", "ETX": "101",
    "EXB": "101 103 106 106L 110 111 112 113 115 116 117 126", "FPS": "110", "FST": "100A 100B 101A 101B",
    "IST": "008A", "LIN": "127 175 177", "NUT": "010 010V 010Y 111AV 111B", "PMI": "126", "PHE": "133 135",
    "PSC": "041 100 100Y 101 103A 103B 104 113 121 122 123 124 125 126 127 129 130 131 132 133 135 137 146 180B",
    "WFC": "010",
})
NATURAL_EXAMS = {"Biology", "Chemistry", "Computer Science A", "Computer Science Principles", "Environmental Science",
                 "Calculus AB", "Calculus BC", "Physics 1", "Physics 2", "Physics C: Mechanics",
                 "Physics C: Electricity and Magnetism", "Statistics"}


def _natural(code):
    subject, _, n = code.partition(" ")
    return (subject in NATURAL and n[:3].isdigit() and 0 < int(n[:3]) < 200 and
            n not in ("092", "097T", "097TC", "098", "192", "197T", "197TC", "198")) or (
            code in NATURAL_CODES or bool(re.fullmatch(r"ECS (?:089[A-L]|189[A-N])", code)))


def _upper(code):
    n = code.partition(" ")[2][:3]
    return n.isdigit() and 100 <= int(n) < 200


@lru_cache(maxsize=256)
def _rank(term):
    if not term or term == "prior":
        return -1
    parts = term.split()
    if len(parts) < 2 or not parts[-1].isdigit() or parts[0] not in ("Fall", "Winter", "Spring", "Summer"):
        return -1
    return 4 * int(parts[-1]) + ("Winter", "Spring", "Summer", "Fall").index(parts[0])


START, END = _rank("Fall 2026"), _rank("Summer 2027")


def _version(code, when):
    entry = COURSES.get(code)
    if not entry or when < START or ("until" in entry and when >= _rank(entry["until"])):
        return None
    return next((v for v in reversed(entry["versions"]) if _rank(v.get("from")) <= when), None)


def designations(code, term):
    """Return a copy of the effective codes. Beyond 2026–27 these are projections."""
    return list((_version(code, _rank(term)) or {}).get("ge", ()))


class Credit(NamedTuple):
    code: str
    term: str
    units: float
    done: bool
    grade: str = ""
    origin: str = "ucd"

    @property
    def when(self):
        return _rank(self.term)


def _credits(catalog, plan):
    seen, records = set(), []
    for h in plan.get("history", ()):
        code = h.get("course", "")
        done = h.get("status") == "completed"
        grade = h.get("grade") or ""
        origin = h.get("origin", "ucd")
        if (not done and h.get("status") not in ("in-progress", "in_progress", "inProgress")) or (
                grade and grade not in PASS and done) or origin in ("ib", "exam"):
            continue
        units = h.get("earnedUnits") if done else h.get("progressUnits", h.get("inProgressUnits"))
        if units is None:
            units = h.get("units") or catalog["courses"].get(code, {}).get("units", 0)
        # A repeat in progress can have no new units but leave an earlier
        # D grade's original credit intact. Keep that earlier GE evidence.
        if not done and not units and h.get("earnedUnits", 0) and h.get("previousGrade") in PASS:
            records.append(Credit(code, h.get("previousTerm") or "", h["earnedUnits"], True,
                                  h["previousGrade"], origin))
            seen.add(code)
        if units > 0 and code not in seen:
            records.append(Credit(code, h.get("term") or "", units, done, grade, origin))
            seen.add(code)
    for term in sorted(plan.get("quarters", {}), key=_rank):
        for code in plan["quarters"][term]:
            if code in seen:
                continue
            units = plan.get("projectedCredit", {}).get(code, catalog["courses"].get(code, {}).get("units", 0))
            if units > 0:
                records.append(Credit(code, term, units, False))
                seen.add(code)
    return sorted(records, key=lambda r: (not r.done, r.when, r.code))


def _row(key, label, area, source, target=0, done=0, future=0, counted=(), detail="", status=None, remaining=()):
    if status is None:
        status = ("review" if not target else "completed" if done >= target else
                  "planned" if done + future >= target else "remaining")
    return dict(id=key, label=label, area=area, source=source, effective=EFFECTIVE, status=status, ruleVersion=DATA["version"],
                completed=done, planned=future, target=target, counted=list(counted),
                remaining=list(remaining), detail=detail, kind="units" if target > 1 else "review")


def _sum(records):
    return (sum(r.units for r in records if r.done), sum(r.units for r in records if not r.done))


def _unit_row(key, label, area, source, target, records, detail, status=None):
    return _row(key, label, area, source, target, *_sum(records), [r.code for r in records], detail, status)


def _cert(plan):
    name = {"igetc": "IGETC", "cal_getc": "Cal-GETC"}.get(plan.get("certification"))
    if not name or not plan.get("certificationPosted"):
        return ""
    if plan.get("pathway") == "transfer" or (
            name == "IGETC" and any(h.get("origin") == "dual" for h in plan.get("history", ()))):
        return name
    return ""


def _entry(plan, records):
    ap = plan.get("apCredit", {})
    exam = next((k for k in (*ENGLISH, "Seminar", "Research", "AP Seminar", "AP Research") if ap.get(k, 0) >= 3), None)
    if exam:
        if exam in plan.get("apExpected", ()):
            return -1, True, f"AP {exam} score {ap[exam]}, expected. Confirm it posts to your UC Davis record."
        return -1, True, f"Posted AP {exam} score {ap[exam]}."
    if plan.get("elwrTerm"):
        term = plan["elwrTerm"]
        if term == "prior" or _rank(term) >= 0:
            return _rank(term), True, "Reported as cleared " + ("before enrollment." if term == "prior" else f"in {term}.")
    for r in records:
        if r.done and r.grade not in COMPOSITION - {"P", "C-"}:
            continue
        if r.origin in ("transfer", "dual") and r.code in LOWER and 0 <= r.when < _rank(plan.get("admissionTerm")) and r.units >= 4:
            return r.when, r.done, f"Approved pre-entry writing equivalent {r.code} with C or higher."
        if r.origin != "ucd":
            continue
        pair = r.code in PAIR and any(s.code in PAIR[r.code] and s.term == r.term for s in records)
        if r.code in ELWR or pair:
            return (r.when if r.when >= 0 else None), r.done, f"{r.code} in {r.term or 'an unknown term'} requires C or higher."
    return None, False, "Confirm the posted ELWR term or placement. UWP 007 requires C or higher and appropriate placement."


def _composition(catalog, plan, major_id, records, cert, elwr, messages):
    major = catalog.get("majors", {}).get(major_id, {})
    college = major.get("college")
    allowed = {c for group in major.get("groups", ()) for c in group["courses"] if c.startswith("UWP ")}
    source = COLLEGES.get(college, C)
    score = max((plan.get("apCredit", {}).get(k, 0) for k in ENGLISH), default=0)
    lower_paid = score >= 4 or (college == LS and cert == "IGETC")
    lower = set(LOWER)
    if college == BIO:
        lower = (lower - {"ENL 003V", "NAS 005V"}) | {"UWP 048", "UWP 049"}
    if college == AG:
        lower = {"ENL 003", "ENL 003V", "UWP 001", "UWP 001Y", "UWP 001V", "UWP 048", "UWP 049"}
    if college == ENG and major_id != CS:
        lower.intersection_update(c for group in major.get("groups", ()) for c in group["courses"])
    valid = [r for r in records if r.origin in ("ucd", "transfer", "dual") and
             (not r.done or r.grade in COMPOSITION and (college != ENG or r.grade != "P"))]
    candidates = [r for r in valid if r.code in lower]
    first = None if lower_paid else min(candidates, key=lambda r: (not r.done, len(designations(r.code, r.term))), default=None)
    earned = plan.get("_earnedUnits", sum(r.units for r in records if r.done))

    def before(r):
        # For a historical course, do not use later credit or same-term credit.
        if r.done:
            return sum(s.units for s in records if s.done and 0 <= s.when < r.when)
        return earned + sum(s.units for s in records if not s.done and s.when < r.when)

    def upper_course(r):
        return bool(re.fullmatch(r"UWP (?:101[VY]?|10[24][A-Z]{1,2})", r.code)) and (
            college != ENG or r.code in allowed)

    options = [r for r in valid if upper_course(r)]
    if college == AG:
        options += [r for r in valid if r != first and r.code in lower | LOWER | {"CMN 001", "CMN 001V"}
                    and not (lower_paid and r.code in {"UWP 001", "UWP 001V", "UWP 001Y", "ENL 003", "ENL 003V"})]
        if not first and not lower_paid and options and upper_course(options[0]):
            first = options.pop(0)
    if college == BIO and not first and not lower_paid and len(options) > 1:
        first = options.pop(0)
    minimum = 84 if college == LS else 90
    second = next((r for r in options if not _upper(r.code) or before(r) >= minimum), None)
    checks = []
    for idx, item in enumerate((first, second)):
        paid = idx == 0 and lower_paid
        if idx == 0:
            detail = ("Posted AP English satisfies one composition course." if score >= 4 else
                      "Posted IGETC satisfies lower composition in Letters & Science." if paid else
                      "Complete an approved composition course after ELWR.")
        else:
            detail = ("Choose a second approved writing or oral communication course." if college == AG else
                      f"Use an approved upper writing course after {minimum} prior units. Confirm registration standing with the college.")
            if college == LS:
                detail += " Check approved alternatives or the exam."
        status = None
        if not paid:
            detail += " Earn C- or higher" + (" for a letter grade." if college == ENG else " or P.")
        if college == ENG and not item and any(r.grade == "P" and (
                r.code in lower if idx == 0 else upper_course(r)) for r in records):
            detail += " Verify whether the department accepts P in place of a letter grade."
            status = "review"
        if not item and idx == 1 and options:
            status = "review"
            detail += f" Confirm prior standing for {options[0].code} in {options[0].term or 'its original term'}."
        if item and (elwr is None or (elwr >= 0 and item.when <= elwr and item.origin == "ucd" and not
                                     any(r.code in PAIR and item.code in PAIR[r.code] and item.term == r.term for r in valid))):
            status = "review"
            detail += " Confirm ELWR clearance before counting this course."
        if college not in COLLEGES or (college == ENG and not allowed and not paid):
            status = "review"
            detail += " Confirm the program's approved composition list."
        if cert and not paid and not item and idx == 0:
            status = "review"
            detail += f" Verify how {cert} writing transfers to this college."
        if item and item.units < 4:
            status = "review"
            detail += " Confirm equivalence to four quarter units."
        row_source = (AP_WRITING if paid and score >= 4 else IG if paid else
                      major.get("source", source) if college == ENG and idx else source)
        checks.append(_row(("writing-lower", "writing-upper")[idx],
                           ("First composition course", "Second composition course")[idx] if college == AG else
                           ("Lower-division composition", "Upper-division composition")[idx],
                           "college", row_source, 4, 4 if paid or item and item.done and not status else 0,
                           4 if item and not item.done and not status else 0, [item.code] if item else [], detail, status))
    if second and not first and not lower_paid:
        checks[1].update(status="review", completed=0, planned=0,
                         detail=checks[1]["detail"] + " Confirm the lower-writing prerequisite.")
    ids = [r.code for r in (first, second) if r]
    if not second and options:
        ids.append(options[0].code)
    if any(row["status"] == "review" for row in checks):
        messages.append("Confirm placement, admission credit and prior units for the composition courses under review.")
    return checks, set(ids)


@lru_cache(maxsize=384)
def _allocate(weights, caps):
    """Maximize useful units with a whole course going to at most one slot.

    The DP stores only the best earned-credit tie break at each capped unit
    vector. All continuations have the same options from an identical vector.
    """
    empty = (0,) * len(caps)
    states = {empty: (0, ())}
    for index, (units, done, choices) in enumerate(weights):
        next_states = {}
        for filled, (earned, allocation) in states.items():
            used = False
            for j in choices:
                gain = min(caps[j] - filled[j], units)
                if gain <= 0:
                    continue
                used = True
                after = filled[:j] + (filled[j] + gain,) + filled[j+1:]
                value = earned + (gain if done else 0)
                if after not in next_states or value > next_states[after][0]:
                    next_states[after] = value, allocation + ((index, j, gain),)
            if not used and (filled not in next_states or earned > next_states[filled][0]):
                next_states[filled] = earned, allocation
        states = next_states
        if caps in states and len(states) == 1:
            break
    def score(item):
        amounts, (earned, _) = item
        if len(caps) == 3:
            return min(sum(amounts), 52), sum(min(n, 12) for n in amounts), earned, sum(amounts)
        return sum(amounts), earned, sum(x == y for x, y in zip(amounts, caps)), amounts[0]
    return max(states.items(), key=score)[1][1]


def _assignment(inputs, slots, caps):
    choices = []
    for record, labels in inputs:
        options = tuple(i for i, slot in enumerate(slots) if slot in labels or slot == "OL" and "WE" in labels)
        if options:
            choices.append((record, options))
    choices.sort(key=lambda pair: (not pair[0].done, len(pair[1]), pair[0].code))
    weights = tuple((r.units, r.done, options) for r, options in choices)
    assigned = {k: [] for k in slots}
    for i, j, units in _allocate(weights, caps):
        assigned[slots[j]].append(choices[i][0]._replace(units=units))
    return assigned


def _ge(plan, records, excluded, cert, when, cleared, messages):
    rows, inputs = [], []
    if cert:
        rows.append(_row("ge-cert", f"Posted {cert}", "ge", G, 1, 1,
                         detail=f"{cert} covers GE that can be completed in lower division. College writing, AHI and residence are checked separately."))
        return rows
    if plan.get("certification", "none") != "none":
        rows.append(_row("ge-cert", "Transfer certification", "ge", G,
                         detail="Confirm a complete posted certificate and the eligible pathway. Partial or unposted records do not waive GE."))
    missing, transfer, uncertain, delayed, future, conditional = [], [], [], [], [], []
    admitted = _rank(plan.get("admissionTerm"))
    for r in records:
        if r.code in excluded:
            continue
        if r.origin != "ucd":
            transfer.append(r.code)
            continue
        if r.code not in COURSES:
            continue
        if r.when < START or (r.done and (r.when > END or not r.grade)):
            if any(v["ge"] for v in COURSES[r.code]["versions"]):
                missing.append(r.code)
            continue
        v = _version(r.code, r.when)
        if not v or v.get("review"):
            uncertain.append(r.code)
        if not v:
            continue
        labels = set(v["ge"])
        if r.when > END and labels:
            future.append(r.code)
        if "WE" in labels and not (0 <= r.when < admitted):
            if when is None and not r.done:
                conditional.append(r.code)
            elif when is None or (when >= 0 and r.when <= when) or (r.done and not cleared):
                delayed.append(r.code)
                labels.remove("WE")
        if labels:
            inputs.append((r, labels))
    notes = [
        (missing, "Check the original term, grade and GE record"),
        (transfer, "Request the college’s GE evaluation for these external equivalents"),
        (uncertain, "Verify the course version or ambiguous designation"),
        (delayed, "Writing experience excluded until prior ELWR clearance is documented"),
    ]
    for codes, reason in notes:
        if codes:
            messages.append(reason + " for " + ", ".join(codes) + ".")
    if missing or transfer or uncertain:
        rows.append(_row("ge-evidence", "GE evidence to confirm", "ge", G,
                         detail=" ".join(reason + " for " + ", ".join(codes) + "." for codes, reason in notes if codes)))
    if future:
        messages.append("GE beyond Summer 2027 assumes the latest published designations continue. Recheck each future catalog.")
    if conditional:
        messages.append("Future writing experience depends on ELWR clearance before the course.")
    topical = _assignment(inputs, TOP, (20, 20, 20))
    core = _assignment(inputs, CORE, CORE_TARGETS)
    credited = [r for values in topical.values() for r in values]
    rows.append(_unit_row("ge-topical", "Topical breadth", "ge", G, 52, credited,
                          "Count 52 units. Each area contributes 12–20 units. A course can serve one area and one core literacy."))
    for slot in TOP:
        rows.append(_unit_row("ge-" + slot.lower(), NAMES[slot], "ge", G, 12, topical[slot],
                              f"{slot} requires at least 12 units. Up to 20 count toward the breadth total."))
    for slot, target in zip(CORE, CORE_TARGETS):
        detail = (f"Count {target} units of {slot}. A course can serve only one core literacy." if slot != "OL" else
                  "Use three units of oral skills or writing experience beyond the six-unit writing requirement.")
        if slot in ("WE", "OL"):
            detail += " Writing experience requires prior ELWR clearance after matriculation."
        row = _unit_row("ge-" + slot.lower(), NAMES[slot], "ge", G, target, core[slot], detail)
        if slot in ("WE", "OL") and set(row["counted"]).intersection(conditional):
            row.update(status="review", detail=detail + " Confirm ELWR before relying on these planned units.")
        rows.append(row)
    assumed = set(future)
    for row in rows:
        if assumed.intersection(row["counted"]):
            row["detail"] += " Future catalog designations are projected beyond Summer 2027."
    return rows


def _residence(records, messages, plan):
    dates = {r.term for r in records if r.origin == "ucd" and r.when >= 0}
    earned = future = 0
    for t in dates:
        sessions = [r for r in records if r.term == t and r.origin == "ucd"]
        weight = .5 if t.startswith("Summer") else 1
        minimum = 2 if weight == .5 else 0.01
        if max((r.units for r in sessions if r.done), default=0) >= minimum:
            earned += weight
        elif max((r.units for r in sessions), default=0) >= minimum:
            future += weight
    terms = _row("residence-terms", "Three quarters in residence", "university", R, 3, earned, future,
                 sorted(dates, key=_rank), "At least three quarters. A summer session with a course of two or more units contributes half a quarter.")
    recent = []
    remaining = 45
    mixed = False
    # Same-term external work at a boundary is ordered conservatively.
    for t in sorted({r.when for r in records if r.when >= 0}, reverse=True):
        batch = [r for r in records if r.when == t]
        if sum(r.units for r in batch) > remaining and len({r.origin == "ucd" for r in batch}) > 1:
            mixed = True
        for r in sorted(batch, key=lambda rec: rec.origin == "ucd"):
            number = min(remaining, r.units)
            if r.origin == "ucd" and number > 0:
                recent.append(r._replace(units=number))
            remaining -= number
        if not remaining:
            break
    original_codes = {r.code for r in records if r.origin != "ucd"}
    cutoff = min((r.when for r in recent), default=-1)
    unmatched = any(h.get("posted") and h.get("kind") != "ib" and h.get("course") not in original_codes and
                    (not h.get("term") or _rank(h["term"]) >= cutoff) for h in plan.get("external", ()))
    uncertain = mixed or unmatched or any(r.when < 0 for r in records)
    if uncertain:
        messages.append("Confirm the order of undated or mixed-campus work in the last 45 units.")
    senior = _unit_row("residence-units", "Senior residence", "university", R, 35, recent,
                       "Complete 35 of the final 45 units at UC Davis. Verify any study abroad, extension or residence exception.",
                       "review" if uncertain else None)
    return [terms, senior]


def _area(records, plan, cert):
    if cert:
        return _row("ls-area", "Natural sciences & mathematics", "college", COLLEGES[LS], 1, 1,
                    detail=f"Posted {cert} satisfies the Letters & Science B.S. area requirement.")
    used, special = [], 10
    for r in records:
        if not _natural(r.code) or r.origin not in ("ucd", "transfer", "dual"):
            continue
        if r.code.split()[1] in ("099", "194H", "199"):
            if not special:
                continue
            r = r._replace(units=min(r.units, special))
            special -= r.units
        used.append(r)
    ap = plan.get("apCredit", {})
    for name, score in ap.items():
        if name in NATURAL_EXAMS and score >= 3 and not (name == "Calculus AB" and ap.get("Calculus BC", 0) >= 3):
            used.append(Credit("AP " + name, "", 8 if name == "Calculus BC" else 4, True, origin="exam"))
    return _unit_row("ls-area", "Natural sciences & mathematics", "college", COLLEGES[LS], 90, used,
                     "Count listed courses and eligible AP area credit. Special study contributes at most 10. Confirm IB or other approved substitutions.")


def _college_gpas(plan, college):
    """Only campus letter-grade attempts surviving the repeat policy enter GPAs."""
    source = COLLEGES.get(college, C)
    attempts = [a for a in plan.get("_gpaAttempts", ()) if a.get("grade") in POINTS and (a.get("units") or 0) > 0]
    missing = {r["course"] for r in plan.get("history", ()) if r.get("origin", "ucd") == "ucd" and
               r.get("status") == "completed" and not r.get("grade")}
    major = set(plan.get("_majors", ()))

    def grade_row(key, label, selected, verified):
        units = sum(a["units"] for a in selected)
        points = sum(POINTS[a["grade"]] * a["units"] for a in selected)
        current = points / units if units else 0
        status = "review" if not units or not verified else "remaining" if current < 2 else "completed"
        detail = (f"Current GPA {current:.3f} across {units:g} graded units. " if units else
                  "No qualifying letter grades recorded. ")
        detail += "Maintain 2.000. Repeat-adjusted Davis grades only."
        if not verified:
            detail += " Confirm which courses apply to the major before relying on this estimate."
        if key == "gpa-engineering":
            missing_grades = {c for c in missing if c in COURSES and c.split()[0] in DATA["engineeringSubjects"]}
        else:
            missing_grades = {c for c in missing & major if key == "gpa-major" or _upper(c)}
        if missing_grades:
            status = "review"
            detail += " Supply grades for " + ", ".join(sorted(missing_grades)) + "."
        row = _row(key, label, "college", source, 2, round(current, 3), counted=[a["course"] for a in selected],
                   detail=detail, status=status)
        row["kind"] = "gpa"
        return row

    if college == ENG:
        subjects = DATA["engineeringSubjects"]
        eligible = [a for a in attempts if a["course"] in COURSES and a["course"].split()[0] in subjects]
        return [grade_row("gpa-engineering", "Engineering GPA", eligible, True)]
    if college in (LS, AG, BIO):
        verified = plan.get("_majorProgramSupported", False)
        selected = [a for a in attempts if a["course"] in major]
        rows = [grade_row("gpa-major", "Major GPA", selected, verified)]
        if college != BIO:
            rows.append(grade_row("gpa-upper-major", "Upper-division major GPA",
                                  [a for a in selected if _upper(a["course"])], verified))
        return rows
    return []


def _college(plan, major, records, cert, messages):
    college = major.get("college")
    source = COLLEGES.get(college, major.get("source", C))
    rows = _college_gpas(plan, college)
    upper = [r for r in records if _upper(r.code) and r.origin == "ucd"]
    if college in (LS, AG, BIO):
        rows.append(_unit_row("college-upper", "Upper-division credit", "college", source,
                              54 if college == AG else 64, upper,
                              "Count UC Davis 100–199 coursework. Check limits on independent study and approved outside or graduate credit."))
    if college == LS:
        major_set = set(plan.get("_majors", ()))
        for key, title, pool, target in (
            ("ls-residence", "Upper division in residence", upper, 27),
            ("ls-major-residence", "Upper major units in residence", [r for r in upper if r.code in major_set], 18),
        ):
            rows.append(_unit_row(key, title, "college", source, target, pool,
                                  "Confirm college registration at the time of each Davis course. Extension and Education Abroad do not qualify.",
                                  "review" if sum(r.units for r in pool) >= target or not major_set and key == "ls-major-residence" else None))
        if major.get("degree") == "B.S.":
            rows.append(_area(records, plan, cert))
        elif major.get("degree") == "A.B.":
            exams = plan.get("apCredit", {})
            exam = next((name for name, score in exams.items() if "Language" in name and
                         not name.startswith(("English", "Latin")) and score >= 3), None)
            languages = LANGUAGES
            series = max(([r for r in records if r.code.split(" ")[0] == prefix and r.code.split(" ")[-1] in ("001", "002", "003")]
                          for prefix in languages), key=lambda ids: sum(r.units for r in ids))
            certificate = cert == "IGETC" or (cert == "Cal-GETC" and plan.get("certificationLote"))
            if certificate or exam:
                evidence = "posted IGETC" if cert == "IGETC" else "posted Cal-GETC with the optional UC language area"
                rows.append(_row("ls-language", "Foreign language", "college", source, 1, 1,
                                 detail=f"Satisfied by {evidence}." if certificate else f"Satisfied by posted AP {exam}."))
            else:
                rows.append(_unit_row("ls-language", "Foreign language", "college", source, 15, series,
                                      "Complete three quarters in one language or equivalent. Confirm placement, proficiency or Cal-GETC’s optional Language Other Than English (LOTE) certification."))
        total = sum(r.units for r in records)
        if total >= 200:
            messages.append("At 200 non-exam units prepare a Letters & Science completion plan. Further registration after 225 requires permission.")
    if college == ENG:
        detail = ("Maintain a 2.000 GPA across UC Davis engineering coursework. Confirm letter grades, approved substitutions and major rules "
                  "for the graduation year or the year immediately before it.")
    elif college == AG:
        detail = "Verify 35 of the final 45 units in this college, 2.000 major and upper-major GPAs, and limits on internships."
    elif college == BIO:
        detail = "Verify 2.000 major and Depth Subject Matter GPAs, special studies, transfer work and restricted credit."
    elif college == LS:
        detail = "Verify major GPA course selection, limits on P/NP, transfer work and any restricted credit."
    else:
        detail = "Verify this program’s college requirements, writing, residence and credit limits directly with advising."
    rows.append(_row("college-review", (college or "College") + " checks", "college", source, detail=detail))
    return rows


def evaluate(catalog, plan, major_id):
    """Return reviewable requirement rows with the exact courses allocated."""
    major = catalog.get("majors", {}).get(major_id, {})
    records = _credits(catalog, plan)
    cert = _cert(plan)
    messages = []
    when, cleared, why = _entry(plan, records)
    rows = [_row("elwr", "Entry-level writing", "university", EL, 1, int(cleared),
                 int(not cleared and when is not None), detail=why, status="review" if when is None else None)]
    checks, excluded = _composition(catalog, plan, major_id, records, cert, when, messages)
    rows.extend(checks)
    rows.extend(_ge(plan, records, excluded, cert, when, cleared, messages))
    history = next((r for r in records if r.code in HISTORY and r.origin in ("ucd", "transfer", "dual")), None)
    exam = plan.get("apCredit", {}).get("United States History", 0) >= 3
    posted = plan.get("ahiSatisfied") or exam
    rows.append(_row("ahi", "American history & institutions", "university", AP if exam else AHI, 1,
                     int(bool(posted or history and history.done)), int(bool(not posted and history and not history.done)),
                     [history.code] if history and not posted else [],
                     "Student confirmed prior satisfaction." if plan.get("ahiSatisfied") else
                     "Posted AP United States History provides HIS 017A and 017B equivalents." if exam else
                     "Confirm high-school clearance or complete an approved course. An ACGH designation alone is insufficient."))
    rows.extend(_residence(records, messages, plan))
    gpa = plan.get("_ucGPA")
    rows.append(_row("gpa-university", "University scholarship", "university", SCH, 2, gpa if isinstance(gpa, (int, float)) else 0,
                     detail=(f"Current UC GPA {gpa:.3f}. " if isinstance(gpa, (int, float)) else "") +
                            "Maintain a 2.000 UC GPA for all attempts. Confirm repeat adjustments and work on other UC campuses.",
                     status="review" if not isinstance(gpa, (int, float)) else "remaining" if gpa < 2 else "completed"))
    rows[-1]["kind"] = "gpa"
    missing = [r["course"] for r in plan.get("history", ()) if r.get("origin", "ucd") == "ucd" and
               r.get("status") == "completed" and not r.get("grade")]
    if missing:
        rows[-1]["status"] = "review"
        rows[-1]["detail"] += " Supply the posted grade for " + ", ".join(sorted(missing)) + "."
    rows.extend(_college(plan, major, records, cert, messages))
    return {"rows": rows, "messages": messages, "version": DATA["version"], "year": YEAR,
            "certification": cert, "coverage": DATA["coverage"]}


# Start with diverse, stable four-unit options in the catalog. Verify each
# version again at runtime before showing it as an open option or a swap.
PREFERRED = (
    "HIS 017A", "ASA 001", "AAS 010", "CHI 010", "NAS 001", "NAS 010", "POL 001", "HIS 072A",
    "AHI 001A", "AHI 001B", "PHI 001", "SOC 001", "ECN 001A", "ECN 001B", "SOC 002",
    "ANT 001", "ANT 054", "MCB 010", "EVE 016", "CMN 001", "ANT 015", "EVE 010", "NPB 014",
    "PHY 012", "PLB 010", "EVE 012", "EVE 013", "EVE 020", "NPB 017", "NPB 018",
    "ASA 141", "ASA 115", "ASA 116", "AAS 169", "AAS 172", "AHI 110", "AHI 121", "AHI 122",
    "ANT 102", "ECI 164", "ECI 165", "ECI 122", "CMN 150V", "EDU 114", "EDU 119", "STS 101",
    "NAS 123", "AAS 107C", "AAS 136", "AHI 130", "AHI 150", "ASA 121", "AAS 162", "AAS 163",
    "AAS 116", "AAS 110", "AAS 180", "AHI 186", "AHI 188A", "ASA 130", "ASA 150E",
)
OPEN = tuple(c for c in COURSES if "until" not in COURSES[c] and len(COURSES[c]["versions"]) == 1
             and set(COURSES[c]["versions"][0]) == {"ge"} and COURSES[c]["versions"][0]["ge"])
OPEN_SET = frozenset(OPEN)
SHORTLIST = tuple(c for c in PREFERRED if c in OPEN_SET)
SCIENCE = tuple(c for c in OPEN if _natural(c))
GENERAL = tuple(dict.fromkeys((*SHORTLIST, *SCIENCE, *(c for c in OPEN if _upper(c)))))


def _pool(catalog, plan, ids):
    """(classes already used, open classes to choose from). A class the student skipped is never offered."""
    used = {r.get("course") for r in plan.get("history", ())}
    used.update(c for terms in plan.get("quarters", {}).values() for c in terms)
    used.update(plan.get("examCourses", ()))
    skipped = set(plan.get("skipped", ()))
    available = set().union(*catalog.get("available", {}).values())
    courses = catalog["courses"]
    choices = []
    for code in ids:
        c = courses.get(code)
        if not c or code in used or code in skipped or c.get("units") not in (3, 4, 5) or c.get("variableUnits"):
            continue
        if (c.get("creditLimit") or c.get("prerequisiteText") or c.get("prereq") or c.get("aliases") or
                c.get("unavailableFrom") or c.get("aliasReview")):
            continue
        choices.append((code, c["units"], COURSES[code]["versions"][0]["ge"], _upper(code), code in available))
    return used, choices


def suggestions(catalog, plan, major_id):
    """Propose a complete, conservative set of open coursework for the gaps."""
    result = evaluate(catalog, plan, major_id)
    rows = {row["id"]: row for row in result["rows"]}
    used, choices = _pool(catalog, plan, SHORTLIST)
    courses = catalog["courses"]
    major = catalog.get("majors", {}).get(major_id, {})
    college = major.get("college")
    items = []

    def add(code, reason, swaps, **extra):
        used.add(code)
        items.append(dict(course=code, reason=reason, swaps=list(swaps), source=courses[code].get("source", G),
                          effective=EFFECTIVE, **extra))

    lower = rows["writing-lower"]
    upper = rows["writing-upper"]
    if (rows["elwr"]["status"] == "review" and not result["certification"] and
            plan.get("pathway") != "transfer" and "UWP 007" not in used and "UWP 007" in courses):
        options = [c for c in ("UWP 007Y", "UWP 007V") if c in courses and c not in used]
        add("UWP 007", "Conditional ELWR option. Confirm PATH 3 placement or qualifying UWP 022 and earn C or higher. Remove if already cleared.", options)
    # In Agricultural & Environmental Sciences either class can be the first, so a major's own UWP 104A leaves the second one open.
    second = college == AG and not upper["counted"] and any(c.startswith(("UWP 101", "UWP 102", "UWP 104")) for c in used)
    if (not lower["counted"] or second) and lower["status"] != "completed" and not result["certification"]:
        options = [c for c in ("UWP 001", "ENL 003", "UWP 001Y", "UWP 001V") if c in courses and c not in used]
        if options:
            add(options[0], "Lower composition. Clear ELWR first and earn C- or higher.", options[1:3], requiresElwr=True)
    approved = {c for g in major.get("groups", ()) for c in g["courses"] if c.startswith("UWP 1")}
    if not upper["counted"] and not any(c.startswith(("UWP 101", "UWP 102", "UWP 104")) for c in used):
        upper_options = ("UWP 101", "UWP 101Y", "UWP 101V", "UWP 104E", "UWP 102E")
        options = [c for c in upper_options if c in courses and c not in used and (college != ENG or c in approved)]
        if options:
            minimum = 84 if college == LS else 90
            add(options[0], f"Upper composition after approved lower writing and {minimum} prior units. Confirm upper standing and earn C- or higher.",
                options[1:3], minUnitsBefore=minimum)
    language = rows.get("ls-language")
    if language and language["status"] == "remaining":
        # Keep going in the language the student started. Otherwise it's Spanish.
        subject = next((c.split()[0] for c in language["counted"]), "SPA")
        for i in range(1, 4):
            code = f"{subject} 00{i}"
            if code in courses and not any(c.startswith(code) for c in used):
                why = ("Confirm your placement and prior high-school credit." if i == 1 else
                       f"Complete {subject} 00{i-1} or verify equivalent placement first.")
                add(code, "Three-quarter Letters & Science A.B. language sequence. " + why, [])
    need_ahi = rows["ahi"]["status"] == "remaining"
    topical = {s: rows["ge-" + s.lower()]["completed"] + rows["ge-" + s.lower()]["planned"]
               for s in TOP if "ge-" + s.lower() in rows}
    core = {s: max(0, r["target"] - r["completed"] - r["planned"]) for s in CORE
            if (r := rows.get("ge-" + s.lower()))}
    ud = rows.get("college-upper", {})
    higher = ud.get("target", 0) - ud.get("completed", 0) - ud.get("planned", 0)
    natural = rows.get("ls-area", {})
    science = natural.get("target", 0) - natural.get("completed", 0) - natural.get("planned", 0)
    for _ in range(24):
        left = max(0, 52 - sum(topical.values())) if topical else 0
        if not (left or need_ahi or any(core.values())):
            break
        best = None
        for code, units, tags, high, offered in choices:
            if code in used:
                continue
            tb = max((s for s in TOP if s in tags and s in topical and topical[s] < 20 and left),
                     key=lambda s: 20 - topical[s], default=None)
            core_tag = max((s for s in CORE if core.get(s) and (s in tags or s == "OL" and "WE" in tags)),
                           key=lambda s: min(core[s], units), default=None)
            ahi = need_ahi and code in HISTORY
            gain = (min(units, 20 - topical[tb], left) if tb else 0) + (min(units, core[core_tag]) if core_tag else 0)
            if not (ahi or gain):
                continue
            quality = (int(ahi), gain, int(high and higher > 0), int(science > 0 and _natural(code)), int(offered),
                       int(bool(tb and topical[tb] < 12)), int(units == 4))
            if best is None or quality > best[0]:
                best = (quality, code, units, tb, core_tag, ahi)
        if best is None:
            break
        _, code, units, t, k, a = best
        why = []
        if t:
            topical[t] = min(topical[t] + units, 20)
            why.append(NAMES[t])
        if k:
            core[k] = max(0, core[k] - units)
            why.append(NAMES[k].lower())
        if a:
            need_ahi = False
            why.append("American history & institutions")
        high = _upper(code) and higher > 0
        if high:
            higher -= units
            why.append("upper-division credit")
        sci = science > 0 and _natural(code)
        if sci:
            science -= units
            why.append("natural sciences area")
        swaps = [c for c, u, tags, h, _ in choices if c != code and c not in used and u >= units and
                 (not t or t in tags) and (not k or k in tags or k == "OL" and "WE" in tags) and
                 (not a or c in HISTORY) and (not high or h) and (not sci or _natural(c))]
        reason = "Covers " + ", ".join(why) + "."
        writing = k == "WE" or (k == "OL" and "OL" not in designations(code, "Fall 2026"))
        if writing:
            reason += " Requires prior ELWR clearance for writing credit."
        # The GE areas this class holds a place for. A student may pick any
        # other class that covers them; see backend/fouryear.py.
        add(code, reason, swaps, requiresElwr=writing, ge=[x for x in (t, k) if x])
    for item in items:
        item["swaps"] = [code for code in item["swaps"] if code not in used][:3]
    return items


def electives(catalog, plan, major_id, units):
    """Fill residual units with distinct courses, prioritizing college gaps."""
    if units <= 0:
        return []
    records = _credits(catalog, plan)
    major = catalog.get("majors", {}).get(major_id, {})
    college = major.get("college")
    natural = _area(records, plan, _cert(plan)) if college == LS and major.get("degree") == "B.S." else {}
    science = natural.get("target", 0) - natural.get("completed", 0) - natural.get("planned", 0)
    higher = {LS: 64, BIO: 64, AG: 54}.get(college, 0) - sum(r.units for r in records if _upper(r.code) and r.origin == "ucd")
    used, choices = _pool(catalog, plan, GENERAL)
    items = []
    for _ in range(60):
        if units <= 0:
            break
        def score(item):
            code, u, _, high, offered = item
            sci = science > 0 and _natural(code)
            up = high and higher > 0
            return (int(sci) + int(up), int(sci), int(offered), -abs(u - min(units, 4)), int(high))
        option = max((x for x in choices if x[0] not in used), key=score, default=None)
        if not option:
            break
        code, size, _, high, _ = option
        sci = science > 0 and _natural(code)
        up = high and higher > 0
        parts = ["degree units"]
        if sci:
            science -= size
            parts.append("the natural sciences area")
        if up:
            higher -= size
            parts.append("upper-division units")
        units -= size
        used.add(code)
        items.append(dict(course=code, reason="Elective for " + " and ".join(parts) + ". Check the term offering.",
                          swaps=[], source=catalog["courses"][code].get("source", G), effective=EFFECTIVE,
                          _needs=(size, up, sci)))
    for item in items:
        size, up, sci = item.pop("_needs")
        item["swaps"] = [c for c, u, _, high, _ in choices if c not in used and u == size and
                         (not up or high) and (not sci or _natural(c))][:3]
    return items
