"""
AFG Fix v2 — verify_afg.py failures of December 9th, 2026
(replaces the first fix_verify_2026-12-09.py)

Run from C:\\Users\\qwhit\\AFG\\ AFTER copying the corrected December 9th
approved_predictions.csv and approved_narrative.md into data\\:
    python fix_verify_2026-12-09.py

Everything it prints is also written to logs\\fix_verify_2026-12-09.log.
A backup of the database, the CSV and the narrative is made first.

  1. Chambliss (KXHEISMAN-27-TCHAM). Kalshi settled it early (No) and
     05_update_scorecard.py recorded the outcome without a settlement date.
     This writes Kalshi's settlement date into resolution_date. If Kalshi shows
     it unsettled, the outcome is cleared and the row reopened instead.
  2. Burrow (KXNFLMVP-27-JBUR). Deletes the BUY YES logged December 9th
     (a publishing error) and restores the earlier BUY NO rows to closed
     as of November 20th, 2026.
  3. Empty published_date. Copies report_date into published_date where empty.
  4. Contract codes. Asks Kalshi for every ticker in today's CSV. For the three
     that return Not Found (the two impeachment contracts and Steven Cheung),
     it looks up the real code on Kalshi and, if exactly one match is found,
     corrects it in the database, the CSV and the narrative.
"""

import csv
import datetime as dt
import re
import shutil
import sqlite3
import sys

import requests

DB = "afg_scorecard.db"
CSV = "data/approved_predictions.csv"
NARR = "data/approved_narrative.md"
LOG = "logs/fix_verify_2026-12-09.log"
API = "https://api.elections.kalshi.com/trade-api/v2"
TODAY = dt.date.today()

_log = open(LOG, "w", encoding="utf-8")
def say(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    _log.write(s + "\n")
    _log.flush()


def pdate(v):
    if not v:
        return None
    t = str(v).strip()[:10]
    for f in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(t, f).date()
        except ValueError:
            pass
    return None


def get(path, **params):
    try:
        r = requests.get(API + path, params=params, timeout=20)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()
    except Exception as e:
        say(f"    Kalshi error on {path}: {e}")
        return "ERROR"


def market(t):
    """Kalshi market dict, None if Kalshi says Not Found, or "ERROR" if unreachable."""
    err = False
    for p in (f"/markets/{t}", f"/historical/markets/{t}"):
        d = get(p)
        if isinstance(d, dict) and d.get("market"):
            return d["market"]
        err = err or d == "ERROR"
    return "ERROR" if err else None


def list_markets(**params):
    out, cursor = [], None
    for _ in range(10):
        q = dict(params, limit=200)
        if cursor:
            q["cursor"] = cursor
        d = get("/markets", **q)
        if not isinstance(d, dict):
            break
        out += d.get("markets", [])
        cursor = d.get("cursor")
        if not cursor:
            break
    return out


def desc(m):
    return " | ".join(str(m.get(k, "")) for k in ("ticker", "title", "yes_sub_title", "close_time", "status"))


# ── backups ───────────────────────────────────────────────────────────────────
stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
for f in (DB, CSV, NARR):
    shutil.copyfile(f, f"{f}.bak_{stamp}")
say(f"Backups written with suffix .bak_{stamp}\n")

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
cols = {r[1] for r in conn.execute("PRAGMA table_info(predictions)")}
both = "kalshi_ticker" in cols and "ticker" in cols
WHERE_T = "(ticker=? OR kalshi_ticker=?)" if both else ("ticker=?" if "ticker" in cols else "kalshi_ticker=?")
def ta(t):
    return (t, t) if both else (t,)

# ── 1. premature resolutions ─────────────────────────────────────────────────
say("STEP 1: premature resolutions")
found = False
for r in conn.execute("SELECT * FROM predictions WHERE outcome IS NOT NULL AND outcome!='' "
                      "AND status NOT IN ('Void','Superseded')").fetchall():
    d = pdate(r["close_date"]) if "close_date" in cols else None
    rd = pdate(r["resolution_date"]) if "resolution_date" in cols else None
    if not (d and d > TODAY and (rd is None or rd > TODAY)):
        continue
    found = True
    t = r["ticker"] if "ticker" in cols and r["ticker"] else r["kalshi_ticker"]
    m = market(t)
    if m == "ERROR":
        say(f"  id={r['id']} {t}: Kalshi could not be reached; row left unchanged")
        continue
    m = m or {}
    res, st = m.get("result", ""), m.get("status", "")
    say(f"  id={r['id']} {t} outcome={r['outcome']} close_date={r['close_date']} | Kalshi status={st} result={res}")
    stored = str(r["outcome"]).strip().upper()
    stored = 1 if stored in ("1", "1.0", "YES") else 0 if stored in ("0", "0.0", "NO") else None
    if res in ("yes", "no") and stored == (1 if res == "yes" else 0):
        cands = [pdate((m.get(k) or "")[:10]) for k in ("settlement_ts", "close_time", "expiration_time")]
        cands = [c for c in cands if c and c <= TODAY]
        when = min(cands) if cands else TODAY
        conn.execute("UPDATE predictions SET resolution_date=? WHERE id=?", (when.isoformat(), r["id"]))
        say(f"    settled early by Kalshi -> resolution_date = {when}")
    else:
        sets = ["outcome=NULL", "status='Open'"]
        if "resolution_date" in cols:
            sets.append("resolution_date=NULL")
        if "resolved" in cols:
            sets.append("resolved=0")
        conn.execute(f"UPDATE predictions SET {', '.join(sets)} WHERE id=?", (r["id"],))
        say("    not settled on Kalshi (or result differs) -> reopened")
if not found:
    say("  none found")

# ── 2. Burrow ─────────────────────────────────────────────────────────────────
say("\nSTEP 2: Burrow KXNFLMVP-27-JBUR")
dcol = "report_date" if "report_date" in cols else "published_date"
n_del = 0
for r in conn.execute(f"SELECT id, {dcol} AS d FROM predictions WHERE {WHERE_T} AND recommendation='BUY YES' "
                      f"AND (outcome IS NULL OR outcome='')", ta("KXNFLMVP-27-JBUR")).fetchall():
    if pdate(r["d"]) == dt.date(2026, 12, 9) or r["d"] in (None, ""):
        conn.execute("DELETE FROM predictions WHERE id=?", (r["id"],))
        n_del += 1
        say(f"  deleted id={r['id']} BUY YES (date {r['d']})")
say(f"  {n_del} row(s) deleted")
if "afg_closed" in cols:
    n = conn.execute(f"UPDATE predictions SET afg_closed=1, afg_closed_date='2026-11-20', "
                     f"afg_closed_reason='AFG published NO TRADE on 2026-11-20' "
                     f"WHERE {WHERE_T} AND COALESCE(afg_closed,0)=0 AND (outcome IS NULL OR outcome='')",
                     ta("KXNFLMVP-27-JBUR")).rowcount
    say(f"  {n} earlier BUY NO row(s) restored to closed (2026-11-20)")

# ── 3. published_date backfill ───────────────────────────────────────────────
say("\nSTEP 3: empty published_date")
if {"report_date", "published_date"} <= cols:
    n = conn.execute("UPDATE predictions SET published_date=report_date WHERE (published_date IS NULL OR "
                     "published_date='') AND report_date IS NOT NULL AND report_date!=''").rowcount
    say(f"  filled on {n} row(s)")

# ── 4. contract codes ─────────────────────────────────────────────────────────
say("\nSTEP 4: contract codes in today's CSV")
rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
bad, unchecked = [], 0
for r in rows:
    t = r["kalshi_ticker"]
    m = market(t)
    if m == "ERROR":
        unchecked += 1
        say(f"  UNCHECKED  {t}  (Kalshi could not be reached)")
    elif m is None:
        bad.append(t)
        say(f"  NOT FOUND  {t}  ({r['market']})")
say(f"  {len(rows) - len(bad) - unchecked} of {len(rows)} codes found on Kalshi, {len(bad)} not found, {unchecked} unchecked")

fixes = {}
def pick(old, cands, label):
    say(f"\n  Looking up {old} ({label}): {len(cands)} candidate(s)")
    for c in cands:
        say("    " + desc(c))
    if len(cands) == 1:
        fixes[old] = cands[0]["ticker"]
        say(f"    -> {old} becomes {cands[0]['ticker']}")
    else:
        say("    -> not changed (needs exactly one match); send this log to Claude")

if "KXTRUMPADMINLEAVE-26DEC31-SCHE" in bad:
    ms = list_markets(event_ticker="KXTRUMPADMINLEAVE-26DEC31")
    pick("KXTRUMPADMINLEAVE-26DEC31-SCHE",
         [m for m in ms if "cheung" in (m.get("title", "") + m.get("yes_sub_title", "") + m.get("subtitle", "")).lower()],
         "Steven Cheung")
imp = [t for t in bad if t.startswith("KXIMPEACH")]
if imp:
    ms = list_markets(series_ticker="KXIMPEACH")
    say("\n  All KXIMPEACH markets on Kalshi:")
    for m in ms:
        say("    " + desc(m))
    want = {"KXIMPEACH-27OCT01": ("oct", dt.date(2027, 10, 1)), "KXIMPEACH-27AUG01": ("aug", dt.date(2027, 8, 1))}
    for old in imp:
        mon, day = want.get(old, (None, None))
        if not mon:
            continue
        c = []
        for m in ms:
            text = (m.get("title", "") + " " + m.get("yes_sub_title", "") + " " + m.get("ticker", "")).lower()
            close = pdate((m.get("close_time") or "")[:10])
            if (mon in text and "27" in text) or (close and abs((close - day).days) <= 2):
                c.append(m)
        uniq = {m["ticker"]: m for m in c}
        pick(old, list(uniq.values()), f"House impeaches Trump before {day:%B} 1st, {day.year}")

if fixes:
    say("\n  Applying code corrections")
    for old, new in fixes.items():
        if "kalshi_ticker" in cols:
            conn.execute("UPDATE predictions SET kalshi_ticker=? WHERE kalshi_ticker=?", (new, old))
        if "ticker" in cols:
            conn.execute("UPDATE predictions SET ticker=? WHERE ticker=?", (new, old))
        for f in (CSV, NARR):
            s = open(f, encoding="utf-8").read()
            if old in s:
                open(f, "w", encoding="utf-8").write(s.replace(old, new))
        say(f"    {old} -> {new} (database, CSV, narrative)")

conn.commit()
conn.close()
say("\nDone. Re-run run_cycle.py next.")
_log.close()
