# AI-Enhanced Customer Feedback Data Pipeline

An ETL pipeline that ingests Amazon product reviews from several sources
(CSV, REST API, PostgreSQL), cleans and validates the text, enriches every
review with a Hugging Face sentiment model, stores the results in PostgreSQL,
and orchestrates everything with Apache Airflow.

Data: [Amazon Reviews 2023](https://amazon-reviews-2023.github.io) (McAuley Lab).

## Project structure

| Folder | Purpose |
|---|---|
| `ingestion/` | Read reviews from CSV, API and PostgreSQL |
| `processing/` | Text cleaning, validation and de-duplication |
| `quality/` | Data-quality checks |
| `mock_api/` | FastAPI service that acts as the API source |
| `ai/` | Sentiment model, tokenization, batch inference |
| `notebooks/` | Model comparison |
| `sql/` | Database schema |
| `dags/` | Airflow DAG |
| `dashboard/`, `analytics/` | Aggregations and dashboard |
| `docs/` | Architecture diagram and documentation |
| `tests/` | Unit tests |

## Ingestion: setup and run

Reviews are read from three sources (CSV, REST API, PostgreSQL) and stored in `raw_reviews`.

### Before you run (all three must be ready)

1. PostgreSQL must be running and reachable on the host and port set in `.env`. In our setup it runs in Docker (container `feedback-db`, host port 5433). Open Docker Desktop and start the container.
2. The mock API must be running. In a separate terminal, from the project root:
   uvicorn mock_api.main:app --port 8000
3. `.env` must exist (copy `.env.example` to `.env` and fill in your PostgreSQL values).

### Run

1. Create a virtual environment and install requirements:
   pip install -r requirements.txt
2. Create the tables by running `sql/schema.sql` on the database.
3. Run ingestion from the project root:
   python -m ingestion.run

Expected result: about 10,200 rows loaded into `raw_reviews` (CSV 4080, API 3060, DB 3060).

Common errors:
- Connection refused on port 8000: the mock API is not running (step 2 above).
- Connection refused on the database port: the PostgreSQL container is not running (step 1 above).

Sample data is in `data/sources/` (small samples only). The full Amazon Reviews 2023 dataset is not uploaded because of its license. Download it from https://amazon-reviews-2023.github.io

More details: [docs/handoff_team3.md](docs/handoff_team3.md) 