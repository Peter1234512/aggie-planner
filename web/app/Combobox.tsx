"use client";
// The one type-ahead used by every search box: courses, GE courses, professors,
// majors, AP exams and quarters. Ranking and highlighting live in search.ts so
// they can be tested without a browser.
//
// Keyboard: ↓/↑ move, Enter picks, Esc closes (or puts back the saved value).
// ARIA: the input is a combobox that controls a listbox of options and points
// at the highlighted one with aria-activedescendant.
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Plus, Search } from "lucide-react";
import { highlight, type Option } from "./search";

export type { Option } from "./search";

/** The value, `ms` after it stops changing. */
export function useDebounced<T>(value: T, ms: number) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    if (ms <= 0) {
      setSettled(value);
      return;
    }
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return ms <= 0 ? value : settled;
}

/** Text with the parts that match the query in <mark>. */
export function Highlight({ text, query }: { text: string; query: string }) {
  return (
    <>
      {highlight(query, text).map((piece, i) =>
        piece.hit ? <mark key={i}>{piece.text}</mark> : <span key={i}>{piece.text}</span>,
      )}
    </>
  );
}

export function Combobox({
  label,
  placeholder,
  search,
  options: given,
  onQuery,
  onChoose,
  value,
  display,
  hint = "Try one word, like calculus.",
  help,
  inline = false,
  multiple = false,
  disabled = false,
  debounce = 60,
  icon = <Plus size={17} />,
  loading = false,
  className = "",
}: {
  /** Read by screen readers and used as the list's name. */
  label: string;
  placeholder?: string;
  /** Ranked matches for a query. An empty query may return a starting list. */
  search?: (query: string) => Option[];
  /** Or: options the parent finds itself (a server search), with onQuery to hear the text. */
  options?: Option[];
  /** Called with the settled query whenever it changes. */
  onQuery?: (query: string) => void;
  onChoose: (value: string) => void;
  /** For a box that holds a choice (a major, a quarter): its value and label. */
  value?: string;
  display?: string;
  /** Shown after "No matches for …". */
  hint?: string;
  /** Shown when nothing is typed and there is no starting list. */
  help?: ReactNode;
  /** Keep the list open under the box instead of dropping it down. */
  inline?: boolean;
  /** Keep focus in the box after a pick, to add several. */
  multiple?: boolean;
  disabled?: boolean;
  debounce?: number;
  /** The mark at the end of each option. */
  icon?: ReactNode;
  loading?: boolean;
  className?: string;
}) {
  const [text, setText] = useState("");
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const holds = value !== undefined;
  const typed = text.trim();
  const query = useDebounced(typed, debounce);
  const shown = !disabled && (inline || open);
  const matches = given ?? (shown && search ? search(query) : []);
  useEffect(() => {
    onQuery?.(query);
  }, [query, onQuery]);

  function close() {
    setOpen(false);
    setEditing(false);
    setText("");
    setCurrent(0);
  }
  function choose(next: string) {
    close();
    document.getElementById(id)?.scrollTo(0, 0);
    if (multiple || inline) input.current?.focus();
    else input.current?.blur();
    onChoose(next);
  }
  function move(next: number) {
    const last = Math.max(matches.length - 1, 0);
    const to = Math.min(Math.max(next, 0), last);
    setCurrent(to);
    document.getElementById(id + "-" + to)?.scrollIntoView({ block: "nearest" });
  }
  const shownValue = holds && !editing ? (display ?? "") : text;
  const waiting = typed !== query || loading;
  return (
    <div
      className={"picker combobox" + (inline ? " inline-picker" : "") + (className ? " " + className : "")}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) {
          setOpen(false);
          if (holds) close();
        }
      }}
    >
      <div className="search-box">
        <Search size={18} aria-hidden="true" />
        <input
          ref={input}
          type="search"
          role="combobox"
          aria-label={label}
          placeholder={placeholder}
          disabled={disabled}
          autoComplete="off"
          spellCheck={false}
          aria-autocomplete="list"
          aria-controls={shown ? id : undefined}
          aria-expanded={shown}
          aria-activedescendant={shown && matches.length ? id + "-" + current : undefined}
          value={shownValue}
          onChange={(e) => {
            setText(e.target.value);
            setEditing(true);
            setOpen(true);
            setCurrent(0);
            document.getElementById(id)?.scrollTo(0, 0);
          }}
          onFocus={(e) => {
            setOpen(true);
            if (holds) e.currentTarget.select();
          }}
          onClick={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape" && (open || editing)) {
              e.preventDefault();
              if (inline) setText("");
              else close();
            } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setOpen(true);
              move(shown ? current + (e.key === "ArrowDown" ? 1 : -1) : 0);
            } else if (e.key === "Enter" && shown) {
              // Typed faster than the list settled: pick the best match for what is typed now.
              const now = typed !== query && search && !given ? search(typed) : matches;
              const pick = now[typed !== query ? 0 : current];
              if (pick) {
                e.preventDefault();
                choose(pick.value);
              }
            }
          }}
        />
      </div>
      {shown && (
        <div className="choices" id={id} role="listbox" aria-label={label} aria-busy={waiting}>
          {!matches.length && !query && help && <p className="muted">{help}</p>}
          {!matches.length && !!query && !waiting && (
            <p className="muted" role="status">
              No matches for “{query}”. {hint}
            </p>
          )}
          {matches.map((o, i) => (
            <button
              type="button"
              role="option"
              key={o.value}
              id={id + "-" + i}
              aria-selected={current === i}
              className={holds && o.value === value ? "chosen" : undefined}
              tabIndex={-1}
              onMouseDown={(e) => e.preventDefault()}
              onMouseMove={() => current !== i && setCurrent(i)}
              onClick={() => choose(o.value)}
            >
              <span>
                <b>
                  <Highlight text={o.label} query={query} />
                </b>
                {!!o.extra?.length && <span className="extra"> · {o.extra.join(" · ")}</span>}
                {!!o.flags?.length && <em> · {o.flags.join(" · ")}</em>}
                {o.detail && (
                  <small>
                    <Highlight text={o.detail} query={query} />
                  </small>
                )}
                {o.note && <small className="ge-areas">{o.note}</small>}
              </span>
              {icon}
            </button>
          ))}
        </div>
      )}
      <span className="sr-only" aria-live="polite">
        {shown && query && !waiting
          ? matches.length
            ? `${matches.length} match${matches.length === 1 ? "" : "es"}`
            : "No matches"
          : ""}
      </span>
    </div>
  );
}
