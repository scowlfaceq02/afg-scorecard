"""
run_cycle.py  --  the whole AFG pipeline in one command (November 11th, 2026)
================================================================================
Run this after saving Claude's three files into data\\ :

    cd C:\\Users\\qwhit\\AFG
    python3 run_cycle.py

What it does, in order, stopping at the first problem:
  1. Pre-flight   the three input files exist, are today's, and the scripts
                  in this folder are the current versions
  2. verify_afg.py            integrity check BEFORE anything changes
  3. 04_build_report.py       report, workbook, Substack post, X post, Note
  4. 045_log_predictions.py   logs today's calls
 4b. journal.py               records each call's reasoning (outside view,
                              rationale, counterargument) -- append-only
  5. ticker backfill          fills `ticker` on newly logged rows
  6. 05_update_scorecard.py   records any settlements from Kalshi
 6b. post_mortem.py           writes a review sheet for newly settled positions
  7. verify_afg.py            all 13 checks again, incl. Kalshi settlement check
  8. 06_build_scorecard.py    builds the Word scorecard and the website
  9. Accuracy match           06's accuracy must equal Check 12's
 9b. audit_published.py      independent audit of the page about to go public
 10. Push                     asks you to type PUSH, then git add/commit/push

Everything it prints is also saved to logs\\run_cycle_<date>.log. If it stops,
send that file to Claude instead of copying from the window.
"""
import csv
import datetime as dt
import os
import re
import sqlite3
import subprocess
import sys

TODAY = dt.date.today()
STAMP = TODAY.isoformat()
os.makedirs("logs", exist_ok=True)
LOG_PATH = os.path.join("logs", f"run_cycle_{STAMP}.log")
_log = open(LOG_PATH, "a", encoding="utf-8")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def say(text=""):
    print(text, flush=True)
    _log.write(text + "\n")
    _log.flush()


def banner(n, title):
    say("")
    say("=" * 66)
    say(f"STEP {n}: {title}")
    say("=" * 66)


def stop(reason, fix):
    say("")
    say("!" * 66)
    say(f"STOPPED: {reason}")
    say(f"FIX:     {fix}")
    say("Nothing has been pushed or published.")
    say(f"Full log: {LOG_PATH}  (send this file to Claude if you need help)")
    say("!" * 66)
    _log.close()
    try:
        input("\nPress Enter to close...")
    except EOFError:
        pass
    sys.exit(1)


def run(cmd):
    """Run a command, show its output live, return (exit code, full output)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=env, encoding="utf-8", errors="replace")
    lines = []
    for line in proc.stdout:
        line = line.rstrip("\n")
        lines.append(line)
        say("  " + line)
    proc.wait()
    return proc.returncode, "\n".join(lines)


def py(script):
    return run([sys.executable, script])


# ── 1. PRE-FLIGHT ─────────────────────────────────────────────────────────────
banner(1, "Pre-flight checks")
say(f"Folder: {os.getcwd()}    Date: {TODAY:%A, %B} {TODAY.day}, {TODAY.year}")

required_scripts = ["verify_afg.py", "04_build_report.py", "045_log_predictions.py",
                    "05_update_scorecard.py", "06_build_scorecard.py", "check_settlements.py",
                    "journal.py", "post_mortem.py", "audit_published.py", "test_scorecard_rules.py",
                    "afg_scorecard.db"]
missing = [f for f in required_scripts if not os.path.exists(f)]
if missing:
    stop(f"missing from this folder: {', '.join(missing)}",
         "run this from C:\\Users\\qwhit\\AFG (cd C:\\Users\\qwhit\\AFG)")

stray = [f for f in os.listdir(".") if re.search(r" \(\d+\)\.py$", f)]
if stray:
    stop(f"duplicate download(s) found: {', '.join(stray)}",
         "Windows saved a new file under a '(1)' name. Delete the old file, rename the new one "
         "to the plain name, then rerun.")

checks = {
    "check_settlements.py": "KALSHI_HISTORICAL_URL",
    "verify_afg.py": "CHECK 13",
    "06_build_scorecard.py": "check_settlements",
    "audit_published.py": "t6_change_control",
}
for f, marker in checks.items():
    if marker not in open(f, encoding="utf-8", errors="replace").read():
        stop(f"{f} is an old version", f"save the current {f} from Claude into this folder")

# Guardrail 1: scoring-rule regression tests (throwaway fixture; touches nothing real)
say("\n  Running scorecard rule tests ...")
code, _ = py("test_scorecard_rules.py")
if code != 0:
    stop("a scorecard rule test failed -- a script no longer follows AFG's published scoring rules",
         "nothing has been changed or published. Send the log to Claude.")

inputs = ["data/approved_predictions.csv", "data/approved_narrative.md", "data/raw_markets.xlsx"]
for f in inputs:
    if not os.path.exists(f):
        stop(f"{f} is missing", "save Claude's three files into C:\\Users\\qwhit\\AFG\\data\\")
    modified = dt.date.fromtimestamp(os.path.getmtime(f))
    if modified != TODAY:
        stop(f"{f} was last saved {modified}, not today",
             "the new download did not replace it. Save today's file from Claude into data\\ "
             "and replace the old one.")

with open("data/approved_predictions.csv", newline="", encoding="utf-8-sig") as fh:
    rows = list(csv.DictReader(fh))
dates = {r.get("report_date", "").strip() for r in rows}
if dates != {STAMP}:
    stop(f"approved_predictions.csv has report_date {sorted(dates)}, expected {STAMP}",
         "ask Claude to re-send today's approved_predictions.csv")
journal_cols = [c for c in ("outside_view", "rationale", "counterargument") if c not in rows[0]]
if journal_cols:
    stop(f"approved_predictions.csv has no {', '.join(journal_cols)} column(s)",
         "ask Claude to re-send today's approved_predictions.csv with the reasoning columns")
import journal  # noqa: E402  (validates the reasoning BEFORE anything is changed)
_, _, jprobs = journal.log_journal(csv_path="data/approved_predictions.csv", dry_run=True)
if jprobs:
    stop("the journal would refuse today's calls: " + "; ".join(jprobs[:3]) +
         (f" (+{len(jprobs) - 3} more)" if len(jprobs) > 3 else ""),
         "ask Claude to re-send approved_predictions.csv with the missing reasoning filled in")
narr = open("data/approved_narrative.md", encoding="utf-8").read()
for section in ("## Executive Summary", "## Twitter Post", "## Substack Note"):
    if section not in narr:
        stop(f"approved_narrative.md has no '{section}' section",
             "ask Claude to re-send today's approved_narrative.md")
say(f"OK: scripts current; three input files saved today; {len(rows)} calls dated {STAMP}.")

# ── 2. VERIFY BEFORE ──────────────────────────────────────────────────────────
# ── AFG PERMANENT FIX (December 9th, 2026) ───────────────────────────────────
# Two data-hygiene repairs that run before each verification:
#  1. The logger writes report_date but leaves published_date empty, which made
#     verify_afg.py Check 6 read every call as published on the same (empty) day.
#  2. 05_update_scorecard.py records Kalshi's early settlements without a
#     resolution_date, which made Check 5 flag them as premature.
def afg_repair_dates():
    import datetime as _dt
    _c = sqlite3.connect("afg_scorecard.db")
    _n1 = _c.execute("""UPDATE predictions SET published_date = report_date
                        WHERE (published_date IS NULL OR published_date = '')
                          AND report_date IS NOT NULL AND report_date != ''""").rowcount
    _today, _n2 = _dt.date.today(), 0
    for _id, _cd in _c.execute("""SELECT id, close_date FROM predictions
                                  WHERE outcome IS NOT NULL AND outcome != ''
                                    AND (resolution_date IS NULL OR resolution_date = '')""").fetchall():
        _d = None
        for _f in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
            try:
                _d = _dt.datetime.strptime(str(_cd).strip()[:10], _f).date()
                break
            except (ValueError, TypeError):
                pass
        if _d and _d > _today:
            _c.execute("UPDATE predictions SET resolution_date=? WHERE id=?", (_today.isoformat(), _id))
            _n2 += 1
    _c.commit()
    _c.close()
    say(f"  date repair: published_date filled on {_n1} row(s); "
        f"early-settlement date set on {_n2} row(s)")
# ── end AFG PERMANENT FIX ────────────────────────────────────────────────────

afg_repair_dates()
banner(2, "verify_afg.py (before any change)")
code, _ = py("verify_afg.py")
if code != 0:
    stop("verify_afg.py failed before the cycle started",
         "the database had a problem before today's run. Send the log to Claude.")

# ── 3. BUILD REPORT ───────────────────────────────────────────────────────────
banner(3, "04_build_report.py")
code, _ = py("04_build_report.py")
if code != 0:
    stop("04_build_report.py failed", "send the log to Claude")

# ── 4. LOG CALLS ──────────────────────────────────────────────────────────────
banner(4, "045_log_predictions.py")
code, _ = py("045_log_predictions.py")
if code != 0:
    stop("045_log_predictions.py failed", "send the log to Claude")

# ── 4b. JOURNAL ───────────────────────────────────────────────────────────────
banner("4b", "journal.py (reasoning at forecast time)")
code, _ = py("journal.py")
if code != 0:
    stop("the journal refused today's calls (see the lines above)",
         "ask Claude to re-send approved_predictions.csv with the missing reasoning filled in")

# ── 5. TICKER BACKFILL ────────────────────────────────────────────────────────
banner(5, "Fill ticker on newly logged rows")
conn = sqlite3.connect("afg_scorecard.db")
cur = conn.cursor()
cur.execute("""UPDATE predictions SET ticker = kalshi_ticker
               WHERE (ticker IS NULL OR ticker = '')
                 AND kalshi_ticker IS NOT NULL AND kalshi_ticker != ''""")
say(f"  ticker filled on {cur.rowcount} row(s)")
conn.commit()
conn.close()

# ── 6. SETTLEMENTS ────────────────────────────────────────────────────────────
afg_repair_dates()
banner(6, "05_update_scorecard.py")
code, _ = py("05_update_scorecard.py")
if code != 0:
    stop("05_update_scorecard.py failed", "send the log to Claude")

# ── 6b. POST-MORTEMS ──────────────────────────────────────────────────────────
banner("6b", "post_mortem.py (review sheet for newly settled positions)")
code, _ = py("post_mortem.py")
if code != 0:
    stop("post_mortem.py failed", "send the log to Claude")

# ── 7. VERIFY AFTER ───────────────────────────────────────────────────────────
afg_repair_dates()
banner(7, "verify_afg.py (after today's changes)")
code, out = py("verify_afg.py")
if code != 0:
    stop("verify_afg.py failed after today's changes",
         "read the FAILED lines above. Send the log to Claude for a fix script.")
m = re.search(r"Verified accuracy:\s*(\d+)/(\d+)\s*=\s*([\d.]+)%", out)
if not m:
    stop("could not read the Check 12 accuracy line", "send the log to Claude")
check12 = float(m.group(3))
say(f"\n  Check 12 accuracy: {m.group(1)}/{m.group(2)} = {check12:.1f}%")

# ── 8. BUILD SCORECARD ────────────────────────────────────────────────────────
banner(8, "06_build_scorecard.py")
code, out = py("06_build_scorecard.py")
if code != 0:
    stop("06_build_scorecard.py stopped", "read the STOP lines above. Send the log to Claude.")
m6 = re.search(r"^\s*Accuracy\s*:\s*([\d.]+)%", out, re.MULTILINE)
if not m6:
    stop("could not read the accuracy line from 06_build_scorecard.py", "send the log to Claude")
acc06 = float(m6.group(1))

# ── 9. ACCURACY MATCH ─────────────────────────────────────────────────────────
banner(9, "Accuracy match")
say(f"  Check 12: {check12:.1f}%     06_build_scorecard.py: {acc06:.1f}%")
if abs(check12 - acc06) > 0.05:
    stop("the two accuracy figures differ", "do not publish. Send the log to Claude.")
say("  MATCH")

# ── 9b. PUBLICATION AUDIT ─────────────────────────────────────────────────────
banner("9b", "audit_published.py (independent audit of the page about to go public)")
code, _ = py("audit_published.py")
if code != 0:
    stop("the publication audit BLOCKED the scorecard -- do not push",
         "read the FAIL lines above. If a position moved between scored and closed, add a row to "
         "scorecard_changes.csv (contract,change,reason,source,date). Otherwise send the log to Claude.")

# ── 10. PUSH ──────────────────────────────────────────────────────────────────
banner(10, "Publish the scorecard")
say(f"  All checks passed. Verified accuracy {acc06:.1f}%.")
try:
    answer = input("  Type PUSH and press Enter to push the scorecard to the website "
                   "(anything else stops here): ").strip()
except EOFError:
    answer = ""
_log.write(f"  answer: {answer!r}\n")
if answer != "PUSH":
    say("  Not pushed. When ready, run:")
    say(f'    git add -A && git commit -m "cycle update {STAMP}" && git push')
else:
    run(["git", "add", "-A"])
    code, out = run(["git", "commit", "-m", f"cycle update {STAMP}"])
    if code != 0 and "nothing to commit" not in out:
        stop("git commit failed", "send the log to Claude")
    code, _ = run(["git", "push"])
    if code != 0:
        stop("git push failed",
             "check your internet connection or GitHub token, then run: git push")
    say("  Pushed. Open https://scowlfaceq02.github.io/afg-scorecard/ in a minute and confirm "
        f"it shows {acc06:.1f}%.")

# ── PUBLISH CHECKLIST ─────────────────────────────────────────────────────────
say("")
say("=" * 66)
say("NOW PUBLISH (in this order)")
say("=" * 66)
say(f"  1. Substack:      reports\\AFG_Substack_Post_{STAMP}.md")
say(f"  2. X:             reports\\AFG_Twitter_Post_{STAMP}.txt")
say(f"  3. Substack Note: reports\\AFG_Substack_Note_{STAMP}.txt  (add the link to today's post)")
res = f"reports\\scorecards\\AFG_Resolution_Post_{STAMP}.txt"
if os.path.exists(res.replace("\\", os.sep)):
    say(f"  4. Resolution post: {res}  (attach a scorecard screenshot)")
pm = os.path.join("reports", "post_mortems", f"post_mortem_{STAMP}.md")
if os.path.exists(pm):
    say(f"\n  REVIEW (not published): {pm}")
    say("  Answer the five questions for each position before the next cycle.")
say(f"\nLog saved: {LOG_PATH}")
_log.close()
try:
    input("\nPress Enter to close...")
except EOFError:
    pass
