# Change request 2: unit counter, smarter major switches, minors, your professors, seat alerts

A prompt for the next round of work on Aggie Course Planner. Give it to your coding assistant as is: "Do CHANGE_REQUEST_2.md."

## How to work

- **Build it in the Streamlit app**, the one that's live: `streamlit_app.py`, `app_pages/`, `planner_app/` and `backend/`. Don't build these in the Next.js `web/` front end; `make check` must still pass for it.
- **Ship every iteration.** One numbered change (or one clear piece of it) is one iteration. After each one, follow `RULES.md` Rule 1:
  1. Run `make check` and `.venv/bin/python -m pytest -q`. Fix anything that fails.
  2. Commit (small commits), push the branch.
  3. Open a pull request and merge it into `main` with a merge commit.
  4. Open https://aggie-course-planner.streamlit.app/ and check the change is live. Don't start the next iteration until it is.
- **Follow the rest of `RULES.md`.** Don't invent academic facts. Anything you can't check against the UC Davis catalog or registrar gets a `needs review` label and a source link. Keep each piece of data attached to its source and verification status. Say "confirm with an advisor" where the app can't be sure. Demo students stay made up. Update `README.md` (and `docs/sources.md` for new data) for anything a user can see.
- **Test each change.** Add unit tests and a Streamlit `AppTest` for the page. Look at it in the browser in light mode, dark mode and on a phone. Run axe and fix new issues.
- **Saved plans keep working.** New saved fields are checked in `planner_app/state.import_text`, plans saved before the change still open, and the sample student shows the new feature.
- **Stop and ask** when a check can't pass or when a decision below belongs to the owner.

Suggested order, easiest and safest first: 1, 2, 3, 4, 5.

## 1. A unit counter on the Graduation plan page

**Status: built.** The Minor counter came with change 4.

**What:** At the top of **Graduation plan**, four counters: **Major**, **Minor** (only once a minor is picked, see change 4), **GE** and **All together** (toward 180 units).

**Each counter shows:** units done, units planned and units still needed, as words and a simple bar. For example: *Major: 12 done, 60 planned, 20 still needed*.

**Rules:**
- Use the app's own requirement checks (`engine.evaluate`: requirement rows, the GE rows in `breadth`, the unit ledger). Don't add new numbers.
- A class can count for the major and a GE at once. It shows in both counters, but **All together** counts it once. Say that under the counters.
- If the catalog states a unit total for a major, use it and link the source. If not, add up the units of the major's requirement courses, and say that's how it's counted.
- The GE counter follows the app's GE rules in `backend/breadth.py`. Show topical breadth units and core literacies the way those rules count them.

## 2. Switching majors: classes you won't need anymore

**Status: built.**

**What:** On **Switch major**, for the major you're thinking about, add a list: **You won't need these if you switch**. These are planned classes (not finished ones) that count only toward your current major, and toward nothing in the new major, GE or college and university rules.

**Rules:**
- A class that's a prerequisite for something the new major needs is still needed. Don't list it.
- A class that still counts toward 180 units, or as an elective, says so ("still counts toward your 180 units"), so nobody drops units they need.
- Finished classes that won't count are already shown ("Won't count toward this major"). Keep that.
- Add a **Switch my plan to this major** button. It shows a preview first (what's removed, what's added, the new finish quarter, using the same preview the Graduation plan page uses), keeps locked classes, refills the plan for the new major, and can be undone.
- Switching the plan files nothing. Keep the existing petition steps and say "confirm with an advisor".

## 3. Your professors, for the classes you're signing up for

**Status: built**, with option (a) for difficulty.

**What:** A **Your professors** section on **Weekly schedule**, for the schedule you picked in the quarter you're registering for. It lists only the professors of those classes, not everyone.

**For each professor show:**
- name, department, and which of your classes and sections they teach (with times);
- everything the app already knows from its own sources (`data/professors.v2.json` evidence): course-page summaries, grading breakdowns, the term each is from, and its source link;
- whether the RateMyProfessors link is a checked profile or a UC Davis search;
- a clear button: **See ratings and difficulty on RateMyProfessors ↗**.

**Difficulty ratings: owner decision first.** RateMyProfessors' terms forbid scraping or copying their ratings, and `RULES.md` says links only. RateMyProfessors has no public API that we know of. Don't scrape it. Options:
- **(a) Recommended:** the student types the difficulty they saw on RateMyProfessors (1 to 5) for each of their professors. It's saved only in their plan, and labeled "You entered this from RateMyProfessors on <date>".
- **(b)** Show ratings inline only if the owner says so in writing and a source that permits it exists.

If the owner hasn't chosen, build (a).

Professors listed as TBA say "Not announced yet".

## 4. Minors

**Status: built** with Computer Science, Economics, Mathematics and Statistics. The sharing, department and GPA rules are verified for Mathematics and `needs review` for the other three (see [docs/sources.md](docs/sources.md#minors)).

**What:** Students can pick a minor (start with one; maybe allow two later). The app then plans and checks the minor's classes too.

**Where it shows up:**
- the goals form and **Switch major** ("Thinking about a minor?");
- the Graduation plan board (minor classes get their own color);
- **Fill the gaps for me**;
- the on-time check;
- the unit counter from change 1;
- the advisor sheet.

**Data rules (strict):**
- Requirements come from the UC Davis General Catalog 2026–27, imported the way majors are (`docs/catalog-import.md`). Each minor keeps its source URL and verification status.
- A minor you couldn't verify shows `needs review` and a link. Never guess a requirement.
- Start with 3 to 5 minors the owner picks.
- Find and cite the college's rule on classes counting toward both a major and a minor. If you can't find it, flag the overlap as `needs review` instead of guessing.

**Major switch:** comparing majors shows how much of the minor still counts under the new major and whether any overlap rule changes.

**Saving:** the minor is saved with the plan, checked on import, and old saves open with no minor.

## 5. Tell me when a seat opens in a class I want

**Status: researched, nothing built yet.** See [docs/seat-alerts.md](docs/seat-alerts.md). UC Davis blocks programs from the public seat page, so real alerts need the registrar's permission. The watch list is next, if the owner says so.

**What:** Watch a class (or one section by CRN) and get told when a seat opens.

**Research first, and report to the owner before building any alerts:**
- **Seat data.** The app has no seat data. Schedule Builder needs a UC Davis login: don't scrape logged-in pages and never ask for or store a student's UC Davis password.
  - Look for an official, public source of seat counts and check its terms of use and how often it may be checked.
  - Check whether UC Davis already offers waitlists or seat alerts in Schedule Builder or through the registrar. If it does, link to it instead of copying it.
  - If the cloud session can't reach ucdavis.edu, ask the owner to allow the host.
- **Running in the background.** A Streamlit Community Cloud app sleeps and can't run timed jobs. Alerts need something else to check on a schedule, such as a scheduled GitHub Actions workflow or a small worker. Say what it costs, how often it checks (politely, within the source's limits) and what happens when it fails.
- **Telling the student.** Email or phone alerts need contact details. Ask the owner before collecting any. Store the least possible, only with the student's clear consent, and with a way to delete it. Keep keys in Streamlit secrets, never in git.

**Build now, whatever the research finds:** a **Watch list** on Weekly schedule.
- Classes and sections you want, with CRNs, saved with the plan.
- A link to Schedule Builder for each.
- The Plan B backups for each class.
- An **Add reminders to my calendar** file (`.ics`) with check-for-seats reminders at times the student picks.

Build real alerts only after the owner approves a data source and a way to send them.

## Done means

- All five changes are live on the Streamlit app, each merged in its own pull request (or several small ones).
- Change 5 is either live with real alerts on a source the owner approved, or the watch list is live and the research is written up in `docs/seat-alerts.md` for the owner.
- `README.md` and `docs/sources.md` describe every new feature and data source.
- Every new academic fact has a source; anything not checked says `needs review`.
- `make check` and pytest pass on `main`.
