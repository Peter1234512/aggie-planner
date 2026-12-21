# What counts as evidence

Aggie Course Planner is an independent aid for exploring the **2026–27 UC Davis catalog**. Its local data combines public catalog entries, a smaller set of manually modeled rules, departmental timetables and a separate fictional demo. The following checks explain why a course can appear in the catalog, a route and a weekly search with different levels of certainty.

## Catalog and requirement groups

The [General Catalog](https://catalog.ucdavis.edu/index.html), [Courses A–Z](https://catalog.ucdavis.edu/courses-subject-code/) and [Degree Explorer](https://catalog.ucdavis.edu/degree-explorer/) supply course and degree facts. The [snapshot](../data/ucdavis.index.v2.json.gz) records a source URL, year and status for each course and major. See the [import guide and audit](catalog-import.md) for commands, index reconciliation and exclusions.

- The import read all 230 subject pages and consolidated 10,386 listings into 10,372 distinct codes. Of these, 5,602 fall in the undergraduate 001–199 range. The DVM page withholds its rotations. The former LDA subject points to LED.
- The 125 bachelor’s degree entries span 110 titles. Fourteen titles offer both an A.B. and a B.S. The inventory includes two integrated B.S./M.S. programs and three closed or suspended entries. A listing alone does not establish that a student may enter the program.
- Of the 125 degree pages, 118 have explicit course references across 1,335 groups. Five individual majors and two integrated programs lack linked course groups. A reference can represent an alternative, elective or one part of a required combination. A course missing from the list may qualify through an elective range, substitution or exception.
- Course revisions can differ within a year. For example, the [ECS listings](https://catalog.ucdavis.edu/courses-subject-code/ecs/) describe Fall 2026 versions of ECS 036B and 036C with discussions, followed by Winter 2027 versions with labs. Check the effective term and all required components before planning around a revision.

## Petition and graduation checks

Seven degree entries have selected rules modeled. They cover Computer Science B.S., Computer Science & Engineering B.S., Computer Engineering B.S., Electrical Engineering B.S., Statistics A.B., all four tracks of Statistics B.S. and the Foundations track of Data Science B.S. The other **118 entries need rule review**. This count describes automatic planning coverage. It is independent of the number of pages with linked course groups.

[Route scope and sources](routes.md) give each program’s modeled groups and exclusions. The planner combines the [original structured course records](../data/catalog.v1.json) with [supplemental course and program rules](../data/rules.v2.json). The original 32 course records and 117 supplemental expressions cover 142 distinct codes after overlap. Some explicitly require human review. The public index points to official prerequisites. An optional local import includes their full wording. Unparsed prerequisite text cannot establish eligibility.

| Question | What the planner can show | What still needs confirmation |
| --- | --- | --- |
| Do I need a petition? | Staying in the current major needs no change petition. Comparisons show the modeled courses, grade and GPA checks, timing, advising and approval steps for a target. | Confirm the applicable admission pathway, departmental rules, lottery or transfer conditions. Follow the [Registrar’s change-of-major process](https://registrar.ucdavis.edu/records/changes-major-minor). |
| What could count toward graduation? | Completed coursework, conditional projections, remaining choices and manual checks are shown separately for the major, college and university. | Check track and elective combinations, credit limits and [college requirements](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/). The [180-unit minimum](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/unit-requirements-limitations/) is only one of the [university requirements](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/). |
| Can I rely on a projected date? | The four milestones separate preparation and grade posting, a filing window, the decision process, and conditional degree completion. | Future grades, enrollment restrictions, published offerings, exceptions, advising and approvals can move those dates. The 24-quarter horizon reuses one catalog snapshot. Check your applicable catalog rights. |

### How course credit is counted

An entry marked completed records the student’s claim of credit. A missing grade cannot establish a minimum letter grade. Courses in progress and earlier planned courses remain conditional. Same-quarter credit counts toward a prerequisite only when the expression explicitly allows concurrency. For example, [CHE 004A](https://catalog.ucdavis.edu/courses-subject-code/che/) can pair with MAT 021A in the same quarter. The CHE 001 preparation route requires an earlier qualifying grade. Chemistry placement needs confirmation.

The API preserves repeated attempts across distinct quarters and rejects duplicate records for the same course and term. A repeatable grade allows one planned retake. The [credit engine](credits.md) determines the net units of each posting. The [GE and college rules](breadth.md) allocate the credit across separate checklists. Each modeled choice group counts a course once and gives priority to earned evidence. The same credit can contribute to a major group and the university unit total. Cross-listings and known overlapping-credit rules can reduce counted units or trigger review. Confirm the actual units of variable-credit courses. Transfer and substitution notes award no automatic credit. The app cannot resolve every course exclusion, repeat or transcript conversion. Check [uAchieve](https://registrar.ucdavis.edu/registration/plan/uachieve-students) with an advisor.

## Weekly meetings and instructors

The [published section snapshot](../data/sections.v2.json) includes 418 CRNs across 59 courses. It covers selected departmental records in Fall 2026, Winter 2027 and Spring 2027. Thirteen bundles lack required timing details, leaving 405 usable bundles across 51 courses. Introductory ECS and complete EEC schedules are gaps. A missing listing means the local snapshot cannot confirm an offering. Use [Class Search](https://registrar.ucdavis.edu/registration/schedule/class-search) to check availability and [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder) to register.

An instructor pin restricts the eligible bundles. Preference for documented grading policies only changes ordering among schedules that meet all hard constraints. The [instructor evidence file](../data/professors.v2.json) has ten course and term records for nine instructors. Each points to a primary document and gives the document sample size. Three entries include a published grading policy. For instance, [Benjamin Morris’s MAT 021B policy](https://www.math.ucdavis.edu/~morris/21B/) covers Fall 2019. Its presence beside a later offering does not guarantee the same assessment or curve.

Among 86 instructor labels, 46 have direct Rate My Professors links, 29 are uncertain and 11 have no verified match. The app uses no scraped reviews, student ratings or invented summaries. Automated review analysis needs an authorized feed or explicit permission. No verified historical grade distributions with matching course, instructor, term and sample size were obtained. An average alone cannot establish a curve. The [section and instructor audit](sections.md) lists the public department schedules, evidence links and remaining authorization gaps.

## Fictional data and upgrades

[Jamie Lee’s record](../data/demo.v1.json) and [sample meetings](../data/sections.v1.json) power the opt-in demo. The demo uses fictional rooms and times for practicing scheduling. It skips personal prerequisite checks. The public catalog and professor directory remain available for reference. An edited legacy demo can also be recovered separately. Neither workspace contributes courses to the personal draft. See [drafts, upgrades and reset](../README.md#drafts-upgrades-and-reset) for the migration behavior.
