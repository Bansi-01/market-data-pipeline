"""Run the papers pipeline: fetch, create table, upload, and test data quality."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from create_papers_table import create_papers_table
from data_quality_tests import REPORTS_DIR, SAMPLE_LIMIT, run_quality_checks
from find_ai_papers import fetch_recent_ai_papers
from ingest_papers import ingest_works


class PapersPipeline:
    """Fetch recent AI papers from OpenAlex, store them, and run quality tests."""

    def __init__(
        self,
        sample_limit: int = SAMPLE_LIMIT,
        reports_dir: Path = REPORTS_DIR,
    ) -> None:
        self.sample_limit = sample_limit
        self.reports_dir = reports_dir

    def fetch_papers(self) -> list[dict]:
        print("Step 1/4: Querying OpenAlex for recent papers")
        papers, _query = fetch_recent_ai_papers()
        return papers

    def create_table(self) -> None:
        print("Step 2/4: Creating the papers table if needed")
        create_papers_table()

    def upload_papers(self, papers: list[dict]) -> tuple[int, int]:
        print("Step 3/4: Uploading papers to the database")
        print(f"Loaded {len(papers)} papers")
        return ingest_works(papers)

    def run_quality_tests(self) -> int:
        print("Step 4/4: Running data quality tests")
        return run_quality_checks(
            sample_limit=self.sample_limit,
            reports_dir=self.reports_dir,
        )

    def run(self) -> int:
        papers = self.fetch_papers()
        self.create_table()
        self.upload_papers(papers)
        return self.run_quality_tests()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch recent AI papers, create the papers table if needed, "
            "upload the papers, and run data quality tests."
        )
    )
    parser.add_argument(
        "--sample-limit",
        type=int,
        default=SAMPLE_LIMIT,
        help="Maximum failing rows to print per quality test (default: 10)",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=REPORTS_DIR,
        help="Directory for generated quality reports (default: reports/)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.sample_limit < 1:
        raise SystemExit("--sample-limit must be at least 1")
    pipeline = PapersPipeline(
        sample_limit=args.sample_limit,
        reports_dir=args.reports_dir,
    )
    sys.exit(pipeline.run())


if __name__ == "__main__":
    main()
