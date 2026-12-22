"use client";

import { useEffect, useState, type CSSProperties } from "react";
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  CircleAlert,
  Clock3,
  Ellipsis,
  GraduationCap,
  Leaf,
  LockKeyhole,
  LockOpen,
  PencilLine,
  Plus,
  RefreshCw,
  Route as RouteIcon,
  Snowflake,
  Sprout,
  Sun,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";
import { CoursePicker, Modal } from "./Shared";
import { Source, majors } from "./Catalog";
import {
  majorName,
  unitsText,
  type Catalog,
  type Comparison,
  type Evaluation,
  type FourYear,
  type Issue,
  type PlannerProps,
  type Recommendations,
  type Route,
  type Row,
  type Settings,
} from "./model";
import { Evidence, Progress, Milestones, useEligibility, repeatable } from "./Progress";
import "./degree.css";

type Props = PlannerProps & {
  recommendations: Recommendations | null;
  send: (term: string) => void;
  pending: boolean;
  fourYear?: FourYear | null;
};
const SEASON_ICONS: Record<string, typeof Leaf> = {
  Fall: Leaf,
  Winter: Snowflake,
  Spring: Sprout,
  Summer: Sun,
};
type GeOption = {
  course: string;
  title: string;
  units: number;
  helps: { code: string; name: string }[];
  open: boolean;
  addable: boolean;
};
/** Pick a class for a GE spot: classes that also fill another needed area come first. */
function GeSlot({
  draft,
  code,
  term,
  areas,
  names,
  title,
  onPick,
  onClose,
}: {
  draft: PlannerProps["draft"];
  code: string;
  term: string;
  areas: string[];
  names: Record<string, string>;
  title: string;
  onPick: (course: string) => void;
  onClose: () => void;
}) {
  const [area, setArea] = useState(areas[0]);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<{ key: string; options: GeOption[] | null }>();
  // The spot's current class is left out, so the areas it holds count as still needed.
  const plan = {
    ...draft.plan,
    quarters: Object.fromEntries(
      Object.entries(draft.plan.quarters).map(([t, ids]) => [t, ids.filter((c) => c !== code)]),
    ),
  };
  const body = JSON.stringify({
    plan,
    area,
    term,
    query: query.trim(),
    major: draft.selected?.major || draft.settings?.current || null,
    tracks: draft.settings?.tracks || {},
    limit: 15,
  });
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      fetch("/api/ge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
        signal: controller.signal,
      })
        .then(async (r) => {
          if (!r.ok) throw Error();
          return r.json();
        })
        .then((data) => setFound({ key: body, options: data.options.filter((o: GeOption) => o.addable) }))
        .catch(() => {
          if (!controller.signal.aborted) setFound({ key: body, options: null });
        });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [body]);
  const options = found?.key === body ? found.options : undefined;
  const label = areas.map((a) => names[a] || a).join(" and ");
  return (
    <Modal title="Pick a GE class" onClose={onClose}>
      <div className="dp-dialog ge-slot">
        <p>
          Pick any class that counts for <b>{label}</b> in {term}.
        </p>
        <p className="muted">
          For now this spot holds <b>{code}</b> {title}, so your units add up. Classes that also count
          for another GE area you still need come first.
        </p>
        {areas.length > 1 && (
          <div className="dp-years" role="group" aria-label="Show classes for">
            {areas.map((a) => (
              <button key={a} aria-pressed={a === area} onClick={() => setArea(a)}>
                {names[a] || a}
              </button>
            ))}
          </div>
        )}
        <label>
          Search GE classes
          <input
            type="search"
            value={query}
            placeholder="Try wine, or VEN 3"
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        {options === undefined ? (
          <p role="status">Finding classes…</p>
        ) : options === null ? (
          <p role="status">We couldn&apos;t load GE classes. Try again.</p>
        ) : !options.length ? (
          <p role="status">
            No {names[area] || area} classes match “{query}”. Try one word, like wine, or the subject and
            number, like VEN 3.
          </p>
        ) : (
          <ul className="ge-options">
            {options.map((o) => (
              <li key={o.course}>
                <button className="dp-course" onClick={() => onPick(o.course)}>
                  <span className="dp-line">
                    <b>{o.course}</b>
                    <span>{o.units} units</span>
                    {o.course === code && <span className="tag">Held now</span>}
                  </span>
                  <span className="dp-title">{o.title}</span>
                  {(!!o.helps.length || !o.open) && (
                    <span className="dp-state dp-planned">
                      {[
                        o.helps.length ? "Also " + o.helps.map((h) => h.name).join(" and ") : "",
                        o.open ? "" : "Has prerequisites",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="muted">Check Schedule Builder to see if a class is offered that quarter.</p>
      </div>
    </Modal>
  );
}
const defaultSettings = (catalog: Catalog): Settings => ({
  current: "",
  summers: false,
  breaks: [],
  searchLimit: 2000,
  tracks: {},
  targets: [],
  year: catalog.year,
  start: "Winter 2027",
  graduation: "Spring 2030",
  load: 16,
  lockedCourses: [],
  lockedTerms: [],
});
function programLabel(catalog: Catalog, major: string, s: Settings | null) {
  const track = catalog.tracks[major]?.[s?.tracks[major] || ""];
  return track
    ? majorName(catalog.majors[major]) + " · " + track
    : catalog.modelLabels[major] || majorName(catalog.majors[major]);
}
function Goals({
  catalog,
  initial,
  save,
  cancel,
}: {
  catalog: Catalog;
  initial: Settings | null;
  save: (s: Settings) => void;
  cancel: () => void;
}) {
  const [s, set] = useState(initial || defaultSettings(catalog));
  const patch = (p: Partial<Settings>) => set({ ...s, ...p });
  const labels = (exclude: string[]) =>
    [true, false].map((verified) => (
      <optgroup
        key={String(verified)}
        label={verified ? "Modeled routes" : "Catalog only · Needs review"}
      >
        {majors(catalog)
          .filter((m) => catalog.supported.includes(m.id) === verified && !exclude.includes(m.id))
          .map((m) => (
            <option key={m.id} value={m.id}>
              {catalog.tracks[m.id] ? majorName(m) : catalog.modelLabels[m.id] || majorName(m)}
              {m.admissionStatus === "closed" ? " · Closed" : ""}
            </option>
          ))}
      </optgroup>
    ));
  const options = catalog.terms.map((t) => <option key={t}>{t}</option>);
  const invalid = catalog.terms.indexOf(s.start) > catalog.terms.indexOf(s.graduation);
  const unsupported = [s.current, ...s.targets].filter((id) => id && !catalog.supported.includes(id));
  return (
    <form
      className="card goals"
      onSubmit={(e) => {
        e.preventDefault();
        const tracks = Object.fromEntries(
          [s.current, ...s.targets]
            .filter((m) => catalog.tracks[m])
            .map((m) => [m, s.tracks[m] || Object.keys(catalog.tracks[m])[0]]),
        );
        save({ ...s, tracks });
      }}
    >
      <div className="goal-title">
        <span className="step-icon">
          <GraduationCap />
        </span>
        <div>
          <h2>Set your degree goals</h2>
          <p className="muted">Compare your current major with up to four others.</p>
        </div>
      </div>
      <div className="goal-fields">
        <label>
          Current major
          <select
            required
            value={s.current}
            onChange={(e) =>
              patch({ current: e.target.value, targets: s.targets.filter((m) => m !== e.target.value) })
            }
          >
            <option value="">Choose your major</option>
            {labels([])}
          </select>
        </label>
        <label>
          Target majors{" "}
          <select
            value=""
            disabled={s.targets.length >= 4}
            onChange={(e) => e.target.value && patch({ targets: [...s.targets, e.target.value] })}
          >
            <option value="">Add a major to compare</option>
            {labels([s.current, ...s.targets])}
          </select>
        </label>
        {!!s.targets.length && (
          <div className="tags full">
            {s.targets.map((m) => (
              <button
                type="button"
                key={m}
                className="tag blue"
                aria-label={"Remove " + majorName(catalog.majors[m])}
                onClick={() => patch({ targets: s.targets.filter((id) => id !== m) })}
              >
                {majorName(catalog.majors[m])}
                <X size={14} />
              </button>
            ))}
          </div>
        )}
        <label>
          Catalog year
          <select value={s.year} onChange={(e) => patch({ year: e.target.value })}>
            <option>{catalog.year}</option>
          </select>
        </label>
        <label>
          Maximum units per quarter
          <input
            type="number"
            required
            min={12}
            max={17}
            value={s.load || ""}
            onChange={(e) => patch({ load: Number(e.target.value) })}
          />
        </label>
        <label>
          First planned quarter
          <select value={s.start} onChange={(e) => patch({ start: e.target.value })}>
            {options}
          </select>
        </label>
        <label>
          Target graduation quarter
          <select value={s.graduation} onChange={(e) => patch({ graduation: e.target.value })}>
            {options}
          </select>
        </label>
        {[s.current, ...s.targets]
          .filter((m) => catalog.tracks[m])
          .map((m) => (
            <label key={m}>
              {majorName(catalog.majors[m])} track
              <select
                value={s.tracks[m] || Object.keys(catalog.tracks[m])[0]}
                onChange={(e) => patch({ tracks: { ...s.tracks, [m]: e.target.value } })}
              >
                {Object.entries(catalog.tracks[m]).map(([id, name]) => (
                  <option value={id} key={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          ))}
        <label>
          Search limit
          <select value={s.searchLimit} onChange={(e) => patch({ searchLimit: Number(e.target.value) })}>
            {[1, 3, 5, 2000, 10000].map((n) => (
              <option key={n} value={n}>
                {n.toLocaleString("en-US")} {n === 1 ? "state" : "states"}
              </option>
            ))}
          </select>
        </label>
        <label className="tick">
          <input
            type="checkbox"
            checked={s.summers}
            onChange={(e) => patch({ summers: e.target.checked })}
          />{" "}
          Include summer quarters
        </label>
      </div>
      <details className="breaks">
        <summary>Planned breaks · {s.breaks.length}</summary>
        <p className="muted">
          Exclude quarters when you’ll be away. Summer offerings need separate verification.
        </p>
        <div>
          {catalog.terms
            .slice(catalog.terms.indexOf(s.start))
            .filter((t) => s.summers || !t.startsWith("Summer") || s.breaks.includes(t))
            .map((t) => (
              <label className="tick" key={t}>
                <input
                  type="checkbox"
                  checked={s.breaks.includes(t)}
                  onChange={() => patch({ breaks: toggle(s.breaks, t) })}
                />
                {t}
              </label>
            ))}
        </div>
      </details>
      {invalid && <p className="notice">Choose a graduation quarter on or after your first quarter.</p>}
      {!!unsupported.length && (
        <p className="notice">
          Catalog review only for {unsupported.map((id) => majorName(catalog.majors[id])).join(", ")}.
          Automated routes need verified department rules.
        </p>
      )}
      <div className="actions">
        {initial && (
          <button type="button" className="secondary" onClick={cancel}>
            Cancel
          </button>
        )}
        <button className="primary" disabled={invalid || !s.current} type="submit">
          Generate routes <ArrowRight size={17} />
        </button>
      </div>
    </form>
  );
}

const statusText = { completed: "Completed", planned: "Projected", remaining: "Open", review: "Review" };
function List({ name, rows, earned }: { name: string; rows: Row[]; earned: Set<string> }) {
  return (
    <section className="audit">
      <h3>{name}</h3>
      {rows.map((r, i) => (
        <details key={r.id + i}>
          <summary>
            <span>{r.label}</span>
            <span
              className={
                "tag " +
                (r.status === "completed"
                  ? "good"
                  : r.status === "planned"
                    ? "blue"
                    : r.status === "review"
                      ? ""
                      : "open")
              }
            >
              {statusText[r.status] || "Review"}
            </span>
          </summary>
          {r.area === "ge" && r.target > 1 && (
            <p>
              {r.completed} earned + {r.planned} projected · {r.target} units required
            </p>
          )}
          <p>{r.detail}</p>
          {r.counted?.some((c) => earned.has(c)) && (
            <p>
              <b>Completed matches</b> · {r.counted.filter((c) => earned.has(c)).join(", ")}
            </p>
          )}
          {r.counted?.some((c) => !earned.has(c)) && (
            <p>
              <b>Other credit or projected work</b> ·{" "}
              {r.counted.filter((c) => !earned.has(c)).join(", ")}
            </p>
          )}
          {!!r.remaining?.length && (
            <p>
              <b>Outstanding or alternative courses</b> · {r.remaining.join(", ")}
            </p>
          )}
          {r.source && <Source href={r.source}>Check rule · {r.effective || "2026–27"}</Source>}
        </details>
      ))}
    </section>
  );
}
function Warnings({ items }: { items: string[] }) {
  return items.length ? (
    <ul className="route-warnings">
      {items.map((m) => (
        <li key={m}>{m}</li>
      ))}
    </ul>
  ) : null;
}
function Audit({
  comparison: c,
  catalog,
  earned,
}: {
  comparison: Comparison;
  catalog: Catalog;
  earned: Set<string>;
}) {
  return (
    <article className="card compare-major">
      <div className="tags">
        <span className="tag blue">{c.current ? "Current major" : "Target major"}</span>
        <span className={"tag " + (c.supported ? "good" : "")}>
          {c.supported ? "Modeled core" : "Needs review"}
        </span>
      </div>
      <h2>{c.label}</h2>
      <p className="muted">
        {c.supported ? "Completed major matches" : "Possible carryover for review"} ·{" "}
        {c.carry.join(", ") || "None yet"}
      </p>
      {c.supported && (
        <p className="muted">
          Dates reflect a suggested route. Checklists below use your saved record and quarter plan.
        </p>
      )}
      <Milestones value={c} />
      <Warnings items={c.messages} />
      <List earned={earned} name="Petition to enter" rows={c.petition} />
      {["major", "ge", "college", "university"].map((area) => (
        <List
          earned={earned}
          key={area}
          name={"Graduation · " + (area === "ge" ? "General education" : area)}
          rows={c.degree.filter((r) => r.area === area)}
        />
      ))}
      <Source href={catalog.majors[c.id].source}>Official degree requirements</Source>
    </article>
  );
}
function FastestPath({ value }: { value: Comparison }) {
  const f = value.fastest;
  if (!f) return null;
  return (
    <section className="card fastest-card" aria-label={"Fastest way to switch to " + value.label}>
      <h2>{value.current ? "Your fastest graduation" : "Fastest way to switch"}</h2>
      <p className="fastest-line">{f.text}</p>
      {f.delay !== null && (
        <p className="muted">
          Quarters are counted from your graduation goal of {f.goal}. This plan can choose different courses than
          your current plan.
        </p>
      )}
      <div className="fastest-split">
        <div>
          <h3>Counts toward {value.label}</h3>
          {f.counts.length ? (
            <ul>
              {f.counts.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nothing yet.</p>
          )}
        </div>
        <div>
          <h3>Won’t count toward this major</h3>
          {f.wont.length ? (
            <ul>
              {f.wont.map((w) => (
                <li key={w.course}>
                  {w.course} · {w.ge ? "still counts for a GE" : "still counts toward 180 units"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nothing. Every course you’ve taken counts.</p>
          )}
        </div>
      </div>
      <p className="muted">
        Fastest means the earliest quarter you can apply, then the earliest graduation, then the fewest units and
        courses that won’t count.{" "}
        {f.proven
          ? "No other order of these courses applies or graduates sooner."
          : f.limited
            ? "The search limit was reached, so a faster order may exist."
            : ""}{" "}
        Assumes passing grades and projected offerings. Admission isn’t guaranteed. Confirm with an advisor.
      </p>
    </section>
  );
}

function RouteCard({
  r,
  catalog,
  apply,
  pending,
}: {
  r: Route;
  catalog: Catalog;
  apply: () => void;
  pending: boolean;
}) {
  const terms = catalog.terms.filter((t) => r.quarters[t]?.length);
  const loads = terms.map((t) => r.units[t]);
  const low = Math.min(...loads),
    high = Math.max(...loads);
  return (
    <article className="card route-card">
      <div className="route-head">
        <h2>
          {r.label} {r.fastest && <span className="tag good">Fastest</span>}
        </h2>
        <p className="muted">{r.summary}</p>
      </div>
      <Milestones value={r} />
      <dl>
        {[
          ["Earned + in progress", r.tally ? r.tally.earned + " + " + r.tally.inProgress : "—"],
          ["Planned units", r.tally?.planned ?? "—"],
          ["Units still needed", r.tally?.remaining ?? "—"],
          ["Active quarters", terms.length],
          ["Units per quarter", terms.length ? (low === high ? low : low + "–" + high) : "—"],
          ["Shared courses", r.shared],
        ].map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <button
        disabled={pending}
        className="primary"
        aria-label={"Use this route · " + r.label}
        onClick={apply}
      >
        Use this route <ArrowRight size={16} />
      </button>
      <div className="route-terms">
        {terms.map((term, i) => (
          <details key={term} open={i === 0}>
            <summary>
              {term}
              <span>{r.units[term]} units</span>
              <small className="term-codes">{r.quarters[term].join(" · ")}</small>
            </summary>

            {r.quarters[term].map((c) => (
              <div className="route-reason" key={c}>
                <b>{c}</b> · {unitsText(catalog.courses[c])}
                <br />
                {catalog.courses[c].title}
                <p>{r.reasons[c]}</p>
                {r.checks
                  ?.filter((x) => x.course === c && x.term === term)
                  .map((x) => (
                    <Evidence key={c} row={x} />
                  ))}
                {!!r.swaps?.[c]?.length && <p>Swap candidates · {r.swaps[c].join(", ")}</p>}
                <span className={catalog.published[term]?.[c] ? "has-section" : "flag"}>
                  {catalog.published[term]?.[c] ? "Published sections" : "Offering unknown"}
                </span>
              </div>
            ))}
          </details>
        ))}
      </div>
      <Warnings items={r.messages} />
    </article>
  );
}
function toggle(list: string[], key: string) {
  return list.includes(key) ? list.filter((c) => c !== key) : [...list, key];
}
type Edit = { from: string; code: string; to: string };
/** Without goals there is no four-year view yet: show four school years from the first planned one. */
function fallbackYears(terms: string[], quarters: Record<string, string[]>, summers: boolean) {
  const used = terms.map((t, i) => (quarters[t]?.length ? i : -1)).filter((i) => i >= 0);
  const begin = Math.floor((used[0] ?? 0) / 4);
  const end = Math.max(begin + 3, Math.floor((used[used.length - 1] ?? 0) / 4));
  const out = [];
  for (let y = begin; y <= end && y * 4 < terms.length; y++) {
    const year = terms.slice(y * 4, y * 4 + 4).filter((t) => summers || !t.startsWith("Summer") || quarters[t]?.length);
    out.push({ label: year[0].slice(-4) + "–" + terms[y * 4 + 2].slice(-2), number: y - begin + 1, terms: year });
  }
  return out;
}
function Outlook({ four }: { four: FourYear }) {
  const o = four.outlook;
  return (
    <div className={"card dp-banner " + (o.onTime ? "good" : "warn")} role="status">
      {o.onTime ? <CheckCircle2 size={22} /> : <TriangleAlert size={22} />}
      <div>
        <b>{o.title}</b>
        {!o.onTime && (
          <ul>
            {o.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
        {!!o.notes.length && (
          <ul className="dp-notes">
            {o.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
const states = {
  review: { label: "Needs review", Icon: CircleAlert },
  conditional: { label: "Conditional", Icon: Clock3 },
  missing: { label: "Missing prerequisite", Icon: TriangleAlert },
  met: { label: "Prerequisites clear", Icon: CheckCircle2 },
};
function PlanBoard({
  catalog,
  draft,
  evaluation,
  change,
  send,
  regenerate,
  pending,
  fourYear,
}: Props & { regenerate: () => void }) {
  const { plan, settings: s, selected } = draft;
  const { terms, courses } = catalog;
  const four = s ? fourYear || null : null;
  const years = four ? four.years : fallbackYears(terms, plan.quarters, !!s?.summers);
  const slots = selected?.slots || {};
  const slotName = (areas: string[]) => areas.map((a) => catalog.geNames[a] || a).join(" + ");
  const unposted =
    four &&
    years
      .flatMap((y) => y.terms)
      .find((t) => four.offerings[t] && !four.posted.includes(t) && plan.quarters[t]?.length);
  const [drag, setDrag] = useState<{ code: string; from: string } | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [picking, setPicking] = useState<{ code: string; term: string } | null>(null);
  const [risky, setRisky] = useState<{ code: string; from: string; to: string; added: Issue[] } | null>(null);
  const [add, setAdd] = useState("");
  const [edit, setEdit] = useState<Edit | null>(null);
  const termLocked = (t: string) => !!s?.lockedTerms.includes(t);
  const locked = (c: string) => !!s?.lockedCourses.includes(c);
  const pin = (key: "lockedCourses" | "lockedTerms", item: string) => {
    if (s) change({ settings: { ...s, [key]: toggle(s[key], item) } });
  };
  const excluded = [
    ...plan.history.filter((h) => !repeatable(h)).map((h) => h.course),
    ...Object.values(plan.quarters).flat(),
  ];
  const alternatives = edit
    ? (selected?.swaps?.[edit.code] || [])
        .filter((c) => !excluded.includes(c) && courses[c])
        .slice(0, 12)
    : [];
  const swaps = useEligibility(draft, alternatives, edit?.from || s?.start || terms[0], edit?.code);
  function swap(c: string) {
    if (!edit || !selected) return;
    const { from, code } = edit;
    const quarters = { ...plan.quarters, [from]: plan.quarters[from].map((q) => (q === code ? c : q)) };
    change(
      {
        plan: { ...plan, quarters },
        selected: {
          ...selected,
          reasons: {
            ...selected.reasons,
            [c]: "Alternative for " + code + ". Review the updated checklist.",
          },
          swaps: { ...selected.swaps, [c]: [code, ...alternatives.filter((x) => x !== c)] },
        },
      },
      c + " replaces " + code + ".",
    );
    setEdit(null);
  }
  function place(c: string, to?: string, from?: string, message?: string) {
    const quarters = { ...plan.quarters };
    if (from) quarters[from] = quarters[from].filter((code) => code !== c);
    if (to) quarters[to] = [...(quarters[to] || []), c];
    change({ plan: { ...plan, quarters } }, message || c + (to ? " planned for " + to + "." : " removed."));
    setAdd("");
    setEdit(null);
  }
  const canDrop = (t: string) =>
    !!drag && t !== drag.from && terms.includes(t) && !termLocked(t) && !s?.breaks.includes(t);
  /** Move a dragged course, after checking it breaks no prerequisite. If it would, ask first. */
  async function drop(code: string, from: string, to: string) {
    const quarters = { ...plan.quarters, [from]: plan.quarters[from].filter((c) => c !== code) };
    quarters[to] = [...(quarters[to] || []), code];
    const major = selected?.major || s?.current || "";
    const key = (r: Issue) => r.course + "|" + r.term;
    const before = new Set(checks.filter((r) => r.status === "missing").map(key));
    try {
      const query = new URLSearchParams({ major, ...(s?.current ? { current: s.current } : {}) });
      const r = await fetch("/api/evaluate?" + query, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...plan, quarters }),
      });
      if (!r.ok) throw Error();
      const after: Evaluation = await r.json();
      const added = after.checks.filter((row) => row.status === "missing" && !before.has(key(row)));
      if (added.length) {
        setRisky({ code, from, to, added });
        return;
      }
    } catch {
      // The plan's own checks still flag a problem after the move.
    }
    place(code, to, from, "Moved " + code + " to " + to + ". We checked prerequisites: nothing new to fix.");
  }
  function fill(code: string, term: string, chosen: string) {
    const quarters = {
      ...plan.quarters,
      [term]: plan.quarters[term].map((c) => (c === code ? chosen : c)),
    };
    const rest = { ...slots };
    const names = slotName(rest[code] || []);
    delete rest[code];
    change(
      {
        plan: { ...plan, quarters },
        selected: selected && {
          ...selected,
          slots: rest,
          reasons: { ...selected.reasons, [chosen]: "Your pick for the " + names + " GE." },
        },
      },
      chosen + " fills your " + names + " GE in " + term + ".",
    );
    setPicking(null);
  }
  const { units, checks } = evaluation;
  const match = edit && checks.find((c) => c.course === edit.code && c.term === edit.from);
  const movable = edit && !locked(edit.code) && !termLocked(edit.from);
  return (
    <div className="dp-main">
      <div className="card plan-head flex-between">
        <div>
          <h2>
            {selected
              ? selected.label + " · " + programLabel(catalog, selected.major, s)
              : "Quarter plan"}
          </h2>
          <p>Changes here update eligibility and degree progress. Recheck route dates after editing.</p>
        </div>
        {s && (
          <button className="secondary" disabled={pending} onClick={regenerate}>
            <RefreshCw size={16} />
            Regenerate routes
          </button>
        )}
      </div>
      <Progress evaluation={evaluation} major={selected?.major || s?.current} />
      <div className="dp-toolbar">
        <h2>Your four years</h2>
      </div>
      <p className="dp-instructions">
        Drag a course to another quarter, or select it to move it or review prerequisites.{" "}
        {s
          ? "Locks keep courses in place when generating alternatives."
          : "Set degree goals to lock courses and generate routes."}
      </p>
      {four && <Outlook four={four} />}
      {evaluation.issues
        .filter((i) => i.term === "History" || i.term === "Catalog")
        .map((i, j) => (
          <p className="notice" key={j}>
            {i.message}
          </p>
        ))}
      {!!four?.before && (
        <p className="dp-before">
          <b>{four.before} units before your first quarter</b> from AP exams, transfer work or classes with
          no quarter listed. They count toward 180.
        </p>
      )}
      {years.map((y) => (
        <section key={y.label} className="dp-year" aria-label={"Year " + y.number + ", " + y.label}>
          <h3 className="dp-year-label">
            Year {y.number} <span>{y.label}</span>
          </h3>
          <div className="dp-board" style={{ "--cols": y.terms.length } as CSSProperties}>
            {y.terms.map((t) => {
              const Season = SEASON_ICONS[t.split(" ")[0]] || Leaf;
              const ids = plan.quarters[t] || [];
              const done = plan.history.filter((h) => h.term === t);
              const registrationUnits = ids.reduce((sum, c) => sum + courses[c].units, 0);
              const unknown = ids.filter((c) => !catalog.available[t]?.includes(c));
              const run = four?.running[t];
              const planning = terms.includes(t);
              return (
                <section
                  key={t}
                  className={"card dp-quarter" + (over === t ? " drop" : "")}
                  aria-label={t}
                  onDragOver={(e) => {
                    if (!canDrop(t)) return;
                    e.preventDefault();
                    e.dataTransfer.dropEffect = "move";
                    setOver(t);
                  }}
                  onDragLeave={() => setOver((o) => (o === t ? null : o))}
                  onDrop={(e) => {
                    e.preventDefault();
                    setOver(null);
                    if (drag && canDrop(t)) void drop(drag.code, drag.from, t);
                    setDrag(null);
                  }}
                >
                  <h3>
                    <Season size={18} className={"dp-season-" + Math.max(0, four?.seasons.indexOf(t.split(" ")[0]) ?? 0)} />
                    {t}
                    <span>{registrationUnits} units</span>
                    {run && (ids.length > 0 || done.length > 0) && (
                      <em className="dp-total" title="Units toward the 180 you need to graduate, counting this quarter">
                        {run.total} of 180
                      </em>
                    )}
                  </h3>
                  {s && planning && (
                    <button
                      className="link lock-term"
                      aria-pressed={termLocked(t)}
                      aria-label={(termLocked(t) ? "Unlock " : "Lock ") + t}
                      onClick={() => pin("lockedTerms", t)}
                    >
                      {termLocked(t) ? <LockKeyhole size={15} /> : <LockOpen size={15} />}
                      {termLocked(t) ? "Quarter locked" : "Lock quarter"}
                    </button>
                  )}
                  <div className="dp-courses">
                    {done.map((h, k) => (
                      <div key={h.course + k} className="dp-course dp-done">
                        <span className="dp-line">
                          <b>{h.course}</b>
                          <span>{h.status === "in_progress" ? "Taking now" : h.grade || "Done"}</span>
                        </span>
                        <span className="dp-title">{courses[h.course]?.title}</span>
                      </div>
                    ))}
                    {ids.map((c) => {
                      const status =
                        checks.find((row) => row.course === c && row.term === t)?.status || "review";
                      const { Icon, label } = states[status];
                      const slot = slots[c];
                      const unsure = four?.offerings[t]?.[c] === "missing";
                      const canMove = !locked(c) && !termLocked(t);
                      return (
                        <div
                          key={c}
                          className={"planned-row" + (drag?.code === c ? " dragging" : "")}
                          draggable={canMove}
                          onDragStart={(e) => {
                            e.dataTransfer.effectAllowed = "move";
                            e.dataTransfer.setData("text/plain", c);
                            setDrag({ code: c, from: t });
                          }}
                          onDragEnd={() => {
                            setDrag(null);
                            setOver(null);
                          }}
                        >
                          {slot ? (
                            <button
                              className="dp-course dp-slot"
                              aria-label={"Pick a class for the " + slotName(slot) + " GE in " + t}
                              onClick={() => setPicking({ code: c, term: t })}
                            >
                              <span className="dp-line">
                                <b>{slotName(slot)} GE</b>
                                <span>{unitsText(courses[c])}</span>
                              </span>
                              <span className="dp-title">Holding {c} for now</span>
                              <span className="dp-state dp-planned">
                                <Plus size={14} />
                                Pick a class
                              </span>
                            </button>
                          ) : (
                            <button
                              className="dp-course"
                              aria-label={"Edit " + c + " in " + t}
                              onClick={() => setEdit({ code: c, from: t, to: t })}
                            >
                              <span className="dp-line">
                                <b>{c}</b>
                                {unsure && (
                                  <span className="dp-unsure" title={"Not in the posted " + t + " sections. Check Schedule Builder."}>
                                    ?<span className="sr-only">Not in the posted {t} sections.</span>
                                  </span>
                                )}
                                <span>{unitsText(courses[c])}</span>
                                {!s && <Ellipsis size={17} />}
                              </span>
                              <span className="dp-title">{courses[c].title}</span>
                              <span className={"dp-state dp-" + status}>
                                <Icon size={14} />
                                {label}
                              </span>
                            </button>
                          )}
                          {s && (
                            <button
                              className="icon pin"
                              disabled={termLocked(t)}
                              aria-pressed={locked(c)}
                              aria-label={(locked(c) ? "Unlock " : "Lock ") + c}
                              onClick={() => pin("lockedCourses", c)}
                            >
                              {locked(c) || termLocked(t) ? (
                                <LockKeyhole size={16} />
                              ) : (
                                <LockOpen size={16} />
                              )}
                            </button>
                          )}
                        </div>
                      );
                    })}
                    {s?.breaks.includes(t) ? (
                      <p className="dp-empty">Planned break{ids.length ? " · Move these courses" : ""}</p>
                    ) : (
                      !ids.length && !done.length && <p className="dp-empty">No courses planned yet</p>
                    )}
                    {planning && (
                      <button
                        className="dp-add"
                        disabled={termLocked(t) || s?.breaks.includes(t) || ids.length >= 64}
                        aria-label={"Add course to " + t}
                        onClick={() => setAdd(t)}
                      >
                        <Plus size={16} />
                        Add course
                      </button>
                    )}
                  </div>
                  {planning && (
                    <div className="dp-send">
                      {s && registrationUnits > s.load && (
                        <p className="flag">
                          Above your preferred {s.load}-unit load. Move a course or adjust your goals.
                        </p>
                      )}
                      {registrationUnits !== (evaluation.ledger.plannedByTerm[t] ?? 0) && (
                        <p>
                          {evaluation.ledger.plannedByTerm[t] ?? 0} projected degree units after credit
                          adjustments.
                        </p>
                      )}
                      {evaluation.issues
                        .filter((issue) => issue.term === t && issue.message.includes("degree credit"))
                        .map((issue) => (
                          <p key={issue.course}>
                            {issue.course} · {issue.message}
                          </p>
                        ))}
                      {!four && !!unknown.length && (
                        <p>
                          Offerings unknown for {unknown.join(", ")}.{" "}
                          <Source href={catalog.sources.classSearch}>Check Class Search</Source>
                        </p>
                      )}
                      {ids.length > 8 && <p>Choose up to eight courses for a weekly schedule.</p>}
                      <button
                        className="secondary"
                        aria-label={"Schedule " + t}
                        disabled={!ids.length || ids.length > 8}
                        onClick={() => send(t)}
                      >
                        <CalendarDays size={16} />
                        Schedule quarter
                      </button>
                    </div>
                  )}
                </section>
              );
            })}
          </div>
        </section>
      ))}
      {four && Object.values(four.offerings).some((row) => Object.values(row).includes("missing")) && (
        <p className="dp-small">
          <b className="dp-unsure">?</b> Not in that quarter&apos;s posted sections, so it may not be offered then.{" "}
          <Source href={catalog.sources.classSearch}>Check Class Search</Source>
        </p>
      )}
      {!!unposted && (
        <p className="dp-small">
          Classes aren&apos;t posted yet for {unposted} and later. The plan assumes each class runs every Fall,
          Winter and Spring until UC Davis posts the schedule.
        </p>
      )}
      <p className="disclaimer">
        A plan is a projection. Open a quarter to check linked sections. Moving a course leaves any
        existing weekly search unchanged.{four ? " " + four.outlook.note : ""}
      </p>
      {picking && slots[picking.code] && (
        <GeSlot
          draft={draft}
          code={picking.code}
          term={picking.term}
          areas={slots[picking.code]}
          names={catalog.geNames}
          title={courses[picking.code].title}
          onPick={(c) => fill(picking.code, picking.term, c)}
          onClose={() => setPicking(null)}
        />
      )}
      {risky && (
        <Modal title={"Move " + risky.code + " to " + risky.to + "?"} onClose={() => setRisky(null)}>
          <div className="dp-dialog">
            <p>This move would break a prerequisite:</p>
            <ul className="dp-risks">
              {risky.added.map((r) => (
                <li key={r.course + r.term}>
                  <b>
                    {r.course} in {r.term}
                  </b>
                  : {r.message}
                </li>
              ))}
            </ul>
            <div className="dp-actions">
              <button className="secondary" onClick={() => setRisky(null)}>
                Keep it in {risky.from}
              </button>
              <button
                className="primary"
                onClick={() => {
                  place(risky.code, risky.to, risky.from, risky.code + " moved to " + risky.to + ". Fix the prerequisite it needs.");
                  setRisky(null);
                }}
              >
                Move anyway
              </button>
            </div>
          </div>
        </Modal>
      )}
      {add && (
        <Modal title={"Add to " + add} onClose={() => setAdd("")}>
          <div className="dp-dialog">
            <p>
              Select a new course or a repeatable attempt. Check the updated eligibility flag after
              adding it.
            </p>
            <CoursePicker catalog={catalog} exclude={excluded} onChoose={(c) => place(c, add)} />
          </div>
        </Modal>
      )}
      {edit && (
        <Modal title={edit.code + " · " + unitsText(courses[edit.code])} onClose={() => setEdit(null)}>
          <div className="dp-dialog">
            <h3>{courses[edit.code].title}</h3>
            {selected?.reasons[edit.code] && <p>{selected.reasons[edit.code]}</p>}
            <div className="dp-proof">
              {match && (
                <>
                  <b className={"dp-" + match.status}>
                    {states[match.status].label} · {edit.from}
                  </b>
                  <Evidence row={match} />
                </>
              )}
              <p>{courses[edit.code].prerequisiteText}</p>
              <Source href={courses[edit.code].source}>{catalog.year} catalog</Source>
            </div>
            {!movable ? (
              <p>Unlock this course or quarter to make changes.</p>
            ) : (
              <>
                {!!alternatives.length && (
                  <details className="swaps">
                    <summary>Check swaps for {edit.from}</summary>
                    <p>Recheck GE allocation, downstream prerequisites and units after a swap.</p>
                    {swaps === undefined ? (
                      <p>Checking eligibility…</p>
                    ) : swaps === null ? (
                      <p>Cannot verify these swaps yet.</p>
                    ) : (
                      swaps.map((x) => {
                        const load =
                          (units.by_term[edit.from] || 0) -
                          courses[edit.code].units +
                          courses[x.course].units;
                        const over = !!s && load > s.load;
                        return (
                          <div key={x.course} className="count-row">
                            <b>
                              {x.course} · {courses[x.course].title}
                            </b>
                            <Evidence row={x} />
                            <p>
                              {over
                                ? "Exceeds unit limit"
                                : x.offered
                                  ? "Section records available"
                                  : "Offering unverified"}
                            </p>
                            {["met", "conditional"].includes(x.status) && !over && (
                              <button className="secondary" onClick={() => swap(x.course)}>
                                Swap for {x.course}
                              </button>
                            )}
                          </div>
                        );
                      })
                    )}
                  </details>
                )}
                <label className="dp-destination">
                  Move to
                  <select value={edit.to} onChange={(e) => setEdit({ ...edit, to: e.target.value })}>
                    {terms.map((t) => (
                      <option key={t} disabled={termLocked(t) || s?.breaks.includes(t)}>
                        {t}
                      </option>
                    ))}
                  </select>
                </label>
                <p>
                  {catalog.available[edit.to]?.includes(edit.code)
                    ? draft.demo
                      ? "Sample times available."
                      : "Published section records available."
                    : "Offering unverified for " + edit.to + "."}
                </p>
                <div className="dp-actions">
                  <button className="dp-remove" onClick={() => place(edit.code, undefined, edit.from)}>
                    <Trash2 size={16} />
                    Remove
                  </button>
                  <button
                    className="primary"
                    disabled={edit.from === edit.to}
                    onClick={() => place(edit.code, edit.to, edit.from)}
                  >
                    Move course
                  </button>
                </div>
              </>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}

export default function Degree(props: Props) {
  const { catalog, draft, recommendations: rec, change, pending } = props;
  const { settings: s, selected } = draft;
  const [editing, setEditing] = useState(false);
  const [panel, setPanel] = useState(selected ? "plan" : "options");
  const [focus, setFocus] = useState(selected?.major || "");
  const [replacement, setReplacement] = useState<Route | null>(null);
  // One major selection drives both the route cards and the comparison.
  // A current-major route compares against the first target by default.
  const hasPlan = Object.values(draft.plan.quarters).some((ids) => ids.length);
  const comps = rec?.comparisons || [];
  const active = comps.find((c) => c.id === focus) || comps.find((c) => c.supported) || comps[0];
  const choices = (rec?.routes || []).filter((r) => r.major === active?.id);
  function generate(settings: Settings) {
    change({ settings });
    setFocus(
      selected && [settings.current, ...settings.targets].includes(selected.major) ? selected.major : "",
    );
    setEditing(false);
    setPanel("options");
  }
  function apply(r: Route) {
    const { id, major, label, reasons } = r;
    change(
      {
        selected: { id, major, label, reasons, swaps: r.swaps || {}, slots: r.slots || {} },
        plan: { ...draft.plan, quarters: r.quarters },
      },
      "Route applied. Your course history is unchanged.",
    );
    setFocus(major);
    setReplacement(null);
    setPanel("plan");
    window.scrollTo(0, 0);
  }
  const current = comps[0];
  const earned = new Set(
    draft.plan.history
      .filter((h) => h.status === "completed" && !["NP", "W", "I", "F"].includes(h.grade || ""))
      .map((h) => h.course),
  );
  const other = active && !active.current ? active : comps[1];
  return (
    <div className="degree">
      {s && !editing && (
        <div className="goal-summary card flex-between">
          <div>
            <h2>
              {programLabel(catalog, s.current, s)} <span className="tag blue">Current major</span>
            </h2>
            <p>
              {s.year} catalog · {s.start} to {s.graduation} · {s.load} units maximum
              {s.summers ? " · Summers included" : ""}
              {s.breaks.length ? " · Breaks " + s.breaks.join(", ") : ""}
            </p>
          </div>
          <button className="secondary" onClick={() => setEditing(true)}>
            <PencilLine size={16} />
            Edit goals
          </button>
        </div>
      )}
      {(s || hasPlan) && !editing && (
        <div className="catalog-tabs degree-tabs">
          {[
            ["options", s ? "Route options" : "Set goals"],
            ...(s ? [["compare", "Compare majors"]] : []),
            ["plan", "My plan"],
          ].map(([key, label]) => (
            <button key={key} aria-pressed={panel === key} onClick={() => setPanel(key)}>
              {label}
            </button>
          ))}
        </div>
      )}
      {editing || (!s && panel === "options") ? (
        <div className="setup-grid">
          <Goals initial={s} catalog={catalog} save={generate} cancel={() => setEditing(false)} />
          <aside className="card setup-guide">
            <RouteIcon size={25} />
            <h2>What you’ll get</h2>
            <p>
              Compare petition steps and graduation requirements, then choose a quarter-by-quarter plan.
            </p>
            <h3>Rule coverage</h3>
            <p>
              Selected requirements are modeled for {catalog.supported.length} of{" "}
              {catalog.coverage.majors} programs in {catalog.year}. All other programs need advisor
              review.
            </p>
            <p>
              Your record uses {draft.plan.pathway === "transfer" ? "transfer" : "first-year"} entry.
              Confirm admission, certification, standing and permission in My Courses. Later years
              project {catalog.year} rules.
            </p>
            <details className="coverage-list">
              <summary>Supported programs and tracks</summary>
              {catalog.supported.map((m) => (
                <p key={m}>
                  <Source href={catalog.majors[m].source}>{majorName(catalog.majors[m])}</Source>
                  {catalog.tracks[m] && " · " + Object.values(catalog.tracks[m]).join(", ")}
                </p>
              ))}
              <p>
                See Compare majors for petition evidence and open rules. AP charts cover{" "}
                {Math.min(...catalog.examYears)}–{Math.max(...catalog.examYears)}. Other awards require
                posted units and approved equivalencies.
              </p>
            </details>
            <p>
              GE projections use dated breadth and literacy designations. Confirm enrollment
              restrictions, future offerings and catalog rights with advising.
            </p>
            <button className="link" onClick={() => change({ screen: "catalog" })}>
              Explore the catalog <ArrowRight size={16} />
            </button>
          </aside>
        </div>
      ) : panel === "plan" ? (
        <PlanBoard {...props} regenerate={() => s && generate(s)} />
      ) : pending || !rec ? (
        <p className="muted" role="status">
          Calculating route options…
        </p>
      ) : panel === "compare" ? (
        <>
          <div className="flex-between compare-intro">
            <p>
              Based on your course history and applied plan. Projected courses do not earn completed
              credit.
            </p>
            {comps.length > 2 && (
              <label>
                <span className="muted">Fastest first </span>
                <select
                  aria-label="Compare target major"
                  value={other?.id || ""}
                  onChange={(e) => setFocus(e.target.value)}
                >
                  {comps.slice(1).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                      {c.fastest?.apply ? " · apply " + c.fastest.apply : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {other && <FastestPath value={other} />}
          <div className="audit-grid">
            {current && <Audit earned={earned} comparison={current} catalog={catalog} />}
            {other ? (
              <Audit earned={earned} comparison={other} catalog={catalog} />
            ) : (
              <div className="card empty">
                <h2>Compare another major</h2>
                <button className="secondary" onClick={() => setEditing(true)}>
                  Add target majors
                </button>
              </div>
            )}
          </div>
        </>
      ) : (
        <>
          <div className="program-tabs">
            {comps.map((c) => (
              <button key={c.id} aria-pressed={c.id === active?.id} onClick={() => setFocus(c.id)}>
                {c.label} · {c.current ? "Current" : "Target"}
              </button>
            ))}
          </div>
          {active && <Warnings items={active.messages} />}
          {active && <FastestPath value={active} />}
          {choices.length ? (
            <>
              <p className="route-intro">
                Open each milestone to see its conditions. Check grades, electives and approvals in{" "}
                <button
                  className="link"
                  aria-label="Review petition and graduation requirements"
                  onClick={() => setPanel("compare")}
                >
                  Compare majors
                </button>
                . {hasPlan && "Your plan stays in place until you use a replacement."}
              </p>
              <div className="route-grid">
                {choices.map((r) => (
                  <RouteCard
                    key={r.id}
                    r={r}
                    catalog={catalog}
                    pending={pending}
                    apply={() => (hasPlan ? setReplacement(r) : apply(r))}
                  />
                ))}
              </div>
            </>
          ) : (
            <div className="card empty gate">
              <RouteIcon />
              <h2>No route to preview</h2>
              {active && <Milestones value={active} />}
              <p>
                {active?.supported
                  ? "Check the notices above, adjust your goals or release locked courses."
                  : "This program’s rules need review. Check the published requirements with an advisor."}
              </p>
              <button className="secondary" onClick={() => setPanel("compare")}>
                Review requirements
              </button>
            </div>
          )}
        </>
      )}
      {replacement && (
        <Modal title="Replace your quarter plan?" onClose={() => setReplacement(null)}>
          <p className="muted">
            Apply {replacement.label} for {majorName(catalog.majors[replacement.major])}? This replaces
            unlocked plans. Your history, locks and weekly search will stay in place.
          </p>
          <div className="actions">
            <button className="secondary" onClick={() => setReplacement(null)}>
              Cancel
            </button>
            <button className="primary" onClick={() => apply(replacement)}>
              Replace plan
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
