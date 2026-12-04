# Ingestion: how to run it

## Setup
1. `pip install -r requirements.txt`
2. Create `.env` in the project root:
   `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DB_URL`
3. Start PostgreSQL. Two options, and `DB_URL` must match the one you pick:
   - the whole stack: `docker compose up -d postgres` -> port **5432**
   - only a database container (what we used on the laptop):
     `docker run -d --name feedback-db --env-file .env -p 5433:5432 -v feedback-pgdata:/var/lib/postgresql/data postgres:16` -> port **5433**
4. Create the tables using `sql/schema.sql`.

## Prepare the data (once)
```powershell
mkdir data\raw
curl.exe -L -o data\raw\All_Beauty.jsonl.gz "https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/All_Beauty.jsonl.gz"
curl.exe -L -o data\raw\meta_All_Beauty.jsonl.gz "https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_All_Beauty.jsonl.gz"
python ingestion/prepare_sources.py
python -m ingestion.db_source
```

## Run
1. Start the API: `uvicorn mock_api.main:app --port 8000`
2. Run: `python -m ingestion.run` (expected: 10200 rows)

## For Airflow
- Call `run_ingestion()` from `ingestion.run`.
- The mock API must run as a service in docker-compose.
- Set `DB_URL`, `API_URL`, `CSV_PATH`, `DB_CSV_PATH` to match the containers.
- The DAG calls `run_ingestion()` through `common/team1_adapter.py`, which also creates `src_db_reviews` once if it is missing.
- `src_db_reviews` is the database source table, not part of the shared contract.
## raw_reviews: columns and quick check

Columns: review_id, source, product_id, category, review_text, rating, review_date, ingested_at.
`source` tells where the row came from: csv, api or db. Duplicates are expected in raw_reviews (no primary key). Team 1 removes them in cleaning.

Expected rows after one run: 10200 in total (csv 4080, api 3060, db 3060).
Check it with this query:

SELECT source, count(*) FROM raw_reviews GROUP BY source;

Create the tables (once), from the project root in PowerShell. Use the same user and database names as in your .env:

Get-Content sql\schema.sql | docker exec -i feedback-db psql -U <POSTGRES_USER> -d <POSTGRES_DB>

Re-running is safe: `load_raw` truncates `raw_reviews` and reloads it, so a second run gives the same 10,200 rows (it does not add them twice).

Before running: Docker container `feedback-db` must be running and the mock API must be started:
uvicorn mock_api.main:app --port 8000  
