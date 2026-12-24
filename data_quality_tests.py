"""Run SQL data tests against the papers table and write a report."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from db_connection import connect

SAMPLE_LIMIT = 10
REPORTS_DIR = Path(__file__).resolve().parent / "reports"

TESTS: tuple[dict[str, Any], ...] = (
    {
        "name": "missing_required_fields",
        "description": "Required columns are present and titles/IDs are non-blank",
        "sql": """
            SELECT openalex_id, title, cited_by_count, ingested_at
            FROM papers
            WHERE openalex_id IS NULL
               OR btrim(openalex_id) = ''
               OR title IS NULL
               OR btrim(title) = ''
               OR cited_by_count IS NULL
               OR ingested_at IS NULL
        """,
    },
    {
        "name": "citation_count_validation",
        "description": "cited_by_count is present and non-negative",
        "sql": """
            SELECT openalex_id, cited_by_count
            FROM papers
            WHERE cited_by_count IS NULL
               OR cited_by_count < 0
        """,
    },
    {
        "name": "score_range_validation",
        "description": "Percentile and topic score are in [0, 1]; FWCI is non-negative",
        "sql": """
            SELECT openalex_id, citation_percentile, primary_topic_score, fwci
            FROM papers
            WHERE (citation_percentile IS NOT NULL
                   AND (citation_percentile < 0 OR citation_percentile > 1))
               OR (primary_topic_score IS NOT NULL
                   AND (primary_topic_score < 0 OR primary_topic_score > 1))
               OR (fwci IS NOT NULL AND fwci < 0)
        """,
    },
    {
        "name": "duplicate_detection",
        "description": "openalex_id values are unique; DOI values are unique when present",
        "sql": """
            SELECT 'openalex_id' AS duplicate_type, openalex_id AS duplicate_value, COUNT(*) AS n
            FROM papers
            GROUP BY openalex_id
            HAVING COUNT(*) > 1
            UNION ALL
            SELECT 'doi' AS duplicate_type, doi AS duplicate_value, COUNT(*) AS n
            FROM papers
            WHERE doi IS NOT NULL
            GROUP BY doi
            HAVING COUNT(*) > 1
        """,
    },
)

PROFILE_SQL = """
    SELECT
        COUNT(*) AS paper_count,
        MIN(publication_date) AS min_publication_date,
        MAX(publication_date) AS max_publication_date,
        MIN(ingested_at) AS min_ingested_at,
        MAX(ingested_at) AS max_ingested_at,
        COUNT(*) FILTER (WHERE doi IS NULL) AS missing_doi,
        COUNT(*) FILTER (WHERE publication_date IS NULL) AS missing_publication_date,
        COUNT(*) FILTER (WHERE first_author IS NULL) AS missing_first_author,
        COUNT(*) FILTER (WHERE lead_country IS NULL) AS missing_lead_country,
        COUNT(*) FILTER (WHERE citation_percentile IS NULL) AS missing_citation_percentile,
        COUNT(*) FILTER (WHERE fwci IS NULL) AS missing_fwci
    FROM papers
"""


def json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def run_query(conn, sql: str) -> tuple[list[str], list[tuple]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        columns = [desc.name for desc in cur.description]
        return columns, cur.fetchall()


def rows_as_dicts(columns: list[str], rows: list[tuple]) -> list[dict[str, Any]]:
    return [
        {column: json_value(value) for column, value in zip(columns, row)}
        for row in rows
    ]


def format_row(row: tuple) -> str:
    return " | ".join("" if value is None else str(value) for value in row)


def collect_profile(conn) -> dict[str, Any]:
    columns, rows = run_query(conn, PROFILE_SQL)
    return rows_as_dicts(columns, rows)[0]


def run_tests(conn, sample_limit: int) -> list[dict[str, Any]]:
    results = []
    for test in TESTS:
        columns, rows = run_query(conn, test["sql"])
        results.append(
            {
                "name": test["name"],
                "description": test["description"],
                "status": "FAIL" if rows else "PASS",
                "failing_row_count": len(rows),
                "columns": columns,
                "sample_rows": rows[:sample_limit],
                "failing_rows": rows_as_dicts(columns, rows),
            }
        )
    return results


def print_results(paper_count: int, results: list[dict[str, Any]], sample_limit: int) -> None:
    print(f"Running {len(results)} data tests on {paper_count} papers")
    for result in results:
        if result["status"] == "FAIL":
            print(f"FAIL {result['name']}: {result['failing_row_count']} failing row(s)")
            print(f"  {result['description']}")
            for row in result["sample_rows"]:
                print(f"  {format_row(row)}")
            remaining = result["failing_row_count"] - sample_limit
            if remaining > 0:
                print(f"  ... {remaining} more")
        else:
            print(f"PASS {result['name']}")


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    profile = report["profile"]
    lines = [
        "# Papers data quality report",
        "",
        f"- Generated at: `{report['generated_at']}`",
        f"- Overall status: **{report['overall_status']}**",
        f"- Tests run: {report['tests_run']}",
        f"- Tests failed: {report['tests_failed']}",
        "",
        "## Table profile",
        "",
        markdown_table(
            ["Metric", "Value"],
            [
                ["Paper count", str(profile["paper_count"])],
                ["Publication date min", str(profile["min_publication_date"])],
                ["Publication date max", str(profile["max_publication_date"])],
                ["Ingested at min", str(profile["min_ingested_at"])],
                ["Ingested at max", str(profile["max_ingested_at"])],
                ["Missing DOI", str(profile["missing_doi"])],
                ["Missing publication date", str(profile["missing_publication_date"])],
                ["Missing first author", str(profile["missing_first_author"])],
                ["Missing lead country", str(profile["missing_lead_country"])],
                ["Missing citation percentile", str(profile["missing_citation_percentile"])],
                ["Missing FWCI", str(profile["missing_fwci"])],
            ],
        ),
        "",
        "## Test results",
        "",
        markdown_table(
            ["Test", "Status", "Failing rows", "Description"],
            [
                [
                    result["name"],
                    result["status"],
                    str(result["failing_row_count"]),
                    result["description"],
                ]
                for result in report["tests"]
            ],
        ),
        "",
    ]

    failed = [result for result in report["tests"] if result["status"] == "FAIL"]
    if failed:
        lines.extend(["## Failing rows", ""])
        for result in failed:
            lines.extend(
                [
                    f"### {result['name']}",
                    "",
                    result["description"],
                    "",
                ]
            )
            sample = result["failing_rows"][: report["sample_limit"]]
            if sample:
                headers = result["columns"]
                lines.append(
                    markdown_table(
                        headers,
                        [
                            ["" if row[column] is None else str(row[column]) for column in headers]
                            for row in sample
                        ],
                    )
                )
                remaining = result["failing_row_count"] - len(sample)
                if remaining > 0:
                    lines.extend(["", f"{remaining} additional failing row(s) omitted."])
            lines.append("")
    else:
        lines.extend(["All tests passed. No failing rows.", ""])

    return "\n".join(lines)


def write_reports(report: dict[str, Any], reports_dir: Path) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["stamp"]
    markdown_path = reports_dir / f"data_quality_report_{stamp}.md"
    json_path = reports_dir / f"data_quality_report_{stamp}.json"

    serializable = {
        key: value
        for key, value in report.items()
        if key != "tests"
    }
    serializable["tests"] = [
        {
            "name": result["name"],
            "description": result["description"],
            "status": result["status"],
            "failing_row_count": result["failing_row_count"],
            "columns": result["columns"],
            "failing_rows": result["failing_rows"],
        }
        for result in report["tests"]
    ]

    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(serializable, indent=2), encoding="utf-8")
    return markdown_path, json_path


def run_quality_checks(sample_limit: int = SAMPLE_LIMIT, reports_dir: Path = REPORTS_DIR) -> int:
    generated_at = datetime.now(timezone.utc)
    stamp = generated_at.strftime("%Y%m%d_%H%M%S")

    with connect() as conn:
        profile = collect_profile(conn)
        results = run_tests(conn, sample_limit)

    paper_count = int(profile["paper_count"])
    tests_failed = sum(1 for result in results if result["status"] == "FAIL")
    report = {
        "generated_at": generated_at.isoformat(),
        "stamp": stamp,
        "overall_status": "FAIL" if tests_failed else "PASS",
        "tests_run": len(results),
        "tests_failed": tests_failed,
        "sample_limit": sample_limit,
        "profile": profile,
        "tests": results,
    }

    print_results(paper_count, results, sample_limit)
    markdown_path, json_path = write_reports(report, reports_dir)
    print(f"Wrote report: {markdown_path}")
    print(f"Wrote report: {json_path}")

    if tests_failed:
        print(f"{tests_failed} test(s) failed")
        return 1

    print("All data tests passed")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run SQL data tests on the papers table and write a report."
    )
    parser.add_argument(
        "--sample-limit",
        type=int,
        default=SAMPLE_LIMIT,
        help="Maximum failing rows to print per test (default: 10)",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=REPORTS_DIR,
        help="Directory for generated reports (default: reports/)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.sample_limit < 1:
        raise SystemExit("--sample-limit must be at least 1")
    sys.exit(run_quality_checks(sample_limit=args.sample_limit, reports_dir=args.reports_dir))


if __name__ == "__main__":
    main()
