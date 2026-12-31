"""Collect recent publications from Europe PMC and the bioRxiv API."""
from html import unescape
import json
import re
import time
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FEED = Path(__file__).with_name("feed.json")
FEED_VERSION = 2
XENO = re.compile(
    r"\b(?:xenotransplant\w*|xenogeneic (?:organ|kidney|heart|liver|lung)|"
    r"(?:porcine|pig)[- ](?:to[- ]human|to[- ]primate)|"
    r"(?:pig|porcine) (?:kidney|heart|liver|lung) (?:transplant\w*|graft\w*))\b", re.I
)
PRINT = re.compile(
    r"\b(?:bioprint\w*|bioprinted|bioink\w*|biofabricat\w*|"
    r"(?:embedded|extrusion|sacrificial) printing)\b", re.I
)
REGEN = re.compile(
    r"\b(?:organoid\w*|islet\w*|engineered (?:tissue|organ)\w*|"
    r"tissue engineer\w*|regenerative medicine|(?:liver|kidney|lung|heart) progenitor\w*)\b", re.I
)
FUNCTION = re.compile(r"\b(?:transplant\w*|allograft\w*|engraft\w*|perfus\w*|vascular\w*|implant\w*)\b", re.I)
OUT_OF_SCOPE = re.compile(
    r"\b(?:cancer\w*|tumou?r\w*|oncolog\w*|sarcoma\w*|rhabdomyosarcoma\w*|"
    r"osteosarcoma\w*|melanoma\w*|glioblastoma\w*|leukemia\w*|lymphoma\w*|"
    r"myeloma\w*|carcinoma\w*|oncolytic|AML|wound\w*|periodontal|biomimetic skin)\b", re.I
)
QUERY = (
    '(xenotransplant* OR "porcine kidney" OR "porcine heart" OR "porcine liver" OR "porcine lung" '
    'OR bioprint* OR bioink* OR biofabricat* OR "embedded printing" OR '
    '((organoid* OR islet* OR "tissue engineering" OR "regenerative medicine") AND '
    '(transplant* OR allograft* OR engraft* OR perfus* OR vascular* OR implant*)))'
)


def get_json(url, attempts=4):
    """Fetch JSON, retrying transient failures (429/5xx, timeouts) with backoff."""
    for attempt in range(attempts):
        request = Request(url, headers={"User-Agent": "OrganManufacturingScienceBrief/1.0"})
        try:
            with urlopen(request, timeout=45) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise
            last_error = error
        except (URLError, TimeoutError) as error:
            last_error = error
        if attempt < attempts - 1:
            wait = 5 * (3 ** attempt)  # 5s, 15s, 45s
            print(f"WARNING: {url} failed ({last_error}); retrying in {wait}s")
            time.sleep(wait)
    raise last_error


def classify(title, abstract):
    if OUT_OF_SCOPE.search(title):
        return None
    if XENO.search(title) or XENO.search(abstract):
        return "Xenotransplantation"
    if PRINT.search(title):
        return "3D bioprinting"
    if REGEN.search(title) and FUNCTION.search(f"{title} {abstract}"):
        return "Regenerative medicine"
    return None


def pubmed(start, end):
    cursor = "*"
    while True:
        query = urlencode({
            "query": f"SRC:MED AND FIRST_PDATE:[{start} TO {end}] AND {QUERY}",
            "format": "json", "resultType": "core", "pageSize": 100, "cursorMark": cursor,
        })
        data = get_json(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{query}")
        for record in data["resultList"]["result"]:
            types = record.get("pubTypeList", {}).get("pubType", [])
            if {kind.lower() for kind in types} & {
                "review", "systematic review", "editorial", "comment", "published erratum"
            }:
                continue
            doi = record.get("doi")
            yield {
                "id": doi or f'pmid:{record["id"]}',
                "title": record.get("title", ""),
                "abstract": record.get("abstractText", ""),
                "journal": record.get("journalTitle", ""),
                "date": record.get("firstPublicationDate", ""),
                "type": "PubMed indexed",
                "url": f"https://doi.org/{doi}" if doi else f'https://pubmed.ncbi.nlm.nih.gov/{record["id"]}/',
            }
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor


def biorxiv(start, end):
    cursor = 0
    while True:
        data = get_json(f"https://api.biorxiv.org/details/biorxiv/{start}/{end}/{cursor}/json")
        records = data["collection"]
        if not records:
            message = data["messages"][0].get("status", "")
            if cursor == 0 and message not in {"ok", "no posts found"}:
                raise RuntimeError(f"bioRxiv status: {message}")
            break
        for record in records:
            if str(record.get("version")) != "1":
                continue
            yield {
                "id": record["doi"],
                "title": record["title"],
                "abstract": record.get("abstract", ""),
                "journal": "bioRxiv",
                "date": record["date"],
                "type": "Preprint · not peer reviewed",
                "url": f'https://doi.org/{record["doi"]}',
            }
        cursor += len(records)
        if cursor >= int(data["messages"][0]["total"]):
            break


def collect(collectors, end):
    previous = json.loads(FEED.read_text())
    cutoff = end - timedelta(days=90)
    prior_items = previous["items"] if previous.get("version") == FEED_VERSION else []
    items = {item["id"]: item for item in prior_items if item["date"] >= str(cutoff)}
    start = end - timedelta(days=7)
    if previous["checked"]:
        last_check = date.fromisoformat(previous["checked"])
        start = max(cutoff, min(start, last_check - timedelta(days=1)))
    succeeded = 0
    for collector in collectors:
        try:
            for record in collector(start, end):
                record["title"] = re.sub(r"</?[a-zA-Z][^>]*>", "", unescape(record["title"]))
                category = classify(record["title"], record.pop("abstract"))
                if category and record["title"].strip() and str(cutoff) <= record["date"] <= str(end):
                    item_id = record["id"].lower()
                    record["id"] = item_id
                    record["topic"] = category
                    if item_id not in items or items[item_id]["date"] <= record["date"]:
                        items[item_id] = record
            succeeded += 1
        except Exception as error:  # one dead source must not kill the whole feed
            print(f"WARNING: {collector.__name__} failed, skipping it this run: {error}")
    if not succeeded:
        raise RuntimeError("All sources failed; feed left unchanged")
    ordered = sorted(items.values(), key=lambda item: (item["date"], item["title"]), reverse=True)
    temp = FEED.with_suffix(".tmp")
    temp.write_text(json.dumps({"version": FEED_VERSION, "checked": str(end), "items": ordered}, indent=2) + "\n")
    temp.replace(FEED)


if __name__ == "__main__":
    collect((pubmed, biorxiv), datetime.now(timezone.utc).date())
