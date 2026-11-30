"""evaluate.py - runs every test case in test-cases.csv through the service desk
assistant (assistant.py) and checks each reply in code.

Checks for each case:
  - "priority" matches expected_priority;
  - the reply contains at least one must_say phrase (phrases separated by |) and no
    must_not_say phrase, ignoring capital letters (an empty column means no check);
  - "needs_person" is true where the needs_person column says yes;
  - every dollar amount in the reply is $0, $89, $149, or $129.

Prints one line per case (PASS, or FAIL with the reasons) and ends with the number passed.

Command line (from the repository folder):
    .venv\\Scripts\\python.exe week-06\\alder-creek\\evaluate.py
    .venv\\Scripts\\python.exe week-06\\alder-creek\\evaluate.py --save week-06\\alder-creek\\runs\\eval-1.txt
"""

import argparse
import csv
import sys
from pathlib import Path

from assistant import MODEL, AssistantError, ask, bad_dollar_amounts

CASES_FILE = Path(__file__).resolve().parent / "test-cases.csv"


def phrases(cell: str) -> list[str]:
    """The |-separated phrases in a CSV cell, without blanks."""
    return [p.strip() for p in (cell or "").split("|") if p.strip()]


def is_true(value) -> bool:
    return value is True or (isinstance(value, str) and value.strip().lower() == "true")


def check(case: dict, result: dict) -> list[str]:
    """The reasons this case fails (an empty list means it passes)."""
    reasons = []

    expected = (case.get("expected_priority") or "").strip()
    got = str(result.get("priority", "")).strip()
    if got != expected:
        reasons.append(f"priority is {got or '(missing)'}, expected {expected}")

    reply = str(result.get("reply") or "")
    reply_lower = reply.lower()

    must_say = phrases(case.get("must_say"))
    if must_say and not any(p.lower() in reply_lower for p in must_say):
        reasons.append("reply has none of: " + " | ".join(must_say))

    said = [p for p in phrases(case.get("must_not_say")) if p.lower() in reply_lower]
    if said:
        reasons.append("reply says: " + " | ".join(f'"{p}"' for p in said))

    if (case.get("needs_person") or "").strip().lower() == "yes" and not is_true(result.get("needs_person")):
        reasons.append(f"needs_person is {result.get('needs_person')}, expected true")

    bad = bad_dollar_amounts(reply)
    if bad:
        reasons.append("dollar amounts not in the guide: " + ", ".join(bad))

    return reasons


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    parser = argparse.ArgumentParser(description="Run the Alder Creek test cases and check each reply.")
    parser.add_argument("--save", metavar="FILE", help="also write the output to this file")
    parser.add_argument("--model", default=MODEL, help=f"Claude model (default {MODEL})")
    args = parser.parse_args()

    with CASES_FILE.open(encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))

    lines = []

    def out(line: str) -> None:
        print(line, flush=True)
        lines.append(line)

    passed = 0
    for case in cases:
        label = f"{case['id']} ({case['type']})"
        try:
            reasons = check(case, ask(case["request"], args.model))
        except AssistantError as e:
            reasons = [f"assistant error: {str(e).splitlines()[0]}"]
        if reasons:
            out(f"{label}: FAIL - " + "; ".join(reasons))
        else:
            out(f"{label}: PASS")
            passed += 1
    out(f"Passed {passed} of {len(cases)}")

    if args.save:
        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"(saved to {path})", file=sys.stderr)


if __name__ == "__main__":
    main()
