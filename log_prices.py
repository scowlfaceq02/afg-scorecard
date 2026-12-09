"""
log_prices.py — Price-history logger for Chart 3 (Probability Movement Tracker).

Run once per cycle (Mon/Wed/Fri) BEFORE 04_build_report.py.  It reads
approved_predictions.csv (which must already exist for that cycle) and appends
one row per market to data/price_history.csv, keyed by ticker + date.

The log is append-only.  Duplicate rows (same ticker + date) are silently
skipped, so it is safe to run the script more than once in a cycle.

Columns written
---------------
log_date          YYYY-MM-DD  (the report_date from approved_predictions.csv)
kalshi_ticker     str
market            str         (display label — taken from the same CSV)
category          str
kalshi_price      float       (0.0–1.0 decimal, as stored in the CSV)
afg_probability   float       (0.0–1.0 decimal)
recommendation    str

Usage
-----
    python3 log_prices.py
"""

import csv
import os
from datetime import date

PREDICTIONS_PATH = "data/approved_predictions.csv"
HISTORY_PATH = "data/price_history.csv"

HISTORY_COLUMNS = [
    "log_date",
    "kalshi_ticker",
    "market",
    "category",
    "kalshi_price",
    "afg_probability",
    "recommendation",
]


def load_existing_keys(path: str) -> set:
    """Return the set of (log_date, kalshi_ticker) pairs already in the log."""
    if not os.path.exists(path):
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {(r["log_date"], r["kalshi_ticker"]) for r in reader}


def main():
    if not os.path.exists(PREDICTIONS_PATH):
        print(f"ERROR: {PREDICTIONS_PATH} not found. Run after approved_predictions.csv is ready.")
        return

    with open(PREDICTIONS_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    existing_keys = load_existing_keys(HISTORY_PATH)

    new_rows = []
    for row in rows:
        ticker = row.get("kalshi_ticker", "").strip()
        log_date = row.get("report_date", str(date.today())).strip()
        if not ticker:
            continue
        if (log_date, ticker) in existing_keys:
            continue  # already logged this cycle
        new_rows.append({
            "log_date": log_date,
            "kalshi_ticker": ticker,
            "market": row.get("market", ""),
            "category": row.get("category", ""),
            "kalshi_price": row.get("kalshi_price", ""),
            "afg_probability": row.get("afg_probability", ""),
            "recommendation": row.get("recommendation", ""),
        })

    if not new_rows:
        print(f"log_prices.py: nothing new to log for {rows[0].get('report_date', '?') if rows else '?'}.")
        return

    file_exists = os.path.exists(HISTORY_PATH)
    with open(HISTORY_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HISTORY_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerows(new_rows)

    print(f"log_prices.py: appended {len(new_rows)} rows to {HISTORY_PATH}.")


if __name__ == "__main__":
    main()
