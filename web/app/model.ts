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
  course: string;
  status: "completed" | "in_progress";
  grade: string | null;
  term?: string | null;
  units?: number | null;
};
export type Plan = {
  history: HistoryEntry[];
  quarters: Record<string, string[]>;
  exceptions?: string[];
};
export type Issue = {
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
export type Evaluation = {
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
  current: string;
  targets: string[];
  year: string;
  start: string;
  graduation: string;
  load: number;
  lockedCourses: string[];
  lockedTerms: string[];
};
export type Selection = { id: string; major: string; label: string; reasons: Record<string, string> };
export type Route = Selection & {
  summary: string;
  quarters: Record<string, string[]>;
  units: Record<string, number>;
  petitionTerm: string | null;
  finishTerm: string | null;
  messages: string[];
  shared: number;
};
export type Row = Omit<Requirement, "area" | "kind"> & { area: string; source: string };
export type Comparison = {
  id: string;
  label: string;
  current: boolean;
  supported: boolean;
  petition: Row[];
  degree: Row[];
  carry: string[];
  messages: string[];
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
export type Professor = {
  name: string;
  department: string;
  source: string;
  rmp: string | null;
  match: "matched" | "uncertain" | "unverified";
  evidence: Evidence[];
};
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
export const unitsText = (course: Course) => (course.unitsText || course.units) + " units";
