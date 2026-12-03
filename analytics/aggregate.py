"""
Team 3 - aggregations.

build_sentiment_summary(engine): the DAG's last task. Rebuilds
sentiment_summary (product x category x date x sentiment) from
enriched_reviews + clean_reviews in one transaction, so the dashboard
never sees a half-written table.

The report_* functions are the read side used by the dashboard.
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text

REBUILD_SQL = """
DELETE FROM sentiment_summary;

INSERT INTO sentiment_summary (product_id, category, date, sentiment, review_count, avg_confidence)
SELECT
    c.product_id,
    COALESCE(NULLIF(TRIM(c.category), ''), 'unknown') AS category,
    c.review_date::date                               AS date,
    e.sentiment,
    COUNT(*)                                          AS review_count,
    ROUND(AVG(e.confidence)::numeric, 4)              AS avg_confidence
FROM enriched_reviews e
JOIN clean_reviews  c ON c.review_id = e.review_id
WHERE c.is_valid
  AND c.review_date IS NOT NULL
  AND c.product_id  IS NOT NULL
GROUP BY 1, 2, 3, 4;
"""


def build_sentiment_summary(engine) -> int:
    with engine.begin() as conn:
        conn.exec_driver_sql(REBUILD_SQL)
        return int(conn.execute(text("SELECT COUNT(*) FROM sentiment_summary")).scalar_one())


# ----------------------------------------------------------------- read side
def _df(engine, sql: str, **params) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def _where(categories: list[str] | None, start=None, end=None) -> tuple[str, dict]:
    clauses, params = ["1=1"], {}
    if categories:
        keys = [f"c{i}" for i in range(len(categories))]
        clauses.append(f"category IN ({', '.join(':' + k for k in keys)})")
        params.update(dict(zip(keys, categories)))
    if start is not None:
        clauses.append("date >= :start")
        params["start"] = start
    if end is not None:
        clauses.append("date <= :end")
        params["end"] = end
    return " AND ".join(clauses), params


def report_kpis(engine, categories=None, start=None, end=None) -> dict:
    w, p = _where(categories, start, end)
    df = _df(engine, f"""
        SELECT COALESCE(SUM(review_count), 0) AS total,
               COALESCE(SUM(review_count) FILTER (WHERE sentiment = 'positive'), 0) AS pos,
               COALESCE(SUM(review_count) FILTER (WHERE sentiment = 'negative'), 0) AS neg,
               COUNT(DISTINCT product_id) AS products,
               ROUND(SUM(avg_confidence * review_count) / NULLIF(SUM(review_count), 0), 4) AS avg_conf
        FROM sentiment_summary WHERE {w}""", **p)
    row = df.iloc[0]
    total = int(row["total"])
    with engine.connect() as conn:
        failed = int(conn.execute(text("SELECT COUNT(DISTINCT review_id) FROM failed_inference")).scalar_one())
    return {
        "total_reviews": total,
        "products": int(row["products"]),
        "positive_pct": round(100 * int(row["pos"]) / total, 1) if total else 0.0,
        "negative_pct": round(100 * int(row["neg"]) / total, 1) if total else 0.0,
        "avg_confidence": float(row["avg_conf"]) if pd.notna(row["avg_conf"]) else None,
        "failed_inference": failed,
    }


def report_distribution(engine, categories=None, start=None, end=None) -> pd.DataFrame:
    w, p = _where(categories, start, end)
    return _df(engine, f"""
        SELECT sentiment, SUM(review_count)::int AS reviews
        FROM sentiment_summary WHERE {w}
        GROUP BY sentiment ORDER BY reviews DESC""", **p)


def report_trend(engine, categories=None, start=None, end=None, grain: str = "week") -> pd.DataFrame:
    if grain not in {"day", "week", "month"}:
        raise ValueError("grain must be day/week/month")
    w, p = _where(categories, start, end)
    return _df(engine, f"""
        SELECT DATE_TRUNC('{grain}', date)::date AS period, sentiment,
               SUM(review_count)::int AS reviews
        FROM sentiment_summary WHERE {w}
        GROUP BY 1, 2 ORDER BY 1, 2""", **p)


def report_by_category(engine, categories=None, start=None, end=None) -> pd.DataFrame:
    w, p = _where(categories, start, end)
    return _df(engine, f"""
        SELECT category, sentiment, SUM(review_count)::int AS reviews
        FROM sentiment_summary WHERE {w}
        GROUP BY 1, 2 ORDER BY 1, 2""", **p)


def report_worst_products(engine, categories=None, start=None, end=None,
                          min_reviews: int = 5, limit: int = 10) -> pd.DataFrame:
    """Products ranked by share of negative reviews (min_reviews avoids noise)."""
    w, p = _where(categories, start, end)
    p.update(min_reviews=min_reviews, limit=limit)
    return _df(engine, f"""
        SELECT product_id, MIN(category) AS category,
               SUM(review_count)::int AS total_reviews,
               COALESCE(SUM(review_count) FILTER (WHERE sentiment = 'negative'), 0)::int AS negative_reviews,
               ROUND(100.0 * COALESCE(SUM(review_count) FILTER (WHERE sentiment = 'negative'), 0)
                     / SUM(review_count), 1) AS negative_pct
        FROM sentiment_summary WHERE {w}
        GROUP BY product_id
        HAVING SUM(review_count) >= :min_reviews
        ORDER BY negative_pct DESC, total_reviews DESC
        LIMIT :limit""", **p)


def list_categories(engine) -> list[str]:
    return _df(engine, "SELECT DISTINCT category FROM sentiment_summary ORDER BY 1")["category"].tolist()


def date_bounds(engine):
    df = _df(engine, "SELECT MIN(date) AS lo, MAX(date) AS hi FROM sentiment_summary")
    return df.iloc[0]["lo"], df.iloc[0]["hi"]
