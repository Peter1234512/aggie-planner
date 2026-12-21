# Aggie Course Planner: the plan

Written December 21, 2026 for a UC Davis Data Science B.S. student. The goal is one app that answers
**"Am I going to graduate on time, and what do I take next?"** It should be simple enough for a 5th grader.

## 1. Where things stood (audit)

### Worth keeping

The backend engine is solid. All 142 tests passed before any changes.

| Piece | What it already did |
| --- | --- |
| Degree rules | Seven majors with real rules, including Data Science B.S. (Foundations), Statistics, CS, CSE, CE and EE. The other 118 majors have their preparatory course lists from the catalog. |
| Credit ledger | UC Davis units, AP/IB/transfer credit, repeats (the 16-unit grade-replacement rule), P/NP and withdrawals. |
| GE check | Every GE area, writing, American History, residence and college rules, using dated GE designations for 5,602 courses. |
| Route search | Builds a quarter-by-quarter plan to graduation around locks, breaks, unit caps and prerequisites. It schedules a retake after an F. |
| Major-switch rules | Petition preparation, GPA thresholds and application windows for the modeled majors, including the Data Science lottery. |
| Weekly solver | Finds conflict-free section bundles and ranks them by start time, gaps and days on campus. |

### What was wrong

| Problem | Why it hurt |
| --- | --- |
| The UI read like a legal document | Sentences such as "Pass One is restricted. Verify major access or later registration in Schedule Builder" and settings such as "Search limit: 2,000 states" were shown to students. |
| No Rate My Professors ratings | Only links were shown, and only for 46 math instructors. No stars, difficulty or "would take again". |
| No section times for your major | The bundled timetable covers Math and Education only. There were no STA, ECS or other Data Science classes, so the weekly scheduler could not help. |
| One quarter at a time | There was no way to see the whole year's schedule. |
| No way to pick GE classes | The planner chose GE classes for you. You could not browse "which classes count for Arts & Humanities?" |
| Random filler classes | Free electives were filled with whatever had published times, such as a whole quarter of EDU courses. |
| No GPA view | GPA only appeared inside petition rows. There was no "what grades do I need?" calculator. |
| Major switching was buried | It sat four clicks deep, mixed into advisor-style text. |
| Not self-hostable | There was no Docker setup or password option. |

## 2. What you asked for, and how it is built

| You asked for | What the app does now | Where |
| --- | --- | --- |
| Simple enough for a 5th grader | Six plain tabs, big status cards, one main button per screen and plain words. Details hide behind "Why?" buttons. | Whole app |
| Rate My Professors, when applicable | Shows stars, difficulty, "would take again" and the number of ratings next to each professor. It uses the curated profile ID when one is known. Otherwise it only accepts an exact full-name match at UC Davis. Ratings are cached for a week and the app still works offline. | Schedule, Explore → Professors |
| Full year scheduled | One page shows Fall, Winter and Spring (and Summer if you want it) side by side. Each quarter is built from your plan and auto-picks the best conflict-free sections. You can type in section times from Schedule Builder for classes the app has no times for. | Schedule |
| Pick general education courses | A GE picker for every area. Classes that count for two or more GE areas at once are listed first. You add a class to any quarter with one tap. | My Plan → Pick GE classes |
| Account for failed classes | Mark a grade as F, NP, or D. The app explains what happens, plans the retake and shows the new GPA after the retake. | My Classes, Home |
| Major switches and their prerequisites | Pick any of the 125 majors. You get a checklist of the classes you need before you can switch (done, planned or still needed), the GPA they require versus yours, and when you could apply. | Switch Major |
| GPA average | Overall GPA, GPA per quarter and major GPA, all following the UC Davis repeat rule. A what-if calculator shows "What do I need to average to reach a 3.2?" | Home, My Classes |
| Graduate on time, optimized routes | Pick your graduation quarter and units per quarter, then press **Make my plan**. You get three routes: fastest prep, balanced and keep options open. A clear ✓ or ⚠ shows whether you finish on time. Free electives are labeled "Your choice", with a button to swap them. | My Plan |
| UWDegreeExplorer ideas | A four-year grid of term cards (like their 8-term planner), a GPA calculator and color-coded course chips. | My Plan, My Classes |
| Helium self-hosting ideas | `docker compose up` runs everything. An optional `PLANNER_PASSWORD` protects it if you host it anywhere other than your own laptop. | `docker-compose.yml`, `docs/self-hosting.md` |
| shadcn/ui | The new UI uses shadcn/ui components (Radix + Tailwind): Button, Card, Badge, Dialog, Sheet, Tabs, Select, Progress, Tooltip and more. | `web/components/ui/` |
| FullCalendar | The weekly calendars use FullCalendar's time-grid view. | Schedule |

## 3. Design rules for the simple UI

1. **One question per screen.** Home asks "Am I on track?". My Classes asks "What have I taken?". My Plan asks "What will I take?". Schedule asks "When are my classes?". Switch Major asks "What if I change majors?". Explore asks "What is this class or professor like?"
2. **Plain words.** Use "Classes you still need", not "Remaining requirement groups". Use "Times not posted yet", not "Offering unverified".
3. **Big numbers first, details on tap.** Each card leads with one number or one ✓/⚠, and a "Why?" link opens the full explanation.
4. **Colors mean one thing everywhere.** Blue = major class, green = GE, amber = your choice (elective), red = needs attention (failed or missing a prerequisite).
5. **Never a dead end.** Every empty state has one button that fixes it.
6. **Advanced stays available.** The original detailed view (AP/IB/transfer details, approvals, locks, full audit) stays at `/advanced` for when you need it.

## 4. Architecture

```
web/ (Next.js 16, React 19)
  app/(simple)/        new UI: Tailwind v4 + shadcn/ui + FullCalendar   → "/"
  app/(classic)/       original detailed UI, unchanged                    → "/advanced"
  components/ui/       shadcn/ui components
backend/ (FastAPI, Python 3.11+)
  gpa.py               GPA summary, per-term, major GPA, target calculator   (new)
  ge_picker.py         GE options per area ranked by double-counting         (new)
  switch.py            simple major-switch checklist for all 125 majors      (new)
  year.py              full-year schedule + student-entered section times    (new)
  ratings.py           Rate My Professors lookup with cache                   (new)
  routes.py, degree.py, credits.py, breadth.py, solver.py ...               (existing engine)
Dockerfile.api, Dockerfile.web, docker-compose.yml                         (new)
```

Both UIs read and write the same saved draft. Older saved drafts keep working, because the new fields are optional.

## 5. Phases

### Phase 1: done in this pass

- [x] Audit and plan (this document)
- [x] GPA module and API, with tests
- [x] GE picker API, with tests
- [x] Major-switch checklist API for all 125 majors, with tests
- [x] Full-year schedule API and student-entered section times, with tests
- [x] Rate My Professors lookup with cache and offline fallback, tested against recorded responses
- [x] New simple UI (Home, My Classes, My Plan, Schedule, Switch Major, Explore) with shadcn/ui + FullCalendar
- [x] Original UI kept at `/advanced`
- [x] Docker self-hosting and optional password
- [x] Plain-language README

### Phase 2: needs live data (the sites are blocked in the build environment)

- [ ] **Check Rate My Professors against the live site.** The request format follows the public site's GraphQL API and is unit-tested with recorded responses. It has not yet been run live.
- [ ] **Import real section times for STA, ECS and every other subject** from the Registrar's public class search (`registrar-apps.ucdavis.edu/courses/search`). Until then, type times in from Schedule Builder. The app saves them and schedules around them.
- [ ] **Refresh the catalog** for 2027–28 when it is published (`docs/catalog-import.md`).

### Phase 3: nice to have

- [ ] Drag-and-drop between quarters in My Plan (today you tap a class and choose "Move to…")
- [ ] Transcript import: paste your OASIS unofficial transcript text and have it parsed into My Classes (UWDegreeExplorer parses PDFs the same way)
- [ ] Workload estimate per quarter (hours per week), like UWDegreeExplorer's workload calculator
- [ ] Model the other Data Science tracks, plus more majors' full rules, starting with whichever ones you're considering switching to
- [ ] Export your plan to a calendar file (.ics) for Google Calendar or Apple Calendar

## 6. Limits to keep in mind

- **The app is a planning aid, not the official audit.** Confirm with your advisor and the official degree audit (Plan Your Degree). Register in Schedule Builder.
- **Future quarters assume you pass** and that classes are offered when expected.
- **Rate My Professors is crowd-sourced** and only shows when a match is certain. A missing rating means "not found", not "bad".
- **Section times** exist only for classes in the bundled snapshot, plus any you type in.
