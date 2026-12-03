#!/usr/bin/env python
# coding: utf-8

# # Model evaluation: choosing the sentiment model (Team 2)
# 
# We compare pre-trained Hugging Face sentiment models on the **same sample of our reviews**, on CPU, using the exact same code the pipeline runs (`ai/sentiment.py`).
# 
# **Ground truth:** the star rating (1–2 → negative, 3 → neutral, 4–5 → positive). It's an approximation, since some people write negative text with 4 stars, but it's a fair yardstick for comparing models against each other.
# 
# **What we measure:** 3-class accuracy and macro-F1, positive/negative-only accuracy (fair to 2-class models), and speed in reviews per second.

# In[1]:


import os, sys, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report

# ---- parameters -----------------------------------------------------------
MODELS = os.getenv("EVAL_MODELS", ",".join([
    "distilbert/distilbert-base-uncased-finetuned-sst-2-english",   # light, 2 classes
    "cardiffnlp/twitter-roberta-base-sentiment-latest",            # 3 classes (with neutral)
    "nlptown/bert-base-multilingual-uncased-sentiment",            # 1-5 stars -> 3 classes
])).split(",")
SAMPLE_SIZE = int(os.getenv("EVAL_SAMPLE", 300))
SOURCE = os.getenv("EVAL_SOURCE", "db")            # "db" (clean_reviews) or "csv"
CSV_PATH = ROOT / "data/sample/reviews_sample.csv"
SEED = 42
LABELS = ["negative", "neutral", "positive"]


# ## 1. Load a labelled sample

# In[2]:


def rating_to_label(r):
    return "negative" if r <= 2 else "neutral" if r == 3 else "positive"

if SOURCE == "db":
    from sqlalchemy import text
    from common.db import get_engine
    with get_engine().connect() as conn:
        df = pd.read_sql(text('''
            SELECT c.review_id, c.clean_text AS text, MAX(r.rating) AS rating
            FROM clean_reviews c JOIN raw_reviews r USING (review_id)
            WHERE c.is_valid GROUP BY 1, 2'''), conn)
else:
    df = pd.read_csv(CSV_PATH).rename(columns={"review_text": "text"})
    df = df[df["text"].notna()].drop_duplicates("review_id")

df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
df = df[df["rating"].between(1, 5)].copy()
df["truth"] = df["rating"].map(rating_to_label)

# stratified sample: same share of each class as the data
sample = df.groupby("truth").sample(frac=min(1.0, SAMPLE_SIZE / len(df)), random_state=SEED).reset_index(drop=True)
print(len(sample), "reviews"); sample["truth"].value_counts()


# ## 2. Run every model

# In[ ]:


from ai.sentiment import SentimentModel

results, preds = [], {}
for name in MODELS:
    t0 = time.monotonic(); model = SentimentModel.load(name); load_s = time.monotonic() - t0
    texts = sample["text"].tolist()
    model.predict(texts[:8])                      # warm-up
    t0 = time.monotonic(); out = model.predict(texts); secs = time.monotonic() - t0
    y = [p.sentiment if p.ok else "error" for p in out]
    preds[name] = y
    truth = sample["truth"].tolist()
    pn = [(t, p) for t, p in zip(truth, y) if t != "neutral"]
    results.append({
        "model": name.split("/")[-1],
        "classes": model.n_classes,
        "accuracy_3class": accuracy_score(truth, y),
        "macro_f1_3class": f1_score(truth, y, labels=LABELS, average="macro", zero_division=0),
        "accuracy_pos_neg": accuracy_score([t for t, _ in pn], [p for _, p in pn]),
        "reviews_per_sec": len(texts) / secs,
        "avg_confidence": sum(p.confidence or 0 for p in out) / len(out),
        "errors": sum(not p.ok for p in out),
        "load_seconds": load_s,
    })
summary = pd.DataFrame(results).set_index("model").round(3)
summary


# ## 3. Compare

# In[ ]:


fig, axes = plt.subplots(1, 3, figsize=(15, 4))
summary["macro_f1_3class"].plot.barh(ax=axes[0], title="Macro-F1 (3 classes)", xlim=(0, 1))
summary["accuracy_pos_neg"].plot.barh(ax=axes[1], title="Accuracy pos/neg only", xlim=(0, 1))
summary["reviews_per_sec"].plot.barh(ax=axes[2], title="Speed (reviews/sec, CPU)")
for a in axes: a.set_ylabel("")
plt.tight_layout(); plt.show()


# In[ ]:


for name in MODELS:
    print("=" * 70, "\n", name)
    print(classification_report(sample["truth"], preds[name], labels=LABELS, zero_division=0))
    print(pd.DataFrame(confusion_matrix(sample["truth"], preds[name], labels=LABELS),
                       index=[f"true_{l}" for l in LABELS], columns=[f"pred_{l}" for l in LABELS]))


# ## 4. Where the chosen model disagrees with the rating

# In[ ]:


best = summary["macro_f1_3class"].idxmax()
best_full = next(m for m in MODELS if m.endswith(best))
s = sample.assign(pred=preds[best_full])
s[s["pred"] != s["truth"]][["rating", "truth", "pred", "text"]].head(15)


# ## 5. Decision
# 
# > Fill this in after running on the real data, in 3–4 lines for the presentation.
# 
# - **Chosen model:** `cardiffnlp/twitter-roberta-base-sentiment-latest` (set via `SENTIMENT_MODEL` in `.env`)
# - **Why:** _(e.g.)_ it's the only one that predicts *neutral* natively, which the schema and dashboard need. Its macro-F1 is ___ vs ___ for DistilBERT, at ___ reviews/sec on CPU, which is acceptable for a daily batch.
# - **Trade-off:** DistilBERT is ~___× faster but can't say "neutral" (3-star reviews get forced into pos/neg).
