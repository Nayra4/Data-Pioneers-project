"""
Team 3 - Customer Feedback Sentiment Dashboard (Streamlit + Plotly)

    streamlit run dashboard/app.py        # http://localhost:8501

Reads only sentiment_summary (+ failed_inference count), which the DAG's
aggregate task rebuilds on every run.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from analytics import aggregate as agg  # noqa: E402
from common.db import get_engine  # noqa: E402

COLORS = {"positive": "#2E9E5B", "neutral": "#9AA0A6", "negative": "#D64545"}
ORDER = {"sentiment": ["positive", "neutral", "negative"]}

st.set_page_config(page_title="Customer Feedback Sentiment", page_icon="📊", layout="wide")


@st.cache_resource
def engine():
    return get_engine()


@st.cache_data(ttl=60)
def load(name: str, cats: tuple, start, end, **kw):
    fn = getattr(agg, name)
    return fn(engine(), list(cats) or None, start, end, **kw)


st.title("Customer Feedback Sentiment")
st.caption("Project 7 · AI-Enhanced Customer Feedback Data Pipeline")

try:
    lo, hi = agg.date_bounds(engine())
    categories = agg.list_categories(engine())
except Exception as exc:  # DB down or schema missing
    st.error(f"Can't reach the database: {exc}")
    st.stop()

if lo is None:
    st.info("sentiment_summary is empty — trigger the `feedback_pipeline` DAG in Airflow first.")
    st.stop()

# ---------------------------------------------------------------- filters
with st.sidebar:
    st.header("Filters")
    picked = st.multiselect("Category", categories, default=categories)
    dr = st.date_input("Date range", value=(lo, hi), min_value=lo, max_value=hi)
    start, end = (dr if isinstance(dr, tuple) and len(dr) == 2 else (lo, hi))
    grain = st.radio("Trend by", ["day", "week", "month"], index=1, horizontal=True)
    min_reviews = st.slider("Min reviews for 'worst products'", 1, 50, 5)
    if st.button("Refresh data"):
        st.cache_data.clear()

cats = tuple(picked)

# ---------------------------------------------------------------- KPIs
k = load("report_kpis", cats, start, end)
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Reviews analysed", f"{k['total_reviews']:,}")
c2.metric("Products", k["products"])
c3.metric("Positive", f"{k['positive_pct']}%")
c4.metric("Negative", f"{k['negative_pct']}%")
c5.metric("Avg model confidence", f"{k['avg_confidence']:.2f}" if k["avg_confidence"] else "—",
          help=f"{k['failed_inference']} reviews in failed_inference")

# ---------------------------------------------------------------- charts
left, right = st.columns([1, 2])
with left:
    st.subheader("Sentiment distribution")
    dist = load("report_distribution", cats, start, end)
    fig = px.pie(dist, names="sentiment", values="reviews", hole=0.55,
                 color="sentiment", color_discrete_map=COLORS, category_orders=ORDER)
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), legend_title_text="")
    st.plotly_chart(fig, width="stretch")

with right:
    st.subheader(f"Sentiment trend by {grain}")
    trend = load("report_trend", cats, start, end, grain=grain)
    fig = px.line(trend, x="period", y="reviews", color="sentiment", markers=True,
                  color_discrete_map=COLORS, category_orders=ORDER)
    fig.update_layout(margin=dict(t=10, b=10), xaxis_title="", yaxis_title="Reviews", legend_title_text="")
    st.plotly_chart(fig, width="stretch")

left, right = st.columns([1, 1])
with left:
    st.subheader("Sentiment by category")
    bycat = load("report_by_category", cats, start, end)
    fig = px.bar(bycat, x="category", y="reviews", color="sentiment", barmode="stack",
                 color_discrete_map=COLORS, category_orders=ORDER)
    fig.update_layout(margin=dict(t=10, b=10), xaxis_title="", yaxis_title="Reviews", legend_title_text="")
    st.plotly_chart(fig, width="stretch")

with right:
    st.subheader("Worst products (by % negative)")
    worst = load("report_worst_products", cats, start, end, min_reviews=min_reviews)
    if worst.empty:
        st.info("No product has enough reviews for the current filters.")
    else:
        fig = px.bar(worst.sort_values("negative_pct"), x="negative_pct", y="product_id",
                     orientation="h", text="negative_pct", hover_data=["category", "total_reviews"],
                     color_discrete_sequence=[COLORS["negative"]])
        fig.update_traces(texttemplate="%{text}%", textposition="outside")
        fig.update_layout(margin=dict(t=10, b=10), xaxis_title="% negative", yaxis_title="")
        st.plotly_chart(fig, width="stretch")

with st.expander("Worst products — table"):
    st.dataframe(worst, width="stretch", hide_index=True)
