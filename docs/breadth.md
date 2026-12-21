# General education and graduation checks

The [breadth evaluator](../backend/breadth.py) applies the 2026–27 UC Davis rules to the selected degree and the credit ledger's individual course records. Its output is a planning estimate. Confirm degree clearance with the college and [the Registrar](https://registrar.ucdavis.edu/registration/plan).

## Term-specific course evidence

The [offline GE index](../data/ge.v3.json.gz) comes from the [UC Davis General Catalog](https://catalog.ucdavis.edu/courses-subject-code/). The source cache was collected on December 20, 2026. The importer checks all undergraduate codes, effective terms and retirements against the [catalog index](../data/ucdavis.index.v2.json.gz).

| Check | Result |
| --- | ---: |
| Subject pages in the cache | 230 |
| Undergraduate course codes numbered 001–199 | 5,602 |
| Course versions | 6,290 |
| Codes with at least one GE designation in any version | 4,184 |
| Codes whose designations change between printed versions | 106 |
| Codes with unresolved GE text | 2 |

Each version stores its designation codes and flags for a listed prerequisite, enrollment restriction or credit limit. The subject-page college labels identify 16 Engineering subjects for the GPA check. The index contains no course descriptions. The official subject URL is attached to the corresponding course in the main catalog. A change takes effect [in the term specified by the catalog](https://catalog.ucdavis.edu/about-courses/). For example, [AHI 178B](https://catalog.ucdavis.edu/courses-subject-code/ahi/) carries writing experience in Winter 2027. In Spring 2027 it gains world cultures and loses writing experience.

The evaluator checks dated work from Fall 2026 through Summer 2027. Earlier coursework, undated history and completed courses outside that window require the original GE record. A later plan projects the last published designations and reports that assumption. Published effective and retirement boundaries still apply. A term with no applicable course version earns no modeled GE. A catalog designation gives no evidence of a class meeting, seat or term offering.

For [HDE 133V](https://catalog.ucdavis.edu/courses-subject-code/hde/) the initial version's unfamiliar DL label stays under review. Its explicit social sciences and writing designations remain available. The [MGT 001](https://catalog.ucdavis.edu/courses-subject-code/mgt/) GE field describes an enrollment restriction and supplies no recognizable designation. The importer recognizes complete subject names where an abbreviation is missing a letter or closing parenthesis.

## Allocation and overlap

The [GE requirements](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/general-education-ge-requirements/) and [Davis regulations 521 and 522](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/) establish the following checks.

| Component | Modeled test |
| --- | --- |
| Topical breadth | 52 units across arts and humanities, science and engineering, and social sciences. Each contributes 12–20 units. |
| English composition | 8 units or equivalent through the college's writing checks. Courses used for composition leave both other GE pools. |
| Writing and oral skills | 6 units of writing experience plus 3 units of oral skills or additional writing experience. |
| Visual literacy | 3 units |
| Civic and cultural literacy | 3 units each in American cultures, governance and history, domestic diversity, and world cultures |
| Quantitative and scientific literacies | 3 units each |

The ledger removes repeated or overlapping units first. Each eligible major course may also fill one topical area and one core literacy. The allocator explores whole-course assignments separately in the two pools. For each vector of capped units, it retains the assignment with the most earned credit. It then maximizes useful units across the plan. Excess over a slot's cap cannot spill into another slot. Breadth and its three area rows describe the same coursework and should never be added together. The separate composition rows account for eight of the 35 core units. Blocked courses are removed before the final credit audit.

For example, AHI 001A can serve visual literacy or world cultures. If AHI 121 is also present and prior writing clearance is unknown, the pair can satisfy both visual literacy and world cultures. The allocation can change after a course is added, moved or removed. The suggestion engine chooses courses to close the remaining gaps. This selection is a heuristic and does not prove that the course set is the shortest possible.

## Writing, exams and transfer work

[Entry-level writing](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/entry-level-writing/) is checked separately from college composition. Recorded clearance, eligible approved pre-entry composition coursework, supported posted AP scores and the specified UC Davis writing pathways supply evidence. A qualifying UWP 007 variant or supported paired workshop requires at least C. Unknown placement makes a suggested UWP 007 conditional. Confirm the placement path before registering. For work after matriculation the planner checks that ELWR preceded writing experience. It honors the exemption for work before matriculation in the regulation effective September 1, 2026. It asks for the admission or clearance evidence needed when timing cannot be established.

Posted AP English scores of 3 can satisfy ELWR. A 4 or 5 can also satisfy one [lower-division composition course](https://writingcenter.ucdavis.edu/english-composition-pathway). Posted AP Seminar and Research scores of 3 or more count as ELWR evidence. AP and IB credit never enters the ordinary topical or core allocation. A posted [AP United States History equivalent](https://catalog.ucdavis.edu/academic-information-policies-regulations/academic-credit/advanced-placement-ap-examinations/) is checked separately against [American History and Institutions](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/american-history-institutions-requirement/). The planner accepts reported prior AHI clearance or a listed AHI course. A modern U.S. Government AP exam or an ACGH designation alone does not satisfy this check.

Full, posted IGETC or Cal-GETC exempts transfer students from GE that can be met in lower division. A partial or unposted certificate keeps the ordinary checklist open. The [Letters & Science transfer guidance](https://lettersandscience.ucdavis.edu/degree-requirements/igetc) also recognizes IGETC for an eligible dual-enrollment student and for lower composition. Both certificates can satisfy the Letters & Science B.S. natural science area. For an A.B., IGETC satisfies language. Cal-GETC needs the optional UC Language Other Than English certification. AHI, senior residence, upper writing and actual units remain independent. Other college-specific transfer writing equivalencies require confirmation. An external course equivalency alone does not establish a college GE designation. Obtain the college's GE evaluation.

## College and campus coverage

The evaluator selects a college using each of the 125 published undergraduate degree records. A listed course can satisfy a check only under the selected program's rules. A college check under review keeps missing evidence visible.

| Source | Coverage and limits |
| --- | --- |
| [Letters & Science](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/letters-science/) | 64 upper-division units, 27 upper units in residence including 18 in the major, the B.S. 90-unit natural sciences and mathematics list, selected AP area credit and a 10-unit special-study cap. Includes A.B. language sequences and exams, lower composition and upper writing after 84 units. Confirm historical college registration, other approved languages, special writing alternatives, GPA details, the 200-unit plan and permission after 225 units. |
| [Engineering](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/engineering/) | Uses approved writing options referenced by the selected major and the [CS department's list](https://cs.ucdavis.edu/majors). Plans for C− or higher. Confirm P grades, engineering GPA, restricted courses and catalog rights for the graduation year or preceding year. Engineering imposes no separate blanket 64-unit minimum. |
| [Biological Sciences](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/biological-sciences/) | 64 upper-division units and a composition pair including upper writing. Check graduate substitutions, special study standing, limited units and the exam alternative with the college. |
| [Agricultural & Environmental Sciences](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/agricultural-environmental-sciences/) | 54 upper-division units and a writing or writing-plus-oral pair. Confirm graduate credit, college registration in the final 45, internship limits, alternatives by exam and major-specific restrictions. |
| [Other college requirements](https://catalog.ucdavis.edu/undergraduate-education/college-degree-requirements/) | The Graduate School of Management program and unenumerated requirements need a program-specific review. No imported requirement heading by itself verifies a graduation route. |
| [Senior residence](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/senior-residence-requirements/) | Three quarters of residence and 35 UC Davis units among the final 45. A summer with a course of at least two units contributes half a quarter. The app represents one summer per year. Supply separate session evidence and confirm study abroad, extension, missing dates and mixed-campus boundaries. |
| [Scholarship](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/scholarship-requirement/) | The recorded UC GPA is checked against 2.000. Repeat-adjusted, unit-weighted letter grades support separate Engineering, major and upper-major checks. Confirm missing grades, other UC campuses, final major course selection and exceptions. The main degree audit checks the separate 180-unit minimum. |

The Letters & Science composition check uses 84 prior units. The planner schedules upper-division UWP 101, 102 and 104 courses after at least 90 units for class standing. Verify standing against the selected course, college and [University Writing Program](https://uwp.ucdavis.edu/frequently-asked-questions). Approved substitutions and exceptions require advising. The foreign-language course suggestion starts with Spanish only when no other sequence is in progress. Check placement and prior language credit first.

GE and free elective suggestions draw from stable courses without listed prerequisites, enrollment restrictions or credit limits. Writing and language suggestions carry their own clearance conditions. Swaps preserve the proposed category and minimum unit contribution. Recheck quarter availability and the full audit after a swap. Approved external GE allocations, school-specific exceptions, combinations outside the supported rules and future catalog changes can all change the estimate.

## Rebuild and verify

Follow the [catalog import instructions](catalog-import.md) to prepare a complete cache from the same catalog edition. In the same shell, from the repository root, run the following commands. The GE importer itself performs no network requests.

```sh
.venv/bin/python -m pip install -r requirements-import.txt
.venv/bin/python scripts/import_ge.py --cache "$cache" --out "$cache/ge.v3.json.gz"
cmp "$cache/ge.v3.json.gz" data/ge.v3.json.gz
.venv/bin/python -m unittest tests.test_breadth -v
```

To install a reviewed update, omit the output option. For a new catalog snapshot, use `--reference` to point at its matching index. The import stops if the subject count, code inventory, revision dates, status boundaries or catalog year differ. The tests also compare the allocator with exhaustive search on small examples.
