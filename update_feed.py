"""Collect recent publications from Europe PMC and the bioRxiv API."""
import json
import re
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FEED = Path(__file__).with_name("feed.json")
TOPICS = {
    "Xenotransplantation": r"xenotransplant\w*|xenograft\w*|porcine (?:kidney|heart|liver|lung)",
    "3D bioprinting": r"bioprint\w*|bioink\w*|biofabricat\w*",
    "Regenerative medicine": (
        r"(?=.*\b(?:organoid\w*|islet\w*|engineered tissue|tissue.engineer\w*|regenerative medicine)\b)"
        r"(?=.*\b(?:transplant\w*|engraft\w*|perfus\w*|vasculariz\w*|implant\w*)\b)"
    ),
}
QUERY = (
    '(xenotransplant* OR xenograft* OR bioprint* OR bioink* OR biofabricat* OR '
    '((organoid* OR islet* OR "tissue engineering") AND '
    '(transplant* OR engraft* OR perfus* OR vasculariz* OR implant*)))'
)


def get_json(url):
    request = Request(url, headers={"User-Agent": "OrganManufacturingScienceBrief/1.0"})
    with urlopen(request, timeout=45) as response:
        return json.load(response)


def classify(title, abstract):
    for label, pattern in TOPICS.items():
        if any(re.search(pattern, value, re.IGNORECASE | re.DOTALL)
               for value in (title, f"{title} {abstract}")):
            if re.search(r"tumo[u]?r|melanoma|carcinoma", title, re.IGNORECASE):
                return None
            return label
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
            yield {
                "id": record.get("doi") or f'pmid:{record["id"]}',
                "title": record.get("title", ""),
                "abstract": record.get("abstractText", ""),
                "journal": record.get("journalTitle", ""),
                "date": record.get("firstPublicationDate", ""),
                "type": "PubMed indexed",
                "url": f'https://pubmed.ncbi.nlm.nih.gov/{record["id"]}/',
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
    items = {item["id"]: item for item in previous["items"] if item["date"] >= str(cutoff)}
    start = end - timedelta(days=7)
    if previous["checked"]:
        last_check = date.fromisoformat(previous["checked"])
        start = max(cutoff, min(start, last_check - timedelta(days=1)))
    for collector in collectors:
        for record in collector(start, end):
            category = classify(record["title"], record.pop("abstract"))
            if category and record["title"].strip() and str(cutoff) <= record["date"] <= str(end):
                item_id = record["id"].lower()
                record["id"] = item_id
                record["topic"] = category
                if item_id not in items or items[item_id]["date"] <= record["date"]:
                    items[item_id] = record
    ordered = sorted(items.values(), key=lambda item: (item["date"], item["title"]), reverse=True)
    temp = FEED.with_suffix(".tmp")
    temp.write_text(json.dumps({"checked": str(end), "items": ordered}, indent=2) + "\n")
    temp.replace(FEED)


if __name__ == "__main__":
    collect((pubmed, biorxiv), datetime.now(timezone.utc).date())
