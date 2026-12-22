"use client";

import { useCallback, useMemo, useState } from "react";
import { Check, ChevronRight, ExternalLink, Info } from "lucide-react";
import { Combobox, Highlight } from "./Combobox";
import { Modal, courseOption, geText } from "./Shared";
import { ChoiceIndex, CourseIndex, majorOption, professorOption } from "./search";
import { Eligibility } from "./Progress";
import { clock, dayText } from "./Week";
import {
  type Catalog,
  type Major,
  type Professor,
  type Draft,
  type Update,
  type Section,
  majorName,
  rmpLink,
  unitsText,
} from "./model";
export const majors = (c: Catalog) =>
  Object.values(c.majors).sort((a, b) => majorName(a).localeCompare(majorName(b)));
/** Type-ahead options for every major, modeled routes first. */
export function majorChoices(catalog: Catalog, exclude: string[] = []) {
  const list = majors(catalog).filter((m) => !exclude.includes(m.id));
  return [true, false].flatMap((modeled) =>
    list
      .filter((m) => catalog.supported.includes(m.id) === modeled)
      .map((m) =>
        majorOption(
          m,
          modeled ? "Modeled routes" : m.admissionStatus === "closed" ? "Admissions closed" : "Needs review",
        ),
      ),
  );
}
export function Source({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a className="source" target="_blank" rel="noreferrer" href={href}>
      {children} <ExternalLink size={14} />
    </a>
  );
}
const offeringsFor = (catalog: Catalog, code: string) =>
  Object.keys(catalog.published).filter((t) => catalog.published[t]?.[code]?.length);
function professorTerms(catalog: Catalog, name: string) {
  return Object.entries(catalog.published).flatMap(([term, courses]) =>
    Object.entries(courses).flatMap(([code, items]) => {
      const sections = items.filter((s) => s.instructor === name);
      return sections.length ? [{ term, code, sections }] : [];
    }),
  );
}
/** A RateMyProfessors button: the checked profile, or a UC Davis search for the name. */
export function RmpButton({ catalog, name }: { catalog: Catalog; name?: string | null }) {
  const link = rmpLink(catalog.professors, name);
  if (!link?.url) return null;
  return (
    <a className={"rmp-link " + link.status} href={link.url} target="_blank" rel="noreferrer" title={link.note}>
      {link.label}
      <ExternalLink size={13} aria-hidden="true" />
      <span className="sr-only"> for {link.name}, opens RateMyProfessors</span>
    </a>
  );
}
export function Evidence({
  prof,
  course,
  catalog,
}: {
  prof: Professor;
  course?: string;
  /** Pass the catalog to show the RateMyProfessors button here. */
  catalog?: Catalog;
}) {
  const docs = prof.evidence.filter((e) => !course || e.course === course);
  return (
    <div className="evidence">
      <div className="identity">{prof.department} · UC Davis</div>
      <div className="sources">
        <Source href={prof.source}>UC Davis source</Source>
        {catalog && <RmpButton catalog={catalog} name={prof.name} />}
        {prof.match !== "matched" && (
          <span className="flag">
            {prof.match === "uncertain" ? "Uncertain identity" : "No verified profile match"}
          </span>
        )}
      </div>
      {docs.map((e, i) => (
        <div className="proof" key={i}>
          <b>
            {e.course} · {e.term}
          </b>
          <p>{e.summary}</p>
          {e.grading && (
            <p>
              <b>Grading policy</b> {e.grading}
            </p>
          )}
          <small>
            {e.sampleSize} source document{e.sampleSize !== 1 ? "s" : ""} ·{" "}
            <Source href={e.source}>Read source</Source>
          </small>
        </div>
      ))}
      {!docs.length && (
        <p className="muted">
          No verified teaching or grading evidence{course ? " for " + course : ""} in this snapshot.
        </p>
      )}
    </div>
  );
}
function Times({ section }: { section: Section }) {
  return (
    <div className="section-times">
      <div>
        <b>{section.id}</b>
        {section.crn ? " · CRN " + section.crn : ""}
        {section.status === "incomplete" && <span className="flag"> · Incomplete timing</span>}
      </div>
      {section.meetings.map((m, i) => (
        <p key={i}>
          {m.kind} {m.section} ·{" "}
          {m.start == null || m.end == null || !m.days.length
            ? "Time TBA"
            : dayText(m.days) + " " + clock(m.start) + "–" + clock(m.end)}{" "}
          · {m.location}
        </p>
      ))}
    </div>
  );
}
export function SectionBrowser({
  catalog,
  term,
  code,
  chosen,
  choose,
  sample = false,
}: {
  catalog: Catalog;
  term: string;
  code: string;
  chosen?: string;
  choose?: (name: string) => void;
  sample?: boolean;
}) {
  const rows = (sample ? catalog.sections : catalog.published)[term]?.[code] ?? [];
  const names = Array.from(new Set(rows.map((b) => b.instructor || "TBA")));
  return (
    <div className="section-browser">
      <h3>
        {code} · {term}
      </h3>
      {sample ? (
        <p className="notice">Demo only. These times are fictional and have no assigned instructors.</p>
      ) : (
        <p className="muted">
          Published meeting details can change. Check availability and linked components in{" "}
          <Source href={catalog.sources.scheduleBuilder}>Schedule Builder</Source>.
        </p>
      )}
      {!rows.length && (
        <p className="notice">
          No section records for this quarter. Try another quarter or check{" "}
          <Source href={catalog.sources.classSearch}>Class Search</Source>.
        </p>
      )}
      {choose && chosen && (
        <button className="link" onClick={() => choose("")}>
          Remove instructor filter
        </button>
      )}
      {names.map((name) => {
        const matches = rows.filter((b) => (b.instructor || "TBA") === name);
        const prof = catalog.professors[name];
        return (
          <section className="professor-panel" key={name}>
            <div className="flex-between">
              <h3>
                {sample ? "Sample sections" : name === "TBA" ? "Instructor TBA" : name}
                {!sample && <RmpButton catalog={catalog} name={name} />}
              </h3>
              {choose && !sample && !/^(tba|staff|unassigned|to be announced)$/i.test(name) && (
                <button
                  className={chosen === name ? "primary" : "secondary"}
                  onClick={() => choose(chosen === name ? "" : name)}
                >
                  {chosen === name ? (
                    <>
                      <Check size={16} />
                      Selected
                    </>
                  ) : (
                    "Choose instructor"
                  )}
                </button>
              )}
            </div>
            {prof && !sample && <Evidence prof={prof} course={code} />}
            {!prof && !sample && (
              <p className="muted">Instructor identity unverified. No verified grading policy.</p>
            )}
            <details open={matches.length < 4}>
              <summary>
                {matches.length} section{matches.length !== 1 ? "s" : ""} · Show meetings
              </summary>
              {matches.map((b) => (
                <Times section={b} key={b.id} />
              ))}
            </details>
            {matches[0]?.source && <Source href={matches[0].source}>Published timetable</Source>}
          </section>
        );
      })}
      {!sample && !!rows.length && (
        <p className="muted">
          No student reviews or historical grade distributions were imported. Past policies can change. A
          high average alone would not establish a curve.
        </p>
      )}
    </div>
  );
}
export function Professors({ catalog }: { catalog: Catalog }) {
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(18);
  const [open, setOpen] = useState("");
  const all = useMemo(
    () =>
      Object.values(catalog.professors)
        .map((p) => ({ ...p, teaching: professorTerms(catalog, p.name) }))
        .sort((a, b) => b.evidence.length - a.evidence.length || a.name.localeCompare(b.name)),
    [catalog],
  );
  const index = useMemo(
    () =>
      new ChoiceIndex(
        all.map((p) => {
          const codes = Array.from(new Set(p.teaching.map((t) => t.code)));
          return professorOption(
            p.name,
            p.department,
            codes,
            codes.map((c) => catalog.courses[c]?.title ?? ""),
          );
        }),
      ),
    [all, catalog],
  );
  // Same ranking as the suggestions: name first, then department and courses.
  const order = useMemo(
    () => (text ? new Map(index.ranked(text).map((m, i) => [m.option.value, i])) : null),
    [index, text],
  );
  const items = all
    .filter(
      (p) =>
        (!filter ||
          (filter === "match" && p.match === "matched") ||
          (filter === "policy" && p.evidence.some((e) => e.grading))) &&
        (!term || p.teaching.some((t) => t.term === term)) &&
        (!order || order.has(p.name)),
    )
    .sort((a, b) => (order ? order.get(a.name)! - order.get(b.name)! : 0));
  const suggest = useCallback((q: string) => (q ? index.search(q, 10) : []), [index]);
  const typed = useCallback((q: string) => {
    setText(q);
    setLimit(18);
  }, []);
  const selected = all.find((p) => p.name === open);
  return (
    <div className="directory">
      <div className="card catalog-controls">
        <Combobox
          label="Search by professor, department or course"
          placeholder="Search by professor, department or course"
          search={suggest}
          onQuery={typed}
          onChoose={setOpen}
          hint="Try a last name, a department like math, or a course like MAT 21B."
          icon={<ChevronRight size={17} />}
        />
        <select value={term} aria-label="Filter by term" onChange={(e) => setTerm(e.target.value)}>
          <option value="">All published terms</option>
          {Object.keys(catalog.published).map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
        <select
          value={filter}
          aria-label="Filter by evidence"
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="">All instructors</option>
          <option value="match">Matched profiles</option>
          <option value="policy">Grading policy available</option>
        </select>
      </div>
      <div className="result-count">
        <b>
          {items.length} instructor{items.length === 1 ? "" : "s"}
        </b>{" "}
        · {catalog.sectionStats.matched} matched profiles in this snapshot
      </div>
      <div className="directory-grid">
        {items.slice(0, limit).map((p) => (
          <button className="card faculty" key={p.name} onClick={() => setOpen(p.name)}>
            <span className="fac-title">
              <span className="monogram">
                {p.name
                  .split(" ")
                  .filter(Boolean)
                  .map((v) => v[0])
                  .slice(0, 2)
                  .join("")}
              </span>
              <span>
                <strong>
                  <Highlight text={p.name} query={text} />
                </strong>
                <small>
                  <Highlight text={p.department} query={text} />
                </small>
              </span>
              <ChevronRight size={17} />
            </span>
            <span className="fac-codes">
              {Array.from(new Set(p.teaching.map((t) => t.code))).join(" · ")}
            </span>
            <span className="tags">
              {p.evidence.some((e) => e.grading) && <span className="tag good">Grading evidence</span>}
              <span className={"tag " + (p.match === "matched" ? "blue" : "")}>
                {p.match === "matched"
                  ? "Checked RateMyProfessors profile"
                  : p.match === "uncertain"
                    ? "Uncertain identity"
                    : "No verified match"}
              </span>
            </span>
          </button>
        ))}
      </div>
      {!items.length && (
        <p className="notice">
          No matching instructors in these department schedules. Try a different term or course.
        </p>
      )}
      {limit < items.length && (
        <button className="secondary more" onClick={() => setLimit(limit + 18)}>
          Show more instructors
        </button>
      )}
      <p className="disclaimer">
        <Info size={16} />
        Each instructor has one RateMyProfessors link: their profile when we checked it is the same person,
        otherwise a search for the name at UC Davis. This app doesn’t copy ratings or reviews, and never
        infers grading curves from a name or schedule.
      </p>
      {selected && (
        <Modal title={selected.name} onClose={() => setOpen("")}>
          <Evidence prof={selected} catalog={catalog} />
          <h3 className="faculty-heading">Published sections</h3>
          {selected.teaching.map((t) => (
            <details key={t.code + t.term} className="faculty-course">
              <summary>
                {t.code} · {t.term} · {t.sections.length} sections
              </summary>
              {t.sections.map((b) => (
                <Times key={b.id} section={b} />
              ))}
              {t.sections[0].source && <Source href={t.sections[0].source}>Department source</Source>}
            </details>
          ))}
          <p className="muted">
            No verified historical grade distributions or imported student reviews. Syllabus policies
            apply only to the terms shown.
          </p>
        </Modal>
      )}
    </div>
  );
}
export function CatalogView({
  catalog,
  draft,
  change,
  add,
}: {
  catalog: Catalog;
  draft: Draft;
  change: Update;
  add: (code: string) => void;
}) {
  const [mode, setMode] = useState("course");
  const [text, setText] = useState("");
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(24);
  const [code, setCode] = useState("");
  const [major, setMajor] = useState<Major | null>(null);
  const [term, setTerm] = useState("");
  const index = useMemo(() => new CourseIndex(catalog.courses), [catalog]);
  const majorIndex = useMemo(() => new ChoiceIndex(majorChoices(catalog)), [catalog]);
  const list = useMemo(() => {
    const keep = (id: string) => {
      const c = catalog.courses[id];
      return (
        !filter ||
        (filter === "undergrad" && c.undergraduate) ||
        (filter === "offered" && offeringsFor(catalog, id).length > 0) ||
        (filter.startsWith("ge:") && !!catalog.ge?.[id]?.includes(filter.slice(3))) ||
        !!catalog.published[filter]?.[id]
      );
    };
    return text.trim() ? index.search(text, keep) : Object.keys(catalog.courses).filter(keep);
  }, [catalog, index, text, filter]);
  const keepMajor = useCallback(
    (id: string) => !filter || (filter === "supported") === catalog.supported.includes(id),
    [catalog, filter],
  );
  const programs = (text.trim() ? majorIndex.search(text) : majorChoices(catalog))
    .filter((o) => keepMajor(o.value))
    .map((o) => catalog.majors[o.value]);
  const suggest = useCallback(
    (q: string) => {
      if (!q) return [];
      if (mode !== "course") return majorIndex.search(q).filter((o) => keepMajor(o.value)).slice(0, 10);
      return index
        .search(q, undefined, 200)
        .filter((id) => list.includes(id))
        .slice(0, 10)
        .map((id) => courseOption(catalog, id));
    },
    [mode, majorIndex, keepMajor, index, list, catalog],
  );
  const typed = useCallback((q: string) => {
    setText(q);
    setLimit(24);
  }, []);
  const course = catalog.courses[code];
  const isCourse = mode === "course";
  const hits = isCourse ? list.length : programs.length;
  const show = (id: string) => {
    setCode(id);
    const terms = offeringsFor(catalog, id);
    setTerm(terms.includes(draft.schedule.term) ? draft.schedule.term : terms[0] || "");
  };
  const inHistory = draft.plan.history.some((h) => h.course === code);
  return (
    <div>
      <div className="catalog-summary card">
        <div>
          <b>{catalog.coverage.courses.toLocaleString("en-US")}</b>
          <span>Course codes</span>
        </div>
        <div>
          <b>{catalog.coverage.majors}</b>
          <span>Degree programs</span>
        </div>
        <div>
          <b>{catalog.supported.length}</b>
          <span>With modeled routes</span>
        </div>
        <div>
          <b>{catalog.coverage.majors - catalog.supported.length}</b>
          <span>Need rule review</span>
        </div>
        <Source href={catalog.sources.catalog}>General Catalog</Source>
      </div>
      <details className="catalog-scope">
        <summary>Section coverage and verification</summary>
        <p>
          These department schedules are a snapshot. Confirm seat availability and enrollment
          restrictions through <Source href={catalog.sources.classSearch}>Class Search</Source>.
        </p>
        {Object.entries(catalog.sectionStats.terms).map(([term, item]) => (
          <p key={term}>
            <b>{term}</b> · {item.courses} courses · {item.bundles - item.incomplete} fully timed bundles
            · {item.incomplete} incomplete
          </p>
        ))}
        <p>
          Future quarters outside this snapshot have no published times here. The scheduler requires
          verified prerequisite evidence and excludes incomplete meetings.
        </p>
      </details>
      <div className="catalog-tabs">
        {[
          ["course", "Courses"],
          ["major", "Majors & degrees"],
        ].map(([key, label]) => (
          <button
            key={key}
            aria-pressed={mode === key}
            onClick={() => {
              setMode(key);
              setText("");
              setFilter("");
              setLimit(24);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <section className="card catalog-list">
        <div className="catalog-controls">
          <Combobox
            key={mode}
            label={isCourse ? "Search by course code or title" : "Search by major or college"}
            placeholder={isCourse ? "Search by course code or title" : "Search by major or college"}
            search={suggest}
            onQuery={typed}
            onChoose={(id) => (isCourse ? show(id) : setMajor(catalog.majors[id]))}
            hint={
              isCourse
                ? "Try a code like VEN 3, one word from the title, or clear the filter."
                : "Try one word, like science, or clear the filter."
            }
            icon={<ChevronRight size={17} />}
          />
          <select
            aria-label="Catalog filter"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setLimit(24);
            }}
          >
            {isCourse ? (
              <>
                <option value="">All courses</option>
                <option value="undergrad">Undergraduate numbers</option>
                <option value="offered">Published sections</option>
                {Object.keys(catalog.published).map((t) => (
                  <option key={t}>{t}</option>
                ))}
                <optgroup label="Counts for GE">
                  {Object.entries(catalog.geNames ?? {}).map(([area, name]) => (
                    <option key={area} value={"ge:" + area}>
                      GE: {name}
                    </option>
                  ))}
                </optgroup>
              </>
            ) : (
              <>
                <option value="">All degree programs</option>
                <option value="supported">Modeled routes</option>
                <option value="unverified">Needs review</option>
              </>
            )}
          </select>
          <span role="status">
            {hits.toLocaleString("en-US")} result{hits === 1 ? "" : "s"}
          </span>
        </div>
        {isCourse
          ? list.slice(0, limit).map((id) => {
              const c = catalog.courses[id];
              const terms = offeringsFor(catalog, id);
              return (
                <button className="catalog-row" key={id} onClick={() => show(id)}>
                  <b>
                    <Highlight text={id} query={text} />
                  </b>
                  <span>
                    <Highlight text={c.title} query={text} />
                    {geText(catalog, id) && <small className="ge-areas">{geText(catalog, id)}</small>}
                  </span>
                  <small>{unitsText(c)}</small>
                  <small className={terms.length ? "has-section" : ""}>
                    {terms.length ? "Published sections" : "Availability unknown"}
                  </small>
                  <ChevronRight size={17} />
                </button>
              );
            })
          : programs.slice(0, limit).map((m) => (
              <button className="catalog-row major-row" key={m.id} onClick={() => setMajor(m)}>
                <strong>
                  <Highlight text={majorName(m)} query={text} />
                </strong>
                <small>
                  <Highlight text={m.college} query={text} />
                </small>
                <span className={"tag " + (catalog.supported.includes(m.id) ? "good" : "")}>
                  {catalog.supported.includes(m.id)
                    ? "Modeled routes"
                    : m.admissionStatus === "closed"
                      ? "Admissions closed"
                      : "Needs rule review"}
                </span>
                <ChevronRight size={17} />
              </button>
            ))}
        {!hits && (
          <p className="no-match">
            No matches{text.trim() ? " for “" + text.trim() + "”" : ""}. Try a code like VEN 3, one
            word from the title, or clear the filter.
          </p>
        )}
        {hits > limit && (
          <button className="secondary more" onClick={() => setLimit(limit + 36)}>
            Show more
          </button>
        )}
      </section>
      <p className="disclaimer">
        <Info size={16} />
        The {catalog.year} snapshot covers {catalog.coverage.subjects} subjects, including{" "}
        {catalog.coverage.undergraduateCourses.toLocaleString("en-US")} course numbers from 001 to 199. A
        catalog listing does not guarantee an offering. Modeled routes cover selected requirements only.
      </p>
      {course && (
        <Modal title={code} onClose={() => setCode("")}>
          <div className="prose">
            <h3>
              {course.title} · {unitsText(course)}
            </h3>
            <div>
              <b>Prerequisites</b>
              <p>
                {course.prerequisiteText ||
                  "No prerequisite text in this catalog entry. Check placement and enrollment restrictions."}
              </p>
            </div>
            <div>
              <b>General education</b>
              <p>
                {geText(catalog, code)
                  ? geText(catalog, code).slice(4) + " in " + catalog.year + "."
                  : "No GE credit listed for " + catalog.year + "."}{" "}
                GE areas can change by quarter. Confirm with the catalog or an advisor.
              </p>
            </div>
            {course.creditLimit && (
              <div>
                <b>Credit restrictions</b>
                <p>{course.creditLimit}</p>
              </div>
            )}
            {course.effectiveFrom && <p>Effective from {course.effectiveFrom}.</p>}
            {course.prereq && "review" in course.prereq && (
              <p className="notice">
                Manual prerequisite review needed. You can compare published sections here, but the
                scheduler cannot verify eligibility from this record alone.
              </p>
            )}
            {course.versions?.map((v, i) => (
              <details key={i}>
                <summary>Catalog revision · {v.effectiveFrom || "Review dates"}</summary>
                <p>
                  {v.title} · {v.unitsText} units
                </p>
                <p>{v.prerequisiteText}</p>
              </details>
            ))}
            {course.note && <p>{course.note}</p>}
            {course.aliasReview?.length ? (
              <p className="notice">
                Check possible cross-listings with advising · {course.aliasReview.join(", ")}
              </p>
            ) : null}
            {course.unavailableFrom && (
              <p className="notice">Listed as unavailable from {course.unavailableFrom}.</p>
            )}
            {!!course.aliases?.length && (
              <p>Cross-listed with {course.aliases.join(", ")}. Count shared credit only once.</p>
            )}
            <div>
              <b>Requirement groups</b>
              {course.groups?.length ? (
                <ul className="group-list">
                  {course.groups.map((g, i) => (
                    <li key={i}>
                      {majorName(catalog.majors[g.major])} · {g.label}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>
                  No direct requirement-group reference found. Check elective and substitution rules.
                </p>
              )}
            </div>
            <small>
              Course references can include alternatives. Confirm counting rules with an advisor.
            </small>
            {draft.confirmed && (
              <Eligibility catalog={catalog} draft={draft} change={change} code={code} />
            )}
            <Source href={course.source}>{catalog.year} catalog entry</Source>
            <div className="catalog-actions">
              <button
                className="secondary"
                onClick={() => {
                  setCode("");
                  add(code);
                }}
              >
                {inHistory ? "Edit in My Courses" : "Add to My Courses"}
              </button>
              {term && draft.confirmed && !draft.demo && (
                <button
                  className="primary"
                  onClick={() =>
                    change({
                      screen: "schedule",
                      schedule: { ...draft.schedule, courses: [code], term, instructors: {} },
                      option: 0,
                      generated: true,
                    })
                  }
                >
                  Schedule this course
                </button>
              )}
            </div>
            {term ? (
              <>
                <label>
                  Published quarter{" "}
                  <select
                    aria-label="Published quarter"
                    value={term}
                    onChange={(e) => setTerm(e.target.value)}
                  >
                    {offeringsFor(catalog, code).map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </select>
                </label>
                <SectionBrowser catalog={catalog} code={code} term={term} />
              </>
            ) : (
              <p>
                No published section in this snapshot.{" "}
                <Source href={catalog.sources.classSearch}>Check Class Search</Source>
              </p>
            )}
          </div>
        </Modal>
      )}
      {major && (
        <Modal title={majorName(major)} onClose={() => setMajor(null)}>
          <div className="prose">
            <p>
              {major.college} · {catalog.year}
            </p>
            <strong>
              {catalog.supported.includes(major.id)
                ? "Selected petition and degree rules modeled for " + catalog.modelLabels[major.id]
                : "Advisor review required before generating routes"}
            </strong>
            {major.admissionNote && <p className="notice">{major.admissionNote}</p>}
            <p>
              These catalog references include alternatives and electives. They are not all required
              courses.
            </p>
            {major.groups.map((g, i) => (
              <details key={i}>
                <summary>
                  {g.label} · {g.courses.length} references
                </summary>
                <p>{g.courses.join(", ")}</p>
              </details>
            ))}
            <Source href={major.source}>Official major requirements</Source>
            <button
              className="primary"
              onClick={() => change({ screen: draft.confirmed ? "degree" : "courses" })}
            >
              {draft.confirmed ? "Compare degree routes" : "Start with My Courses"}
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
