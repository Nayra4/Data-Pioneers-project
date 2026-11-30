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

1. Create a virtual environment and install requirements:
   pip install -r requirements.txt
2. Copy .env.example to .env and fill in your PostgreSQL values.
3. Create the tables by running sql/schema.sql on your PostgreSQL database.
4. Run ingestion from the project root:
   python -m ingestion.run

Sample data is in data/sources/ (small samples only). The full Amazon Reviews 2023 dataset is not uploaded because of its license. Download it from https://amazon-reviews-2023.github.io

More details: [docs/handoff_team3.md](docs/handoff_team3.md) 