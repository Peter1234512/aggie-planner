"""Rebuild the local UC Davis General Catalog snapshot from public HTML only."""

import argparse
import collections
import concurrent.futures
import gzip
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

import httpx
from lxml import html

BASE = "https://catalog.ucdavis.edu"
AGENT = "AggieCoursePlanner/2.0 (educational local course index)"
YEAR = "2026–27"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "ucdavis.v2.json.gz"
SUBJECTS = "/courses-subject-code/"
DEGREES = "/degree-explorer/"
PROGRAMS = "/departments-programs-degrees/"


def normalized(value):
    return " ".join(value.replace("\u200b", "").split())


def text(element):
    return normalized(element.text_content()) if element is not None else ""


def cache_file(cache, path):
    if path in ("/robots.txt", "/sitemap.xml"):
        return cache / path[1:]
    if path == SUBJECTS:
        return cache / "subjectindex.html"
    if path == DEGREES:
        return cache / "degrees.html"
    if not re.fullmatch(r"/(?:departments-programs-degrees/[a-z0-9-]+|courses-subject-code)/[a-z0-9-]+/", path):
        raise ValueError(f"Unexpected catalog path: {path}")
    return cache / (path.strip("/").replace("/", "__") + ".html")


class Source:
    """Select one consistent cache directory per import. Never follow off-site links."""

    def __init__(self, cache, offline):
        self.cache = cache
        self.offline = offline
        self.lock = threading.Lock()
        self.previous = 0.0
        self.client = httpx.Client(base_url=BASE, timeout=35.0, headers={"User-Agent": AGENT})
        self.policy = RobotFileParser()
        self.policy.parse(self.read("/robots.txt").splitlines())

    def read(self, path):
        dest = cache_file(self.cache, path)
        if path != "/robots.txt" and not self.policy.can_fetch(AGENT, BASE + path):
            raise ValueError(f"Crawl policy disallows {path}")
        if dest.is_file():
            content = dest.read_text(encoding="utf-8")
            if path.endswith("/") and "2026-2027 General Catalog" not in content:
                raise ValueError(f"Unexpected cached catalog year at {path}")
            return content
        if self.offline:
            raise FileNotFoundError(dest)
        for attempt in range(4):
            with self.lock:
                # Even the parallel fetches start at most four requests a second.
                time.sleep(max(0, 0.25 - (time.monotonic() - self.previous)))
                self.previous = time.monotonic()
            try:
                response = self.client.get(path)
                if response.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                    retry = response.headers.get("retry-after", "")
                    time.sleep(max(2 ** (attempt + 1), int(retry) if retry.isdecimal() else 0))
                    continue
                response.raise_for_status()
            except httpx.TransportError:
                if attempt == 3:
                    raise
                time.sleep(2 ** (attempt + 1))
                continue
            content = response.content.decode("utf-8")
            if path.endswith("/") and "2026-2027 General Catalog" not in content:
                raise ValueError(f"Catalog year or page unavailable at {path}")
            dest.write_text(content, encoding="utf-8")
            return content

    def fetch(self, paths):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(self.read, p): p for p in paths}
            errors = []
            for i, task in enumerate(concurrent.futures.as_completed(futures), 1):
                try:
                    task.result()
                except Exception as e:
                    errors.append(f"{futures[task]} — {e}")
                    print(errors[-1], flush=True)
                if i % 25 == 0 or i == len(paths):
                    print(f"{i}/{len(paths)} catalog pages checked", flush=True)
            if errors:
                raise RuntimeError("Incomplete source cache. Retry with the same directory.\n" + "\n".join(errors))


def indices(source):
    xml = ElementTree.fromstring(source.read("/sitemap.xml"))
    urls = {urlparse(node.text).path for node in xml.findall(".//{*}loc")
            if node.text and node.text.startswith(BASE + "/")}
    subjects = {p for p in urls if p.startswith(SUBJECTS) and p != SUBJECTS and p.endswith("/")}
    listing = html.fromstring(source.read(SUBJECTS))
    links = {p for p in listing.xpath("//a/@href") if p.startswith(SUBJECTS) and p != SUBJECTS and p.endswith("/")}
    degrees = html.fromstring(source.read(DEGREES))
    explorer = {el.xpath("ancestor::a[1]/@href")[0] for el in degrees.xpath('//span[@class="title"]')
                if "Bachelor of" in text(el)}
    sitemap = {p for p in urls if p.startswith(PROGRAMS) and re.search(r"-(ab|bs)/$", p)}
    if not subjects or not links or not explorer or not sitemap:
        raise ValueError("An expected index is empty. Check the current catalog layout.")
    audit = {
        "subjectIndex": len(links), "subjectSitemap": len(subjects),
        "subjectDifference": sorted(subjects ^ links),
        "degreeExplorer": len(explorer), "degreeSitemap": len(sitemap),
        "sitemapOnly": sorted(sitemap - explorer), "explorerOnly": sorted(explorer - sitemap),
    }
    return sorted(subjects | links), sorted(explorer | sitemap), audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path, help="Directory for this run's original public HTML")
    parser.add_argument("--offline", action="store_true", help="Use a complete cache without making requests")
    parser.add_argument("--fetch-only", action="store_true", help="Populate the cache without writing the snapshot")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    source = Source(args.cache, args.offline)
    try:
        subjects, degrees, audit = indices(source)
        print(f"{len(subjects)} subjects and {len(degrees)} degree pages", flush=True)
        source.fetch(subjects + degrees)
        if not args.fetch_only:
            build(source, subjects, degrees, audit, args.out)
    finally:
        source.client.close()


CODE = re.compile(r"[A-Z]{2,4} \d{3}[A-Z0-9]*")
HEADING = re.compile(r"([A-Z]{2,4} \d{3}[A-Z0-9]*) — (.+) \(([0-9.]+(?:-[0-9.]+)?) units?\)")
PERIODS = ["Summer Session 1 2026", "Fall 2026", "Winter 2027", "Spring 2027", "Summer Session 1 2027",
           "Summer 2027", "Fall 2027"]


def period(value):
    return value.replace(" Quarter", "").replace(" Semester", "").rstrip(".")


def number(value):
    return float(value) if "." in value else int(value)


def parse_version(heading, prerequisites, ul):
    match = HEADING.fullmatch(heading)
    if not match:
        raise ValueError(f"Unrecognized course heading: {heading}")
    code, title, units = match.groups()
    low, high = number(units.split("-")[0]), number(units.split("-")[-1])
    record = {"title": title, "units": low, "maxUnits": high, "unitsText": units.replace("-", "–"),
              "variableUnits": low != high, "prerequisiteText": prerequisites, "aliases": []}
    for row in ul.xpath("./li"):
        line = text(row)
        label, _, value = line.partition(":")
        value = value.strip()
        if label == "Prerequisite(s)":
            record["prerequisiteText"] = value
        elif label == "Cross Listing":
            record["aliases"] = sorted(set(CODE.findall(value)) - {code})
            if not record["aliases"]:
                record["crossListingReview"] = True
        elif label == "This course version is effective from, and including":
            record["effectiveFrom"] = period(value)
            if "Semester" in value:
                record["semester"] = True
        elif label == "Credit Limitation(s)":
            record["creditLimit"] = value
    return code, record


def parse_subject(page, path):
    doc = html.fromstring(page)
    for block in doc.xpath('//div[@class="courseblock"]'):
        header = " ".join(text(part) for part in block.xpath("./h3/span"))
        prerequisites = block.xpath('./div/p[contains(@class,"detail-prerequisite")]')
        prereq = text(prerequisites[0]).removeprefix("Prerequisite(s):").strip() if prerequisites else ""
        lists = block.xpath(".//ul")
        code, first = parse_version(header, prereq, lists[0])
        versions = [first]
        for ul in lists[1:]:
            duplicate, update = parse_version(text(ul.xpath(".//h5")[0]), "", ul)
            if code != duplicate or "effectiveFrom" not in update:
                raise ValueError(f"Unresolved updated version for {code}")
            versions.append(update)
        # The final printed revision may already belong to next year's catalog.
        versions.sort(key=lambda v: PERIODS.index(v["effectiveFrom"]) if "effectiveFrom" in v else -1)
        eligible = [v for v in versions if v.get("effectiveFrom") != "Fall 2027"]
        record = {**(eligible or versions)[-1], "source": BASE + path, "year": YEAR, "status": "imported",
                  "undergraduate": 1 <= int(code.split()[1][:3]) <= 199, "groups": []}
        if len(versions) > 1:
            record["versions"] = versions
        announcement = re.search(r"Starting ([^,]+), this course is no longer offered", text(block))
        if announcement:
            record["unavailableFrom"] = period(announcement.group(1))
        yield code, record


def clean_heading(el):
    # Drop footnote markers and units. Neither belongs to the group title.
    if el is None:
        return ""
    value = normalized(" ".join(el.xpath(".//text()[not(ancestor::sup)]"))).rstrip(":")
    if len(value) > 120:
        return value[:117].rsplit(" ", 1)[0] + "…"
    return value


def parse_groups(doc, courses, audit):
    """Index explicit table entries. A reference is not a requirement predicate."""
    grouped = {}
    for table in doc.xpath('//div[@id="requirementstextcontainer"]//table[@class="sc_courselist"]'):
        audit["tables"] += 1
        heading = table.xpath("preceding-sibling::*[self::h2 or self::h3 or self::h4 or self::h5][1]")
        base = clean_heading(heading[0]) if heading else ""
        area = section = ""
        count = 0
        for row in table.xpath(".//tbody/tr"):
            classes = row.get("class", "").split()
            if "areaheader" in classes:
                area, section = clean_heading(row.find("td")), ""
            if "areasubheader" in classes:
                section = clean_heading(row.find("td"))
            for link in row.xpath('.//a[contains(@href,"?P=")]'):
                # The anchor can show only the suffix of a paired lab, or a
                # cross-listing. Its catalog reference retains the full code.
                code = normalized(unquote(link.get("href").partition("?P=")[2]))
                if not link.xpath('ancestor::td[contains(@class,"codecol")]'):
                    audit["contextLinks"] += 1
                    continue
                audit["courseLinks"] += 1
                if code not in courses:
                    audit["unresolvedCodes"].append(code)
                    continue
                count += 1
                label = " · ".join(dict.fromkeys(x for x in (base, area, section) if x))
                label = label or "Major coursework"
                entries = grouped.setdefault(label, [])
                if code not in entries:
                    entries.append(code)
        if not count:
            audit["tablesWithoutCodes"] += 1
    return [{"label": label, "courses": codes, "status": "review"} for label, codes in grouped.items()]


def parse_major(page, path, courses, audit):
    doc = html.fromstring(page)
    heading = text(doc.xpath("//title")[0]).removeprefix("General Catalog - ")
    title, separator, degree = heading.partition(", Bachelor of ")
    if not separator or "Bachelor" in degree:
        raise ValueError(f"Unexpected degree heading: {heading}")
    key = path.split("/")[-2]
    if degree.endswith(", Individual"):
        key = "individual-" + key
        title = "Individual Major in " + title
        degree = degree.removesuffix(", Individual")
    if degree.startswith("Science/Master of Science Integrated"):
        degree = "B.S./M.S."
    else:
        degree = {"Science": "B.S.", "Arts": "A.B."}[degree]
    college = text(doc.xpath('//span[@class="title-college"]')[0])
    groups = parse_groups(doc, courses, audit)
    record = {"id": key, "title": title, "degree": degree, "college": college, "year": YEAR,
              "source": BASE + path, "status": "review", "groups": groups, "admissionStatus": "review"}
    notices = " ".join(text(el) for el in doc.xpath('//div[contains(@class,"page_content")]//p'))
    if "major is no longer accepting new students" in notices:
        record.update(admissionStatus="closed",
                      admissionNote="Closed to new students since Fall 2022. Consult Plant Sciences advising.")
    elif "The Individual Major in this College has been suspended indefinitely." in notices:
        record.update(admissionStatus="closed", admissionNote="The college has suspended this individual major.")
    return record


def build(source, subjects, degrees, audit, out):
    courses, majors = {}, {}
    empty, duplicate = [], []
    for path in subjects:
        page = source.read(path)
        records = list(parse_subject(page, path))
        if not records:
            if path not in {SUBJECTS + "dvm/", SUBJECTS + "lda/"}:
                raise ValueError(f"No catalog course blocks on {path}. Review this page.")
            empty.append(path)
        for code, record in records:
            if code in courses:
                previous = courses[code]
                if any(v != previous[k] for k, v in record.items() if k != "source"):
                    raise ValueError(f"Conflicting duplicate course: {code}")
                previous.setdefault("additionalSources", []).append(record["source"])
                duplicate.append(code)
            else:
                courses[code] = record
    audit.update(emptySubjects=empty, duplicateCodes=duplicate, tables=0, tablesWithoutCodes=0,
                 contextLinks=0, courseLinks=0, unresolvedCodes=[])
    unresolved, asymmetric = [], []
    for code, course in courses.items():
        for alias in course["aliases"]:
            if alias not in courses:
                unresolved.append([code, alias])
            elif code not in courses[alias]["aliases"]:
                asymmetric.append([code, alias])
    # Retain the evidence for one-way and stale references without treating
    # them as automatically interchangeable student credit.
    for code, alias in unresolved + asymmetric:
        courses[code]["aliases"].remove(alias)
        courses[code].setdefault("aliasReview", []).append(alias)
    audit.update(unresolvedAliases=unresolved, asymmetricAliases=asymmetric)
    for path in degrees:
        major = parse_major(source.read(path), path, courses, audit)
        key = major["id"]
        if key in majors:
            raise ValueError(f"Degree ID collision: {key}")
        majors[key] = major
        for group in major["groups"]:
            for code in group["courses"]:
                link = {"major": key, "label": group["label"]}
                courses[code]["groups"].append(link)
                for other in courses[code]["aliases"]:
                    # Only reciprocal, current declarations support reverse links.
                    if (other in courses and code in courses[other]["aliases"]
                            and other not in group["courses"]
                            and not any(g["major"] == key and g["label"] == link["label"]
                                        for g in courses[other]["groups"])):
                        courses[other]["groups"].append({**link, "via": code})
    stats = {"courses": len(courses), "majors": len(majors), "subjects": len(subjects),
             "undergraduateCourses": sum(c["undergraduate"] for c in courses.values()),
             "distinctTitles": len({m["title"] for m in majors.values()}),
             "undergraduateVariableUnits": sum(c["undergraduate"] and c["variableUnits"] for c in courses.values()),
             "variableUnits": sum(c["variableUnits"] for c in courses.values()),
             "zeroUnits": sum(c["units"] == 0 for c in courses.values()),
             "withPrerequisites": sum(bool(c["prerequisiteText"]) for c in courses.values()),
             "withVersions": sum("versions" in c for c in courses.values()),
             "withAliases": sum(bool(c["aliases"]) for c in courses.values()),
             "withRetirement": sum("unavailableFrom" in c for c in courses.values()),
             "withGroups": sum(bool(c["groups"]) for c in courses.values()),
             "groups": sum(len(m["groups"]) for m in majors.values()),
             "majorsWithGroups": sum(bool(m["groups"]) for m in majors.values()),
             "closedMajors": sum(m["admissionStatus"] == "closed" for m in majors.values()),
             "degrees": dict(collections.Counter(m["degree"] for m in majors.values()))}
    snapshot = {"version": "2.0.0", "year": YEAR, "courses": courses, "majors": majors,
                "coverage": stats, "audit": audit,
                "sources": {"subjects": BASE + SUBJECTS, "degrees": BASE + DEGREES,
                            "sitemap": BASE + "/sitemap.xml", "level": BASE + "/about-courses/"}}
    raw = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    temp = out.with_suffix(".partial")
    temp.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    temp.replace(out)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
