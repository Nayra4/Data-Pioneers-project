import re
import html
import pandas as pd

HTML_TAG = re.compile(r"<[^>]+>")
URL = re.compile(r"https?://\S+|www\.\S+")
SPACES = re.compile(r"\s+")

# Remove common emoji and symbol ranges
EMOJI = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA70-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]+",
    flags=re.UNICODE
)


def clean_text(text):
    if not isinstance(text, str):
        return ""

    text = html.unescape(text)
    text = text.lower()
    text = HTML_TAG.sub(" ", text)
    text = URL.sub(" ", text)
    text = EMOJI.sub(" ", text)
    text = SPACES.sub(" ", text)

    return text.strip()


def clean_reviews(df):
    df = df.copy()
    df["review_text"] = df["review_text"].apply(clean_text)
    return df 