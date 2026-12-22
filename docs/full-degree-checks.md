# Full-degree planner verification

This is an independent planning estimate for the 2026–27 UC Davis catalog. The example is fictional. Its AP scores, grades, status and term choices are reported inputs. No campus record was accessed.

## Reproduce the browser check

Start with the [isolated workspace instructions](../README.md#try-a-complete-workflow). Add a completed four-unit MAT 021A in Fall 2026 with a C−. Add a posted 2026 AP English Language and Composition exam with a score of 4. Leave first-year admission selected. Standing, advising and admission quarter are unconfirmed.

Compare Computer Science B.S. with Statistics B.S., Applied Statistics. Use a Winter 2027 start, Spring 2030 goal, 16 units per quarter, no summer, no breaks and no locks. Choose **Preparation first**. The route uses the economics domain and the default search budget.

| Check | Observed result |
| --- | --- |
| First quarter | MAT 021B, ECN 001A, ECN 001B and ECS 032A pass the modeled catalog prerequisites. Each occupies four units. |
| Timetable | The snapshot has complete meeting times only for MAT 021B among these four. The partial search keeps the other three on the degree plan. A returned section paired lecture A01 with discussion A01 under CRN 27944. A single-course search without filters finds 26 bundles. |
| Preparation | Fall 2027, after MAT 022A. This requires at least a 3.33 average on the remaining modeled preparation and at least C− in each required course. |
| Filing | Winter 2028 is the first modeled regular quarter after the grades post for this route. Verify the OASIS window, good standing, the preparation and applicable overall, major and upper-major GPAs, required peer advising, track and eligibility worksheets, and the academic plan. |
| Decision | Department and college review. No confirmed date. |
| Graduation | Spring 2030, conditional on grades, availability, writing clearance, residence and approval. The original C− gives a 1.7 UC GPA in this example. The GPA checks remain open until the record improves. |
| Unit ledger | Four UC Davis units and eight AP units give 12 earned. Zero in progress, 168 additional planned and zero short of 180 if completed. The 42 registrations have 42 separate course checks. |
| GE | MAT 021A completes quantitative literacy. The other 11 GE rows are projected. The allocation uses 16 arts and humanities units, 20 science and engineering units and 20 social sciences units against a 52-unit topical minimum. The English exam contributes no ordinary GE units. Its separate writing benefit does not establish permission for UWP 101. |

The [Statistics Department](https://statistics.ucdavis.edu/undergrad/advising/change-of-major/statistics) and [Registrar](https://registrar.ucdavis.edu/records/changes-major-minor) control the real filing process. The search proves this route's placement is the fastest for its chosen courses: no other order of them applies or graduates sooner under the modeled rules. It does not compare every possible substitute course.

### Correct the grade without replacing the saved plan

Change the grade to D+ in **My Courses**. The [2026–27 Mathematics rule](https://catalog.ucdavis.edu/courses-subject-code/mat/) requires C− or higher in MAT 021A or MAT 021AH, or B or higher in MAT 017A or MAT 019A. A missing grade requires evidence. A D+ alone fails the threshold.

The original grade edit leaves 12 earned units and invalidates the previous weekly result. The board retains the original registrations for correction. In this example 18 courses lose projected credit through their prerequisite chains, leaving 96 planned and 72 still needed. The GE allocation and checklists update from the reduced credit set. Applying the revised route adds a Winter 2027 retake, then Spring 2027 MAT 021B conditional on a C− or better. The retake adds no new degree units. Confirm placement and [repeat eligibility](https://registrar.ucdavis.edu/records/grades).

The revised best route projects Winter 2028 preparation, Spring 2028 filing and Spring 2030 completion. The decision remains open. The revised route has 43 registrations and the same 12 earned, zero in progress, 168 additional planned and zero outstanding against the unit minimum. This assumes successful grade replacement and the required preparation GPA. In the separate transfer UI test, a full posted Cal-GETC replaced the ordinary GE grid with the certification check. College writing, language evidence where required, AHI, residence and unit rules remained separate.

## Coverage and gaps

- [Degree routes and sources](routes.md) cover the seven modeled programs and selectable tracks. The other 118 of 125 catalog entries support discovery and reference checks. Their curriculum combinations, electives and petition rules need verification. Model coverage for one track or domain does not establish every alternate pathway.
- [GE and college rules](breadth.md) describe 6,290 dated versions of 5,602 undergraduate codes. Earlier work needs historical evidence. After Summer 2027, current rules and GE labels are projections. Two ambiguous GE records, individual transfer GE mappings, historical college enrollment and special residence cases need confirmation.
- [Credit rules](credits.md) cover 37 AP chart choices for 2022–2026 and two additional writing-only exams. Other exam years, outside awards, other-UC GPA, late postings, exceptional repeats and unapplied equivalencies require official evidence. Outside credit uses posted quarter units. Permission records are student-reported.
- [Registration](https://registrar.ucdavis.edu/faculty-staff/faculty/registration) depends on class level, passes and live restrictions. Courses with unresolved restrictions retain review flags. The CS department's [36-series guidance](https://cs.ucdavis.edu/majors) is narrower than some [catalog pass descriptions](https://catalog.ucdavis.edu/courses-subject-code/ecs/). Non-CS/CSE students need confirmation. A target major alone does not establish permission.
- [Section coverage](sections.md) includes 405 fully timed bundles for 51 distinct courses across three terms. There is no live seat feed and no complete ECS or EEC timetable. Summer and later meetings need official data. The planner can project a quarter without certifying the timetable.
- Automatic placement searches for the fastest order of the chosen courses: earliest application, then earliest graduation. It reports when it stops at the search limit. The balanced style uses a quick construction instead. Tests compare the solver with exhaustive enumeration on fixed and random cases. A search limit or missing rule is distinct from a proven scheduling conflict.

## Checks performed

- `make check` passed 142 Python tests, TypeScript checking and the optimized Next.js build. Repeating Python discovery with only the bundled catalog index available also passed 142 tests. The GE rebuild matched the stored gzip file byte for byte.
- `make benchmark` exercised weekly searches from three through eight courses. Seven- and eight-course fixtures correctly reported partial results at the 50,000-candidate cap.
- Both development and production browser checks used a separate SQLite file. They exercised record entry, posted AP credit, milestones, course reasons, GE, weekly bundles, grade edits, retake planning, reload and mobile transfer certification. No browser errors or warnings appeared in the observed production flow.
- The existing SQLite file passed a read-only integrity check. Each stored draft validated and recalculated in memory without migration writes. The original workspace is separate from the test record.
