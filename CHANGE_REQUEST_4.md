# Change request 4: every minor, the quickest switch with a date, classes that follow what you've taken

A prompt for the next round of work on Aggie Course Planner. Give it to your coding assistant as is: "Do CHANGE_REQUEST_4.md."

**The goal, as one student:** I'm in Data Science. I've finished ECS 32A and STA 35A. I want to switch to Computer Science as fast as possible, with a Business minor. The app should tell me when I'll have switched, put ECS 32B next, let me skip the Data Science classes I no longer need, and fit the minor in with my major classes and GEs.

## How to work

[AGENTS.md](AGENTS.md) comes first. If anything here disagrees with it, follow AGENTS.md.

**Ship every step. Don't save them up.** One step is one numbered change, or one batch of minors. For each one:

1. Start from the latest `main`. Other sessions work on this repo too, so look at open and recently merged pull requests first.
2. Build it in the live Streamlit app (`streamlit_app.py`, `app_pages/`, `planner_app/`, `backend/`), not in `web/`.
3. Run `make check` and `.venv/bin/python -m pytest -q`. Fix anything that fails. Never merge with a failing check.
4. Commit in small pieces and push `main`, without a pull request ([AGENTS.md](AGENTS.md), rule 1). Never force-push `main`.
5. Streamlit redeploys from `main` by itself. Open https://aggie-course-planner.streamlit.app/ and check that the change is there. Only then start the next step.

**Every step also needs:**

- Unit tests, a Streamlit `AppTest` for each page you touch, and a look in the browser on a computer and a phone. Run axe and fix new issues.
- Plans saved before the change still open. Check new saved fields in `state.import_text`.
- `README.md` updated for anything a user can see, and `docs/sources.md` for new data.
- This file updated: mark the change **Status: built** and say what turned out differently.

**Facts:** don't invent any. Each rule keeps its catalog link and its status. If you can't check it, label it `needs review`. Some UC Davis pages block automated reading. Don't try to get around that: label the rule and link the page.

**Order:** 2, 3, the Business minor from 1, 4, then the rest of 1 in batches. The first two fix wrong plans, and the student above works end to end before the long part starts.

The results below were measured on December 23, 2026 with made-up students starting in Winter 2027, 16 units a quarter, no summer classes, and a Spring 2030 goal.

## 1. Every UC Davis minor

**What:** pick any UC Davis minor, and every class it needs goes into your plan, next to your major classes and GEs.

**Today:** mixing a minor in works, but the app has only 4 minors: Computer Science, Economics, Mathematics and Statistics. The 2026–27 catalog has 120. They're listed at the end, and the [catalog sitemap](https://catalog.ucdavis.edu/sitemap.xml) has a link for each.

### First: the Business minor

From its [catalog page](https://catalog.ucdavis.edu/departments-programs-degrees/graduate-school-management/business-minor/) and the [MGT course list](https://catalog.ucdavis.edu/courses-subject-code/mgt/), read December 23, 2026. Check them again when you build it.

- 24 units: MGT 11A, plus five of these seven choices.
- At most one class can count for both the major and the minor, and none can count for another minor. The minor needs a 2.0 GPA. Up to two classes can be P/NP, counting MGT 11A. No substitutions for the upper-division classes.

| Choice | Needs first |
| --- | --- |
| MGT 120 | Nothing listed |
| MGT 140 **or** MGT 114 | 140: ECN 1A, and STA 13 or 32. 114: nothing listed |
| MGT 150 (the catalog says take it first) | Nothing listed |
| MGT 151 | MGT 150 |
| MGT 160 **or** MGT 116 | 160: MGT 11A, MGT 11B, ECN 1A, ECN 1B and STA 103. 116: MGT 11A and STA 13 |
| MGT 170 | MGT 11A and MGT 11B |
| MGT 180 | STA 13 or 32 |

Three traps:

- **"Or" means one of the two.** MGT 140 and MGT 114 can't both count. Today's minor format can't say that, so add it.
- **Classes need their prerequisites.** In a quick test with Business added, the planner put MGT 150 and 151 in the same quarter, and planned MGT 140 without ECN 1A or statistics. It doesn't know those rules yet.
- **STA 35A isn't on the statistics list** for MGT 140, 116 or 180. Don't assume it counts. Prefer choices that don't need it, and otherwise say to ask the department.

**Status: built.** What turned out differently. Once the app knew the statistics rules, it never picks MGT 116, 140 or 180 for someone with STA 35A, because STA 13 and 32 earn no credit after it. It picks the five choices that don't need them: MGT 120, 114, 150, 151 and 170. The rule format now also covers unit totals, limits like "at most two from", P/NP limits, lowest grades and parts only a person can check, ready for the other minors. [`scripts/check_minors.py`](scripts/check_minors.py) checks every minor with every major.

### Then: the other 115

**Status: built.** All 120 can be picked, as 135 entries because a minor with tracks lists each one. What turned out differently:

- **The app now has prerequisite rules for 3,718 classes.** About 270 were compared with the catalog by hand, 30 per batch. That found three small reading mistakes, all fixed.
- **Some catalog pages are out of date.** They ask for classes that ended, like ECI 125 (Energy Efficiency), GEL 130 (Environmental Geology), PLP 150 (Fungal Biology & Ecology) and SAS 1 (Science & Society). The app shows those and says to ask the department.
- **General Geology never fits completely,** because EPS 102 still names GEL 50, which ended.
- **A few minors don't fit with some majors.** For Data Science and Statistics, ESP 168A (Environmental Policy) and ENT 110 (Agricultural Pest Management) need STA 13 or 100, which clash with the major's own statistics. For Data Science, ANS 115 and 141 (Equine) and ANG 107 and 111 (Animal Genetics) lead back to the same problem. For Statistics, ARE 100A (Managerial Economics) repeats ECN 100A. The page names the class and says to ask the department.
- **Medieval & Early Modern Studies and most of Global Studies can't be planned,** because the department approves the classes one by one. Their rules and links show.
- **Classes for heritage speakers are never picked for a student,** because the app doesn't know which languages they grew up with.

Work in batches of about 10 to 15, grouped by department. Each batch is one step: ship it and check it live. Start with minors that list exact classes and leave the ones written in sentences for last.

- **Read each minor's own page.** Keep every rule it gives: classes, "choose" counts, prep, units, GPA, sharing, P/NP limits and who can't take it. A rule on the page is verified. The shared rules in `data/minors.v1.json` are only for what the page doesn't say.
- **Extend the format instead of bending a rule to fit.** Expect "or" pairs (73 pages have them), several tracks or tables (8 pages), unit totals like 18–21, "at least 8 units from this list", limits like "no more than two from", and sentences like "five upper-division AMS courses" (14 pages name two classes or fewer).
- **Prerequisites are the biggest job.** The 120 pages name 1,889 classes. The app can check prerequisites for 92 of them, 441 list none, 1,268 aren't checked yet, and 88 aren't in the app's course list. Most catalog prerequisites follow one pattern (`;` means and, `or` means or, with a minimum grade), so teach the importer to read those. Anything with other words stays `needs review`. Use the version of the class for the quarter it's planned in, because some change in Winter 2027. Compare about 30 per batch with the catalog by hand.
- **A class that isn't in the course list** is shown but never planned.
- **If a rule can't be planned,** the minor still appears, with its rules, its link and "ask the department". It never shows as complete.

**On the page:** one box where you type to search all the minors. A minor your major can't have says why. Say when a class is hard to get into, such as MGT classes that open to Business majors first.

**Done when:**

- All 120 can be picked, and a test compares the list with the catalog's so none goes missing.
- For each of the 7 majors the app can plan, with each minor that major can have, the plan has every class the minor needs in the right order, or says exactly what it couldn't place. Put the full check in a script, and a small sample in the tests so they stay fast.
- Picking a minor still takes about as long as it does today.

## 2. The quickest switch, with a date

**Status: built.** Four things turned out differently. The plan is now always made for someone who hasn't switched, so it's no longer also tried as a student already in the new major. Plans made by **Switch my plan** also put applying first and graduating second; before, it was the other way round. If the two pull apart (it happens in few plans, like Computer Engineering to Statistics A.B. at 15 units a quarter), the page asks which matters more. The search limit for switch plans went from 300 to 2,000, because the lower one made some Electrical Engineering plans finish a quarter late. For majors with only prep lists, the app says it can't give a date.

**What:** the first thing you see on **Switch major** is when you'll have switched.

> **You could be in Computer Science by Spring 2028**, if you're approved.
> Finish your prep: Winter 2028 → Apply: Spring 2028 → In the major: Spring 2028 at the earliest → Graduate: Spring 2030

**Today:** the page shows the earliest quarter you can apply, not when you'd be in the major. And **Switch my plan to this major** makes the app think you've already switched, so the dates disappear.

**That also breaks plans.** Switch the sample student to Computer Science, then press **Remake my plan**: Winter 2027 changes from ECS 32B to ECS 36A, which starts programming over. The catalog holds early sign-up for ECS 36A for certain majors, and Data Science isn't one of them.

**Build:**

- Save two majors: the one you're in now and the one you're switching to. Until you say **I'm in the new major now**, plan the classes as someone who hasn't switched yet. **Remake my plan**, **Fill the gaps** and Plan B follow this too.
- Keep the dates on **Graduation plan** after you switch your plan: one line at the top, and a marker on the quarter you apply.
- **Be honest about the date.** For every major except Data Science, the app has no approval date, only the quarter you apply. Show that as the earliest, label it an estimate that `needs review`, and link the department. Data Science is a lottery, so say "if you're picked".
- **Say what's holding the date back.** For Computer Science it's ECS 32C (fall only), then ECS 34 (winter only).
- **Show what would make it faster,** only when the planner finds a sooner date: summer classes, more units, or a different class order. Data Science to Statistics goes from Winter 2028 to Fall 2027 with summer classes. Data Science to Computer Science doesn't get faster with summer or 17 units.
- Quickest means the soonest quarter to apply, then the soonest graduation. If those pull apart, show both and let the student pick.
- Keep the petition steps and "confirm with an advisor".

**Done when:** the sample student switches the plan to Computer Science, remakes it, still has ECS 32B in Winter 2027, and still sees the date on both pages.

## 3. The next class follows what you've taken

**Status: built.** What turned out differently. The app now reads prerequisites and credit limits for every class from the catalog, which was planned for the minors; this step needed them to know what comes next and what earns no credit. Computer Science's seven electives are now three lists (four from ECS, one from math or statistics, two from either), so more finished classes count, like MAT 167. ECS 154B was removed from Computer Engineering's electives because the catalog excludes it. When a required class would earn no credit, like MAT 21A after MAT 17B, the plan leaves it out and says to ask the department. The Statistics department's lists of approved electives outside statistics block automated reading, so a person has to look those up.

**What:** you finished ECS 32A, so ECS 32B is next if your new major needs it. The same goes for every series: math, chemistry, physics, biology, statistics and languages.

**Today,** planning for Computer Science B.S.:

| You've finished | The app plans | It should |
| --- | --- | --- |
| ECS 32A, in Data Science | ECS 32B next | Right. Keep it, and add a test |
| ECS 32A, after switching your plan | ECS 36A next | ECS 32B (fixed by change 2) |
| CHE 2A and 2B | PHY 9A and 9B | One more science class, such as CHE 2C |
| CHE 2A, 2B and 2C | PHY 9A and 9B | No more. The catalog asks for three, and these are three |
| BIS 2A, 2B and 2C | PHY 9A, PHY 9B and CHE 2A | No more, for the same reason |

The science rows go wrong because `data/rules.v2.json` has only 6 of the science classes on the [Computer Science page](https://catalog.ucdavis.edu/departments-programs-degrees/computer-science-engineering/computer-science-bs/).

**Build:**

- For all 7 majors, compare every "choose" list with the catalog page and add the classes that are missing.
- When there's a choice, use finished classes first, then continue a series you've started, then start something new. This never makes the switch or graduation later.
- Say why on the class: "Next after ECS 32A."
- Never plan a class that gives no credit after one you've taken.
- **ECS 32 or ECS 36:** the Computer Science catalog page lists only ECS 36A, 36B and 36C. The app plans ECS 32A, 32B, 32C and 34 for students outside computing majors, because the catalog closes ECS 32B and 34 to CS majors and limits who can sign up for the 36 series. Keep that, with the label that asks students to confirm it.
- **If you've already finished ECS 36A,** the 36 series could let you apply in Fall 2027, two quarters sooner. Show it as something to ask the CS department, not as the plan, because Data Science majors may not get a seat.

**Done when:** every row in the table is right and has a test, and the same check passes for the other 6 majors.

## 4. Skip what the new major doesn't need

**What:** check a box to skip a class like STA 35A when your new major doesn't need it.

**Today:** this works. **Switch major** has a box for the STA 35 series, and Computer Science doesn't need it. **Don't rebuild it.** Make it work with the changes above:

- **Check all the new minors.** No box when the minor needs the class. If the minor's rule is `needs review`, say so next to the box.
- **Business minor and STA 35A:** it's skippable for Computer Science, but some Business classes need statistics. Say which ones, and that STA 35A isn't on their list.
- **Keep the boxes after you switch your plan,** until you say you're in the new major, so you can change your mind later.
- **Show what skipping does to the date.** If keeping a class makes the switch later, say by how much.
- A finished class can't be skipped. Its units and grade stay.

**Done when:** a Data Science student with a Business minor switches to Computer Science, skips the STA 35 series, remakes the plan, and it doesn't come back.

**Status: built.** What turned out differently. Kept classes almost never delay the switch, because the planner puts the prep classes first, so the page usually says you could apply "the same as if you skipped them all" and gives the delay for graduation instead. The line for a single class only shows when keeping it really moves the switch. When a skipped class needs another skipped class first, clearing its box brings both back. The note about statistics works for any minor, not just Business, and also shows on the minor's own page. The student under **Done means** is a test in [`tests/test_skip.py`](tests/test_skip.py).

## Done means

Add this made-up student as a test, and walk through it on the live app:

- **In:** Data Science. **Finished:** MAT 21A, ECS 32A and STA 35A. **Going to:** Computer Science B.S. with a Business minor.
- ECS 32B is in Winter 2027.
- The page says when the switch happens: apply in Spring 2028 or sooner.
- STA 35B and 35C can be skipped, and stay out.
- All 24 units of the Business minor are planned, with every prerequisite first and MGT 150 before 151.
- Major, minor and GE classes are mixed, no quarter goes over 16 units, and the plan reaches 180.
- It graduates by Spring 2030. If the minor's prerequisites make that impossible, the app says so and shows the soonest quarter.

Then tell the owner what's live, what's still `needs review`, and what a person has to look up.

## The owner decides

Use the default and keep going. List these in your final message.

- **More majors.** The app has full rules for 7. The other 118 have only prep lists, so it can't plan a switch to them. Default: leave them for later. **Since then:** Economics A.B., Mathematics B.S. and Psychology A.B. have full rules too, so 10 do and 115 have only prep lists.
- **Two minors at once.** Default: one.
- **College rules on blocked pages.** The four college pages on minors block automated reading. Default: keep the stricter rule, labeled `needs review`, until a person reads them.

## The 120 minors

From the 2026–27 catalog sitemap, December 23, 2026. **Bold** ones were in the app before this change; now all are.

Accounting; African American & African Studies; Aging & Adult Development; Agricultural Pest Management; Agricultural Systems & Environment; American Studies; Animal Science; Anthropology; Arab Studies; Arabic; Art History; Art Studio; Asian American Studies; Atmospheric Science; Avian Sciences; Biological Sciences; Biomedical Engineering; Business; Chemistry; Chicana/Chicano Studies; Chinese; Classical Civilization; Climate Science & Policy; Communication; Community Development; Community Nutrition; Comparative Literature; Computational Biology; **Computer Science**; Construction Engineering & Management; Contemporary Leadership; Data in Society; East Asian Studies; **Economics**; Education; Electrical Engineering; Energy Efficiency; Energy Policy; Energy Science & Technology; English; Environmental Geology; Environmental Horticulture; Environmental Policy Analysis & Planning; Environmental Toxicology; Evolution, Ecology & Biodiversity; Exercise Biology; Film Studies; Forensic Entomology; French; Fungal Biology & Ecology; Gender, Sexuality, & Women's Studies; Geographic Information Systems; Geographic Studies; Geology; Geophysics; German; Global Disease Biology; Global Studies; Greek; History; History & Philosophy of Science; Human Development; Human Physiology; Human Rights; Hydrology; India & South Asia Studies; Insect Biology; Insect Ecology & Evolution; International Agricultural Development; International Science Studies; Iran & Persian Studies; Italian; Japanese; Jewish Studies; Landscape Restoration; Latin; Latin American & Hemispheric Studies; Linguistics; Linguistics for Language Teachers; Luso-Brazilian Studies; Managerial Economics; Materials Science; **Mathematics**; Medical Humanities; Medical-Veterinary Entomology; Medieval & Early Modern Studies; Middle East/South Asia Studies; Museum Studies; Music; Native American Studies; Nematology; Neuroscience; Nutrition & Food; Nutrition Science; Oceanography; Philosophy; Physics; Plant Biology; Political Science; Precision Agriculture; Professional Writing; Psychology; Public Health Sciences; Quantitative Biology & Bioinformatics; Religious Studies; Russian; Science & Society; Sexuality Studies; Social Science Data Analysis & Visualization; Social, Ethnic & Gender Relations; Sociology; Soil Science; Spanish; **Statistics**; Sustainability in the Built Environment; Theatre & Dance; Viticulture & Enology; War-Peace Studies; Watershed Science; Wildlife, Fish & Conservation Biology.
