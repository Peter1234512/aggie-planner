# Sections and instructor evidence

This local snapshot was checked on December 20, 2026 for the 2026–27 catalog year. The Math sections were checked again on December 24, 2026, and one that the department took off its page (MAT 019B, CRN 27924) was removed. A published CRN establishes a departmental listing for that term. It cannot establish an open seat, registration priority, personal eligibility, or future availability. Check [Class Search](https://registrar.ucdavis.edu/registration/schedule/class-search) and [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder) before enrolling.

| Quarter | Courses listed | Courses with usable times | Public CRNs | Usable bundles | Incomplete |
|---|---:|---:|---:|---:|---:|
| Fall 2026 | 32 | 31 | 198 | 196 | 2 |
| Winter 2027 | 69 | 65 | 280 | 275 | 5 |
| Spring 2027 | 10 | 6 | 16 | 10 | 6 |

The snapshot has 494 CRNs across 81 distinct courses. Of those, 481 bundles covering 73 distinct courses have complete meeting times. Of those, 142 bundles for ECI 189C, MAT 012, MAT 017A, MAT 019A, MAT 021A, MAT 127A and STA 013 can be browsed but require manual prerequisite or placement review. The remaining 339 timed bundles still depend on the student’s own prerequisites and time constraints. Subjects are MAT, STA (Winter 2027 only), EDU, ENG, ECI, EEC and ECS. **No complete ECS or EEC schedules are included.** The Registrar's Class Search turns programs away, so its times come from [pages a person saves](#add-a-subject-from-class-search). The department's [CS course schedule](https://cs.ucdavis.edu/course-schedule) is tentative. Introductory CS, physics and other missing subjects can be added the same way. Later terms have no included sections. The fictional version 1 data stays in the opt-in demo.

## Paste class times into your own plan

**Weekly schedule** has **Get class times** for each quarter. It's open while a class has no times, and closed after that. It lists every class planned for the quarter, with or without times. The list is always the plan as it is now, also when the plan changes in another tab (`planner_app/device.py`), and it says which classes are only holding a GE spot. The student searches them on Class Search, copies the whole results page and pastes it. `backend/class_search.py` reads the text; nothing contacts the site.

- Only classes in that quarter of the plan are kept, in the student's own plan. The shared snapshot below doesn't change.
- Each section keeps its CRN, its teacher and the day it was copied. Its source is Class Search.
- Pasted sections take the place of the ones we had for that class. When the CRN is one we know from a department's page, the teacher's full name stays, and so do the room and meeting type if the time is the same. Sections the student typed in stay too.
- The meeting type follows the same rules as the importer below. The weekly hours are in [activities.v1.json.gz](../data/activities.v1.json.gz), from the General Catalog's subject pages (4,659 undergraduate classes, read December 24, 2026). Classes with a choice or a range of hours are left out. To rebuild it: `.venv/bin/python -m scripts.import_activities --cache FOLDER`, which needs `requirements-import.txt`.
- The app says so when the copied page is for another quarter, when a class wasn't on it, when it has no weekday time or no CRN, and when only part of the page was copied. Chrome copies the quarter that was picked. If a browser doesn't, the app asks the student to check it.
- Tried with the text Chrome copies from a saved results page: all 181 rows were read, and the Statistics sections were identical to the imported ones. Other browsers and the **multi course search** list haven't been checked on the live site, so they need review.

## Add a subject from Class Search

[Class Search](https://registrar-apps.ucdavis.edu/courses/search/index.cfm) is public and has every subject, but it blocks programs. The app never contacts it and doesn't try to get around the block. A person saves the page instead:

1. Open Class Search, pick the quarter and one **Subject Area**, change nothing else, and press **Search**.
2. Save the results page from the browser (Ctrl+S, or Cmd+S on a Mac). Don't save pages from Schedule Builder: they can show a student's name and ID.
3. Run the importer with the quarter you picked, the files and the day you saved them.

```sh
.venv/bin/python -m scripts.import_class_search "Winter 2027" sta.html ecs.html --saved 2026-12-24
.venv/bin/python -m unittest tests.test_class_search tests.test_sections tests.test_ratings
```

Saved pages stay out of the repository. What the importer does and doesn't know:

- **Quarter:** the saved page doesn't say which quarter was picked, so it's typed in. The STA page was requested as Winter 2027. On December 24, 2026 more than half of its sections had no open seats and 43 had a waitlist, so it's a quarter with registration open, and it lists the second class of A-B-C series such as STA 200B and 231B.
- **Type of meeting:** the list doesn't say lecture, discussion or lab. The importer compares each meeting's weekly time with the "Learning Activities" hours in the [General Catalog](https://catalog.ucdavis.edu/courses-subject-code/sta/). When two types have the same hours, the lecture is the meeting that A01, A02, A03 and so on all share. When that doesn't settle it, the type stays "Class". Checked against the 745 Math meetings whose type the department prints: 677 got the same type, 68 stayed "Class" and none got a different one.
- **Rooms** aren't in the list. The app says "Room not listed" in the table and leaves the room out of calendar files.
- **Teachers** are printed as a last name and an initial. "Farris, A" becomes "A. Farris". See [below](#what-a-professor-comparison-means) for their links.
- **Left out:** rows without a public CRN (independent study and similar; their courses are remembered, so the app doesn't call them "not offered"), graduate courses, and Saturday meetings, which the week can't show.
- **Overlap with a department's own list:** the department's entry stays, with its rooms and full names, when the times match. Otherwise Class Search replaces it, and the importer prints each difference. `scripts/import_sections.py` keeps the Class Search sections when it rebuilds the rest.

## Rebuild or audit

The app loads [sections.v2.json](../data/sections.v2.json) and [professors.v2.json](../data/professors.v2.json) offline. To refresh, run the following from the repository root. Review the output before replacing the snapshot. Changes to source pages can change counts.

```sh
.venv/bin/python scripts/import_sections.py --output /tmp/sections.candidate.json
diff -u data/sections.v2.json /tmp/sections.candidate.json
.venv/bin/python -m unittest tests.test_sections tests.test_solver
```

For reproducible input, save the department's [Fall 2026](https://www.math.ucdavis.edu/undergrad/courses/current-course-offerings?term=202610) and [Winter 2027](https://www.math.ucdavis.edu/undergrad/courses/current-course-offerings?term=202701) HTML in one directory as `202610.html` and `202701.html`. Pass `--offline /path/to/directory` to the script. Omitting `--output` writes to `data/sections.v2.json`. The exporter accepts only the listed term headings. Inspect the meeting rows and compare against the [catalog's learning activities](https://catalog.ucdavis.edu/courses-subject-code/) before accepting a refresh. Update coverage assertions if the public snapshot changes.

- **Mathematics** uses each numeric CRN as one indivisible option. Subsequent time rows belong to that CRN, including both weekly meetings for some discussions. The importer excludes canceled rows and missing CRNs. It keeps a blank display spacer separate from an explicit TBA. A missing time for MAT 111's paper/discussion component makes that course incomplete. The [annual math schedule](https://www.math.ucdavis.edu/courses/academic-schedule) alone is insufficient to establish precise Spring sections.
- **Education** uses a hand-checked selection from the [Winter PDF](https://education.ucdavis.edu/sites/main/files/file-attachments/undergrad_202701_schedule_1.pdf) and [Spring PDF](https://education.ucdavis.edu/sites/main/files/file-attachments/undergrad_202703_schedule_0.pdf), transcribed in the importer. EDU 119 combines a shared lecture with one of two discussions. Unscheduled fieldwork for EDU 081, 100, 130, 181 and 183 leaves the corresponding bundles incomplete. Honors-only, withheld or ambiguous CRNs are omitted. Surnames remain as printed, which is insufficient to match external profiles.
- **Engineering** uses the [Student Startup Center](https://startup.ucdavis.edu/courses/) announcements for ENG 008 and ECI 189C. The CRN identifies these options because separate section letters were absent. [EEC 189L](https://ece.ucdavis.edu/special-topics) lacks the lab weekday and [ECS 189G](https://cs.ucdavis.edu/course-special-topics) lacks a published time in the accessible announcement. Both remain incomplete. Recheck these manually maintained rows when updating the snapshot.

The scheduler excludes incomplete and unknown-time options before ranking. An unknown room or instructor is displayed as TBA and does not change known meeting times. Pinning an instructor keeps only that person's bundles for the course and term. A missing match reports missing data. An instructor cannot override prerequisites or a time collision.

## What a professor comparison means

The snapshot has 104 named instructor labels. Of those, 46 have direct Rate My Professors links matched by school, department and name. Another 47 have ambiguous aliases, duplicate profiles or partial names, and 11 have no verified match. The latter two groups never get a checked profile link. 14 of the 47 get a likely match, and the rest get a RateMyProfessors search link for the name at UC Davis.

**Likely matches need review.** Class Search gives only "A. Farris", so nobody's identity is confirmed. On December 24, 2026, public search result titles showed one UC Davis page for that last name and initial, listed under Statistics, for 11 of the 18 Statistics instructors. Three more (Lingfei Cui, Qijia Jiang and Wolfgang Polonik) are listed under Mathematics. The link shows the full name, and its note says to check it's the same person. Jairo Fúquene Patiño's page there says "Jairo Patino". A. Kim, M. Pouokam and X. Tai have more than one page and Z. Quan has none that we found, so they get the search link.
 The department timetable supplies each listing. Match IDs were checked manually against public search result titles and school/department labels. A profile link does not validate a review. No reviews, scores, student reports or rating summaries were collected. Automated review ingestion would require an authorized feed or explicit permission.

Each evidence record stores its course, term, source and number of primary documents. A sample of one document does not represent one student. The three published grading policies are [Benjamin Morris, MAT 021B, Fall 2019](https://www.math.ucdavis.edu/~morris/21B/), [Janko Gravner, MAT 108, Fall 2026](https://www.math.ucdavis.edu/~gravner/MAT108/) and [Janko Gravner, MAT 135B, Winter 2023](https://www.math.ucdavis.edu/~gravner/MAT135B/). Some instructor pages change in place between quarters. Verify that the page still shows the cited term. Published grade bands describe only their stated term. No authorized public same-course, same-instructor historical grade distributions with sample counts were verified. [UC Davis Enrollment Management Analytics](https://enrollmentmanagement.ucdavis.edu/analytics/data-requests) describes the data request process. No request was submitted.

The optional policy sort compares the **number of courses with a documented policy for the same instructor and course**, including earlier terms. It then uses the ordinary time score and stable ID ordering. It has no opinion about difficulty, generosity or future grading. With confirmed MAT 021A credit, try Winter 2027 MAT 021B. All 26 options stay eligible before time blocks. With equal time weights and no blocks, the ordinary ordering starts with Melissa Zhang and the policy-first ordering starts with Benjamin Morris. The linked source is explicitly historical. Declared instructor identity is independent of whether a third-party profile could be matched.
