# How academic credit is counted

The credit engine in [backend/credits.py](../backend/credits.py) uses [version 3 of the local rules](../data/credits.v3.json), checked December 20, 2026. It works offline. Its inputs are the student's reported record and the chosen major. It has no access to campus records.

Each attempt, exam and external posting has its own line in the ledger. The line shows the net quarter units, decision, effective period and source. The original attempts remain in the saved draft. The planner builds a separate record with one active entry per course for checking requirements and prerequisites.

The progress card adds UC Davis units, posted outside coursework and posted exam units. It subtracts earned, additional in-progress and additional planned units from 180, with zero as the floor. The registration load can be larger than the new degree credit. For example, repeating a four-unit D+ in MAT 021A uses four units of schedule space and adds zero new degree units. Minimum grades, GE, residence and all other requirements still need their own checks.

## AP exam years and evidence

Use the year of the exam. UC Davis links duplicate-credit eligibility to that year in the [Registrar’s transfer FAQ](https://registrar.ucdavis.edu/records/transfer-credit). The [UC Davis archive](https://catalog.ucdavis.edu/academic-information-policies-regulations/academic-credit/ap-ib-charts-archive/) supplies the charts for the annual spring administrations.

| Spring exam | Chart used | Example of a difference that matters |
| --- | --- | --- |
| 2022 | [2022–23](https://local-resources.ucdavis.edu/local_resources/docs/APIBCharts/AP20222023.pdf) | Microeconomics and Macroeconomics disallow duplicate course credit. |
| 2023 | [2023–24](https://local-resources.ucdavis.edu/local_resources/docs/APIBCharts/AP20232024.pdf) | These economics exams permit duplicate credit. Calculus BC with a 3 can supply MAT 021A. |
| 2024 | [2024–25](https://local-resources.ucdavis.edu/local_resources/docs/APIBCharts/AP20242025.pdf) | A 3 on Calculus BC supplies eight units without a direct course match. |
| 2025 | [2025–26](https://local-resources.ucdavis.edu/local_resources/docs/APIBCharts/AP20252026.pdf) | The BC score of 5 includes a MAT 019A and MAT 019B option. |
| 2026 | [2026–27](https://local-resources.ucdavis.edu/local_resources/docs/APIBCharts/APCurrent.pdf) and [catalog table](https://catalog.ucdavis.edu/academic-information-policies-regulations/academic-credit/advanced-placement-ap-examinations/) | Computer Science A gives eight units and ECS 032A credit. Computer Science Principles gives eight units without a course match. |

The snapshot has 37 chart options, counting the two English exams separately. It handles scores 3–5 and records lower scores with zero units. Research and Seminar are two additional options for [entry-level writing](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/entry-level-writing/) at a score of 3 or higher. They have no automatic unit award in this snapshot. The engine withholds unsupported years and unrecognized awards. A qualifying score that isn't posted to the UC Davis record yet counts as *expected* credit: the plan uses it, labels it, and prerequisite checks that rely on it show as conditional, not met. AP Precalculus (first given May 2024) is listed with `"review": true` because this snapshot hasn't confirmed its UC Davis award. It earns no units or courses and shows as *needs review* with the chart link. A reported exam after UC admission needs verification of the dates and high school eligibility.

Enter a qualifying Calculus AB subscore from BC as a separate Calculus AB record for the exam year. The AB and BC awards share an eight-unit ceiling. English, studio art and physics each have separate eight-unit ceilings. The older charts also specify language limits. Repeated exams count once. The ledger shows the selected sequence and other eligible matches when the chart offers a choice. It favors matches in the selected curriculum. Confirm which alternative was actually posted before relying on the match.

For example, a posted 2026 Calculus AB score of 4 can supply MAT 021A toward Computer Science and support the MAT 021B continuation. It has no letter grade. The [Math Department](https://www.math.ucdavis.edu/undergrad/math_readiness) still requires readiness for a student choosing to enroll in MAT 021A. Outside the modeled calculus continuations, a specific minimum letter grade requires separate evidence. AP and IB award no ordinary GE credit. See the separate composition and writing checks.

## Grades, repeated work and limits

The [grading policy](https://catalog.ucdavis.edu/academic-information-policies-regulations/grades-grading/) governs the modeled repeat and GPA rules. A D-range grade can earn units and still fail a prerequisite. F, NP, W and an unresolved I supply no units. A P contributes units without GPA points. A completion with a blank grade records the student's claim of credit and asks for the grade before a letter threshold can be verified. The posting quarter stays attached to each graded attempt.

An eligible first repeat replaces prior letter-grade evidence for the first 16 repeated units. A course crossing that limit keeps both grades in the GPA. The engine records each attempt, counts degree credit once and flags a further repeat for dean approval. It also flags a P/NP repeat of letter-graded work. A withdrawal does not erase a prior grade. Confirm permanent incompletes, repeatable topics, course-specific repetition exceptions, a failed repeat after a passing grade and any transcript annotations with advising.

The [university unit limits](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/unit-requirements-limitations/) include 84 prior units for 192, 194H and 199 and a 15-unit internship maximum. The [course numbering guide](https://catalog.ucdavis.edu/about-courses/) describes the special-study limits. The model caps 099, 194H and 199 study credit at five combined units per term. Colleges can impose additional limits.

The engine checks catalog cross-listings, five reviewed groups of course variants and 48 courses with directional credit rules. For example, [MAT 067 after MAT 022A](https://catalog.ucdavis.edu/courses-subject-code/mat/) can add one unit. [STA 032 after STA 013](https://catalog.ucdavis.edu/courses-subject-code/sta/) can add two. [ECS 036A after ECS 032A](https://catalog.ucdavis.edu/courses-subject-code/ecs/) can add two. An unresolved matching catalog restriction or an earlier historical rule can withhold the affected units pending review. Future credits identify the 2026–27 projection in the ledger. The planner does not have an exhaustive historical catalog or every department’s repeat and overlap policy.

## Transfer, dual enrollment, IB and other postings

Enter the **quarter units actually posted** by UC Davis. Use the external record for non-UC work. A posted transfer or dual-enrollment course without an approved Davis match adds elective units only. A confirmed match supplies subject evidence and retains any reported letter grade for prerequisite checks. [The Registrar](https://registrar.ucdavis.edu/records/transfer-credit) describes course equivalency, [ASSIST](https://assist.org/), simultaneous enrollment and the department review process.

The [non-UC lower-division ceiling](https://www.ucdavis.edu/sites/default/files/upload/files/f17tip_unitlimits.pdf#page=2) is 105 quarter units. Excess subject evidence remains available. Approved upper-division matches and exam units stay outside this cap. The calculation treats unclassified transfer units as lower division until their level is established. Other posted credit appears in the outside-work subtotal. Automatic UC GPA includes UC Davis letter grades only. Other UC and UC Davis Continuing and Professional Education work that may affect the official UC GPA requires separate verification.

IB uses the posted unit amount and an explicitly approved course match, if present. A matching AP subject or equivalent flags possible duplication. Free-text labels cannot establish every AP, IB, A-Level or college-content overlap. Verify the official net award, any posted transfer GE designation and any special college exception. Never enter the same award as both an exam and a second outside posting.

## Local verification

Run `.venv/bin/python -B -m unittest tests.test_credits` from the repository root. The suite exercises each of the 39 verified options for all five supported exam years at scores 3, 4 and 5. It also checks unsupported inputs, duplicate exceptions, retakes, delayed grades, special study, transfer caps, cross-listing, projected units and immutability.
