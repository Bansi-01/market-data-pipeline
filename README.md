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

## Scripts

| File | Role |
|---|---|
| `find_ai_papers.py` | Fetch recent AI papers from OpenAlex into `temp/` |
| `ingest_papers.py` | Flatten a JSON dump and insert papers with deduplication |
| `create_papers_table.py` | Create the `papers` table from `simplified_schema.sql` |
| `db_connection.py` | Open a connection to the Neon PostgreSQL database |
| `simplified_schema.sql` | Dashboard schema for the `papers` table |
