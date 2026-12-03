"""
Generate a small, deliberately dirty sample dataset so Team 3 can run the
whole pipeline before Team 1 delivers the real Amazon/Kaggle data.

    python scripts/generate_sample_data.py            # -> data/sample/reviews_sample.csv
    python scripts/generate_sample_data.py --rows 2000
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "sample" / "reviews_sample.csv"

CATEGORIES = {
    "Electronics": ["headphones", "charger", "smart watch", "speaker", "keyboard"],
    "Home & Kitchen": ["blender", "kettle", "air fryer", "knife set", "coffee maker"],
    "Clothing": ["jacket", "running shoes", "jeans", "t-shirt", "dress"],
}
POS = ["Great {p}, works perfectly!", "Love this {p}. Excellent quality for the price.",
       "The {p} arrived fast and exceeded my expectations.", "Very happy with the {p}, would buy again."]
NEU = ["The {p} is okay, nothing special.", "Average {p}. Does the job but could be better.",
       "{p} is fine, delivery was a bit slow."]
EXTRA = ["", " Battery life is {d} hours.", " Used it for {d} days.", " Bought it as a gift.",
         " Packaging was {adj}.", " Customer service was {adj}.", " Size {d} fits as expected.",
         " Compared to my old one it is {adj}.", " Delivery took {d} days."]
ADJ = ["good", "bad", "fine", "excellent", "slow", "average", "great", "poor"]
NEG = ["Terrible {p}, stopped working after a week.", "Very disappointed with this {p}. Poor quality.",
       "The {p} broke on day two, asking for a refund.", "Waste of money, the {p} is not as described."]


def make(rows: int, seed: int = 7) -> pd.DataFrame:
    rnd = random.Random(seed)
    products = [(f"P{c[:2].upper()}{i:03d}", c, n)
                for c, names in CATEGORIES.items() for i, n in enumerate(names * 2, 1)]
    # a few "bad" products get mostly negative reviews -> visible in the dashboard
    bad = {p[0] for p in rnd.sample(products, 4)}
    start = date(2026, 6, 1)
    recs = []
    for i in range(rows):
        pid, cat, name = rnd.choice(products)
        if pid in bad:
            rating = rnd.choices([1, 2, 3, 4, 5], [45, 25, 15, 10, 5])[0]
        else:
            rating = rnd.choices([1, 2, 3, 4, 5], [7, 8, 15, 30, 40])[0]
        pool = POS if rating >= 4 else NEG if rating <= 2 else NEU
        recs.append({
            "review_id": f"R{i + 1:06d}",
            "product_id": pid,
            "category": cat,
            "review_text": rnd.choice(pool).format(p=name)
            + rnd.choice(EXTRA).format(d=rnd.randint(2, 40), adj=rnd.choice(ADJ))
            + rnd.choice(EXTRA).format(d=rnd.randint(2, 40), adj=rnd.choice(ADJ)),
            "rating": rating,
            "review_date": (start + timedelta(days=rnd.randint(0, 170))).isoformat(),
        })
    df = pd.DataFrame(recs)

    # ---- inject dirt so the cleaning step has something to show ----
    n = len(df)
    idx = lambda k: rnd.sample(range(n), k)  # noqa: E731
    for j in idx(n // 25):
        df.at[j, "review_text"] = f"<p>{df.at[j, 'review_text']}</p> see https://shop.example.com/{j}"
    for j in idx(n // 50):
        df.at[j, "review_text"] = "   " + df.at[j, "review_text"].upper() + "   "
    for j in idx(n // 60):
        df.at[j, "review_text"] = None
    for j in idx(n // 80):
        df.at[j, "rating"] = rnd.choice([0, 7, -1])
    for j in idx(n // 80):
        df.at[j, "review_date"] = rnd.choice(["2026-13-45", "not a date", ""])
    dupes = df.sample(n // 20, random_state=seed)                    # exact duplicates
    df = pd.concat([df, dupes], ignore_index=True)
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=1500)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    data = make(a.rows)
    data.to_csv(a.out, index=False)
    print(f"wrote {len(data)} rows -> {a.out}")
