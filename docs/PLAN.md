# Aggie Course Planner: the plan

Written December 21, 2026 for a UC Davis Data Science B.S. student. The goal is one app that answers
**"Am I going to graduate on time, and what do I take next?"** It should be simple enough for a 5th grader.

## 1. Where things stood (audit)

### Worth keeping

The backend engine is solid. All 142 tests passed before any changes.

| Piece | What it already did |
| --- | --- |
| Degree rules | Eleven majors with real rules: Data Science B.S. (Foundations), Statistics A.B. and B.S., CS, CSE, CE, EE, Economics A.B. (seven specializations), Mathematics B.S. (two plans), Applied Mathematics B.S. and Psychology A.B. The other 114 majors have their preparatory course lists from the catalog. |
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

The simple front end is a Streamlit app (`streamlit_app.py`) on the same Python engine. It deploys to Streamlit Community Cloud on every push. The original detailed Next.js UI in `web/` is unchanged and still runs with `make run`.

| You asked for | What the app does now | Page |
| --- | --- | --- |
| Simple enough for a 5th grader | Seven pages, each answering one question in plain words. One main button per task. Details sit in (?) tooltips and closed sections. | Whole app |
| Rate My Professors, when applicable | One RateMyProfessors button on every section, in every subject: the hand-checked profile when there is one, otherwise a search for the name at UC Davis. Link out only: their terms forbid copying ratings, so the app shows none and never contacts their site (change request, December 2026). | Weekly schedule, Look up, Professors |
| Full year scheduled | Fall, Winter and Spring (and Summer if you take it) at a glance, built from your plan with the best conflict-free sections picked for you. You can pick from three options per quarter, block busy times, and choose a professor. Classes with no known times can be typed in from Schedule Builder. | Weekly schedule |
| Pick general education courses | Which GEs in the plan can be swapped, for what, and why. Search for a class, see what it can replace, and save. A change that would open a covered rule is never saved here. | Pick GEs |
| Account for failed classes | An F, D or NP shows up under "Classes to fix" with a "Retake it in …" button and your GPA after a B on the retake. The plan marks retakes. | My grades, Graduation plan |
| Major switches and their prerequisites | Pick any of the 125 majors. You see the prep classes you've done, planned or still need, the GPA they ask for next to yours, the earliest quarter you could apply, and when you'd graduate. One button adds the missing prep classes to your plan. | Switch major |
| GPA average | Overall and major GPA under the UC Davis repeat rule, a chart by quarter, "What grades do I need?" for a goal GPA, and a what-if for next quarter's grades. | My grades, Home |
| Graduate on time, optimized routes | Three plan styles: Hard classes first, Even mix and Keep options open. Home says plainly whether you finish on time. Every class in the plan can be moved, swapped or removed, and "Remake my plan" keeps the classes you picked. | Graduation plan |
| UWDegreeExplorer ideas | A year-by-year grid of quarters, a GPA calculator and a what-if for grades. | Graduation plan, My grades |
| inertlabs/infra self-hosting ideas | `docker compose up -d` runs the app as a non-root user on a read-only file system. `APP_PASSWORD` turns on a password screen. | `compose.yaml`, `docs/self-hosting.md` |
| shadcn/ui | The Streamlit theme copies shadcn/ui's look: the zinc palette, the Inter font, and 6px corners. No React components are used. | `.streamlit/config.toml` |
| FullCalendar | The weekly calendar is FullCalendar 6's time-grid view, bundled (MIT license) in a Streamlit component. | Weekly schedule |

Your plan stays in your browser on that device and in the file from **Save my plan**. If you sign in with your email, it's saved to your account too. The Streamlit app doesn't use the Next.js UI's SQLite draft. The two keep separate plans.

## 3. Design rules for the simple UI

1. **One question per page, answered in the first line.** Home: "Am I on track, and what next?" ("You're on track to graduate in Spring 2030"). My grades: "How am I doing?" Switch major: "Am I staying in my major?" It comes before the plan, because the plan is built from the major. Graduation plan: "What will I take?" Pick GEs: "Which GEs can I swap, and for what?" Weekly schedule: "When are my classes?" Look up: "What is this class or professor like?"
2. **Plain words.** Use "Classes you still need", not "Remaining requirement groups". Use "Some times missing", not "Offering unverified".
3. **Answer, then evidence, then details.** Each page title is the answer where it can be, with the numbers behind it on the next line. Explanations sit in (?) tooltips and closed sections. No rows of metric cards, no boxes around ordinary lists.
4. **Time maps to position.** Home shows the quarters from the first one to graduation as a path. The graduation plan is a board: school years down, quarters across. Press a class to move, swap or remove it; the dialog shows how both quarters' units change and any prerequisite a change would break or fix, before anything is saved.
5. **Words, not just colors.** Every class says its role in words (Major, GE, Writing, Retake, Free choice), problems have a red outline and a sentence, and the calendar labels each class with its code. Every page passes axe-core with no violations.
6. **One look, the original one.** The Streamlit app looks like the first `web/` app: DM Sans for text and Source Serif 4 for page titles (SIL Open Font License, served from `static/fonts`), navy and blue ink on a pale blue-gray page with white cards, and an edge-to-edge banner behind each page title with the UC Davis drawing (`static/art`). There's one light theme and no dark mode, like the original, so it stays white on a device in dark mode. The styles are in `.streamlit/config.toml` and `planner_app/theme.css`. Calendar blocks use the original soft class colors, each with its text at 5.7:1 or more. Role colors on the plan board are the first three slots of a palette checked for color-blind separation.
7. **Never a dead end.** Every empty state has one link or button that fixes it.
8. **The numbers match what's on screen.** On the Graduation plan, the unit bar stays in view and counts the plan the student is looking at, saved or not. Details open on a press.

## 4. Architecture

```
streamlit_app.py       top navigation and the password gate
app_pages/             one file per page: home, grades, plan, ge, schedule, switch, lookup
planner_app/
  engine.py            cached calls into the backend engine
  state.py             the plan in session state, with checked edits, save and open
  device.py            remembers the plan in this browser (localStorage)
  account.py           the bell: sign in with an email, save the plan to the account, email the schedule
  schedule_email.py    what the schedule email says
  sharing.py           shared course ratings: the switch, sending changes, reading everyone's
  calendar.py          FullCalendar week view (Streamlit custom component)
  pictures.py          Home's path and the graduation plan board (Streamlit custom components)
  gate.py              optional APP_PASSWORD screen
  words.py, ui.py, progress.py   plain-language labels, the page header with the "Your plan" menu
                       (save, open, sample, start over), shared widgets
  vendor/              FullCalendar 6.1.22 (MIT)
backend/ (Python 3.12+)
  gpa.py               GPA summary, per-term, major GPA, target calculator   (new)
  ge_picker.py         GE options per area ranked by double-counting         (new)
  switch.py            simple major-switch checklist for all 125 majors      (new)
  year.py              full-year schedule + student-entered section times    (new)
  shared_ratings.py    the one database table: ratings students choose to share (new)
  ratings.py           RateMyProfessors links (profile or UC Davis search)   (new)
  api.py               FastAPI endpoints for all of the above (used by web/)
  routes.py, degree.py, credits.py, breadth.py, solver.py ...               (existing engine)
web/                   original Next.js UI, unchanged
Dockerfile, compose.yaml                                                     (new)
```

## 5. Phases

### Phase 1: done

- [x] Audit and plan (this document)
- [x] GPA module and API, with tests
- [x] GE picker API, with tests
- [x] Major-switch checklist API for all 125 majors, with tests
- [x] Full-year schedule API and student-entered section times, with tests
- [x] RateMyProfessors links on every section, tested for profile, search and surname-only names (the earlier live rating lookup was removed: their terms forbid it)
- [x] Simple Streamlit front end with seven pages, a shadcn-style theme and FullCalendar, with tests
- [x] Original detailed UI kept in `web/` (`make run`)
- [x] Docker self-hosting and optional password
- [x] Plain-language README

### Phase 2: needs live data

- [x] **RateMyProfessors, link out only.** The live rating lookup added on December 21, 2026 was removed on December 22, 2026: RateMyProfessors' terms forbid scraping or copying ratings. Each section now links to the hand-checked profile or to a UC Davis search for the name.
- [ ] **Import real section times for ECS and every other subject.** STA for Winter 2027 is in. The Registrar's public class search blocks programs, so each subject needs its results page [saved from a browser](sections.md#add-a-subject-from-class-search). Until then, students [paste a copied results page](sections.md#paste-class-times-into-your-own-plan) into **Get class times** on Weekly schedule, or type times in from Schedule Builder.
- [ ] **Refresh the catalog** for 2027–28 when it is published (`docs/catalog-import.md`).

### Phase 3: nice to have

- [ ] Drag and drop between quarters (today you click a class and choose "Move to another quarter")
- [ ] Transcript import: paste your OASIS unofficial transcript text and have it parsed into My grades (UWDegreeExplorer parses PDFs the same way)
- [ ] Workload estimate per quarter (hours per week), like UWDegreeExplorer's workload calculator
- [ ] Model the other Data Science tracks, plus more majors' full rules, starting with whichever ones you're considering switching to
- [ ] Export your schedule to a calendar file (.ics) for Google Calendar or Apple Calendar
- [ ] Sign-in with `st.login` so a shared copy keeps a plan per person

## 6. Limits to keep in mind

- **The app is a planning aid, not the official audit.** Confirm with your advisor and the official degree audit (Plan Your Degree). Register in Schedule Builder.
- **Future quarters assume you pass** and that classes are offered when expected.
- **RateMyProfessors is crowd-sourced** and lives on their site. A profile link means we checked the identity; a search link means we didn't, so check the department.
- **Section times** exist only for classes in the bundled Fall 2026 to Spring 2027 snapshot (mostly MAT and EDU), plus any you type in.
- **Eleven majors have full rules** (including Data Science B.S. Foundations). The other 114 show their catalog prep classes only.
