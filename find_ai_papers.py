"""Fetch recent AI research papers from OpenAlex and save them as JSON."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pyalex import Fields, Subfields, Works, config

OUTPUT_DIR = Path("temp")
SEARCH_TERM = "artificial intelligence"
LOOKBACK_DAYS = 3
PER_PAGE = 200


def _short_id(openalex_id: str) -> str:
    return str(openalex_id).rstrip("/").rsplit("/", 1)[-1]


def _summarize(entity: dict) -> dict:
    return {
        "id": _short_id(entity["id"]),
        "openalex_id": entity["id"],
        "display_name": entity.get("display_name"),
        "description": entity.get("description"),
        "works_count": entity.get("works_count"),
    }


def _exact_name_matches(results, name: str) -> list[dict]:
    needle = name.casefold()
    return [
        item
        for item in results
        if str(item.get("display_name", "")).casefold() == needle
    ]


def find_ai_field_and_subfield() -> tuple[list[dict], list[dict]]:
    """Resolve Artificial Intelligence field/subfield IDs from the OpenAlex taxonomy."""
    field_hits = Fields().search(SEARCH_TERM).get(per_page=50)
    subfield_hits = Subfields().search(SEARCH_TERM).get(per_page=50)

    fields = [_summarize(item) for item in _exact_name_matches(field_hits, SEARCH_TERM)]
    subfields = [
        _summarize(item) for item in _exact_name_matches(subfield_hits, SEARCH_TERM)
    ]
    if not fields and not subfields:
        raise RuntimeError(
            f'No OpenAlex field or subfield named "{SEARCH_TERM}". '
            f"Field hits: {[h.get('display_name') for h in field_hits[:5]]}; "
            f"Subfield hits: {[h.get('display_name') for h in subfield_hits[:5]]}"
        )
    return fields, subfields


def api_filter_clauses(fields: list[dict], subfields: list[dict]) -> list[str]:
    """OpenAlex Works filters for AI as topics.field or topics.subfield.

    OpenAlex cannot OR two different filter keys in one request, so each clause
    is its own API query. Results are unioned by work id.
    """
    clauses = []
    if fields:
        clauses.append("topics.field.id:" + "|".join(item["id"] for item in fields))
    if subfields:
        clauses.append("topics.subfield.id:" + "|".join(item["id"] for item in subfields))
    return clauses


def _works_query(clause: str, from_publication_date: str, to_publication_date: str):
    key, value = clause.split(":", 1)
    return Works().filter(
        **{
            key: value,
            "from_publication_date": from_publication_date,
            "to_publication_date": to_publication_date,
        }
    )


def configure_openalex() -> None:
    """Apply OpenAlex client settings from the environment."""
    config.max_retries = 4
    config.retry_backoff_factor = 0.5
    email = os.environ.get("OPENALEX_EMAIL")
    api_key = os.environ.get("OPENALEX_API_KEY")
    if email:
        config.email = email
    if api_key:
        config.api_key = api_key


def fetch_recent_ai_papers() -> tuple[list[dict], dict]:
    """Look up the AI taxonomy and download works published in the last few days."""
    configure_openalex()

    from_publication_date = (date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat()
    print(f'Searching OpenAlex fields and subfields for "{SEARCH_TERM}"...')
    fields, subfields = find_ai_field_and_subfield()
    if fields:
        print("AI fields:", ", ".join(f"{f['id']} ({f['display_name']})" for f in fields))
    else:
        print("No OpenAlex field named Artificial Intelligence")
    if subfields:
        print(
            "AI subfields:",
            ", ".join(f"{s['id']} ({s['display_name']})" for s in subfields),
        )
    else:
        print("No OpenAlex subfield named Artificial Intelligence")

    papers = fetch_recent_works(fields, subfields, from_publication_date)
    print(f"Retrieved {len(papers)} papers")
    query = {
        "search": SEARCH_TERM,
        "api_filters": api_filter_clauses(fields, subfields),
        "fields": fields,
        "subfields": subfields,
        "from_publication_date": from_publication_date,
        "to_publication_date": date.today().isoformat(),
        "lookback_days": LOOKBACK_DAYS,
    }
    return papers, query


def fetch_recent_works(
    fields: list[dict], subfields: list[dict], from_publication_date: str
) -> list[dict]:
    """Page through Works already filtered by the API. No local topic matching."""
    to_publication_date = date.today().isoformat()
    clauses = api_filter_clauses(fields, subfields)
    use_cursor = bool(config.api_key)
    method = "cursor" if use_cursor else "page"

    papers: list[dict] = []
    seen_ids: set[str] = set()

    for clause in clauses:
        query = _works_query(clause, from_publication_date, to_publication_date)
        print(
            f"API filter: {clause},"
            f"from_publication_date:{from_publication_date},"
            f"to_publication_date:{to_publication_date}"
        )
        print(f"API URL: {query.url}")

        pager = query.paginate(method=method, per_page=PER_PAGE, n_max=None)
        for page_index, page in enumerate(pager):
            if page_index == 0:
                print(f"Matching works: {page.meta['count']}")
            for work in page:
                work_id = work.get("id")
                if work_id in seen_ids:
                    continue
                if work_id:
                    seen_ids.add(work_id)
                papers.append(work)

    return papers


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    fetched_at = datetime.now(timezone.utc)
    papers, query = fetch_recent_ai_papers()

    stamp = fetched_at.strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"ai_papers_{stamp}.json"
    payload = {
        "fetched_at": fetched_at.isoformat(),
        "query": query,
        "count": len(papers),
        "papers": papers,
    }

    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)

    print(f"Saved {len(papers)} papers to {output_path.resolve()}")


if __name__ == "__main__":
    main()
