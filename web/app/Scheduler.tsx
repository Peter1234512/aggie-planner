"use client";

import { useState } from "react";
import { Evidence } from "./Progress";
import {
  CalendarDays,
  CalendarOff,
  CalendarPlus,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  Clock3,
  Coffee,
  ExternalLink,
  Gauge,
  Hourglass,
  Info,
  List,
  MapPin,
  PencilLine,
  Plus,
  SlidersHorizontal,
  Sparkles,
  Star,
  Users,
  Pin,
  X,
} from "lucide-react";
import { CoursePicker, Modal } from "./Shared";
import { RmpButton, SectionBrowser } from "./Catalog";
import { unitsText } from "./model";
import "./schedule-v2.css";
import type {
  Block,
  Bundle,
  Catalog,
  Draft,
  Meeting,
  Option,
  Preferences,
  Prereq,
  RequestData,
  Results,
} from "./model";
import Week, { clock, weekdays, dayText, duration } from "./Week";

/** Ask the server for this option as an .ics file and save it. Returns a sentence for the page. */
export async function saveCalendar(term: string, option: Option, number: number): Promise<string> {
  const sections = option.bundles.map((b) => ({
    course: b.course,
    id: b.id,
    crn: b.crn ?? null,
    instructor: b.instructor ?? null,
    meetings: b.meetings.map((m) => ({
      kind: m.kind ?? "",
      days: m.days,
      start: m.start,
      end: m.end,
      location: m.location ?? "",
    })),
  }));
  const response = await fetch("/api/calendar", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ term, sections, option: number }),
  }).catch(() => null);
  if (!response?.ok) {
    const detail = response ? (await response.json().catch(() => null))?.detail : null;
    return typeof detail === "string" ? detail : "We couldn't make the calendar file. Try again.";
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1];
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name ?? "uc-davis-classes.ics";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return (
    "Saved. Open the file to add your classes to Google, Apple or Outlook. Each class repeats weekly " +
    "through the quarter and skips campus holidays. Quarter dates are from the registrar's calendar " +
    "and need review."
  );
}

type Props = {
  catalog: Catalog;
  draft: Draft;
  result: Results | null;
  pending: boolean;
  change: (patch: Partial<Draft>, message?: string) => void;
  loadDemo: () => void;
};
type Dialog = "preferences" | "score" | { block: number } | { course: string; compare?: boolean } | null;

const prefs = [
  ["later", "Later starts", "Prefer a later first class across the week."],
  ["gaps", "Shorter gaps", "Reduce the total time between classes."],
  ["days", "Fewer campus days", "Keep more weekdays free of classes."],
] as const;

function PreferenceEditor({
  values,
  grading,
  sample,
  save,
  close,
}: {
  values: Preferences;
  grading: boolean;
  sample: boolean;
  save: (p: Preferences, preferGrading: boolean) => void;
  close: () => void;
}) {
  const [weights, setWeights] = useState(values);
  const [preferGrading, setPreferGrading] = useState(grading);
  return (
    <Modal title="Schedule preferences" onClose={close}>
      <p className="muted">
        Set the importance of each preference from 0 (off) to 5 (highest). Time conflicts are always
        excluded.
      </p>
      {prefs.map(([key, label, detail]) => (
        <label className="slider" key={key}>
          <span className="flex-between">
            {label}
            <b>{weights[key]} / 5</b>
          </span>
          <small>{detail}</small>
          <input
            type="range"
            min="0"
            max="5"
            aria-label={label}
            value={weights[key]}
            onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })}
          />
        </label>
      ))}
      {!sample && (
        <label className="policy-priority">
          <input
            type="checkbox"
            checked={preferGrading}
            onChange={(event) => setPreferGrading(event.target.checked)}
          />
          <span>
            <strong>Prioritize documented grading policies</strong>
            <small>
              Rank feasible schedules by the number of courses with a policy from that instructor, then
              by time score. Past policies may change and do not predict your grade.
            </small>
          </span>
        </label>
      )}
      <div className="actions">
        <button className="secondary" onClick={close}>
          Cancel
        </button>
        <button className="primary" onClick={() => save(weights, preferGrading)}>
          Apply preferences
        </button>
      </div>
    </Modal>
  );
}

function hhmm(time: number) {
  return [Math.floor(time / 60), time % 60].map((i) => i.toString().padStart(2, "0")).join(":");
}
function minutes(value: string) {
  const [h, m] = value.split(":").map(Number);
  return h * 60 + m;
}
function BlockEditor({
  blocks,
  index,
  save,
  close,
}: {
  blocks: Block[];
  index: number;
  save: (b: Block[]) => void;
  close: () => void;
}) {
  const current = blocks[index];
  const [label, setLabel] = useState(current?.label ?? "");
  const [days, setDays] = useState<number[]>(current?.days ?? [0, 1, 2, 3, 4]);
  const [error, setError] = useState("");
  const others = blocks.filter((_, i) => i !== index);
  function submit(form: HTMLFormElement) {
    const data = new FormData(form);
    const start = String(data.get("start") ?? "");
    const end = String(data.get("end") ?? "");
    const block = {
      label: label.trim() || "Blocked time",
      days,
      start: minutes(start),
      end: minutes(end),
    };
    if (!days.length) return setError("Select at least one weekday.");
    if (!start || !end || block.end <= block.start)
      return setError("Choose an end time after the start time.");
    const collision = others.find(
      (b) => b.days.some((d) => days.includes(d)) && b.start < block.end && block.start < b.end,
    );
    if (collision)
      return setError(
        "This overlaps “" + collision.label + "”. Edit that block or choose another time.",
      );
    save(current ? blocks.map((b, i) => (index === i ? block : b)) : [...blocks, block]);
  }
  return (
    <Modal title={current ? "Edit blocked time" : "Add blocked time"} onClose={close}>
      <form
        className="block-form"
        onSubmit={(e) => {
          e.preventDefault();
          submit(e.currentTarget);
        }}
      >
        <label>
          Name (optional)
          <input
            value={label}
            maxLength={48}
            placeholder="Work, lunch, practice…"
            onChange={(e) => setLabel(e.target.value)}
          />
        </label>
        <fieldset>
          <legend>Repeat on</legend>
          <div className="day-group">
            {weekdays.map((day, d) => (
              <button
                key={day}
                type="button"
                aria-pressed={days.includes(d)}
                aria-label={day}
                onClick={() =>
                  setDays(days.includes(d) ? days.filter((day) => day !== d) : [...days, d].sort())
                }
              >
                {day.slice(0, 3)}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="time-fields">
          <label>
            Start time
            <input type="time" name="start" defaultValue={hhmm(current?.start ?? 720)} required />
          </label>
          <label>
            End time
            <input type="time" name="end" defaultValue={hhmm(current?.end ?? 780)} required />
          </label>
        </div>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          {current && (
            <button type="button" className="link remove" onClick={() => save(others)}>
              Delete block
            </button>
          )}
          <button type="button" className="secondary" onClick={close}>
            Cancel
          </button>
          <button className="primary">{current ? "Save changes" : "Add block"}</button>
        </div>
      </form>
    </Modal>
  );
}

function describe(expr: Prereq): string {
  if (!expr) return "No prerequisite text is listed. Check placement and enrollment restrictions.";
  if ("review" in expr) return expr.review;
  if ("course" in expr)
    return (
      expr.course +
      (expr.min_grade ? " with " + expr.min_grade + " or higher" : "") +
      (expr.concurrent ? " (concurrent enrollment allowed)" : "")
    );
  if ("all" in expr) return expr.all.map(describe).join(" and ");
  return "One of these options — " + expr.any.map(describe).join(" or ");
}
function CourseInfo({
  code,
  catalog,
  bundle,
  term,
  chosen,
  compare,
  choose,
  close,
}: {
  code: string;
  catalog: Catalog;
  bundle?: Bundle;
  term: string;
  chosen?: string;
  compare?: boolean;
  choose: (name: string) => void;
  close: () => void;
}) {
  const course = catalog.courses[code];
  const [showSections, setShowSections] = useState(!!compare);
  if (showSections)
    return (
      <Modal title={catalog.demo ? "Sample sections" : "Compare instructors"} onClose={close}>
        <div className="schedule-comparison">
          {!catalog.demo && (
            <div className="pin-instructions">
              <Pin size={16} />
              <p>
                {chosen
                  ? "Filtering to " + chosen + ". Change or clear the filter below."
                  : "Choose an instructor to limit the search to their sections. All required meetings must still fit."}
              </p>
            </div>
          )}
          <SectionBrowser
            catalog={catalog}
            term={term}
            code={code}
            sample={catalog.demo}
            chosen={chosen}
            choose={catalog.demo ? undefined : choose}
          />
        </div>
      </Modal>
    );
  return (
    <Modal title={code} onClose={close}>
      <div className="prose">
        <strong>
          {course.title} · {unitsText(course)}
        </strong>
        {bundle && !catalog.demo && (
          <div className="scheduled-teacher">
            <strong>
              {bundle.instructor === "TBA" || !bundle.instructor ? "Instructor TBA" : bundle.instructor}
            </strong>
            {bundle.crn && <span>CRN {bundle.crn}</span>}
            <RmpButton catalog={catalog} name={bundle.instructor} />
          </div>
        )}
        <button className="secondary see-instructors" onClick={() => setShowSections(true)}>
          <Users size={17} />
          {catalog.demo ? "Compare sample sections" : "Compare instructors and sections"}
        </button>
        {bundle && (
          <>
            <h3>Required meetings · {bundle.id}</h3>
            {bundle.meetings.map((meeting: Meeting, i: number) => (
              <div className="meeting-detail" key={i}>
                <strong>
                  {meeting.kind} {meeting.section}
                </strong>
                <div>
                  {dayText(meeting.days)} · {clock(meeting.start)} – {clock(meeting.end)}
                </div>
                <span>
                  <MapPin size={15} />
                  {meeting.location}
                </span>
              </div>
            ))}
            <small>
              {catalog.demo
                ? "Demo only. These meetings and rooms are fictional."
                : "These meetings fit your week. Confirm location, eligibility and open seats in Schedule Builder."}
            </small>
            {bundle.source && (
              <a href={bundle.source} target="_blank" rel="noreferrer">
                Published timetable <ExternalLink />
              </a>
            )}
          </>
        )}
        <h3>Prerequisites</h3>
        <p>{course.prerequisiteText || describe(course.prereq)}</p>
        {course.note && <p>{course.note}</p>}
        <a href={course.source} target="_blank" rel="noreferrer">
          {course.year || catalog.year} course catalog <ExternalLink />
        </a>
        <a href={catalog.sources.scheduleBuilder} target="_blank" rel="noreferrer">
          Check official availability <ExternalLink />
        </a>
      </div>
    </Modal>
  );
}

function Score({
  option,
  preferences,
  results,
  grading,
  close,
}: {
  option: Option;
  preferences: Preferences;
  results: Results;
  grading: boolean;
  close: () => void;
}) {
  const details = [
    clock(option.metrics.earliest) + " earliest class",
    duration(option.metrics.gaps) + " between classes",
    option.metrics.days + " weekdays with classes",
  ];
  return (
    <Modal title="How this option ranked" onClose={close}>
      <div className="prose">
        <strong className="score-total">{option.score} / 100 points</strong>
        {grading && (
          <p className="notice">
            Policy-first sorting is on. Documented grading policies cover {option.gradingCount ?? 0} of{" "}
            {option.bundles.length} course and instructor pairs. A policy from an earlier term counts for
            sorting and may have changed. The time score breaks ties.
          </p>
        )}
        <p>
          Each preference contributes points in proportion to its weight. Ties are settled by section ID
          in search order.
        </p>
        {prefs.map(([key, label], i) => (
          <div key={key} className="points">
            <div className="flex-between">
              <strong>{label}</strong>
              <b>+{option.contributions[key]} pts</b>
            </div>
            <small>
              {details[i]} · Weight {preferences[key]}/5
            </small>
          </div>
        ))}
        {Object.values(preferences).every((v) => v === 0) && (
          <p>All time preferences are off. Every valid schedule scores 100.</p>
        )}
        <p>
          {results.status === "partial" ? "Partial search" : "Search complete"} · {results.visited}{" "}
          section choices checked · {results.found} valid schedules found.
        </p>
        <small>
          Every option includes one bundle per course. All required meetings have times and fit around
          each other and your blocks. Eligibility and travel time need a separate check.
        </small>
      </div>
    </Modal>
  );
}

export default function Scheduler({ catalog, draft, result, change, pending, loadDemo }: Props) {
  const [dialog, setDialog] = useState<Dialog>(null);
  const [expanded, setExpanded] = useState(false);
  const [calendarNote, setCalendarNote] = useState("");
  const { schedule, view, option: rank, generated } = draft;
  const { courses, term, blocked, preferences, instructors, preferGrading } = schedule;
  const option = result?.schedules[rank];
  const close = () => setDialog(null);
  const sample = catalog.demo;
  const hasRecord = sample || draft.confirmed;
  const sections = catalog.sections[term] ?? {};
  const planned = draft.plan.quarters[term] ?? [];
  const outsideSearch = planned.filter((code) => !courses.includes(code));
  const hasTiming = (code: string) =>
    sections[code]?.some(
      (b) =>
        b.status !== "incomplete" &&
        b.meetings.length &&
        b.meetings.every((m) => m.days.length && m.start != null && m.end != null),
    );
  const timed = courses.filter(hasTiming);
  const missing = courses.filter((c) => !timed.includes(c));
  const canNarrow = timed.length > 0 && missing.length > 0;
  const keepPins = (ids: string[]) =>
    Object.fromEntries(Object.entries(instructors).filter(([code]) => ids.includes(code)));
  function edit(patch: Partial<RequestData>) {
    close();
    const next = { ...schedule, ...patch };
    if (patch.courses) next.instructors = keepPins(patch.courses);
    change({ schedule: next, option: 0, generated: false });
  }
  function pin(code: string, name: string) {
    close();
    const next = { ...instructors };
    if (name) next[code] = name;
    else delete next[code];
    change(
      { schedule: { ...schedule, instructors: next }, generated, option: 0 },
      name ? code + " limited to " + name + "." : code + " instructor filter cleared.",
    );
  }
  function useCourses(ids: string[]) {
    setExpanded(false);
    change(
      {
        schedule: { ...schedule, courses: ids, instructors: keepPins(ids) },
        generated: hasRecord,
        option: 0,
      },
      "Schedule updated. The quarter plan is unchanged.",
    );
  }
  function generate() {
    setExpanded(false);
    change({ generated: true, option: 0 }, "Schedule search finished.");
  }
  const empty = !courses.length;
  const editing = expanded || !generated || !option;
  return (
    <div className="scheduler">
      {option && (
        <div className="compact-setup card">
          <button
            aria-controls="schedule-controls"
            aria-expanded={editing}
            onClick={() => setExpanded(!expanded)}
          >
            <strong>
              {editing ? (
                "Schedule setup"
              ) : (
                <>
                  Schedule courses <span className="count">{courses.length}</span>
                </>
              )}
            </strong>
            <span>
              {editing ? "Hide controls" : "Edit schedule"}
              {editing ? <ChevronDown size={17} /> : <PencilLine size={16} />}
            </span>
          </button>
          {!editing && (
            <div className="compact-courses">
              {courses.map((code, i) => (
                <button key={code} className={"tone-" + i} onClick={() => setDialog({ course: code })}>
                  {code}
                </button>
              ))}
              <button className="compact-blocks" onClick={() => setExpanded(true)}>
                <Clock3 size={15} />
                {blocked.length} time block{blocked.length !== 1 ? "s" : ""}
              </button>
            </div>
          )}
        </div>
      )}
      <aside
        id="schedule-controls"
        className={"card controls" + (editing ? "" : " folded")}
        aria-label="Schedule setup"
      >
        <div className="course-section">
          <div className="flex-between section-title">
            <h2>
              Schedule courses <span className="count">{courses.length}</span>
            </h2>
            {courses.length > 0 && (
              <button className="link subtle-link" onClick={() => edit({ courses: [] })}>
                Clear all
              </button>
            )}
          </div>
          {!!result?.checks?.length && (
            <details className="schedule-proof">
              <summary>Prerequisite evidence</summary>
              {result.checks.map((x) => (
                <div key={x.course} className="count-row">
                  <b>
                    {x.course} · {x.status}
                  </b>
                  <Evidence row={x} />
                </div>
              ))}
            </details>
          )}
          <CoursePicker
            catalog={catalog}
            exclude={courses}
            term={term}
            disabled={courses.length >= 8}
            onChoose={(code) => edit({ courses: [...courses, code] })}
          />
          <div className="course-list">
            {courses.map((code, i) => {
              const course = catalog.courses[code];
              const rows = sections[code] ?? [];
              const flag = !rows.length ? "No section data" : !hasTiming(code) ? "Time TBA" : "";
              const names = new Set(rows.map((b) => b.instructor).filter((n) => n && n !== "TBA"));
              const pinned = instructors[code];
              return (
                <div className={"schedule-item tone-" + i} key={code}>
                  <div className="course-row">
                    <button className="course-main" onClick={() => setDialog({ course: code })}>
                      <span className="course-mark" />
                      <span className="course-text">
                        <span>
                          <strong>{code}</strong>
                          <span className={flag ? "flag" : ""}>{flag || unitsText(course)}</span>
                        </span>
                        <small title={course.title}>{course.title}</small>
                      </span>
                    </button>
                    <button
                      className="icon cross"
                      aria-label={"Remove " + code}
                      onClick={() => edit({ courses: courses.filter((c) => c !== code) })}
                    >
                      <X />
                    </button>
                  </div>
                  {!sample && (!!rows.length || pinned) && (
                    <div className="compare-course">
                      <button
                        className="link"
                        onClick={() => setDialog({ course: code, compare: true })}
                        aria-label={`Compare instructors and sections for ${code}`}
                      >
                        {pinned ? <Pin size={14} /> : <Users size={15} />}
                        <span>
                          {pinned ||
                            (names.size > 1
                              ? `Compare ${names.size} instructors`
                              : names.size === 1
                                ? Array.from(names)[0]
                                : "Instructor TBA")}
                        </span>
                        <ChevronRight size={14} />
                      </button>
                      {pinned && (
                        <button
                          className="icon clear-pin"
                          aria-label={"Remove instructor filter for " + code}
                          onClick={() => pin(code, "")}
                        >
                          <X size={14} />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
            {empty && (
              <p className="muted">Search by course code or title to add up to eight courses.</p>
            )}
          </div>
          {!sample && outsideSearch.length > 0 && (
            <div className="quarter-selection">
              <small>
                {outsideSearch.join(", ")} {outsideSearch.length === 1 ? "is" : "are"} in your plan but
                outside this search.
              </small>
              {planned.length <= 8 && (
                <button className="link" disabled={pending} onClick={() => useCourses(planned)}>
                  Load planned quarter
                </button>
              )}
            </div>
          )}
        </div>
        <div className="block-section">
          <div className="flex-between section-title">
            <h2>Blocked times</h2>
            <button
              className="link add-block"
              disabled={blocked.length >= 16}
              onClick={() => setDialog({ block: -1 })}
            >
              <Plus size={17} />
              Add
            </button>
          </div>
          {blocked.length === 0 && <p className="muted">Set aside time for work or breaks.</p>}
          {blocked.map((block, index) => (
            <div className="block-row" key={index}>
              <button className="block-main" onClick={() => setDialog({ block: index })}>
                {block.label.toLowerCase().includes("lunch") ? (
                  <Coffee size={18} />
                ) : (
                  <Clock3 size={18} />
                )}
                <span>
                  <strong>{block.label}</strong>
                  <small>
                    {dayText(block.days)} ·{" "}
                    {clock(block.start, Math.floor(block.start / 720) === Math.floor(block.end / 720))}–
                    {clock(block.end)}
                  </small>
                </span>
              </button>
              <button
                className="icon cross"
                aria-label={"Remove " + block.label}
                onClick={() => edit({ blocked: blocked.filter((_, i) => i !== index) })}
              >
                <X />
              </button>
            </div>
          ))}
        </div>
        <button className="preference-open" onClick={() => setDialog("preferences")}>
          <SlidersHorizontal size={19} />
          <span>Preferences{!sample && preferGrading && <small>Grading policies first</small>}</span>
          <ChevronRight size={18} />
        </button>
        <div className="generate-wrap">
          <button
            className="primary generate"
            disabled={empty || pending || !hasRecord}
            onClick={generate}
          >
            <Sparkles size={19} />
            Generate schedules
          </button>
        </div>
      </aside>
      <section className="card output" aria-label="Ranked schedules">
        {option && result ? (
          <>
            <div className="output-top">
              <div className="toolbar">
                <div className="option-tabs" role="group" aria-label="Ranked schedule options">
                  {result.schedules.map((s, i) => (
                    <button
                      key={i}
                      aria-pressed={rank === i}
                      onClick={() => change({ option: i })}
                      title={"Rank " + (i + 1) + " · " + s.score + " points"}
                    >
                      {i === 0 && <Star size={16} fill="currentColor" />}Option {i + 1}
                    </button>
                  ))}
                </div>
                <div className="view-tabs" role="group" aria-label="Display schedule as">
                  <button
                    aria-label="Calendar"
                    aria-pressed={view === "calendar"}
                    onClick={() => change({ view: "calendar" })}
                  >
                    <CalendarDays />
                    <span>Calendar</span>
                  </button>
                  <button
                    aria-label="List"
                    aria-pressed={view === "list"}
                    onClick={() => change({ view: "list" })}
                  >
                    <List />
                    <span>List</span>
                  </button>
                </div>
                {!sample && (
                  <button
                    className="secondary calendar-export"
                    onClick={async () => {
                      setCalendarNote("Making your calendar file…");
                      setCalendarNote(await saveCalendar(term, option, rank + 1));
                    }}
                  >
                    <CalendarPlus size={17} />
                    Add to calendar
                  </button>
                )}
              </div>
              {calendarNote && (
                <p className="calendar-note" role="status">
                  {calendarNote}{" "}
                  <a href="https://registrar.ucdavis.edu/calendar/master" target="_blank" rel="noreferrer">
                    Registrar's calendar
                  </a>
                </p>
              )}
              <div className="metrics" aria-live="polite">
                <span className="success">
                  <CircleCheck />
                  {sample
                    ? "Demo · Conflict-free"
                    : result.conditional
                      ? "Conditional schedule"
                      : "Conflict-free"}
                </span>
                <span>
                  <CalendarDays />
                  {option.metrics.days} {option.metrics.days === 1 ? "day" : "days"} on campus
                </span>
                <span>
                  <Clock3 />
                  {clock(option.metrics.earliest)} start
                </span>
                <span>
                  <Hourglass />
                  {duration(option.metrics.gaps)} gaps
                </span>
                <button className="score-button" onClick={() => setDialog("score")}>
                  <Gauge />
                  Score {option.score}
                  <Info />
                </button>
              </div>
              {!sample && (
                <section className="week-instructors" aria-label="Compare instructors">
                  <div className="week-instructor-heading">
                    <strong>
                      <Users size={16} /> Compare instructors
                    </strong>
                    <button className="link" onClick={() => setDialog("preferences")}>
                      {preferGrading ? "Grading policies first" : "Time score first"}
                      <SlidersHorizontal size={14} />
                    </button>
                  </div>
                  <div className="week-instructor-choices">
                    {option.bundles.map((b, i) => (
                      <div key={b.course} className="week-choice">
                        <button
                          className={"tone-" + i}
                          aria-label={`Compare instructors for ${b.course}. ${b.instructor || "TBA"}, CRN ${b.crn}`}
                          onClick={() => setDialog({ course: b.course, compare: true })}
                        >
                          <span>
                            <b>{b.course}</b> · CRN {b.crn}
                          </span>
                          <span>
                            {instructors[b.course] && <Pin size={13} />}
                            {b.instructor === "TBA" ? "Instructor TBA" : b.instructor}
                            <ChevronRight size={14} />
                          </span>
                        </button>
                        <RmpButton catalog={catalog} name={b.instructor} />
                      </div>
                    ))}
                  </div>
                  {preferGrading && (
                    <small>
                      Documented grading policies cover {option.gradingCount ?? 0} of {courses.length}{" "}
                      course and instructor pairs. Past policies may change.
                    </small>
                  )}
                </section>
              )}
              {!sample && outsideSearch.length > 0 && (
                <p className="notice">
                  Partial quarter. This schedule excludes {outsideSearch.join(", ")} from your plan.
                </p>
              )}
              {result.messages.map((msg) => (
                <p key={msg} className="notice">
                  {msg}
                </p>
              ))}
            </div>
            <Week
              option={option}
              blocks={blocked}
              list={view === "list"}
              openCourse={(course) => setDialog({ course })}
              editBlock={(block) => setDialog({ block })}
            />
            <div className="output-bottom">
              <span>
                {result.status === "complete" ? "Search complete" : "Partial search"} · Showing{" "}
                {result.schedules.length} of {result.found} option{result.found !== 1 ? "s" : ""}
              </span>
              <button className="link" onClick={() => setDialog("score")}>
                How scores work <Info size={15} />
              </button>
            </div>
          </>
        ) : (
          <div className="empty">
            {result ? <CalendarOff /> : <CalendarDays />}
            <h2>
              {!hasRecord
                ? "Start with My Courses"
                : !generated
                  ? empty
                    ? "Start your schedule"
                    : !sample && missing.length
                      ? canNarrow
                        ? "Some sections are missing"
                        : "Section data needed"
                      : "Ready to generate"
                  : !result
                    ? "Finding options…"
                    : result.status === "prerequisites"
                      ? "Check your course eligibility"
                      : result.status === "missing_data"
                        ? "Section data needed"
                        : result.status === "partial"
                          ? "Search limit reached"
                          : "No conflict-free combination"}
            </h2>
            {!hasRecord ? (
              <>
                <p>
                  Save your history or confirm that you have no prior coursework before checking your
                  schedule.
                </p>
                <button className="primary" onClick={() => change({ screen: "courses" })}>
                  Go to My Courses
                </button>
              </>
            ) : result ? (
              result.messages.map((msg) => (
                <p key={msg} role="status">
                  {msg}
                </p>
              ))
            ) : (
              !generated && (
                <p>
                  {empty
                    ? sample
                      ? "Search for courses to try a fictional schedule."
                      : "Add courses for " +
                        term +
                        " and compare their published sections. Your saved degree plan stays unchanged."
                    : !sample && missing.length
                      ? "To generate a full week, each course needs a section with confirmed times for every required meeting."
                      : "Generate schedules to compare options with your current courses, blocked times and preferences."}
                </p>
              )
            )}
            {hasRecord && !sample && !generated && (
              <p className="coverage-line">
                {Object.keys(sections).length
                  ? `This snapshot lists ${Object.keys(sections).length} courses in ${term}. Confirm changes in Class Search.`
                  : `There are no published section records for ${term} in this snapshot. Choose a covered quarter or check Class Search.`}
              </p>
            )}
            {hasRecord && !sample && canNarrow && (
              <div className="timed-subset">
                <strong>Search a partial quarter</strong>
                <p>
                  {missing.join(", ")} {missing.length === 1 ? "has" : "have"} no complete meeting times
                  here. Search only {timed.join(", ")} and keep your degree plan intact.
                </p>
                <button className="secondary" disabled={pending} onClick={() => useCourses(timed)}>
                  Schedule {timed.length} timed course{timed.length !== 1 && "s"}
                </button>
              </div>
            )}
            {result?.status === "prerequisites" && hasRecord && (
              <button className="secondary" onClick={() => change({ screen: "courses" })}>
                Review My Courses
              </button>
            )}
            {empty && !sample && (
              <button className="secondary" onClick={loadDemo}>
                <Sparkles size={17} />
                Load demo
              </button>
            )}
            {(result || (!sample && hasRecord && !generated)) && (
              <a
                href={result ? catalog.sources.scheduleBuilder : catalog.sources.classSearch}
                target="_blank"
                rel="noreferrer"
              >
                {result ? "Check Schedule Builder" : "Check Class Search"} <ExternalLink size={16} />
              </a>
            )}
          </div>
        )}
      </section>
      {dialog === "preferences" && (
        <PreferenceEditor
          values={preferences}
          grading={preferGrading}
          sample={sample}
          save={(preferences, preferGrading) => {
            if (option && !sample) {
              close();
              change(
                { schedule: { ...schedule, preferences, preferGrading }, option: 0, generated: true },
                "Schedules re-ranked.",
              );
            } else edit({ preferences, preferGrading });
          }}
          close={close}
        />
      )}
      {dialog === "score" && option && result && (
        <Score
          option={option}
          preferences={preferences}
          results={result}
          grading={!sample && preferGrading}
          close={close}
        />
      )}
      {dialog && typeof dialog === "object" && "block" in dialog && (
        <BlockEditor
          blocks={blocked}
          index={dialog.block}
          save={(blocked) => edit({ blocked })}
          close={close}
        />
      )}
      {dialog && typeof dialog === "object" && "course" in dialog && (
        <CourseInfo
          code={dialog.course}
          catalog={catalog}
          term={term}
          compare={dialog.compare}
          chosen={instructors[dialog.course]}
          choose={(name) => pin(dialog.course, name)}
          bundle={option?.bundles.find((b) => b.course === dialog.course)}
          close={close}
        />
      )}
    </div>
  );
}
