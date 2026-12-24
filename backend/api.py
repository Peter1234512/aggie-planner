"""Local API for the versioned catalog, separate workspaces and both engines."""
import json
import os
import re
from contextlib import closing
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import breadth, fouryear, ge_picker, gpa as gpa_tools, ics, ratings, routes, switch as switching, workspaces, year as year_tools
from .degree import GRADES, term_rank
from .eligibility import retake_allowed, metadata
from .seed import CATALOG, CS, DEMO, OFFERINGS, TERMS, availability, empty_draft
from .sections import PROFESSORS, REAL_OFFERINGS, SECTION_STATS
from .solver import MAX_BLOCKS, MAX_BUNDLES, MAX_COURSES, solve, validate_request

DB = Path(os.getenv("AGGIE_DB", Path(__file__).resolve().parents[1] / "planner.sqlite3"))
app = FastAPI(title="Aggie Course Planner", version="3.0")
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=3)
N_OPTIONS = 3
CATALOG.update(availability(REAL_OFFERINGS))
for code, expr in routes.structured_prereqs().items():
    CATALOG["courses"][code]["prereq"] = expr

Workspace = Literal["personal", "demo", "legacy"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True,
                              allow_inf_nan=False)


class Block(Model):
    days: list[int] = Field(min_length=1, max_length=5)
    label: str = Field(min_length=1, max_length=48)
    start: int
    end: int


class Weights(Model):
    later: int
    gaps: int
    days: int


def known(codes):
    if any(c not in CATALOG["courses"] for c in codes):
        raise ValueError("Choose a course from the local catalog.")


class Schedule(Model):
    term: str
    courses: list[str] = Field(max_length=MAX_COURSES)
    blocked: list[Block] = Field(max_length=MAX_BLOCKS)
    preferences: Weights
    instructors: dict[str, str] = Field(default_factory=dict, max_length=MAX_COURSES)
    preferGrading: bool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.term not in TERMS:
            raise ValueError("Choose a supported quarter.")
        known(self.courses)
        validate_request(self.courses, [b.model_dump() for b in self.blocked],
                         self.preferences.model_dump(), self.instructors, self.preferGrading)
        if set(self.instructors) - set(self.courses) or any(
                not v or len(v) > 150 for v in self.instructors.values()):
            raise ValueError("Choose an instructor for a selected course.")
        return self


Quarter = str  # Dates outside the planning horizon are allowed in academic history.
DATE = r"^(Fall|Winter|Spring|Summer) (19|20)\d{2}$"


class Exam(Model):
    name: str = Field(min_length=1, max_length=120)
    year: int = Field(ge=1950, le=2099)
    score: int = Field(ge=1, le=5)
    posted: bool


class External(Model):
    kind: Literal["transfer", "dual", "ib", "other"]
    label: str = Field(min_length=1, max_length=160)
    units: float = Field(ge=0, le=300)
    posted: bool
    course: str | None = None
    approved: bool = False
    term: Quarter | None = Field(default=None, pattern=DATE)
    grade: str | None = None

    @model_validator(mode="after")
    def check_credit(self):
        if self.course:
            known([self.course])
        if self.approved and not self.course:
            raise ValueError("Choose the exact course on the articulation decision.")
        if self.grade not in GRADES + ["P", "NP", "I", "W", None]:
            raise ValueError("Choose the grade on the transcript.")
        if self.kind == "ib" and self.grade:
            raise ValueError("IB exams do not have course grades.")
        return self


class Approval(Model):
    kind: Literal["placement", "equivalency", "restriction"]
    course: str
    term: Quarter | None = Field(default=None, pattern=DATE)
    note: str = Field(min_length=1, max_length=300)


class History(Model):
    id: str | None = Field(default=None, max_length=80)
    gradePostedTerm: Quarter | None = Field(default=None, pattern=DATE)
    course: str
    status: Literal["completed", "in_progress"]
    grade: str | None = None
    term: str | None = None
    units: float | None = Field(default=None, ge=0, le=40)

    @model_validator(mode="after")
    def grade_matches(self) -> Self:
        if self.gradePostedTerm and (self.status == "in_progress" or not self.term or
                                     not re.fullmatch(DATE, self.term) or
                                     term_rank(self.gradePostedTerm) < term_rank(self.term)):
            raise ValueError("A final grade must post in or after the completed course quarter.")
        if self.status == "in_progress" and self.grade is not None:
            raise ValueError("Leave in-progress grades blank.")
        if self.grade not in GRADES + ["P", "NP", "I", "W", None]:
            raise ValueError("Select a recognized grade or leave the grade blank.")
        if self.term and not re.fullmatch(DATE, self.term):
            raise ValueError("Choose a valid quarter and year.")
        return self


class Plan(Model):
    exams: list[Exam] = Field(default_factory=list, max_length=80)
    external: list[External] = Field(default_factory=list, max_length=300)
    approvals: list[Approval] = Field(default_factory=list, max_length=100)
    pathway: Literal["first_year", "transfer"] = "first_year"
    certification: Literal["none", "igetc", "cal_getc", "partial"] = "none"
    certificationPosted: bool = False
    certificationLote: bool = False
    admissionTerm: Quarter | None = Field(default=None, pattern=DATE)
    elwrTerm: str | None = Field(default=None, pattern=r"^(prior|(Fall|Winter|Spring|Summer) (19|20)\d{2})$")
    ahiSatisfied: bool = False
    standing: Literal["unknown", "good", "notice"] = "unknown"
    advising: bool = False
    history: list[History] = Field(max_length=300)
    quarters: dict[str, list[str]] = Field(max_length=len(TERMS))
    exceptions: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if set(self.quarters) - set(TERMS):
            raise ValueError("Choose a quarter from the catalog.")
        known([h.course for h in self.history] + [a.course for a in self.approvals])
        attempts = {(h.course, h.term or None) for h in self.history}
        ids = [h.id for h in self.history if h.id]
        if len(attempts) != len(self.history) or len(ids) != len(set(ids)):
            raise ValueError("Use a distinct quarter for each attempt at the same course.")
        latest = {h.course: h for h in sorted(self.history, key=lambda h: term_rank(h.term))}
        codes = [c for c, h in latest.items() if h.status != "completed" or not retake_allowed(h.grade)]
        for term in self.quarters.values():
            if len(term) > 64:
                raise ValueError("This quarter has too many entries.")
            codes.extend(term)
        known(codes)
        if len(set(codes)) != len(codes):
            raise ValueError("Already recorded or planned. Check the repeat grade or move the existing course.")
        if any(not 1 <= len(e) <= 300 for e in self.exceptions):
            raise ValueError("Use 1–300 characters for each exception.")
        return self


class Settings(Model):
    summers: bool = False
    breaks: list[str] = Field(default_factory=list, max_length=len(TERMS))
    searchLimit: int = Field(default=2000, ge=1, le=20000)
    tracks: dict[str, str] = Field(default_factory=dict, max_length=5)
    current: str
    targets: list[str] = Field(max_length=4)
    year: str
    start: str
    graduation: str
    load: int = Field(ge=4, le=24)
    lockedCourses: list[str] = Field(default_factory=list, max_length=300)
    lockedTerms: list[str] = Field(default_factory=list, max_length=len(TERMS))

    @model_validator(mode="after")
    def validate_goals(self):
        if any(m not in routes.tracks() or track not in routes.tracks()[m]
               for m, track in self.tracks.items()):
            raise ValueError("Select a supported track from this catalog.")
        majors = [self.current, *self.targets]
        if len(set(majors)) != len(majors) or any(m not in CATALOG["majors"] for m in majors):
            raise ValueError("Select distinct majors from this catalog.")
        if self.year != CATALOG["year"]:
            raise ValueError("This catalog year is unavailable.")
        if any(t not in TERMS for t in [self.start, self.graduation, *self.lockedTerms, *self.breaks]):
            raise ValueError("Choose a quarter in the planning horizon.")
        if TERMS.index(self.graduation) < TERMS.index(self.start):
            raise ValueError("Graduation cannot be earlier than the first planned quarter.")
        known(self.lockedCourses)
        return self


class Selected(Model):
    swaps: dict[str, list[str]] = Field(default_factory=dict, max_length=300)
    id: str = Field(max_length=240)
    label: str = Field(max_length=120)
    major: str
    reasons: dict[str, str] = Field(default_factory=dict, max_length=300)
    # GE classes the plan holds a place with, and the areas each one holds.
    slots: dict[str, list[str]] = Field(default_factory=dict, max_length=60)


class CustomMeeting(Model):
    kind: str = Field(default="Lecture", max_length=40, pattern=r"^[A-Z][A-Za-z /-]*$")
    days: list[int] = Field(min_length=1, max_length=5)
    start: int = Field(ge=0, le=1439)
    end: int = Field(ge=1, le=1440)
    location: str = Field(default="", max_length=60)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if any(d not in range(5) for d in self.days) or len(set(self.days)) != len(self.days):
            raise ValueError("Pick weekdays from Monday to Friday, each once.")
        if self.end <= self.start:
            raise ValueError("A class must end after it starts.")
        return self


class CustomSection(Model):
    """Typed in, or pasted from Class Search: then it has a CRN and the day it was copied."""
    id: str = Field(min_length=1, max_length=24)
    crn: str | None = Field(default=None, pattern=r"^\d{5}$")
    copied: str | None = Field(default=None, max_length=10)  # Like "2026-12-24".
    gap: bool = False  # It also has a meeting with no weekday time.
    instructor: str | None = Field(default=None, max_length=80)
    meetings: list[CustomMeeting] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.copied and not self.crn:
            raise ValueError("A section from Class Search needs its CRN.")
        if self.copied and date.fromisoformat(self.copied).isoformat() != self.copied:
            raise ValueError("The day a section was copied should look like 2026-12-24.")
        return self


Custom = dict[str, dict[str, list[CustomSection]]]


def check_custom(custom):
    for term, courses in custom.items():
        if term not in TERMS:
            raise ValueError("Choose a quarter in the planning horizon.")
        known(list(courses))
        if len(courses) > 16 or any(len(v) > MAX_BUNDLES for v in courses.values()):
            raise ValueError(f"Enter at most {MAX_BUNDLES} sections for at most 16 classes per quarter.")
        for sections in courses.values():
            ids = [x.id for x in sections]
            if len(set(ids)) != len(ids):
                raise ValueError("Give each section a different name.")


class YearPrefs(Model):
    picks: dict[str, int] = Field(default_factory=dict, max_length=len(TERMS))
    pins: dict[str, dict[str, str]] = Field(default_factory=dict, max_length=len(TERMS))

    @model_validator(mode="after")
    def valid(self) -> Self:
        if set(self.picks) - set(TERMS) or set(self.pins) - set(TERMS):
            raise ValueError("Choose a quarter in the planning horizon.")
        if any(not 0 <= v < N_OPTIONS for v in self.picks.values()):
            raise ValueError("Choose one of the schedule options.")
        for pins in self.pins.values():
            known(list(pins))
            if any(not 0 < len(n) <= 150 for n in pins.values()):
                raise ValueError("Choose an instructor for a selected course.")
        return self


class Draft(Model):
    demo: bool
    screen: Literal["courses", "degree", "schedule", "catalog", "professors"]
    view: Literal["calendar", "list"]
    option: int = Field(ge=0, lt=N_OPTIONS)
    generated: bool
    schedule: Schedule
    plan: Plan
    confirmed: bool = False
    settings: Settings | None = None
    selected: Selected | None = None
    custom: Custom = Field(default_factory=dict, max_length=len(TERMS))
    year: YearPrefs = Field(default_factory=YearPrefs)

    @model_validator(mode="after")
    def valid_draft(self):
        check_custom(self.custom)
        if (self.settings or self.selected or self.generated) and not self.confirmed:
            raise ValueError("Save your course history or confirm that you have no courses yet.")
        if self.selected and self.selected.major not in CATALOG["majors"]:
            raise ValueError("Unknown selected major.")
        if self.settings:
            scheduled = {c for quarter in self.plan.quarters.values() for c in quarter}
            if set(self.settings.lockedCourses) - scheduled:
                raise ValueError("Unlock a course before removing it from your plan.")
        return self


class Revision(Model):
    revision: int = Field(ge=0)


class Save(Revision):
    draft: Draft


class Reset(Revision):
    demo: bool


class RouteRequest(Model):
    settings: Settings
    plan: Plan
    confirmed: Literal[True]


def feedback(status, messages):
    return dict(status=status, visited=0, found=0, messages=messages, schedules=[])


def scheduled_checks(request, plan, major, current=None, tracks=None):
    # Replace this term with the requested list. A different same-term course
    # cannot supply concurrent credit unless it is actually in the request.
    record = dict(plan.model_dump(), currentMajor=current, tracks=tracks or {})
    record["quarters"] = {t: [c for c in ids if c not in request.courses]
                          for t, ids in record["quarters"].items()}
    record["quarters"][request.term] = request.courses
    checks = routes.evaluate_selected(CATALOG, record, major)["checks"]
    rows = {row["course"]: row for row in checks if row["term"] == request.term}
    return [rows.get(c) or unavailable(c, request.term) for c in request.courses]


def unavailable(code, term):
    return dict(course=code, term=term, status="review",
                message="Already in your record or overlapping credit. Verify repeat eligibility.",
                **metadata(code, CATALOG["courses"][code], term))


def run(request: Schedule, *, sample=False, plan=None, major="", current=None, tracks=None):
    if not request.courses:
        raise HTTPException(422, "Choose at least one course before generating schedules.")
    source = OFFERINGS if sample else REAL_OFFERINGS
    offerings = source.get(request.term, {})
    warnings = []
    if not sample:
        if plan is None:
            plan = Plan(history=[], quarters={})
        checks = scheduled_checks(request, plan, major, current, tracks)
        for row in checks:
            if row["status"] != "met":
                warnings.append(row)
        blockers = [row["course"] + " · " + row["message"] for row in warnings
                    if row["status"] in ("missing", "review")]
        if blockers:
            missing = [c for c in request.courses if not offerings.get(c)]
            if missing:
                blockers.append("No published sections in this snapshot for " + ", ".join(missing) + ".")
            return {**feedback("prerequisites", blockers), "checks": checks}
    try:
        result = solve(request.courses, offerings, [b.model_dump() for b in request.blocked],
                       request.preferences.model_dump(), limit=N_OPTIONS,
                       instructors=request.instructors, prefer_grading=request.preferGrading)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    result["messages"].extend(row["course"] + " · " + row["message"] for row in warnings)
    result["conditional"] = bool(warnings)
    if not sample:
        result["checks"] = checks
        for row in checks:
            if row["status"] == "met" and row.get("registrationRule") == "firstPass" and not any(
                    a.kind == "restriction" and a.course == row["course"] and a.term in (None, row["term"])
                    for a in plan.approvals):
                result["messages"].append(row["course"] + " · Verify access during your registration pass.")
                result["conditional"] = True
    return result


@app.post("/api/schedules")
def schedules(request: Schedule, demo: bool = False):
    """Stateless search with no assumed prior credit. Saved drafts include history."""
    return run(request, sample=demo)


@app.post("/api/evaluate")
def evaluate_plan(plan: Plan, major: str = CS, current: str | None = None):
    """The original stateless v1 endpoint defaults to its CS fixture."""
    if major not in CATALOG["majors"] or (current and current not in CATALOG["majors"]):
        raise HTTPException(422, "Choose a catalog major.")
    return routes.evaluate_selected(CATALOG, dict(plan.model_dump(), currentMajor=current), major)


@app.post("/api/routes")
def options(request: RouteRequest):
    return routes.generate(CATALOG, request.plan.model_dump(), request.settings.model_dump())


@lru_cache(maxsize=8)
def _routes(key):
    # Navigating between views and changing section preferences leave all
    # academic inputs unchanged. An edited grade always produces a new key.
    plan, settings = json.loads(key)
    return routes.generate(CATALOG, plan, settings)


class Lookup(Model):
    plan: Plan
    courses: list[str] = Field(min_length=1, max_length=16)
    term: str
    major: str | None = None
    current: str | None = None
    tracks: dict[str, str] = Field(default_factory=dict, max_length=5)
    replace: str | None = None


@app.post("/api/eligibility")
def lookup(request: Lookup):
    """Test each possible addition independently, with only real co-enrollments."""
    if request.term not in TERMS or any(c not in CATALOG["courses"] for c in request.courses):
        raise HTTPException(422, "Choose a catalog course and a modeled quarter.")
    if any(m and m not in CATALOG["majors"] for m in (request.current, request.major)):
        raise HTTPException(422, "Choose a catalog major.")
    record = dict(request.plan.model_dump(), currentMajor=request.current, tracks=request.tracks)
    major = request.major or request.current or ""
    baseline = routes.evaluate_selected(CATALOG, record, major) if request.replace else None
    rows = []
    for code in request.courses:
        quarters = {t: [c for c in ids if c not in (code, request.replace)]
                    for t, ids in record["quarters"].items()}
        quarters.setdefault(request.term, []).append(code)
        audit = routes.evaluate_selected(CATALOG, {**record, "quarters": quarters}, major)
        row = next((r for r in audit["checks"] if r["course"] == code and r["term"] == request.term), None)
        if baseline and row and row["status"] in ("met", "conditional"):
            # Re-check saved alternatives after a student edits the route or a grade.
            problems = set(audit["excludedCourses"]) - set(baseline["excludedCourses"])
            previous = {r["id"] for r in baseline["requirements"] if r["status"] in ("completed", "planned")}
            reopened = [r["label"] for r in audit["requirements"] if r["id"] in previous
                        and r["status"] in ("remaining", "review")]
            if problems or reopened:
                row = dict(row, status="review", message=row["message"] +
                           " This change would reopen " + ", ".join(sorted(problems) + reopened) + ".")
        rows.append(row or unavailable(code, request.term))
    return rows


def snapshot(draft: Draft, revision: int):
    plan = draft.plan.model_dump()
    if draft.settings:
        plan.update(currentMajor=draft.settings.current, tracks=draft.settings.tracks)
    major = draft.selected.major if draft.selected else draft.settings.current if draft.settings else CS if draft.demo else ""
    evaluation = routes.evaluate_selected(CATALOG, plan, major)
    comparison = _routes(json.dumps([plan, draft.settings.model_dump()], sort_keys=True)) if draft.settings else None
    result = run(draft.schedule, sample=draft.demo, plan=draft.plan, major=major,
                 current=plan.get("currentMajor"), tracks=plan.get("tracks")) if draft.generated else None
    if draft.option and (not result or draft.option >= len(result["schedules"])):
        draft = draft.model_copy(update={"option": 0})
    gpa = gpa_tools.summary(CATALOG, plan, evaluation["ledger"], plan.get("currentMajor") or major)
    four = fouryear.view(CATALOG, plan, draft.settings.model_dump(), evaluation) if draft.settings else None
    return dict(draft=draft, revision=revision, evaluation=evaluation,
                recommendations=comparison, result=result, gpa=gpa, fourYear=four)


class WhatIf(Model):
    plan: Plan
    major: str | None = None
    guesses: dict[str, str] = Field(default_factory=dict, max_length=300)


@app.post("/api/gpa/whatif")
def gpa_what_if(request: WhatIf):
    """GPA if each planned course in `guesses` ends with the guessed grade."""
    if request.major and request.major not in CATALOG["majors"]:
        raise HTTPException(422, "Choose a catalog major.")
    if any(g not in gpa_tools.CHOICES for g in request.guesses.values()):
        raise HTTPException(422, "Pick a letter grade from A+ to F.")
    plan = request.plan.model_dump()
    return {"gpa": gpa_tools.what_if(CATALOG, plan, request.major or "", request.guesses)}


class GeRequest(Model):
    plan: Plan
    major: str | None = None
    tracks: dict[str, str] = Field(default_factory=dict, max_length=5)
    area: str
    term: str
    query: str = Field(default="", max_length=80)
    limit: int = Field(default=40, ge=1, le=200)


class ExamPreview(Model):
    exams: list[Exam] = Field(max_length=80)
    major: str | None = None


@app.post("/api/exams/preview")
def exam_preview(request: ExamPreview):
    """What these AP scores alone are worth: units, courses, limits and notes."""
    from . import credits
    if request.major and request.major not in CATALOG["majors"]:
        raise HTTPException(422, "Choose a catalog major.")
    record = dict(history=[], quarters={}, exams=[e.model_dump() for e in request.exams])
    plan, ledger = credits.normalize(CATALOG, record, request.major or None)
    rows = [e for e in ledger["entries"] if e["category"] == "exam"]
    return {"rows": rows, "units": ledger["exam"], "expected": ledger["expectedExam"],
            "covered": plan["examCourses"], "source": credits.SOURCES["ap"]}


@app.post("/api/ge")
def ge_options(request: GeRequest):
    """GE classes for one area, best double-dippers first, plus what is still needed."""
    if request.term not in TERMS:
        raise HTTPException(422, "Choose a quarter in the planning horizon.")
    if request.major and request.major not in CATALOG["majors"]:
        raise HTTPException(422, "Choose a catalog major.")
    record = dict(request.plan.model_dump(), currentMajor=request.major, tracks=request.tracks)
    evaluation = routes.evaluate_selected(CATALOG, record, request.major or "")
    try:
        result = ge_picker.options(CATALOG, record, evaluation, request.area, request.term,
                                   request.query, request.limit)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {**result, "areas": list(ge_picker.needs(evaluation).values())}


class FourYearRequest(Model):
    plan: Plan
    settings: Settings


@app.post("/api/fouryear")
def four_year(request: FourYearRequest):
    """The four-year grid: running units toward 180, offering marks and an on-time answer."""
    s = request.settings.model_dump()
    if s["start"] not in TERMS or s["graduation"] not in TERMS:
        raise HTTPException(422, "Choose quarters in the planning horizon.")
    record = dict(request.plan.model_dump(), currentMajor=s["current"], tracks=s["tracks"])
    evaluation = routes.evaluate_selected(CATALOG, record, s["current"])
    return fouryear.view(CATALOG, record, s, evaluation)


class SwitchRequest(Model):
    plan: Plan
    current: str | None = None
    target: str
    tracks: dict[str, str] = Field(default_factory=dict, max_length=5)
    start: str = "Winter 2027"
    graduation: str = "Spring 2030"
    load: int = Field(default=16, ge=4, le=24)
    summers: bool = False


@app.post("/api/switch")
def switch_major(request: SwitchRequest):
    """Prep classes, GPA minimums and timing for switching to one major."""
    if request.target not in CATALOG["majors"] or (request.current and request.current not in CATALOG["majors"]):
        raise HTTPException(422, "Choose a catalog major.")
    if request.start not in TERMS or request.graduation not in TERMS:
        raise HTTPException(422, "Choose a quarter in the planning horizon.")
    if TERMS.index(request.graduation) < TERMS.index(request.start):
        raise HTTPException(422, "Graduation cannot be earlier than the first planned quarter.")
    tracks = {m: t for m, t in request.tracks.items() if m in routes.tracks() and t in routes.tracks()[m]}
    settings = dict(summers=request.summers, breaks=[], searchLimit=2000, tracks=tracks,
                    current=request.current or request.target, targets=[], year=CATALOG["year"],
                    start=request.start, graduation=request.graduation, load=request.load,
                    lockedCourses=[], lockedTerms=[])
    return switching.summary(CATALOG, request.plan.model_dump(), request.current, request.target, settings)


class YearRequest(Model):
    quarters: dict[str, list[str]] = Field(max_length=len(TERMS))
    custom: Custom = Field(default_factory=dict, max_length=len(TERMS))
    blocked: list[Block] = Field(default_factory=list, max_length=MAX_BLOCKS)
    preferences: Weights = Field(default_factory=lambda: Weights(later=3, gaps=3, days=3))
    pins: dict[str, dict[str, str]] = Field(default_factory=dict, max_length=len(TERMS))
    year: str = "Fall 2026"
    summer: bool = False
    demo: bool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        check_custom(self.custom)
        if set(self.quarters) - set(TERMS):
            raise ValueError("Choose a quarter from the catalog.")
        known([c for codes in self.quarters.values() for c in codes])
        return self


@app.post("/api/year")
def year_schedule(request: YearRequest):
    """Weekly schedules for every quarter of one academic year."""
    try:
        terms = year_tools.academic_year(request.year, request.summer)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if any(t not in TERMS for t in terms):
        raise HTTPException(422, "That academic year is outside the planning horizon.")
    custom = {t: {c: [x.model_dump() for x in v] for c, v in courses.items()}
              for t, courses in request.custom.items()}
    return year_tools.build(request.quarters, OFFERINGS if request.demo else REAL_OFFERINGS, custom,
                            [b.model_dump() for b in request.blocked], request.preferences.model_dump(),
                            request.pins, request.year, request.summer)


class LinksRequest(Model):
    names: list[str] = Field(min_length=1, max_length=40)
    subject: str | None = Field(default=None, max_length=8)


@app.post("/api/rmp")
def professor_links(request: LinksRequest):
    """RateMyProfessors links: a hand-checked profile, otherwise a UC Davis search. No ratings."""
    if any(not 1 <= len(n) <= 80 for n in request.names):
        raise HTTPException(422, "Use 1–80 characters for each name.")
    return ratings.links(request.names, request.subject)


class CalendarMeeting(Model):
    kind: str = Field(default="", max_length=40)
    days: list[int] = Field(min_length=1, max_length=7)
    start: int = Field(ge=0, le=24 * 60)
    end: int = Field(ge=0, le=24 * 60)
    location: str = Field(default="", max_length=80)


class CalendarSection(Model):
    course: str = Field(min_length=1, max_length=16)
    id: str = Field(default="", max_length=16)
    crn: str | None = Field(default=None, max_length=12)
    instructor: str | None = Field(default=None, max_length=80)
    meetings: list[CalendarMeeting] = Field(min_length=1, max_length=12)


class CalendarRequest(Model):
    term: str = Field(min_length=1, max_length=20)
    sections: list[CalendarSection] = Field(min_length=1, max_length=MAX_COURSES)
    option: int | None = Field(default=None, ge=1, le=99)


@app.post("/api/calendar")
def calendar_file(request: CalendarRequest):
    """An .ics file: each class repeats weekly through the quarter and skips campus holidays."""
    if any(not 0 <= d <= 6 for s in request.sections for m in s.meetings for d in m.days):
        raise HTTPException(422, "Days go from 0 (Monday) to 6 (Sunday).")
    if not ics.dates(request.term):
        raise HTTPException(404, f"We don't have the first and last days of {request.term} yet.")
    try:
        text = ics.build(request.term, [s.model_dump() for s in request.sections], title=lambda code: (CATALOG["courses"].get(code) or {}).get("title", ""))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    name = ics.file_name(request.term, request.option)
    return Response(text, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@lru_cache(maxsize=2)
def catalog_ge():
    """GE areas each course carries in the first quarter of the catalog year."""
    found = {}
    for code in breadth.COURSES:
        areas = [a for a in breadth.designations(code, TERMS[0]) if a in ge_picker.AREAS]
        if areas and code in CATALOG["courses"]:
            found[code] = areas
    return found


def catalog_bytes(demo):
    from . import credits
    groups = OFFERINGS if demo else REAL_OFFERINGS
    data = {**CATALOG, **availability(groups), "supported": routes.covered(),
            "tracks": routes.tracks(), "examOptions": credits.exam_options(), "examYears": credits.EXAM_YEARS,
            "modelLabels": {code: rules["label"] for code, rules in routes.PROGRAMS.items()},
            "sections": groups, "professors": PROFESSORS, "sectionStats": SECTION_STATS,
            "published": REAL_OFFERINGS, "demo": demo, "ge": catalog_ge(),
            "geNames": {code: name for code, (name, _) in ge_picker.AREAS.items()}}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


@app.get("/api/catalog")
def catalog(demo: bool = False):
    return Response(catalog_bytes(demo), media_type="application/json")


@app.get("/api/bootstrap")
def bootstrap(workspace: Workspace = "personal"):
    with closing(workspaces.connect(DB)) as db:
        row = workspaces.read(db, workspace)
        legacy = workspaces.read(db, "legacy") is not None
    if row is None:
        raise HTTPException(404, "That draft was not found.")
    revision, body = row
    return {**snapshot(Draft.model_validate_json(body), revision),
            "workspace": workspace, "hasLegacy": legacy, "demoName": DEMO["name"]}


@app.put("/api/draft")
def save(request: Save, workspace: Workspace = "personal"):
    if request.draft.demo != (workspace != "personal"):
        raise HTTPException(422, "Personal and sample drafts must stay separate.")
    response = snapshot(request.draft, request.revision + 1)
    with closing(workspaces.connect(DB)) as db:
        if not workspaces.write(db, workspace, request.revision, response["draft"].model_dump_json()):
            raise HTTPException(409, "A newer draft is saved in another tab. Reload to see it.")
    return response


@app.post("/api/reset")
def reset(request: Reset):
    workspace = "demo" if request.demo else "personal"
    data = workspaces.upgraded(DEMO["draft"], sample=True) if request.demo else empty_draft()
    with closing(workspaces.connect(DB)) as db:
        workspaces.read(db, workspace)
    return save(Save(revision=request.revision, draft=Draft.model_validate(data)), workspace)
