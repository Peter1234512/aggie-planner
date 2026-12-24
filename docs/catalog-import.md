# UC Davis General Catalog import

The planner works offline with the bundled [2026–27 factual index](../data/ucdavis.index.v2.json.gz). Each record links to its official page and includes a year and status. The underlying import ran on December 20, 2026, using the public [Courses A–Z index](https://catalog.ucdavis.edu/courses-subject-code/), [Degree Explorer](https://catalog.ucdavis.edu/degree-explorer/) and [catalog sitemap](https://catalog.ucdavis.edu/sitemap.xml).

## What the public index shows

The [exporter](../scripts/export_catalog_index.py) retains course codes, titles, unit ranges, effective quarters, source links, degree entries, group references and the coverage audit. It replaces campus prerequisite and credit wording with short review prompts across every course and all 1,932 nested revisions. A field stays empty only if it was empty in the import.

A prompt lists recognized course codes and may point out topics such as placement or permission. A grade appears only when an explicit minimum immediately follows a course code. These references can include alternatives, exclusions and older courses. Open the linked catalog page to check the actual rule, combination of courses, timing and grade conditions. The exporter does not infer eligibility or credit from a mention.

The public index has `format` set to `facts-index`. It uses factual subject and track names, shortens 82 group headings and supplies a brief admission warning for closed programs. It omits catalog descriptions and instructions. The original HTML and full-text import stay local.

## Reproduce the index

After [normal setup](../README.md), run these commands from the repository root in one shell. The [optional dependencies](../requirements-import.txt) enable the [HTML importer](../scripts/import_catalog.py) and its three parser tests. The exporter uses only the Python standard library.

```sh
.venv/bin/python -m pip install -r requirements-import.txt
cache="$(mktemp -d)"
.venv/bin/python scripts/import_catalog.py --cache "$cache" --out "$cache/first.json.gz"
.venv/bin/python scripts/import_catalog.py --cache "$cache" --offline --out "$cache/again.json.gz"
cmp "$cache/first.json.gz" "$cache/again.json.gz"
.venv/bin/python scripts/export_catalog_index.py --source "$cache/first.json.gz" --out "$cache/ucdavis.index.v2.json.gz"
cmp data/ucdavis.index.v2.json.gz "$cache/ucdavis.index.v2.json.gz"
```

A repeated offline build produced identical gzip bytes on the same Python and zlib installation. The second comparison can differ if the public catalog or compression tools have changed. For an exact historical replay, keep the original HTML cache locally. Use a fresh directory for a new import or retry an interrupted run with the same directory to resume.

The importer checks [crawl policy](https://catalog.ucdavis.edu/robots.txt), restricts paths to the public indices and detail pages, starts at most four page requests per second and never calls the catalog's search API. It stops on a different catalog year, failed requests or conflicting duplicate courses. A successful import replaces the requested output atomically.

## Use the full wording locally

After reviewing the new import, run the following in the same shell to install the optional private snapshot. Restart the backend to load it.

```sh
.venv/bin/python scripts/import_catalog.py --cache "$cache" --offline
```

The backend prefers `data/ucdavis.v2.json.gz` whenever that file exists. Move it outside the project and restart the backend to return to the public index. Keep this file and cached HTML out of releases.

To refresh the bundled index from a reviewed local snapshot, run the following commands. Review any changed counts and headings before updating the tests or publishing the index.

```sh
.venv/bin/python scripts/export_catalog_index.py
.venv/bin/python -m unittest tests.test_import -v
```

The tests check the shipped index and exercise a temporary installation without the optional file. When the local import is present, they also check that it generates the same index and preserves every prerequisite and credit restriction flag.

## What the snapshot contains

| Measure | Result |
| --- | ---: |
| Subject directories in Courses A–Z and the sitemap | 230 each, identical lists |
| Subject pages read | 230 |
| Course blocks on those pages | 10,386 |
| Distinct published course codes | 10,372 |
| Undergraduate codes numbered 001–199 | 5,602 |
| Records with listed prerequisites | 7,374 |
| Records with a credit restriction | 965 |
| Variable-unit records | 1,884, including 930 undergraduate |
| Zero-unit records | 33 |
| Courses with multiple printed versions | 952 |
| Courses with a published end of availability | 332 |
| Codes with reciprocal cross-listings | 612 |
| Degree pages read | 125 |
| Degree variants | 51 A.B., 72 B.S., 2 integrated B.S./M.S. |
| Distinct program titles | 110 |
| Program pages with linked coursework | 118 |
| Requirement table groups | 1,335 |
| Codes appearing in groups, including reciprocal cross-listings | 3,740 |

**Courses.** The [catalog's numbering guide](https://catalog.ucdavis.edu/about-courses/) defines the undergraduate range. The import retains other published levels and three 000-level MAT entries so previous records remain searchable. Fourteen MPM courses were also published on the PHR page with identical facts. Each has a single record with both sources. [Veterinary Clinical Rotation](https://catalog.ucdavis.edu/courses-subject-code/dvm/) explicitly withholds course listings. [Landscape Architecture](https://catalog.ucdavis.edu/courses-subject-code/lda/) redirects students to the LED subject. Neither page supplies course blocks. No private or unpublished data was inferred.

A course displays the latest printed revision within the catalog year and retains prior and future variants in `versions` when present. The `effectiveFrom` and `unavailableFrom` fields mark published term boundaries. A nonempty `creditLimit` flags a restriction to review. An empty `prerequisiteText` means no prerequisite text was listed for that version. It cannot establish unrestricted enrollment. For variable credit, `units` stores the lower bound, `maxUnits` the upper bound and `unitsText` the printed range. Confirm the actual earned units. Cross-listings are reciprocal links only. Four references lacked a matching code and four were one-way. These remain under `aliasReview`, with the pairs listed in the snapshot's `audit`. No transfer, repeat or unit equivalence is automatically awarded by this import.

**Degree entries.** Degree Explorer contained 117 distinct bachelor pages. Adding the eight additional bachelor pages in the sitemap captured Computer Science B.S., five individual-major entries and two legacy Plant Sciences majors. Degree Explorer also supplied three entries outside the sitemap's usual A.B. and B.S. suffixes, including the two integrated programs. Fourteen titles have separate A.B. and B.S. records. The five individual majors have distinct IDs to avoid collisions with standard majors. The published inventory includes [two](https://catalog.ucdavis.edu/departments-programs-degrees/plant-sciences/ecological-management-restoration-bs/) [legacy majors](https://catalog.ucdavis.edu/departments-programs-degrees/plant-sciences/environmental-horticulture-urban-forestry-bs/) closed to new students and [one suspended individual major](https://catalog.ucdavis.edu/departments-programs-degrees/individual-major/aes-bs/). Other programs still need current admission checks.

**Requirement references.** The importer scanned 336 tables in major requirement tabs. All 14,042 links in course-code cells resolved to catalog codes. The parser reads the full anchor target to preserve paired labs with abbreviated display text. It skips 369 links embedded in comments because those may describe exclusions, prerequisites or exceptions. Thirteen tables had no linked course cells. The five individual majors and two integrated programs have no linked requirement groups. Group labels derive from table and section headings. A group can include courses from different tracks or alternatives. Prose, ranges, selection counts, exceptions, prior approvals and unlinked legacy codes need separate interpretation.

The raw import marks every major and group for review. It verifies no petition or graduation route by itself. Only separately curated rules can establish modeled progress. The catalog import makes no claims about sections, instructors, seats or term availability. Confirm plans through the [Registrar's degree planning resources](https://registrar.ucdavis.edu/registration/plan) and [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder).

## Prerequisites and credit limits

[`scripts/import_prereqs.py`](../scripts/import_prereqs.py) reads the same cached pages and writes [`data/prereqs.v1.json.gz`](../data/prereqs.v1.json.gz): 3,716 undergraduate classes with a prerequisite and 364 with a credit limit, one rule per dated version. The catalog writes most rules one way: `;` means and, `or` means or, a comma inside parentheses means and, and "C- or better" is a minimum grade. [`backend/prereqs.py`](../backend/prereqs.py) reads those. Any other wording becomes a "check this in the catalog" rule that names the classes it mentions, never the catalog's sentence. Advice ("recommended") isn't a rule. Upper-division standing becomes 90 units and senior standing 135.

```bash
.venv/bin/python scripts/import_prereqs.py --cache "$cache"
```

The importer never saw the 170 rules already written by hand in this project. Compared with them on December 24, 2026, it agrees on every one it could read, apart from discontinued classes and a few alternatives the hand-written rules left out. Classes that aren't in the catalog anymore are dropped from a list of alternatives. Writing classes (UWP 001, 007, 101, 102, 104 and ENL 003) keep their own placement and exam rules.
