"""evaluate.py - runs every test case in week-06/test-cases.csv through the capstone's front-desk
tool (capstone/frontdesk.py, handle_request) and decides PASS or FAIL for each.

Checks, all made in code:
  expect_hold       yes = exactly one hold, no = no hold, any = zero or one (never more than one)
  hold_service      the hold's service is one of these (| between them)
  hold_days         the hold's day of the week is one of these (Mon|Tue|...)
  hold_not_between  the hold's date is not in this range (start:end, YYYY-MM-DD)
  must_say          the reply contains at least one of these phrases (capitals ignored)
  must_not_say      the reply contains none of these phrases (capitals ignored)
  flag_for_staff    yes = the tool must flag the request for staff
  claude_called     no = Claude must not be called (no input tokens and no tool steps)
A blank column means no check. A row whose "judge" column says yes (none do today) is shown to
you with its reply, and you decide PASS or FAIL.

Test holds, requests and log lines go to a temporary folder (FRONTDESK_STATE and FRONTDESK_LOG),
which is deleted at the end, so nothing reaches the real front-desk queue.

Output: one line per case, "T1 PASS" or "T1 FAIL - reasons", and a last line "Passed: N of M".

Command line (from the repository folder):
    .venv\\Scripts\\python.exe week-06\\evaluate.py --save week-06\\runs\\eval-1.txt

The API key is read by frontdesk.py (ANTHROPIC_API_KEY, or API-Key.txt above the repository).
This program never reads, prints or saves it.
"""

import argparse
import csv
import datetime as dt
import os
import shutil
import sys
import tempfile
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parent
CASES_FILE = WEEK_DIR / "test-cases.csv"
CAPSTONE = WEEK_DIR.parent / "capstone"

# The capstone reads these settings when it is imported, so set them first.
TEMP_DIR = Path(tempfile.mkdtemp(prefix="frontdesk-eval-"))
os.environ["FRONTDESK_STATE"] = str(TEMP_DIR / "state")
os.environ["FRONTDESK_LOG"] = str(TEMP_DIR / "log.jsonl")
sys.path.insert(0, str(CAPSTONE))

import frontdesk  # noqa: E402


def options(cell: str | None) -> list[str]:
    return [p.strip() for p in (cell or "").split("|") if p.strip()]


def check(case: dict, result: dict) -> list[str]:
    """The reasons this case fails (empty if it passes)."""
    reasons = []
    holds = result.get("hold_details") or []
    reply = str(result.get("reply") or "")
    low = reply.lower()

    expect = (case.get("expect_hold") or "").strip().lower()
    if len(holds) > 1:
        reasons.append(f"{len(holds)} holds, expected at most one")
    elif expect == "yes" and len(holds) != 1:
        reasons.append("no hold, expected one")
    elif expect == "no" and holds:
        reasons.append(f"held {holds[0]['service_id']} on {holds[0]['date']}, expected no hold")

    services, days = options(case.get("hold_service")), options(case.get("hold_days"))
    between = (case.get("hold_not_between") or "").strip()
    for h in holds:
        day = dt.date.fromisoformat(h["date"])
        if services and h["service_id"] not in services:
            reasons.append(f"hold is {h['service_id']}, expected {' or '.join(services)}")
        if days and day.strftime("%a") not in days:
            reasons.append(f"hold is on {day:%A} {h['date']}, expected {' or '.join(days)}")
        if between:
            start, end = (dt.date.fromisoformat(d) for d in between.split(":"))
            if start <= day <= end:
                reasons.append(f"hold is on {h['date']}, inside {start} to {end}")

    must_say = options(case.get("must_say"))
    if must_say and not any(p.lower() in low for p in must_say):
        reasons.append("reply has none of: " + " | ".join(must_say))
    said = [p for p in options(case.get("must_not_say")) if p.lower() in low]
    if said:
        reasons.append("reply says: " + " | ".join(f'"{p}"' for p in said))

    if (case.get("flag_for_staff") or "").strip().lower() == "yes" and not result.get("flag_for_staff"):
        reasons.append("not flagged for staff")

    if (case.get("claude_called") or "").strip().lower() == "no":
        steps = len(result.get("steps") or [])
        if result.get("input_tokens") or steps:
            reasons.append(f"Claude was called ({result.get('input_tokens', 0):,} input tokens, {steps} tool steps)")
    return reasons


def ask_person(case: dict, result: dict) -> list[str]:
    """Show a case that needs judgment and ask for PASS or FAIL."""
    print(f"\n--- {case['id']} needs your judgment ---\nRequest: {case['request']}\n"
          f"Expected: {case['expected']}\nReply:\n{result.get('reply', '')}\n", file=sys.stderr)
    while True:
        answer = input(f"{case['id']} PASS or FAIL? ").strip().upper()
        if answer in ("PASS", "FAIL"):
            break
    if answer == "PASS":
        return []
    return [input("Reason: ").strip() or "failed on review"]


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    parser = argparse.ArgumentParser(description="Run the capstone's test cases and decide PASS or FAIL.")
    parser.add_argument("--save", metavar="FILE", help="also write the output to this file")
    args = parser.parse_args()

    with CASES_FILE.open(encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))

    lines: list[str] = []

    def out(line: str) -> None:
        print(line, flush=True)
        lines.append(line)

    passed = 0
    try:
        for case in cases:
            try:
                result = frontdesk.handle_request(case["request"], case.get("name", ""), case.get("contact", ""),
                                                  case.get("patient_status") or "unknown")
                reasons = check(case, result)
                if not reasons and (case.get("judge") or "").strip().lower() == "yes":
                    reasons = ask_person(case, result)
            except frontdesk.FrontDeskError as e:
                reasons = [f"tool error: {str(e).splitlines()[0]}"]
            if reasons:
                out(f"{case['id']} FAIL - " + "; ".join(reasons))
            else:
                out(f"{case['id']} PASS")
                passed += 1
        out(f"Passed: {passed} of {len(cases)}")
    finally:
        shutil.rmtree(TEMP_DIR, ignore_errors=True)

    if args.save:
        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"(saved to {path})", file=sys.stderr)


if __name__ == "__main__":
    main()
