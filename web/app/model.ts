export type Prereq =
  | { course: string; min_grade?: string; concurrent?: boolean }
  | { all: Prereq[] }
  | { any: Prereq[] }
  | { review: string }
  | null;
export type Course = {
  title: string;
  units: number;
  year: string;
  status: string;
  note?: string;
  source: string;
  prereq: Prereq;
  unitsText?: string;
  maxUnits?: number;
  variableUnits?: boolean;
  prerequisiteText?: string;
  unavailableFrom?: string;
  creditLimit?: string;
  effectiveFrom?: string;
  versions?: { effectiveFrom?: string; title?: string; unitsText?: string; prerequisiteText?: string }[];
  undergraduate?: boolean;
  groups?: { major: string; label: string }[];
  aliases?: string[];
  aliasReview?: string[];
};
export type Area = "major" | "college" | "university";
export type Status = "completed" | "planned" | "remaining" | "review";
export type Rule = {
  id: string;
  label: string;
  area: Area;
  kind: string;
  source: string;
  status: string;
  note?: string;
  courses?: string[];
  target?: number;
};
export type Catalog = {
  /** GE areas per course for the first quarter of the catalog year. */
  ge: Record<string, string[]>;
  geNames: Record<string, string>;
  examOptions: string[];
  examYears: number[];
  tracks: Record<string, Record<string, string>>;
  program: string;
  year: string;
  version: string;
  terms: string[];
  courses: Record<string, Course>;
  rules: Rule[];
  sources: Record<string, string>;
  available: Record<string, string[]>;
  tba: Record<string, string[]>;
  demo: boolean;
  supported: string[];
  modelLabels: Record<string, string>;
  majors: Record<string, Major>;
  sections: Offerings;
  published: Offerings;
  professors: Record<string, Professor>;
  sectionStats: {
    professors: number;
    matched: number;
    policies: number;
    terms: Record<string, { courses: number; bundles: number; incomplete: number }>;
  };
  coverage: {
    courses: number;
    majors: number;
    undergraduateCourses: number;
    subjects: number;
    groups: number;
    variableUnits: number;
    withPrerequisites: number;
  };
};
export type HistoryEntry = {
  id?: string | null;
  gradePostedTerm?: string | null;
  course: string;
  status: "completed" | "in_progress";
  grade: string | null;
  term?: string | null;
  units?: number | null;
};
export type Exam = { name: string; score: number; posted: boolean; year: number };
export type External = {
  kind: "transfer" | "dual" | "ib" | "other";
  label: string;
  units: number;
  posted: boolean;
  course: string | null;
  approved: boolean;
  term: string | null;
  grade: string | null;
};
export type Approval = {
  kind: "placement" | "equivalency" | "restriction";
  course: string;
  term: string | null;
  note: string;
};
export type Plan = {
  exams: Exam[];
  external: External[];
  approvals: Approval[];
  pathway: "first_year" | "transfer";
  certification: "none" | "igetc" | "cal_getc" | "partial";
  certificationPosted: boolean;
  certificationLote: boolean;
  admissionTerm: string | null;
  elwrTerm: string | null;
  ahiSatisfied: boolean;
  standing: "unknown" | "good" | "notice";
  advising: boolean;
  history: HistoryEntry[];
  quarters: Record<string, string[]>;
  exceptions?: string[];
};
export type Issue = {
  ge?: string[];
  source?: string;
  sources?: string[];
  effective?: string;
  ruleVersion?: string;
  projected?: boolean;
  offered?: boolean;
  term: string;
  course: string;
  status: "met" | "review" | "conditional" | "missing";
  message: string;
};
export type Requirement = {
  id: string;
  label: string;
  area: Area;
  kind: string;
  status: Status;
  completed: number;
  planned: number;
  target: number;
  detail: string;
  counted: string[];
  remaining: string[];
};
export type Tally = {
  earned: number;
  ucd: number;
  transfer: number;
  exam: number;
  inProgress: number;
  planned: number;
  remaining: number;
};
export type Credit = {
  label: string;
  name?: string;
  score?: number;
  equivalents?: string[];
  category: string;
  units: number;
  status: string;
  source: string;
  effective: string;
  detail: string;
};
export type Evaluation = {
  ledger: Tally & {
    plannedByTerm: Record<string, number>;
    enrolled: number;
    entries: Credit[];
    messages: string[];
  };
  breadth: { rows: Row[]; messages: string[] };
  requirements: Requirement[];
  coverage: Record<Area, Record<Status, number>>;
  issues: Issue[];
  checks: Issue[];
  units: { completed: number; in_progress: number; planned: number; by_term: Record<string, number> };
};
export type Times = { days: number[]; start: number; end: number };
export type Block = Times & { label: string };
export type Meeting = Times & { kind: string; section: string; location: string };
export type Preferences = { later: number; gaps: number; days: number };
export type RequestData = {
  term: string;
  courses: string[];
  blocked: Block[];
  preferences: Preferences;
  instructors: Record<string, string>;
  preferGrading: boolean;
};
export type Bundle = Section & { course: string };
export type Option = {
  bundles: Bundle[];
  score: number;
  gradingCount?: number;
  contributions: Preferences;
  metrics: { days: number; gaps: number; earliest: number };
};
export type Results = {
  checks?: Issue[];
  schedules: Option[];
  status: "complete" | "partial" | "missing_data" | "infeasible" | "prerequisites";
  conditional?: boolean;
  messages: string[];
  visited: number;
  found: number;
};
export type Draft = {
  demo: boolean;
  screen: Screen;
  confirmed: boolean;
  settings: Settings | null;
  selected: Selection | null;
  view: "calendar" | "list";
  generated: boolean;
  option: number;
  schedule: RequestData;
  plan: Plan;
};
export type Snapshot = {
  revision: number;
  draft: Draft;
  evaluation: Evaluation;
  recommendations: Recommendations | null;
  result: Results | null;
  /** The four-year grid and on-time answer (backend/fouryear.py). Null until goals are set. */
  fourYear?: FourYear | null;
};
export type Outlook = {
  onTime: boolean;
  title: string;
  reasons: string[];
  notes: string[];
  finish: string | null;
  goal: string;
  units: number;
  note: string;
};
export type FourYear = {
  years: { label: string; number: number; terms: string[] }[];
  seasons: string[];
  /** Units with no quarter in the grid: AP and other exams, transfer work, undated classes. */
  before: number;
  running: Record<string, { units: number; total: number }>;
  /** posted, missing (sections posted, not this class) or unposted (nothing posted yet). */
  offerings: Record<string, Record<string, "posted" | "missing" | "unposted">>;
  posted: string[];
  outlook: Outlook;
  loads: number[];
};
export type Bootstrap = Snapshot & {
  catalog: Catalog;
  demoName: string;
  hasLegacy: boolean;
  workspace: Workspace;
};

export type Screen = "courses" | "degree" | "schedule" | "catalog" | "professors";
export type Workspace = "personal" | "demo" | "legacy";
export type Major = {
  admissionStatus?: string;
  admissionNote?: string;
  id: string;
  title: string;
  degree: string;
  college: string;
  source: string;
  status: string;
  groups: { label: string; courses: string[] }[];
};
export type Settings = {
  summers: boolean;
  breaks: string[];
  tracks: Record<string, string>;
  searchLimit: number;
  current: string;
  targets: string[];
  year: string;
  start: string;
  graduation: string;
  load: number;
  lockedCourses: string[];
  lockedTerms: string[];
};
export type Selection = {
  swaps?: Record<string, string[]>;
  id: string;
  major: string;
  label: string;
  reasons: Record<string, string>;
  /** GE classes the plan holds a place with, and the GE areas each holds. */
  slots?: Record<string, string[]>;
};
export type Milestone = { term: string | null; status: string; detail: string; source: string };
export type Projection = {
  milestones?: Record<"prep" | "apply" | "decision" | "degree", Milestone>;
  search?: {
    status: "optimal" | "best_found" | "insufficient_information" | "infeasible";
    visited: number;
    limit: number;
    detail: string;
  };
  meetsTarget?: boolean | null;
};
export type Route = Selection &
  Projection & {
    tally?: Tally;
    checks?: Issue[];
    summary: string;
    quarters: Record<string, string[]>;
    units: Record<string, number>;
    petitionTerm: string | null;
    finishTerm: string | null;
    messages: string[];
    shared: number;
    /** Set on the fastest route for its major. */
    fastest?: boolean;
    slots?: Record<string, string[]>;
    prep?: string[];
    plannedUnits?: number;
  };
/** How soon a student can switch, from the fastest route (backend/routes.py). */
export type Fastest = {
  text: string;
  apply: string | null;
  needed: string[];
  finish: string | null;
  delay: number | null;
  goal: string;
  counts: string[];
  wont: { course: string; ge: boolean }[];
  route: string | null;
  proven: boolean;
  limited: boolean;
};
export type Row = Omit<Requirement, "area" | "kind"> & {
  area: string;
  source: string;
  effective?: string;
};
export type Comparison = Projection & {
  id: string;
  label: string;
  current: boolean;
  supported: boolean;
  petition: Row[];
  degree: Row[];
  carry: string[];
  messages: string[];
  recommended?: string;
  fastest?: Fastest;
};
export type Recommendations = { comparisons: Comparison[]; routes: Route[]; messages: string[] };
export type Evidence = {
  course: string;
  term: string;
  source: string;
  summary: string;
  grading: string | null;
  sampleSize: number;
};
/** One RateMyProfessors link (backend/ratings.py). The app never copies ratings. */
export type RmpLink = {
  name: string;
  status: "profile" | "likely" | "search" | "none";
  url: string | null;
  label: string | null;
  note: string;
};
export type Professor = {
  name: string;
  department: string;
  source: string;
  rmp: string | null;
  match: "matched" | "uncertain" | "unverified";
  link?: RmpLink;
  evidence: Evidence[];
};
export const RMP_SEARCH = "https://www.ratemyprofessors.com/search/professors/1073?q=";
const NOBODY = /^(tba|staff|unassigned|the staff|to be announced)?$/i;
/**
 * The link for an instructor: the hand-checked profile the backend found, or a
 * UC Davis search for the name. Any subject works, including names a student typed.
 */
export function rmpLink(professors: Record<string, Professor>, name?: string | null): RmpLink | null {
  const clean = (name || "").trim();
  if (NOBODY.test(clean)) return null;
  const known = professors[clean]?.link;
  if (known?.url) return known;
  return {
    name: clean,
    status: "search",
    url: RMP_SEARCH + encodeURIComponent(clean),
    label: "Search RateMyProfessors",
    note: "Searches UC Davis for this name. Check the department matches.",
  };
}
export type Section = {
  id: string;
  meetings: Meeting[];
  instructor?: string;
  crn?: string;
  source?: string;
  status?: string;
  grading?: boolean;
};
export type Offerings = Record<string, Record<string, Section[]>>;
export type Update = (patch: Partial<Draft>, message?: string) => void;
export type PlannerProps = { catalog: Catalog; draft: Draft; evaluation: Evaluation; change: Update };
export const majorName = (m: Major | undefined) =>
  m ? [m.title, m.degree].filter(Boolean).join(" ") : "Choose a major";
export const normalizeSearch = (value: string) =>
  value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "")
    .replace(/([a-z])0+(?=[1-9])/g, "$1");
export const unitsText = (course: Course) => {
  const text = String(course.unitsText || course.units);
  return text + (text === "1" ? " unit" : " units");
};
