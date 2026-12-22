"use client";

import { useEffect, useRef, useState } from "react";
import {
  Award,
  BookOpen,
  LibraryBig,
  Users,
  Route,
  CalendarDays,
  CalendarRange,
  ChevronDown,
  CircleHelp,
  CloudCheck,
  ExternalLink,
  GraduationCap,
  LoaderCircle,
  RotateCcw,
  Sparkles,
  TriangleAlert,
  UserRound,
} from "lucide-react";
import type { Bootstrap, Catalog, Draft, Snapshot, Workspace } from "./model";
import { Modal } from "./Shared";
import { ExamCredit } from "./ExamCredit";
import Scheduler from "./Scheduler";
import Degree from "./Degree";
import MyCourses, { RecordEditor } from "./MyCourses";
import { CatalogView, Professors } from "./Catalog";

const views = [
  ["courses", "My Courses", BookOpen, "Keep track of completed and in-progress courses."],
  ["degree", "Degree Routes", Route, "Compare majors and plan your quarters."],
  ["schedule", "Weekly Schedule", CalendarDays, ""],
  ["catalog", "Course Catalog", LibraryBig, "Browse UC Davis courses and degree requirements."],
  ["professors", "Professors", Users, "Explore instructors and published grading policies."],
] as const;

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch("/api/" + path, {
    method,
    cache: "no-store",
    ...(body ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
  });
  const value = await response.json().catch(() => null);
  if (!response.ok || !value) {
    const detail = value?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : (detail?.[0]?.msg ?? "Can't reach the planner. Check that the local API is running."),
    );
  }
  return value;
}

type Popup = "help" | "reset" | "profile" | null;
export default function Home() {
  const [state, setState] = useState<Bootstrap | null>(null);
  const [editing, setEditing] = useState<{ code: string; index?: number } | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [popup, setPopup] = useState<Popup>(null);
  const [notice, setNotice] = useState("");
  const [examsOpen, setExamsOpen] = useState(false);
  const revision = useRef(0);
  const serial = useRef(Promise.resolve());
  const sequence = useRef(0);
  const profile = useRef<HTMLDivElement>(null);
  const screen = state?.draft.screen;
  useEffect(() => {
    if (screen) window.scrollTo(0, 0);
  }, [screen]);

  useEffect(() => {
    let live = true;
    const key = new URLSearchParams(location.search).get("workspace");
    const workspace = key === "demo" || key === "legacy" ? key : "personal";
    Promise.all([
      request<Omit<Bootstrap, "catalog">>("bootstrap?workspace=" + workspace),
      request<Catalog>("catalog?demo=" + (workspace !== "personal")),
    ])
      .then(([data, catalog]) => {
        if (!live) return;
        revision.current = data.revision;
        setState({ ...data, catalog });
      })
      .catch(() => {
        if (live) setError("Can't load your draft. Start the local API and try again.");
      });
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    if (popup !== "profile") return;
    const outside = (e: PointerEvent) => {
      if (!profile.current?.contains(e.target as Node)) setPopup(null);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPopup(null);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [popup]);
  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 3500);
    return () => window.clearTimeout(timer);
  }, [notice]);

  // Save every snapshot in edit order. Only the newest may replace visible state.
  function persist(change: { draft: Draft } | { demo: boolean }, message = "") {
    const token = ++sequence.current;
    setPending(true);
    setError("");
    setNotice("");
    serial.current = serial.current
      .then(async () => {
        const saving = "draft" in change;
        const snapshot = await request<Snapshot>(
          saving ? "draft?workspace=" + state?.workspace : "reset",
          saving ? "PUT" : "POST",
          {
            revision: revision.current,
            ...change,
          },
        );
        revision.current = snapshot.revision;
        if (token !== sequence.current) return;
        setState((prev) => prev && { ...prev, ...snapshot });
        setPending(false);
        setNotice(message);
      })
      .catch((e: Error) => {
        if (token === sequence.current) {
          setPending(false);
          setError(e.message || "Could not save changes.");
        }
      });
  }
  function change(patch: Partial<Draft>, message = "") {
    if (!state) return;
    const draft = { ...state.draft, ...patch };
    setState({
      ...state,
      draft,
      result: draft.generated && !patch.schedule && !patch.plan && !patch.settings ? state.result : null,
    });
    persist({ draft }, message);
  }
  function reset(demo: boolean) {
    if (pending || resetting) return;
    // Keep the modal open while resetting. Otherwise navigation can enqueue
    // an older draft after the reset and restore the just-cleared history.
    setResetting(true);
    persist({ demo }, demo ? "Jamie Lee’s demo is ready." : "Draft cleared.");
    void serial.current.then(() => {
      setResetting(false);
      setPopup(null);
    });
    window.scrollTo(0, 0);
  }
  if (!state)
    return (
      <main className="loading" aria-live="polite">
        {error ? (
          <>
            <TriangleAlert />
            <p>{error}</p>
            <button className="secondary" onClick={() => location.reload()}>
              Try again
            </button>
          </>
        ) : (
          <>
            <LoaderCircle className="spin" /> Loading planner…
          </>
        )}
      </main>
    );
  const { catalog, draft, demoName, result, evaluation, workspace, recommendations } = state;
  const [, heading, , subtitle] = views.find((v) => v[0] === draft.screen)!;
  const switchDraft = (key: Workspace) => {
    setPopup(null);
    void serial.current.then(() => location.assign(key === "personal" ? "/" : "/?workspace=" + key));
  };
  const demo = () => switchDraft("demo");
  const openEditor = (code = "", index?: number) => setEditing({ code, index });
  const props = { catalog, draft, evaluation, change };
  const needsHistory = !draft.confirmed && (draft.screen === "degree" || draft.screen === "schedule");
  const { term, courses } = draft.schedule;
  const schedule = draft.screen === "schedule";
  const total = courses.reduce((sum, code) => sum + catalog.courses[code].units, 0);
  function openScreen(screen: Draft["screen"]) {
    if (screen !== draft.screen) change({ screen });
  }
  function send(term: string) {
    change(
      {
        screen: "schedule",
        schedule: { ...draft.schedule, term, courses: draft.plan.quarters[term], instructors: {} },
        option: 0,
        generated: true,
      },
      "Loaded " + term + " from your degree plan.",
    );
    window.scrollTo(0, 0);
  }
  return (
    <>
      <a className="skip" href="#planner">
        Skip to planner
      </a>
      <header className="mast">
        <div className="wrap mast-content">
          <div className="brand">
            <svg width="40" height="42" viewBox="0 0 44 44" aria-hidden="true">
              <rect x="1" y="5" width="42" height="38" rx="9" fill="#123664" />
              <path stroke="#123664" strokeWidth="4" strokeLinecap="round" d="M12 3v6M32 3v6" />
              <path stroke="#fff" strokeWidth="2.5" strokeLinecap="round" d="M12 6v4M32 6v4" />
              <path d="M3 14H41" stroke="#fff" strokeWidth="1.5" />
              <path
                fill="#ffcf62"
                d="m22 17 3.1 7.2 7.9.7-6 5.2 1.9 7.6-6.9-4-6.9 4 1.9-7.6-6-5.2 7.9-.7Z"
              />
            </svg>
            Aggie Course Planner
          </div>
          <nav aria-label="Planner views">
            {views.map(([key, label, Icon]) => (
              <button
                key={key}
                aria-current={draft.screen === key ? "page" : undefined}
                onClick={() => openScreen(key)}
              >
                <Icon />
                <span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="account">
            <span className="save-state" role="status">
              {pending ? (
                <>
                  <LoaderCircle className="spin" />
                  Saving…
                </>
              ) : error ? (
                <>
                  <TriangleAlert />
                  Unsaved
                </>
              ) : (
                <>
                  <CloudCheck />
                  Saved locally
                </>
              )}
            </span>
            <button
              className="icon help"
              aria-label="About this planner and official resources"
              onClick={() => setPopup("help")}
            >
              <CircleHelp size={21} />
            </button>
            <div className="profile" ref={profile}>
              <button
                className="profile-toggle"
                aria-label="Draft menu, demo and reset"
                aria-expanded={popup === "profile"}
                onClick={() => setPopup(popup === "profile" ? null : "profile")}
              >
                <span className="avatar">{draft.demo ? "JL" : <UserRound size={19} />}</span>
                <span className="profile-label">{draft.demo ? "Demo" : "My draft"}</span>
                <ChevronDown size={16} />
              </button>
              {popup === "profile" && (
                <div className="profile-box card">
                  <strong>{draft.demo ? demoName : "Your local draft"}</strong>
                  <p>{draft.demo ? "Fictional student · Sample times" : "Saved on this computer"}</p>
                  {draft.demo && (
                    <button disabled={pending} onClick={() => switchDraft("personal")}>
                      <UserRound />
                      My personal draft
                    </button>
                  )}
                  {workspace !== "demo" && (
                    <button disabled={pending} onClick={demo}>
                      <Sparkles />
                      Open demo
                    </button>
                  )}
                  {state.hasLegacy && workspace !== "legacy" && (
                    <button disabled={pending} onClick={() => switchDraft("legacy")}>
                      <BookOpen />
                      Previous draft
                    </button>
                  )}
                  {workspace !== "legacy" && (
                    <button disabled={pending} onClick={() => setPopup("reset")}>
                      <RotateCcw />
                      {draft.demo ? "Restore demo" : "Reset draft"}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </header>
      <section className="banner">
        <div className="wrap banner-content">
          <div className="art" aria-hidden="true" />
          <div className="banner-copy">
            <h1>{heading}</h1>
            {schedule ? (
              <div className="term-controls">
                <div className="select-term">
                  <CalendarRange size={17} />
                  <select
                    aria-label="Schedule quarter"
                    value={term}
                    onChange={(e) =>
                      change({
                        schedule: { ...draft.schedule, term: e.target.value, instructors: {} },
                        generated: false,
                        option: 0,
                      })
                    }
                  >
                    {catalog.terms.map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </select>
                  <ChevronDown size={16} />
                </div>
                <span>
                  {courses.length} course{courses.length !== 1 ? "s" : ""}
                </span>
                <i />
                {total} units
              </div>
            ) : (
              <div className="term-controls">{subtitle}</div>
            )}
          </div>
        </div>
      </section>
      <main id="planner" className="wrap workspace">
        {error && (
          <div className="notice error" role="alert">
            {error} <button onClick={() => location.reload()}>Reload saved draft</button>
          </div>
        )}
        {draft.demo && (
          <div className="sample-bar">
            <span>
              <Sparkles size={17} /> {workspace === "legacy" ? "Previous demo draft" : "Fictional demo"}{" "}
              · Sample schedule times
            </span>
            <button className="link" disabled={pending} onClick={() => switchDraft("personal")}>
              Return to my draft
            </button>
          </div>
        )}
        {needsHistory ? (
          <section className="card empty gate">
            <GraduationCap />
            <h2>Start with My Courses</h2>
            <p>Record your courses or confirm an empty history to personalize this view.</p>
            <button className="primary" onClick={() => openScreen("courses")}>
              Go to My Courses
            </button>
            <button className="link" onClick={() => change({ confirmed: true })}>
              I haven’t taken any courses yet
            </button>
            <p className="muted">Took AP exams in high school? A good score can skip classes like MAT 21A.</p>
            <button className="secondary" onClick={() => setExamsOpen(true)}>
              <Award size={17} /> Add AP exam credit
            </button>
          </section>
        ) : draft.screen === "courses" ? (
          <MyCourses {...props} demo={demo} openEditor={openEditor} openExams={() => setExamsOpen(true)} />
        ) : draft.screen === "degree" ? (
          <Degree
            {...props}
            recommendations={recommendations}
            pending={pending}
            send={send}
            fourYear={state.fourYear}
          />
        ) : draft.screen === "catalog" ? (
          <CatalogView {...props} add={openEditor} />
        ) : draft.screen === "professors" ? (
          <Professors catalog={catalog} />
        ) : (
          <Scheduler {...{ catalog, draft, result, change, pending }} loadDemo={demo} />
        )}
        {examsOpen && <ExamCredit {...props} close={() => setExamsOpen(false)} />}
        {editing !== null && (
          <RecordEditor
            {...props}
            initial={editing.code}
            index={editing.index}
            close={() => setEditing(null)}
          />
        )}
      </main>
      <footer className="wrap footer">
        <div>
          <strong>Independent planning aid</strong>
          <span>UC Davis · {catalog.year} catalog · Confirm requirements with an advisor.</span>
        </div>
        <div>
          <a href={catalog.sources.scheduleBuilder} target="_blank" rel="noreferrer">
            Schedule Builder <ExternalLink />
          </a>
          <a href={catalog.sources.planning} target="_blank" rel="noreferrer">
            Degree planning <ExternalLink />
          </a>
          <button className="link" onClick={() => setPopup("help")}>
            About &amp; sources
          </button>
        </div>
      </footer>
      {popup === "help" && (
        <Modal title="About this planner" onClose={() => setPopup(null)}>
          <div className="prose">
            <p>
              This planner includes {catalog.coverage.courses.toLocaleString("en-US")} course codes and{" "}
              {catalog.coverage.majors} bachelor’s programs from the {catalog.year} catalog (v
              {catalog.version}). {catalog.supported.length} programs have selected petition and degree
              rules modeled.
            </p>
            <p>
              Projections assume future passing grades and available offerings. Placement, restrictions,
              grades and approvals can affect eligibility. Department schedules cover only selected
              courses. Demo meeting times are fictional.
            </p>
            <p>
              Your draft is stored in a local SQLite file. There is no campus sign-in, live seat data or
              registration.
            </p>
            <a href={catalog.sources.catalog} target="_blank" rel="noreferrer">
              <BookOpen />
              UC Davis General Catalog <ExternalLink />
            </a>
            <a href={catalog.sources.planning} target="_blank" rel="noreferrer">
              Check your official degree audit <ExternalLink />
            </a>
            <a href={catalog.sources.scheduleBuilder} target="_blank" rel="noreferrer">
              Confirm sections and register <ExternalLink />
            </a>
          </div>
        </Modal>
      )}
      {popup === "reset" && (
        <Modal
          title={draft.demo ? "Restore the demo?" : "Reset your draft?"}
          onClose={() => {
            if (!resetting) setPopup(null);
          }}
        >
          <p className="muted">
            {draft.demo
              ? "Replace changes in the demo with Jamie’s original sample record. Your personal draft will stay intact."
              : "This clears your personal schedule, course history and quarter plan on this computer. This cannot be undone."}
          </p>
          <div className="actions">
            <button disabled={resetting} className="secondary" onClick={() => setPopup(null)}>
              Cancel
            </button>
            <button
              disabled={pending || resetting}
              className="primary"
              onClick={() => reset(draft.demo)}
            >
              {resetting ? "Resetting…" : draft.demo ? "Restore demo" : "Reset draft"}
            </button>
          </div>
        </Modal>
      )}
      {notice && (
        <div role="status" className="toast">
          {notice}
        </div>
      )}
    </>
  );
}
