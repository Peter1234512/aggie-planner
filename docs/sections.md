# Sections and instructor evidence

This local snapshot was checked on December 20, 2026 for the 2026–27 catalog year. The Math sections were checked again on December 24, 2026, and one that the department took off its page (MAT 019B, CRN 27924) was removed. A published CRN establishes a departmental listing for that term. It cannot establish an open seat, registration priority, personal eligibility, or future availability. Check [Class Search](https://registrar.ucdavis.edu/registration/schedule/class-search) and [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder) before enrolling.

| Quarter | Courses listed | Courses with usable times | Public CRNs | Usable bundles | Incomplete |
|---|---:|---:|---:|---:|---:|
| Fall 2026 | 32 | 31 | 198 | 196 | 2 |
| Winter 2027 | 47 | 43 | 203 | 198 | 5 |
| Spring 2027 | 10 | 6 | 16 | 10 | 6 |

The snapshot has 417 CRNs across 59 distinct courses. Of those, 404 bundles covering 51 distinct courses have complete meeting times. Of those, 128 bundles for ECI 189C, MAT 012, MAT 017A, MAT 019A, MAT 021A and MAT 127A can be browsed but require manual prerequisite or placement review. The remaining 276 timed bundles still depend on the student’s own prerequisites and time constraints. Subjects are MAT, EDU, ENG, ECI, EEC and ECS. **No complete ECS or EEC schedules are included.** The public registrar search was inaccessible to this importer. The department's [CS course schedule](https://cs.ucdavis.edu/course-schedule) is tentative. Introductory CS, statistics, physics and other missing subjects need a permitted term-specific source with section and component details. Later terms have no included sections. The fictional version 1 data stays in the opt-in demo.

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

The snapshot has 86 named instructor labels. Of those, 46 have direct Rate My Professors links matched by school, department and name. Another 29 have ambiguous aliases, duplicate profiles or partial names, and 11 have no verified match. The latter two groups get a RateMyProfessors search link for the name at UC Davis, not a profile link. The department timetable supplies each listing. Match IDs were checked manually against public search result titles and school/department labels. A profile link does not validate a review. No reviews, scores, student reports or rating summaries were collected. Automated review ingestion would require an authorized feed or explicit permission.

Each evidence record stores its course, term, source and number of primary documents. A sample of one document does not represent one student. The three published grading policies are [Benjamin Morris, MAT 021B, Fall 2019](https://www.math.ucdavis.edu/~morris/21B/), [Janko Gravner, MAT 108, Fall 2026](https://www.math.ucdavis.edu/~gravner/MAT108/) and [Janko Gravner, MAT 135B, Winter 2023](https://www.math.ucdavis.edu/~gravner/MAT135B/). Some instructor pages change in place between quarters. Verify that the page still shows the cited term. Published grade bands describe only their stated term. No authorized public same-course, same-instructor historical grade distributions with sample counts were verified. [UC Davis Enrollment Management Analytics](https://enrollmentmanagement.ucdavis.edu/analytics/data-requests) describes the data request process. No request was submitted.

The optional policy sort compares the **number of courses with a documented policy for the same instructor and course**, including earlier terms. It then uses the ordinary time score and stable ID ordering. It has no opinion about difficulty, generosity or future grading. With confirmed MAT 021A credit, try Winter 2027 MAT 021B. All 26 options stay eligible before time blocks. With equal time weights and no blocks, the ordinary ordering starts with Melissa Zhang and the policy-first ordering starts with Benjamin Morris. The linked source is explicitly historical. Declared instructor identity is independent of whether a third-party profile could be matched.
