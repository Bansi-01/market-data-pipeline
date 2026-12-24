# Market data pipeline

Fetches recent artificial intelligence papers from OpenAlex, stores a flattened copy in PostgreSQL, and keeps one row per paper.

## Setup

Use the existing virtual environment at `.venv`.

```powershell
.\.venv\Scripts\pip.exe install -r requirements.txt
```

Create a `.env` file in the project root with the Neon database password:

```
DB_PASSWORD=your_password
```

Optional OpenAlex settings: `OPENALEX_EMAIL` and `OPENALEX_API_KEY`.

## Run the pipeline

`pipeline.py` is the main entry point. `PapersPipeline` runs four steps in order and reuses the same fetch, schema, ingest, and quality-test logic as the standalone scripts.

```powershell
.\.venv\Scripts\python.exe pipeline.py
```

Optional flags:

```powershell
.\.venv\Scripts\python.exe pipeline.py --sample-limit 10 --reports-dir reports
```

`--sample-limit` is the maximum number of failing rows printed per quality test (default: 10). `--reports-dir` is where the quality reports are written (default: `reports/`).

### How the pipeline works

1. **Query OpenAlex for recent papers.** The pipeline looks up the Artificial Intelligence field and subfield, then downloads works published in the last 3 days. Results from the field and subfield queries are unioned by OpenAlex work ID. Papers stay in memory; this step does not write a JSON dump.

2. **Create the `papers` table if needed.** `simplified_schema.sql` is applied with `CREATE TABLE IF NOT EXISTS`. Nested OpenAlex works are stored as one row per paper, with `openalex_id` as the primary key.

3. **Upload the papers.** Each work is flattened onto the `papers` columns. Rows missing an ID or title are skipped, duplicate IDs in the fetched batch are dropped, and existing IDs already in the table are left unchanged with `ON CONFLICT (openalex_id) DO NOTHING`.

4. **Run data quality tests.** Four SQL checks run against the `papers` table:
   - `missing_required_fields`: required columns are present and titles/IDs are non-blank
   - `citation_count_validation`: `cited_by_count` is present and non-negative
   - `score_range_validation`: percentile and topic score are in `[0, 1]`; FWCI is non-negative
   - `duplicate_detection`: `openalex_id` values are unique; DOI values are unique when present

   The pipeline writes a Markdown report and a JSON report to `reports/`, named like `data_quality_report_YYYYMMDD_HHMMSS.md`. It exits with status `0` when every test passes and a non-zero status if any test fails.

## Fetch papers

`find_ai_papers.py` looks up the Artificial Intelligence field and subfield, downloads works published in the last 3 days, and writes a JSON dump to `temp/`.

```powershell
.\.venv\Scripts\python.exe find_ai_papers.py
```

The dump looks like `temp/ai_papers_YYYYMMDD_HHMMSS.json` and contains `fetched_at`, `query`, `count`, and a `papers` list of OpenAlex work objects.

## Create the papers table

`create_papers_table.py` applies `simplified_schema.sql` if the table does not already exist. Nested OpenAlex works are stored as one row per paper. `openalex_id` is the primary key.

```powershell
.\.venv\Scripts\python.exe create_papers_table.py
```

## Ingest a JSON dump

`ingest_papers.py` loads a JSON file, flattens each work onto the `papers` columns, creates the table if needed, and inserts the rows.

```powershell
.\.venv\Scripts\python.exe ingest_papers.py temp/ai_papers_YYYYMMDD_HHMMSS.json
```

The script accepts a dump with a `papers` list, a list of paper objects, or a single paper object. Duplicate `openalex_id` values in the file are dropped. Existing IDs already in the table are skipped with `ON CONFLICT (openalex_id) DO NOTHING`.

## Dashboard

`dashboard.py` connects to Neon and opens a Streamlit view of the `papers` table. Sidebar filters cover publication date, work type, research field, and open access. The latest publication date can look smaller if papers for that day are still being indexed.

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Then open [http://localhost:8501](http://localhost:8501).

### What the dashboard shows

**Headline metrics.** A single row shows paper count, open-access share, full-text share, cited share, solo-authored share, and international collaboration share (`countries_distinct_count` greater than 1). A compact bar under that row breaks open access into gold, green, hybrid, bronze, diamond, and closed.

**Trends and overview.** A full-width daily volume line, papers-by-day bars, day-over-day change, open-access / full-text / preprint rates by day, and a stacked work-type mix by day. The daily table includes volume, change, access rates, preprint share, average authors, and cited papers. A work-type chart sits below the trend block.

**Topics.** Distinct topic count, leading topic and its share, top topics, subfields, fields, and domains. A field comparison table shows paper count, open-access rate, average citations, and average authors.

**Journals and sources.** Distinct source count, share of the top two sources, journal share, top sources, source types, and a source-type comparison of volume, open access, full text, and average citations.

**Collaboration.** Average and median authors, average institutions, average countries, team-size bands, country-span bands, and collaboration by field.

**Impact.** Cited paper count, papers with 10 or more citations, average references, papers flagged in the top 10% of citations, citation bands, average citations by field, and the most cited papers. Citation counts are still low because the papers are recent.

**Geography.** Distinct lead countries and languages, missing lead-country share, top lead countries, and top languages.

**Data quality.** Completeness for DOI, first author, lead country, source, language, FWCI, citation percentile, and topic score, plus retracted-paper count. The four SQL checks from `data_quality_tests.py` run on the full table: required fields, citation counts, score ranges, and duplicates.

## Scripts

| File | Role |
|---|---|
| `pipeline.py` | Fetch papers, create the table, upload rows, and run quality tests |
| `find_ai_papers.py` | Fetch recent AI papers from OpenAlex into `temp/` |
| `ingest_papers.py` | Flatten a JSON dump and insert papers with deduplication |
| `create_papers_table.py` | Create the `papers` table from `simplified_schema.sql` |
| `data_quality_tests.py` | Run SQL data tests on the `papers` table and write a report |
| `dashboard.py` | Streamlit dashboard of fundamental insights from the papers table |
| `db_connection.py` | Open a connection to the Neon PostgreSQL database |
| `simplified_schema.sql` | Dashboard schema for the `papers` table |
