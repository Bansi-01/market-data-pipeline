"""Load OpenAlex paper JSON, flatten it, and insert rows into the papers table."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from create_papers_table import create_papers_table
from db_connection import connect

BATCH_SIZE = 500

PAPER_COLUMNS = (
    "openalex_id",
    "doi",
    "title",
    "publication_date",
    "publication_year",
    "work_type",
    "language",
    "source_name",
    "source_type",
    "oa_status",
    "is_oa",
    "has_fulltext",
    "is_retracted",
    "primary_topic",
    "primary_subfield",
    "primary_field",
    "primary_domain",
    "first_author",
    "lead_country",
    "cited_by_count",
    "fwci",
    "citation_percentile",
    "is_top_1_percent",
    "is_top_10_percent",
    "referenced_works_count",
    "author_count",
    "institutions_distinct_count",
    "countries_distinct_count",
    "locations_count",
    "primary_topic_score",
    "landing_page_url",
    "oa_url",
    "source_updated_at",
)

INSERT_SQL = f"""
INSERT INTO papers ({", ".join(PAPER_COLUMNS)})
VALUES ({", ".join("%(" + col + ")s" for col in PAPER_COLUMNS)})
ON CONFLICT (openalex_id) DO NOTHING
"""


def _nested(obj: Any, *keys: str) -> Any:
    current = obj
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _short_id(value: Any) -> str | None:
    if not value:
        return None
    return str(value).rstrip("/").rsplit("/", 1)[-1]


def _doi(value: Any) -> str | None:
    if not value:
        return None
    doi = str(value).strip()
    lowered = doi.lower()
    for prefix in (
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
        "doi:",
    ):
        if lowered.startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi or None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_timestamp(value: Any) -> datetime | None:
    text = _text(value)
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _first_authorship(work: dict) -> dict | None:
    authorships = work.get("authorships") or []
    if not authorships:
        return None
    for authorship in authorships:
        if isinstance(authorship, dict) and authorship.get("author_position") == "first":
            return authorship
    first = authorships[0]
    return first if isinstance(first, dict) else None


def _lead_country(authorship: dict | None) -> str | None:
    if not authorship:
        return None
    countries = authorship.get("countries") or []
    if countries:
        return _text(countries[0])
    institutions = authorship.get("institutions") or []
    if institutions and isinstance(institutions[0], dict):
        return _text(institutions[0].get("country_code"))
    return None


def flatten_paper(work: dict) -> dict[str, Any] | None:
    """Map one nested OpenAlex work onto the papers table columns."""
    openalex_id = _short_id(work.get("id") or _nested(work, "ids", "openalex"))
    title = _text(work.get("title") or work.get("display_name"))
    if not openalex_id or not title:
        return None

    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source") or {}
    open_access = work.get("open_access") or {}
    primary_topic = work.get("primary_topic") or {}
    percentile = work.get("citation_normalized_percentile") or {}
    first_authorship = _first_authorship(work)
    authorships = work.get("authorships") or []

    first_author = None
    if first_authorship:
        first_author = _text(
            _nested(first_authorship, "author", "display_name")
            or first_authorship.get("raw_author_name")
        )

    cited_by_count = work.get("cited_by_count")
    if cited_by_count is None:
        cited_by_count = 0

    return {
        "openalex_id": openalex_id,
        "doi": _doi(work.get("doi") or _nested(work, "ids", "doi")),
        "title": title,
        "publication_date": _text(work.get("publication_date")),
        "publication_year": work.get("publication_year"),
        "work_type": _text(work.get("type")),
        "language": _text(work.get("language")),
        "source_name": _text(
            source.get("display_name") or primary_location.get("raw_source_name")
        ),
        "source_type": _text(source.get("type")),
        "oa_status": _text(open_access.get("oa_status")),
        "is_oa": open_access.get("is_oa"),
        "has_fulltext": work.get("has_fulltext"),
        "is_retracted": work.get("is_retracted"),
        "primary_topic": _text(primary_topic.get("display_name")),
        "primary_subfield": _text(_nested(primary_topic, "subfield", "display_name")),
        "primary_field": _text(_nested(primary_topic, "field", "display_name")),
        "primary_domain": _text(_nested(primary_topic, "domain", "display_name")),
        "first_author": first_author,
        "lead_country": _lead_country(first_authorship),
        "cited_by_count": cited_by_count,
        "fwci": work.get("fwci"),
        "citation_percentile": percentile.get("value"),
        "is_top_1_percent": percentile.get("is_in_top_1_percent"),
        "is_top_10_percent": percentile.get("is_in_top_10_percent"),
        "referenced_works_count": work.get("referenced_works_count"),
        "author_count": len(authorships),
        "institutions_distinct_count": work.get("institutions_distinct_count"),
        "countries_distinct_count": work.get("countries_distinct_count"),
        "locations_count": work.get("locations_count"),
        "primary_topic_score": primary_topic.get("score"),
        "landing_page_url": _text(primary_location.get("landing_page_url")),
        "oa_url": _text(open_access.get("oa_url")),
        "source_updated_at": _parse_timestamp(work.get("updated_date")),
    }


def load_papers(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        payload = json.load(fh)

    if isinstance(payload, list):
        papers = payload
    elif isinstance(payload, dict) and isinstance(payload.get("papers"), list):
        papers = payload["papers"]
    elif isinstance(payload, dict) and payload.get("id"):
        papers = [payload]
    else:
        raise ValueError(
            f"{path} is not an OpenAlex papers dump, paper list, or single paper object."
        )

    return [paper for paper in papers if isinstance(paper, dict)]


def process_papers(papers: list[dict]) -> tuple[list[dict[str, Any]], int, int]:
    """Flatten papers and drop rows that cannot be stored or are duplicates."""
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    skipped_invalid = 0
    skipped_duplicate = 0

    for paper in papers:
        row = flatten_paper(paper)
        if row is None:
            skipped_invalid += 1
            continue
        openalex_id = row["openalex_id"]
        if openalex_id in seen_ids:
            skipped_duplicate += 1
            continue
        seen_ids.add(openalex_id)
        rows.append(row)

    return rows, skipped_invalid, skipped_duplicate


def insert_papers(rows: list[dict[str, Any]]) -> tuple[int, int]:
    """Insert flattened rows. Existing openalex_id values are left unchanged."""
    if not rows:
        return 0, 0

    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
        with conn.cursor() as cur:
            for start in range(0, len(rows), BATCH_SIZE):
                cur.executemany(INSERT_SQL, rows[start : start + BATCH_SIZE])
        conn.commit()
        after = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]

    inserted = after - before
    skipped_existing = len(rows) - inserted
    return inserted, skipped_existing


def ingest_works(papers: list[dict]) -> tuple[int, int]:
    """Flatten OpenAlex works and insert them into the papers table."""
    rows, skipped_invalid, skipped_duplicate = process_papers(papers)
    print(
        f"Processed {len(rows)} unique papers "
        f"({skipped_duplicate} duplicate IDs, {skipped_invalid} missing id or title)"
    )

    create_papers_table()
    inserted, skipped_existing = insert_papers(rows)
    print(
        f"Inserted {inserted} papers; "
        f"skipped {skipped_existing} already in the papers table."
    )
    return inserted, skipped_existing


def ingest(path: Path) -> None:
    papers = load_papers(path)
    print(f"Loaded {len(papers)} papers from {path}")
    ingest_works(papers)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest OpenAlex paper JSON into the papers table."
    )
    parser.add_argument(
        "json_path",
        type=Path,
        help="Path to a JSON file such as temp/ai_papers_YYYYMMDD_HHMMSS.json",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    path = args.json_path
    if not path.exists():
        raise SystemExit(f"JSON file not found: {path}")
    ingest(path)


if __name__ == "__main__":
    main()
