# AI-Enhanced Customer Feedback Data Pipeline

An ETL pipeline that ingests Amazon product reviews from three sources (CSV, REST API, PostgreSQL), cleans and validates the text, enriches every review with a Hugging Face sentiment model, stores the results in PostgreSQL, and orchestrates everything with Apache Airflow. A dashboard shows the results.

Data: [Amazon Reviews 2023](https://amazon-reviews-2023.github.io) (McAuley Lab), category **All Beauty**: a 10,000-review sample, split into the three sources, with errors and duplicates injected on purpose (`data/sources/`).

Data Engineering Capstone · Data Pioneers · team of 6 in 3 sub-teams

![Architecture](docs/architecture.png)

---

## 1. Quick start

Requirements: **Docker Desktop**, **Git**. Python 3.11 or newer (developed on 3.13) is only needed to run scripts outside Docker.

`.env` is optional. Without it, Docker uses local defaults. To change passwords or settings: `cp .env.example .env` and edit it.

```bash
git clone https://github.com/Nayra4/Data-Pioneers-project.git && cd Data-Pioneers-project
docker compose up -d --build         # first build takes a few minutes (torch CPU)
```

| Service | URL | Login |
|---|---|---|
| Airflow UI | http://localhost:8080 | `admin` / `admin123` (or your values in `.env`) |
| Dashboard | http://localhost:8501 | — |
| Mock API (Team 1 source) | http://localhost:8000/reviews | — |
| PostgreSQL (DBeaver) | `localhost:5432`, database `feedback_db` | `p7_user` / `p7_local_pass` (or your values in `.env`) |

Run the pipeline: in Airflow, **unpause `feedback_pipeline` and click ▶ Trigger DAG**. After that it also runs daily at 02:00 Cairo time.

Expected after one run: `raw_reviews` 10,200 rows (csv 4,080 · api 3,060 · db 3,060), `clean_reviews` 10,000 rows (9,788 valid, 212 invalid), and 9,788 rows in `enriched_reviews`.

> ⚠️ If you already ran an older version, reset the database once: `docker compose down -v`, because the table types changed to match Team 1.

Faster image while testing (no torch/transformers):
`docker compose build --build-arg INSTALL_AI=false && docker compose up -d`
The `enrich` task then **fails** with a message saying torch is missing. To run the pipeline with fake sentiment on purpose, set `USE_STUBS=true` in `.env`: the stub marks every row it writes with `model_name = stub-rating-heuristic` and the task log prints a warning banner. Fake numbers are never presented as model results.

Stop with `docker compose down` (data is kept). To wipe the database and re-create the tables, use `docker compose down -v`.

### Run without Airflow (quick local test)

```bash
pip install -r requirements/dev.txt
uvicorn mock_api.main:app --port 8000          # terminal 1: Team 1's API source
python scripts/run_pipeline_local.py --reset    # terminal 2: same 5 steps as the DAG
streamlit run dashboard/app.py
```

---

## 2. Pipeline (DAG `feedback_pipeline`)

```
ingest → clean → quality_check → enrich → aggregate
```

| Task | Owner | Does | Writes |
|---|---|---|---|
| `ingest` | Team 1 | Reads CSV + mock API + `src_db_reviews` and unifies the columns | `raw_reviews` |
| `clean` | Team 1 | HTML/URL/emoji removal, lowercase, validation, dedup (id, and text within the same product) | `clean_reviews` |
| `quality_check` | Team 1 | Row counts, nulls, ratings, dates, duplicates (`quality.checks.validate_quality` raises `DataQualityError`). **Bad data → the run stops** | — |
| `enrich` | Team 2 | HF sentiment + confidence, batch inference, retry | `enriched_reviews`, `failed_inference` |
| `aggregate` | Team 3 | Rebuilds daily aggregates in one transaction | `sentiment_summary` |

Settings: `retries=2` with exponential backoff (quality_check has 0 retries, since bad data won't fix itself), `max_active_runs=1`, `catchup=False`, and each task logs its function, duration and result (also visible in XCom).

### How the teams plug in

The DAG calls one function per step (`common/contracts.py`). Team 1's functions are used **as they are**: `common/team1_adapter.py` wraps them so they fit the DAG, and none of Team 1's code was changed.

| Step | Team code called | Through |
|---|---|---|
| ingest | `ingestion.run.run_ingestion()` | `common.team1_adapter.run_ingestion` (also creates `src_db_reviews` once if it's missing) |
| clean | `processing.cleaning_pipeline.run_cleaning()` | `common.team1_adapter.run_cleaning` |
| quality_check | `quality.checks.validate_quality(df, clean=...)` | `common.team1_adapter.run_quality_checks`. Raises `DataQualityError` if raw is empty, more than `QC_MAX_BAD_RATING_RATIO` (10%) of ratings are outside 1-5, more than `QC_MAX_BAD_DATE_RATIO` (10%) of dates are unreadable, valid rows are under `QC_MIN_VALID_RATIO` (50%), a valid row has empty text, or `clean_reviews` has duplicate ids |
| enrich | `ai.enrich.run_enrichment(engine)` | called directly |
| aggregate | `analytics.aggregate.build_sentiment_summary(engine)` | called directly |

Team 1's code connects via `DB_URL`, `API_URL`, `CSV_PATH` and `DB_CSV_PATH`. Inside Docker, `docker-compose.yaml` points them at the containers. Re-runs are safe: ingestion truncates and reloads `raw_reviews`, cleaning empties and refills `clean_reviews` (the table is not dropped, so its primary key stays), and enrichment only processes reviews that are not in `enriched_reviews` yet.

`USE_STUBS` in `.env` decides whether the **stubs** in `pipeline_stubs/` are used: `auto` (default) and `false` run the real team code, and if a real module can't be imported the task fails with a message naming what is missing (for `enrich`: CPU torch + `requirements/ai.txt`). `true` runs the stubs on purpose, for a demo without the real code. ⚠️ The enrich stub fakes sentiment from the star rating (`model_name = stub-rating-heuristic`), logs a warning banner and returns `stub: true`. It is not model output.

---

## 3. Database (shared contract — `sql/schema.sql`)

Table and column names are frozen. Any change must be announced to all teams first.

| Table | Owner | Key columns |
|---|---|---|
| `src_db_reviews` | Team 1 | the "database" source (made by `ingestion.db_source`, not part of the contract) |
| `raw_reviews` | Team 1 | `review_id, source, product_id, category, review_text, rating, review_date, ingested_at` |
| `clean_reviews` | Team 1 | `review_id, product_id, category, clean_text, review_date, is_valid` |
| `enriched_reviews` | Team 2 | `review_id (PK), sentiment, confidence, model_name, processed_at` |
| `failed_inference` | Team 2 | `review_id, error_message, attempts, failed_at` |
| `sentiment_summary` | Team 3 | `product_id, category, date, sentiment, review_count, avg_confidence` |

Notes:
- `raw_reviews` has no primary key on purpose: duplicates are expected there, and cleaning removes them.
- `clean_reviews` is emptied and refilled by cleaning on every run (`TRUNCATE` + append, so `review_id` stays the primary key), so no other table holds a foreign key to it.
- Invalid rows stay in `clean_reviews` with `is_valid = FALSE` so they can be reported.
- `review_date` is a TIMESTAMP; `sentiment_summary` groups it by day.
- `sentiment` ∈ `positive | negative | neutral`, and `confidence` ∈ [0, 1] (enforced by CHECK constraints).

---

## 4. Dashboard

Streamlit + Plotly, reading `sentiment_summary` only:
- KPIs: reviews analysed, products, % positive and % negative, average model confidence, failed inferences
- Sentiment distribution (donut)
- Trend by day, week or month
- Sentiment by category
- Worst products ranked by % negative, with a minimum-reviews filter
- Filters: category, date range

---

## 5. Repository layout

```
docker-compose.yaml        Postgres + Mock API + Airflow + Dashboard (one command)
docker/                    Dockerfiles + DB init script
sql/schema.sql             all tables (shared contract)
data/sources/              Team 1 sample data: csv / api / db sources
ingestion/ processing/     Team 1: ingestion, cleaning
quality/ mock_api/         Team 1: quality checks, FastAPI source
ai/ notebooks/             Team 2: sentiment model, model comparison
dags/feedback_pipeline.py  Team 3: the Airflow DAG
common/                    Team 3: db engine, step contract, Team 1 adapter
analytics/ dashboard/      Team 3: aggregations, Streamlit dashboard
pipeline_stubs/            fallbacks used only if a team's code can't load
scripts/                   local runner, sample data generator
docs/                      architecture diagram, Team 1 handoff notes
tests/                     DAG + AI tests
```

---

## 6. Working together

- One repo, one branch per team (`team1-ingestion`, `team1-cleaning`, `team2-team3-integration`), with PRs into `main`.
- No secrets in code: everything goes in `.env`, which is git-ignored.
- Two short syncs a week to review progress and merge.
- Each team writes its own section below.

---

## 7. Team sections

### Team 1 — Ingestion, Cleaning, Data Quality

Inside Docker/Airflow everything below runs automatically. These are Team 1's original instructions for running their part on its own. More details: [docs/handoff_team3.md](docs/handoff_team3.md)

#### Ingestion: setup and run (standalone, without Docker)

Reviews are read from three sources (CSV, REST API, PostgreSQL) and stored in `raw_reviews`.

##### Before you run (all three must be ready)

1. PostgreSQL must be running and reachable on the host and port in `DB_URL`. Two setups are used: `docker compose up` gives port **5432** (database `feedback_db`), a standalone container (`docker run -p 5433:5432 ... --name feedback-db`) gives **5433**. `DB_URL` has to match the one you use.
2. The mock API must be running. In a separate terminal, from the project root:
   uvicorn mock_api.main:app --port 8000
3. `.env` must exist (copy `.env.example` to `.env` and fill in your PostgreSQL values).

##### Run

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

#### Cleaning (standalone)

Prerequisite: ingestion has been run, so raw_reviews has 10200 rows (see the run section above).

Run from the project root:

python -m processing.cleaning_pipeline

What it does: reads raw_reviews, cleans review_text (decodes HTML entities, lowercases, removes HTML tags, URLs and emojis, collapses spaces), flags invalid rows in is_valid, drops duplicate review_id values and duplicate texts **for the same product** (the same words under a different product are a real, separate review, so they stay), and writes the table clean_reviews. Every run empties the table and refills it, keeping the `review_id` primary key.

Expected output: Raw rows 10200, Valid rows 9788, Invalid rows 212, Saved rows 10000.

clean_reviews columns: review_id, product_id, category, clean_text, review_date, is_valid. Invalid rows are kept and flagged, not deleted.


### Team 2 — AI Transformation

| File | What it does |
|---|---|
| `ai/sentiment.py` | Loads the model and tokenizer, tokenizes with truncation to 512 tokens, runs batch inference on CPU, maps labels to positive/negative/neutral |
| `ai/enrich.py` | `run_enrichment(engine)` is the one function the DAG calls: `clean_reviews` → `enriched_reviews` / `failed_inference` |
| `ai/config.py` | Every setting comes from `.env` (model, batch size, retries, limits) |
| `ai/llm_extract.py` | Optional: a local LLM (Ollama + LangChain) extracts product, issue_type, complaint and requested_action → `review_insights` |
| `notebooks/model_eval.ipynb` | Compares 3 models on the same sample: macro-F1, accuracy, speed, confusion matrices |

**Default model:** `cardiffnlp/twitter-roberta-base-sentiment-latest`. It has 3 classes natively (negative, neutral, positive), which match the schema. You can switch models from `.env` (`SENTIMENT_MODEL`) without touching code. The final choice and the numbers behind it are in the notebook.

**Failure handling, in layers:**
1. A failing batch is retried (`tenacity`, exponential backoff, `INFERENCE_MAX_ATTEMPTS`).
2. If it still fails, each review in it is retried on its own, so one bad text doesn't take down the other 31.
3. Reviews that still fail go to `failed_inference` with the error and attempt count, and **the task does not fail**.
4. The next run retries them. On success they leave `failed_inference`, and after `INFERENCE_MAX_TOTAL_ATTEMPTS` they're given up.
5. The task fails (and Airflow retries it) only when the model can't load or the DB is down.

Other behaviour: results are committed every `ENRICH_CHUNK_SIZE` rows, so a crash keeps the finished work. Runs are idempotent (only pending reviews are processed). Empty text is recorded as a failure instead of being sent to the model.

**Speed tip:** the first run downloads the model (~500 MB) into the `hf-cache` volume. To pre-download it:
`docker compose exec airflow-scheduler python -c "from ai.sentiment import SentimentModel; SentimentModel.load()"`

**Run the model comparison** (locally, outside Docker):
```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements/notebook.txt
jupyter notebook notebooks/model_eval.ipynb      # EVAL_SOURCE=csv to use the sample CSV instead of the DB
```

**Optional LLM extraction:** install Ollama, then `ollama pull llama3.2:3b`, `pip install -r requirements/llm.txt`, and `python -m ai.llm_extract --limit 50`.

Tests: `pytest tests` (DB tests skip when PostgreSQL is not reachable, `test_ai` needs torch, `test_dag_integrity` needs Airflow)

### Team 3 — Orchestration, Storage, Analytics
Docker environment, schema, DAG, aggregations, dashboard, architecture and README (this file).

---

## 8. Results

_TODO: fill in after the run on the real dataset: total reviews, % valid, sentiment split, top negative products, average confidence, run time per task, plus dashboard screenshots._

---

## Tech stack
Python 3.11+ (3.13 on the dev machine) · Apache Airflow 2.10.5 · PostgreSQL 16 · pandas · SQLAlchemy · Hugging Face Transformers (CPU) · Streamlit · Plotly · Docker Compose
