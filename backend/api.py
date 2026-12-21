"""Local API for the versioned catalog, separate workspaces and both engines."""
import json
import os
import re
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import routes, workspaces
from .degree import GRADES
from .seed import CATALOG, CS, DEMO, OFFERINGS, TERMS, availability, empty_draft
from .sections import PROFESSORS, REAL_OFFERINGS, SECTION_STATS
from .solver import MAX_BLOCKS, MAX_COURSES, solve, validate_request

DB = Path(os.getenv("AGGIE_DB", Path(__file__).resolve().parents[1] / "planner.sqlite3"))
app = FastAPI(title="Aggie Course Planner", version="2.0")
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


class History(Model):
    course: str
    status: Literal["completed", "in_progress"]
    grade: str | None = None
    term: str | None = None
    units: float | None = Field(default=None, ge=0, le=40)

    @model_validator(mode="after")
    def grade_matches(self) -> Self:
        if self.status == "in_progress" and self.grade is not None:
            raise ValueError("Leave in-progress grades blank.")
        if self.grade not in GRADES + ["P", "NP", "I", "W", None]:
            raise ValueError("Select a recognized grade or leave the grade blank.")
        if self.term and not re.fullmatch(r"(Fall|Winter|Spring|Summer) (19|20)\d{2}", self.term):
            raise ValueError("Choose a valid quarter and year.")
        return self


class Plan(Model):
    history: list[History] = Field(max_length=300)
    quarters: dict[str, list[str]] = Field(max_length=len(TERMS))
    exceptions: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if set(self.quarters) - set(TERMS):
            raise ValueError("Choose a quarter from the catalog.")
        codes = [item.course for item in self.history]
        for term in self.quarters.values():
            if len(term) > 64:
                raise ValueError("This quarter has too many entries.")
            codes.extend(term)
        known(codes)
        if len(set(codes)) != len(codes):
            raise ValueError("Each course can appear only once. Move it or record an exception.")
        if any(not 1 <= len(e) <= 300 for e in self.exceptions):
            raise ValueError("Use 1–300 characters for each exception.")
        return self


class Settings(Model):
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
        majors = [self.current, *self.targets]
        if len(set(majors)) != len(majors) or any(m not in CATALOG["majors"] for m in majors):
            raise ValueError("Select distinct majors from this catalog.")
        if self.year != CATALOG["year"]:
            raise ValueError("This catalog year is unavailable.")
        if any(t not in TERMS for t in [self.start, self.graduation, *self.lockedTerms]):
            raise ValueError("Choose a quarter in the planning horizon.")
        if TERMS.index(self.graduation) < TERMS.index(self.start):
            raise ValueError("Graduation cannot be earlier than the first planned quarter.")
        known(self.lockedCourses)
        return self


class Selected(Model):
    id: str = Field(max_length=240)
    label: str = Field(max_length=120)
    major: str
    reasons: dict[str, str] = Field(default_factory=dict, max_length=300)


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

    @model_validator(mode="after")
    def valid_draft(self):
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


def scheduled_checks(request, plan, major):
    # Replace this term with the requested list. A different same-term course
    # cannot supply concurrent credit unless it is actually in the request.
    record = plan.model_dump()
    record["quarters"] = {t: [c for c in ids if c not in request.courses]
                          for t, ids in record["quarters"].items()}
    record["quarters"][request.term] = request.courses
    checks = routes.evaluate_selected(CATALOG, record, major)["checks"]
    return [row for row in checks if row["term"] == request.term]


def run(request: Schedule, *, sample=False, plan=None, major=CS):
    if not request.courses:
        raise HTTPException(422, "Choose at least one course before generating schedules.")
    source = OFFERINGS if sample else REAL_OFFERINGS
    offerings = source.get(request.term, {})
    warnings = []
    if not sample:
        if plan is None:
            plan = Plan(history=[], quarters={})
        repeats = sorted(set(request.courses) & {h.course for h in plan.history})
        if repeats:
            return feedback("prerequisites", ["Already in your record: " + ", ".join(repeats) +
                            ". Review repeat credit with an advisor before scheduling."])
        for row in scheduled_checks(request, plan, major):
            if row["status"] != "met":
                warnings.append(row)
        blockers = [row["course"] + " · " + row["message"] for row in warnings
                    if row["status"] in ("missing", "review")]
        if blockers:
            missing = [c for c in request.courses if not offerings.get(c)]
            if missing:
                blockers.append("No published sections in this snapshot for " + ", ".join(missing) + ".")
            return feedback("prerequisites", blockers)
    try:
        result = solve(request.courses, offerings, [b.model_dump() for b in request.blocked],
                       request.preferences.model_dump(), limit=N_OPTIONS,
                       instructors=request.instructors, prefer_grading=request.preferGrading)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    result["messages"].extend(row["course"] + " · " + row["message"] for row in warnings)
    result["conditional"] = bool(warnings)
    return result


@app.post("/api/schedules")
def schedules(request: Schedule, demo: bool = False):
    """Stateless search with no assumed prior credit. Saved drafts include history."""
    return run(request, sample=demo)


@app.post("/api/evaluate")
def evaluate_plan(plan: Plan):
    return routes.evaluate_selected(CATALOG, plan.model_dump(), CS)


@app.post("/api/routes")
def options(request: RouteRequest):
    return routes.generate(CATALOG, request.plan.model_dump(), request.settings.model_dump())


def snapshot(draft: Draft, revision: int):
    plan = draft.plan.model_dump()
    major = draft.selected.major if draft.selected else draft.settings.current if draft.settings else CS
    evaluation = routes.evaluate_selected(CATALOG, plan, major)
    comparison = routes.generate(CATALOG, plan, draft.settings.model_dump()) if draft.settings else None
    result = run(draft.schedule, sample=draft.demo, plan=draft.plan, major=major) if draft.generated else None
    if draft.option and (not result or draft.option >= len(result["schedules"])):
        draft = draft.model_copy(update={"option": 0})
    return dict(draft=draft, revision=revision, evaluation=evaluation,
                recommendations=comparison, result=result)


@lru_cache(maxsize=2)
def catalog_bytes(demo):
    groups = OFFERINGS if demo else REAL_OFFERINGS
    data = {**CATALOG, **availability(groups), "supported": routes.covered(),
            "modelLabels": {code: rules["label"] for code, rules in routes.PROGRAMS.items()},
            "sections": groups, "professors": PROFESSORS, "sectionStats": SECTION_STATS,
            "published": REAL_OFFERINGS, "demo": demo}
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
