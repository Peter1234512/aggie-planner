"use client";
import { useEffect, useState } from "react";
import { CoursePicker } from "./Shared";
import {
  type Catalog,
  type Draft,
  type Evaluation,
  type Issue,
  type PlannerProps,
  type Projection,
  type Row,
  type HistoryEntry,
  type Prereq,
} from "./model";

export const repeatable = (h: HistoryEntry) =>
  h.status === "completed" && ["D+", "D", "D-", "F", "NP", "W"].includes(h.grade || "");
export function Evidence({ row }: { row: Issue }) {
  return (
    <div className="evidence">
      <p>{row.message}</p>
      {row.source && (
        <small>
          <a href={row.source} target="_blank" rel="noreferrer">
            Catalog
          </a>{" "}
          · {row.effective}
          {!!row.ge?.length && " · GE " + row.ge.join(", ")}
          {row.projected ? " · Future rules unconfirmed" : ""}
          {row.sources?.map((s) => (
            <span key={s}>
              {" "}
              ·{" "}
              <a target="_blank" rel="noreferrer" href={s}>
                {s.includes("registration")
                  ? "Class standing"
                  : s.includes("entry-level-writing")
                    ? "Writing rule"
                    : s.includes("registrar")
                      ? "Repeat policy"
                      : s.includes("math")
                        ? "Math readiness"
                        : "Enrollment rules"}
              </a>
            </span>
          ))}
        </small>
      )}
    </div>
  );
}

export function useEligibility(draft: Draft, codes: string[], term: string, replace?: string) {
  const body = JSON.stringify({
    plan: draft.plan,
    term,
    courses: codes,
    major: draft.selected?.major || draft.settings?.current,
    current: draft.settings?.current,
    tracks: draft.settings?.tracks || {},
    replace,
  });
  const [result, setResult] = useState<{ key: string; rows: Issue[] | null }>();
  const enabled = !!codes.length && draft.confirmed;
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    fetch("/api/eligibility", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      signal: controller.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((rows) => setResult({ key: body, rows }))
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key: body, rows: null });
      });
    return () => controller.abort();
  }, [body, enabled]);
  return result?.key === body ? result.rows : undefined;
}
const labels = {
  met: "Prerequisites met",
  missing: "Blocked",
  review: "Needs review",
  conditional: "Conditional",
};
function refs(rule: Prereq): string[] {
  if (!rule || "review" in rule) return [];
  if ("course" in rule) return [rule.course];
  return ("all" in rule ? rule.all : rule.any).flatMap(refs);
}
export function Eligibility({
  catalog,
  draft,
  change,
  code,
}: {
  catalog: Catalog;
  draft: Draft;
  change: PlannerProps["change"];
  code?: string;
}) {
  const { plan, settings: s } = draft;
  const [term, setTerm] = useState(s?.start || "Winter 2027"),
    [query, setQuery] = useState("");
  const attempted = new Set(plan.history.map((h) => h.course));
  const major = draft.selected?.major || s?.current;
  const needed = new Set(major ? catalog.majors[major].groups.flatMap((g) => g.courses) : []);
  const known = new Set([
    ...attempted,
    ...plan.external.filter((e) => e.course && e.posted && e.approved).map((e) => e.course),
    ...catalog.terms.slice(0, catalog.terms.indexOf(term)).flatMap((t) => plan.quarters[t] || []),
  ]);
  const next = code
    ? []
    : Object.keys(catalog.courses)
        .filter(
          (c) =>
            !known.has(c) &&
            catalog.courses[c].undergraduate &&
            refs(catalog.courses[c].prereq).some((x) => known.has(x)),
        )
        .sort(
          (a, b) =>
            Number(needed.has(b)) - Number(needed.has(a)) ||
            Number(catalog.available[term]?.includes(b)) -
              Number(catalog.available[term]?.includes(a)) ||
            a.localeCompare(b),
        );
  const list = [
    ...new Set([
      ...(query ? [query] : []),
      ...plan.history.filter(repeatable).map((h) => h.course),
      ...(attempted.has("MAT 021A") ||
      attempted.has("MAT 017A") ||
      attempted.has("MAT 019A") ||
      attempted.has("MAT 021AH") ||
      plan.exams.some((e) => e.name.includes("Calculus"))
        ? ["MAT 021B"]
        : []),
      ...(plan.quarters[term] || []),
      ...next.slice(0, 2),
      ...(attempted.has("MAT 021B") ? ["MAT 021C"] : []),
      ...(attempted.has("ECS 032A") ? ["ECS 032B"] : []),
      ...[...needed]
        .filter((c) => catalog.courses[c] && !known.has(c) && !catalog.courses[c].prereq)
        .slice(0, 2),
      ...["ECS 032A", "ENL 003", "MAT 021A", "ANT 002", "ECS 020"].filter((c) => !attempted.has(c)),
    ]),
  ]
    .filter((c) => catalog.courses[c])
    .slice(0, 7);
  const rows = useEligibility(draft, code ? [code] : list, term);
  const elsewhere = Object.values(plan.quarters).flat();
  const locked = s?.lockedTerms.includes(term) || s?.breaks.includes(term);
  const load = (plan.quarters[term] || []).reduce((n, c) => n + catalog.courses[c].units, 0);
  return (
    <section className={code ? "next-check" : "card next-check"}>
      <div className="flex-between">
        <h2>{code ? "Eligibility" : "What can I take next?"}</h2>
        <select aria-label="Eligibility quarter" value={term} onChange={(e) => setTerm(e.target.value)}>
          {catalog.terms.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </div>
      {!code && <CoursePicker catalog={catalog} term={term} exclude={[]} onChoose={setQuery} />}
      <p className="muted">
        Checks use your saved record and earlier plan. Confirm live restrictions and seats in{" "}
        <a href={catalog.sources.scheduleBuilder} target="_blank" rel="noreferrer">
          Schedule Builder
        </a>
        .
      </p>
      {rows === undefined ? (
        <p role="status">Checking courses…</p>
      ) : rows === null ? (
        <p className="notice">Couldn’t verify prerequisites. Reopen this view to try again.</p>
      ) : (
        rows.map((r) => {
          const eligible = ["met", "conditional"].includes(r.status),
            planned = elsewhere.includes(r.course);
          const overload = s && load + catalog.courses[r.course].units > s.load;
          return (
            <article key={r.course}>
              <div className="flex-between">
                <strong>
                  {r.course} · {catalog.courses[r.course].title}
                </strong>
                <span
                  className={
                    "tag " + (r.status === "met" ? "good" : r.status === "conditional" ? "blue" : "warn")
                  }
                >
                  {labels[r.status]}
                </span>
              </div>
              <Evidence row={r} />
              <div className="flex-between">
                <small>
                  {r.offered ? "Section records available" : "Offering unverified"} ·{" "}
                  {catalog.courses[r.course].units} units
                </small>
                {eligible &&
                  !code &&
                  (planned ? (
                    <small>In your plan</small>
                  ) : locked || overload ? (
                    <small>{locked ? "Locked or on break" : "Above unit limit"}</small>
                  ) : (
                    <button
                      className="link"
                      onClick={() =>
                        change(
                          {
                            plan: {
                              ...plan,
                              quarters: {
                                ...plan.quarters,
                                [term]: [...(plan.quarters[term] || []), r.course],
                              },
                            },
                          },
                          r.course + " added for " + term + ".",
                        )
                      }
                    >
                      {plan.history.some((h) => h.course === r.course) ? "Plan retake" : "Add to plan"}
                    </button>
                  ))}
              </div>
            </article>
          );
        })
      )}
    </section>
  );
}
export function Progress({ evaluation: e, major }: { evaluation: Evaluation; major?: string }) {
  const l = e.ledger;
  if (!l) return null;
  const planned = e.units.planned;
  const items = [
    ["Earned", l.earned],
    ["In progress", l.inProgress],
    ["Planned", planned],
    ["Still needed", Math.max(0, 180 - l.earned - l.inProgress - planned)],
  ] as const;
  const rows = [
    ...e.requirements.filter((r) => r.area === "major"),
    ...(e.breadth?.rows || []),
  ] as Row[];
  return (
    <section className="card unit-card">
      <div className="flex-between">
        <h2>Degree progress</h2>
        <small>180-unit minimum</small>
      </div>
      <div className="unit-tally">
        {items.map(([k, n]) => (
          <div key={k}>
            <strong>{Math.round(n * 100) / 100}</strong>
            <span>{k}</span>
          </div>
        ))}
      </div>
      <div className="credit-bar" aria-hidden>
        {items.slice(0, 3).map(([k, n]) => (
          <i key={k} style={{ width: n / 1.8 + "%" }} />
        ))}
      </div>
      <p>
        UC Davis <b>{l.ucd}</b> · Transfer & other <b>{l.transfer}</b> · Exams <b>{l.exam}</b>
      </p>
      <p className="muted">
        Remaining units assume successful coursework. Each checklist must also be satisfied.
      </p>
      {e.checks.some((x) => x.status === "missing") && (
        <p className="notice">
          Your plan has blocked coursework. Open the credit breakdown for the affected courses.
        </p>
      )}
      <details>
        <summary>Credit breakdown · {l.entries.length} entries</summary>
        {l.enrolled !== undefined && l.enrolled !== l.inProgress && (
          <p>{l.enrolled} enrolled units include work with no additional credit.</p>
        )}
        {l.entries.map((x, i) => (
          <div key={i} className="count-row">
            <b>
              {x.label} · {x.units} units
            </b>{" "}
            <small>{x.status}</small>
            <p>{x.detail}</p>
            {x.source && (
              <a href={x.source} target="_blank" rel="noreferrer">
                {x.effective || "Credit rule"}
              </a>
            )}
          </div>
        ))}
        {l.messages.map((m, i) => (
          <p key={i}>{m}</p>
        ))}
        {e.checks.map((x) => (
          <div className="count-row" key={x.course + x.term}>
            <b>
              {x.term} · {x.course}
            </b>{" "}
            · {labels[x.status]}
            <Evidence row={x} />
          </div>
        ))}
      </details>
      {(["major", "ge", "other"] as const).map((area, i) => {
        const group = rows.filter((r) =>
          area === "other" ? ["college", "university"].includes(r.area) : r.area === area,
        );
        return (
          <details key={area}>
            <summary>
              {["Major", "General education", "Other graduation requirements"][i]} ·{" "}
              {area === "major" && !major
                ? "Choose a major"
                : group.filter((r) => r.status === "completed").length +
                  " of " +
                  group.length +
                  " complete"}
            </summary>
            {area === "major" && !major ? (
              <p>Choose your major in Degree Routes to see the applicable requirements.</p>
            ) : (
              group.map((r, j) => (
                <div key={r.id + j} className="count-row">
                  <b>{r.label}</b>{" "}
                  <span className={"tag " + (r.status === "completed" ? "good" : "")}>{r.status}</span>
                  {r.area === "ge" && r.target > 1 && (
                    <p>
                      {r.completed} earned + {r.planned} projected · {r.target} units required
                    </p>
                  )}
                  <p>{r.detail}</p>
                  {r.counted.length > 0 && <p>Counted · {r.counted.join(", ")}</p>}
                  {r.remaining?.length > 0 && <p>Open · {r.remaining.join(", ")}</p>}
                  {r.source && (
                    <a href={r.source} target="_blank" rel="noreferrer">
                      {r.effective || "Requirement source"}
                    </a>
                  )}
                </div>
              ))
            )}
          </details>
        );
      })}
      {!!e.breadth?.messages?.length && (
        <details>
          <summary>Assumptions and advising checks</summary>
          {e.breadth.messages.map((m, i) => (
            <p key={i}>{m}</p>
          ))}
        </details>
      )}
    </section>
  );
}

export function Milestones({ value: v }: { value: Projection }) {
  const names = {
    prep: "Finish preparation",
    apply: "Apply to switch",
    decision: "Switch decision",
    degree: "Finish degree",
  };
  const search = v.search;
  return (
    <div className="milestones">
      {search && (
        <details className="search-proof">
          <summary>
            {
              {
                optimal: "Earliest under modeled rules",
                best_found: "Best route found",
                insufficient_information: "Insufficient information",
                infeasible: "No feasible route",
              }[search.status]
            }
          </summary>
          <p>{search.detail}</p>
          <small>
            {search.visited} states visited · limit {search.limit}
          </small>
        </details>
      )}
      {v.milestones &&
        (["prep", "apply", "decision", "degree"] as const).map((k) => {
          const m = v.milestones![k];
          return (
            <details key={k}>
              <summary>
                {names[k]}
                <b>
                  {m.term ||
                    (m.status === "completed"
                      ? k === "degree"
                        ? "Completed"
                        : "No petition needed"
                      : "Under review")}
                </b>
                {m.term && <small>{m.status.replaceAll("_", " ")}</small>}
              </summary>
              <p>{m.detail}</p>
              {m.source && (
                <a href={m.source} target="_blank" rel="noreferrer">
                  Official requirements
                </a>
              )}
            </details>
          );
        })}
      {v.meetsTarget != null && (
        <p className={v.meetsTarget ? "" : "flag"}>
          {v.meetsTarget ? "On target if conditions hold" : "Beyond your target quarter"}
        </p>
      )}
    </div>
  );
}
