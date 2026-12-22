// One course search for every picker. Same rules as backend/find.py, and
// tests/fixtures/search_cases.json is run against both so they stay in step.
//
// Codes match with or without spaces and leading zeros: VEN 3, ven 003, ven3
// and VEN003 all mean VEN 003. Any other word has to start a word of the code
// or title (wine -> Wine Science) or sit inside one (making -> Winemaking).
// Short words, numbers and subject codes only match at the start of a word.
//
// Best first: 0 exact code, 1 code prefix, 2 every word starts a word,
// 3 some word only found inside a title word. Ties: undergraduate, lower
// division, shorter matched words, then catalog order.

export type Searchable = { title: string; undergraduate?: boolean };
export type Hit = { tier: number; code: string };

/** Calderón -> calderon, so accents never block a match. */
export const fold = (text: string) =>
  (text || "")
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, "")
    .toLowerCase();

/** VEN 003, VEN 3, ven3 and "ven 03" all become VEN3. */
export const codeKey = (text: string) =>
  fold(text)
    .replace(/[^0-9a-z]/g, "")
    .toUpperCase()
    .replace(/(?<=[A-Z])0+(?=[0-9])/g, "");

/** Lowercase words. Numbers drop leading zeros so 003 matches 3. */
export const words = (text: string) =>
  (fold(text).match(/[a-z0-9]+/g) ?? []).map((w) => w.replace(/^0+(?=[0-9])/, ""));

const courseNumber = (code: string) => {
  const parts = code.split(" ");
  if (parts.length < 2) return 0;
  return Number(parts[parts.length - 1].replace(/\D/g, "").slice(0, 3) || 0);
};

function lowerBound(sorted: string[], value: string) {
  let lo = 0;
  let hi = sorted.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (sorted[mid] < value) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

const add = (map: Map<string, Set<number>>, word: string, i: number) => {
  const set = map.get(word);
  if (set) set.add(i);
  else map.set(word, new Set([i]));
};

/** Pre-normalized course list. Build once, search on every keystroke. */
export class CourseIndex {
  codes: string[] = [];
  private grad: boolean[] = [];
  private upper: boolean[] = [];
  private keys: { key: string; i: number }[] = [];
  private keyList: string[] = [];
  private exact = new Map<string, number>();
  private titles = new Map<string, Set<number>>();
  private parts = new Map<string, Set<number>>();
  private titleWords: string[];
  private partWords: string[];
  private subjects = new Set<string>();
  private cache = new Map<string, [Map<number, number>, Map<number, number>]>();

  constructor(courses: Record<string, Searchable>) {
    Object.entries(courses).forEach(([code, course], i) => {
      this.codes.push(code);
      const key = codeKey(code);
      this.keys.push({ key, i });
      if (!this.exact.has(key)) this.exact.set(key, i);
      this.grad.push(course.undergraduate === false);
      this.upper.push(courseNumber(code) >= 100);
      new Set(words(course.title)).forEach((w) => add(this.titles, w, i));
      new Set(words(code)).forEach((w) => add(this.parts, w, i));
      this.subjects.add(code.split(" ")[0].toLowerCase());
    });
    this.keys.sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : a.i - b.i));
    this.keyList = this.keys.map((k) => k.key);
    this.titleWords = [...this.titles.keys()].sort();
    this.partWords = [...this.parts.keys()].sort();
  }

  /** {course: shortest word starting with this query word}. */
  private starting(vocab: string[], postings: Map<string, Set<number>>, word: string) {
    const found = new Map<number, number>();
    for (let n = lowerBound(vocab, word); n < vocab.length && vocab[n].startsWith(word); n++) {
      const token = vocab[n];
      for (const i of postings.get(token)!) {
        if (token.length < (found.get(i) ?? 99)) found.set(i, token.length);
      }
    }
    return found;
  }

  private word(word: string) {
    let hit = this.cache.get(word);
    if (!hit) {
      const strong = this.starting(this.partWords, this.parts, word);
      for (const [i, n] of this.starting(this.titleWords, this.titles, word)) {
        strong.set(i, Math.min(n, strong.get(i) ?? 99));
      }
      const weak = new Map<number, number>();
      const inside = word.length >= 3 && /^[a-z]+$/.test(word) && !this.subjects.has(word);
      if (inside) {
        for (const token of this.titleWords) {
          if (!token.includes(word) || token.startsWith(word)) continue;
          for (const i of this.titles.get(token)!) {
            if (!strong.has(i)) weak.set(i, Math.min(token.length, weak.get(i) ?? 99));
          }
        }
      }
      hit = [strong, weak];
      if (this.cache.size > 4096) this.cache.clear();
      this.cache.set(word, hit);
    }
    return hit;
  }

  /** Every match with its tier, best first. */
  ranked(query: string): Hit[] {
    const key = codeKey(query);
    const terms = words(query);
    if (!key) return [];
    const tier = new Map<number, number>();
    const length = new Map<number, number>();
    for (let n = lowerBound(this.keyList, key); n < this.keys.length; n++) {
      const { key: k, i } = this.keys[n];
      if (!k.startsWith(key)) break;
      tier.set(i, k === key ? 0 : 1);
      length.set(i, 0);
    }
    const matches = terms.map((term) => this.word(term));
    const all = (pick: (m: [Map<number, number>, Map<number, number>]) => Iterable<number>) =>
      matches
        .map((m) => new Set(pick(m)))
        .reduce((a, b) => new Set([...a].filter((i) => b.has(i))));
    for (const [strong, weak] of matches) {
      for (const i of new Set([...strong.keys(), ...weak.keys()])) {
        length.set(i, (length.get(i) ?? 0) + (strong.get(i) ?? weak.get(i) ?? 0));
      }
    }
    if (matches.length) {
      const strongAll = all(([strong]) => strong.keys());
      for (const i of all(([strong, weak]) => [...strong.keys(), ...weak.keys()])) {
        if (!tier.has(i)) tier.set(i, strongAll.has(i) ? 2 : 3);
      }
    }
    const best = [...tier.keys()].sort(
      (a, b) =>
        tier.get(a)! - tier.get(b)! ||
        Number(this.grad[a]) - Number(this.grad[b]) ||
        Number(this.upper[a]) - Number(this.upper[b]) ||
        (length.get(a) ?? 0) - (length.get(b) ?? 0) ||
        (this.codes[a] < this.codes[b] ? -1 : this.codes[a] > this.codes[b] ? 1 : 0),
    );
    return best.map((i) => ({ tier: tier.get(i)!, code: this.codes[i] }));
  }

  /** Matching codes, best first. keep(code) can drop rows before the limit. */
  search(query: string, keep?: (code: string) => boolean, limit?: number) {
    const found = this.ranked(query)
      .map((h) => h.code)
      .filter((code) => !keep || keep(code));
    return limit === undefined ? found : found.slice(0, limit);
  }

  /** The one code a query names exactly, or undefined. */
  lookup(query: string) {
    const i = this.exact.get(codeKey(query));
    return i === undefined ? undefined : this.codes[i];
  }
}

/**
 * Where a query matches a plain label, like an AP exam or a major:
 * 0 exact, 1 the label starts with it, 2 every word starts a word,
 * 3 every word is somewhere in the label, -1 no match.
 */
export function rankText(query: string, text: string) {
  const q = fold(query).replace(/[^a-z0-9]/g, "");
  const t = fold(text).replace(/[^a-z0-9]/g, "");
  if (!q) return -1;
  if (t === q) return 0;
  if (t.startsWith(q)) return 1;
  const asked = words(query);
  const have = words(text);
  if (asked.every((w) => have.some((x) => x.startsWith(w)))) return 2;
  if (asked.every((w) => have.some((x) => x.includes(w)))) return 3;
  return -1;
}

/** One row in a type-ahead list. */
export type Option = {
  value: string;
  /** Shown in bold and searched first. */
  label: string;
  /** A second line, like a course title or a professor's department. Searched too. */
  detail?: string;
  /** Short facts after the label, like "4 units". Not searched. */
  extra?: string[];
  /** Short warnings after the facts, like "No sections". Not searched. */
  flags?: string[];
  /** A small note under the detail, like GE areas. Not searched. */
  note?: string;
  /** More words to search but not show, like course codes a professor teaches. */
  keys?: string[];
};
type Row<T> = { option: T; i: number; compact: string; labelWords: string[]; keys: string[]; allWords: string[] };
const squash = (text: string) => fold(text).replace(/[^a-z0-9]/g, "");

/**
 * A short list (professors, majors, AP exams, quarters), normalized once so
 * every keystroke is cheap. Best first:
 * 0 the label or a key is exactly the query, 1 the label starts with it,
 * 2 every word starts a word of the label, 3 every word is inside the label,
 * 4 every word starts a word of the label, detail or keys, 5 inside any of them.
 * Ties keep the list's own order.
 */
export class ChoiceIndex<T extends Option = Option> {
  private rows: Row<T>[];
  constructor(options: T[]) {
    this.rows = options.map((option, i) => {
      const extra = [option.detail ?? "", ...(option.keys ?? [])];
      const labelWords = words(option.label);
      return {
        option,
        i,
        compact: squash(option.label),
        labelWords,
        keys: extra.map(squash).filter(Boolean),
        allWords: [...labelWords, ...extra.flatMap(words)],
      };
    });
  }

  tier(row: Row<T>, q: string, asked: string[]) {
    if (row.compact === q || row.keys.includes(q)) return 0;
    if (row.compact.startsWith(q)) return 1;
    if (!asked.length) return -1;
    const starts = (have: string[]) => asked.every((w) => have.some((x) => x.startsWith(w)));
    const inside = (have: string[]) => asked.every((w) => have.some((x) => x.includes(w)));
    if (starts(row.labelWords)) return 2;
    if (inside(row.labelWords)) return 3;
    if (starts(row.allWords)) return 4;
    if (inside(row.allWords)) return 5;
    return -1;
  }

  /** Every match with its tier, best first. An empty query lists everything in order. */
  ranked(query: string) {
    const q = squash(query);
    if (!q) return this.rows.map((r) => ({ option: r.option, tier: 0 }));
    const asked = words(query);
    return this.rows
      .map((r) => ({ r, tier: this.tier(r, q, asked) }))
      .filter((m) => m.tier >= 0)
      .sort((a, b) => a.tier - b.tier || a.r.i - b.r.i)
      .map((m) => ({ option: m.r.option, tier: m.tier }));
  }

  search(query: string, limit?: number) {
    const found = this.ranked(query).map((m) => m.option);
    return limit === undefined ? found : found.slice(0, limit);
  }
}

export type Piece = { text: string; hit: boolean };

/**
 * Split text into pieces so the parts that match the query can be marked.
 * A query word marks the start of a word (wine -> **Wine**making) or, from
 * three letters, the inside of one (making -> Wine**making**). Numbers ignore
 * leading zeros (3 marks 003), and a code typed without a space (ven3) marks
 * the code.
 */
export function highlight(query: string, text: string): Piece[] {
  // Fold one character at a time so marks land on the original, accented text.
  let folded = "";
  const at: number[] = [];
  for (let i = 0; i < text.length; i++) {
    for (const ch of fold(text[i])) {
      folded += ch;
      at.push(i);
    }
  }
  at.push(text.length);
  const marks: [number, number][] = [];
  const asked = words(query);
  for (const token of folded.matchAll(/[a-z0-9]+/g)) {
    const word = token[0];
    const start = token.index ?? 0;
    const zeros = /^[0-9]/.test(word) ? word.length - (word.replace(/^0+(?=[0-9])/, "").length) : 0;
    const bare = word.slice(zeros);
    for (const w of asked) {
      if (bare.startsWith(w)) marks.push([start, start + zeros + w.length]);
      else if (w.length >= 3 && /^[a-z]+$/.test(w) && word.includes(w)) {
        const from = start + word.indexOf(w);
        marks.push([from, from + w.length]);
      }
    }
  }
  // "ven3" against "VEN 003": mark the code when its compact form starts with the query.
  const key = codeKey(query);
  if (!marks.length && key.length > 1 && codeKey(text).startsWith(key)) {
    for (let end = 1; end <= folded.length; end++) {
      if (codeKey(folded.slice(0, end)) === key) {
        const first = folded.search(/[a-z0-9]/);
        marks.push([first, end]);
        break;
      }
    }
  }
  if (!marks.length) return text ? [{ text, hit: false }] : [];
  marks.sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const [a, b] of marks) {
    const last = merged[merged.length - 1];
    if (last && a <= last[1]) last[1] = Math.max(last[1], b);
    else merged.push([a, b]);
  }
  const pieces: Piece[] = [];
  let pos = 0;
  for (const [a, b] of merged) {
    const [from, to] = [at[a], at[b]];
    if (from > pos) pieces.push({ text: text.slice(pos, from), hit: false });
    pieces.push({ text: text.slice(from, to), hit: true });
    pos = to;
  }
  if (pos < text.length) pieces.push({ text: text.slice(pos), hit: false });
  return pieces;
}

/** A professor: name, then department; the courses they teach are searchable too. */
export function professorOption(name: string, department: string, codes: string[] = [], titles: string[] = []): Option {
  const shown = codes.slice(0, 3).join(", ") + (codes.length > 3 ? ` +${codes.length - 3}` : "");
  return { value: name, label: name, detail: department, extra: shown ? [shown] : undefined, keys: [...codes, ...titles] };
}

/** A major: its name, its degree, and the college. "data sci bs" and "Data Science B.S." both find it. */
export function majorOption(
  major: { id: string; title: string; degree: string; college: string },
  status?: string,
): Option {
  const full = [major.title, major.degree].filter(Boolean).join(" ");
  return {
    value: major.id,
    label: major.title,
    extra: [major.degree, status].filter((x): x is string => !!x),
    detail: major.college,
    keys: [full, major.degree, major.id],
  };
}

/** A quarter like "Winter 2027". "win 27", "w27" and "2027" all find it. */
export function termOption(term: string, extra?: string): Option {
  const [season = "", year = ""] = term.split(" ");
  return {
    value: term,
    label: term,
    extra: extra ? [extra] : undefined,
    keys: [season[0] + year.slice(-2), season.slice(0, 2) + year.slice(-2), year.slice(-2)],
  };
}
