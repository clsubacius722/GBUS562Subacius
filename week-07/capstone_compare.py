"""capstone_compare.py - run the Week 6 test cases on two (or more) Claude models and compare them
(GBUS562 Week 7 applied task).

For each model named with --models:
  1. Every case in week-06/test-cases.csv goes through the capstone's front-desk tool
     (capstone/frontdesk.py, handle_request) on that model, and is checked PASS or FAIL with the same
     code checks as week-06/evaluate.py.
  2. Every case on every model is appended as one line of JSON to week-07/runs/compare.jsonl, with
     timestamp, model, case_id, input, output, input_tokens, output_tokens, seconds and result (PASS or
     FAIL). Tokens and seconds are totals across every Claude call made for that case. The log is only
     ever appended to, by this program, so earlier runs are never lost.
  3. Each model starts from the same empty schedule, in a temporary folder that is deleted at the end,
     so no test holds reach the real front-desk queue and no model gets the other's leftover holds. The
     capstone's own run log (capstone/runs/log.jsonl) is not touched: its lines go to that folder too.

Output: one line per case (id, PASS or FAIL with reasons, tokens, seconds, cost), then a table with one
row per model: cases passed (N of M), cost per run, average seconds per run, and monthly cost (cost per
run times --volume requests a month). Everything printed is also saved to
week-07/runs/capstone-compare-<date>-<time>.txt.

Cost per run = the average over the model's runs of
(input_tokens x input price + output_tokens x output price) / 1,000,000, with prices from
week-07/prices.csv (dollars per million tokens). The three emergency cases never reach Claude, so they
count as runs that cost $0 and take 0 seconds. Prompt caching is off (the capstone sends no
cache_control), so the token counts are plain input and output tokens.

Command line (from the repository folder):
    .venv\\Scripts\\python.exe week-07\\capstone_compare.py --models claude-sonnet-5 claude-haiku-5-5 [--volume 1040]

The API key is read by frontdesk.py (ANTHROPIC_API_KEY, or API-Key.txt above the repository).
This program never reads, prints or saves it.
"""

import argparse
import csv
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parent
REPO = WEEK_DIR.parent
RUNS = WEEK_DIR / "runs"
PRICES = WEEK_DIR / "prices.csv"
LOG = RUNS / "compare.jsonl"

# Importing week-06/evaluate.py points the capstone at a temporary state and log folder, then imports
# frontdesk. Its test cases and checks are reused as they are.
sys.path.insert(0, str(REPO / "week-06"))
import evaluate  # noqa: E402

frontdesk = evaluate.frontdesk
STATE_DIR = evaluate.TEMP_DIR / "state"


def load_prices() -> dict[str, tuple[float, float]]:
    with PRICES.open(newline="", encoding="utf-8") as f:
        return {row["model"]: (float(row["input_per_million"]), float(row["output_per_million"]))
                for row in csv.DictReader(f)}


def log_case(entry: dict) -> None:
    """Append one run to week-07/runs/compare.jsonl. The only place the log is written."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_model(model: str, cases: list[dict], price: tuple[float, float], out) -> dict:
    """Run every case on one model. Returns the totals for the summary table."""
    shutil.rmtree(STATE_DIR, ignore_errors=True)  # same empty schedule for every model
    out(f"\n{model}")

    passed = 0
    cost = seconds = 0.0
    for case in cases:
        in_tok = out_tok = 0
        secs = 0.0
        output = ""
        try:
            result = frontdesk.handle_request(case["request"], case.get("name", ""), case.get("contact", ""),
                                              case.get("patient_status") or "unknown", model=model)
            in_tok, out_tok, secs = result["input_tokens"], result["output_tokens"], result["seconds"]
            output = result["output"]
            reasons = evaluate.check(case, result)
            if not reasons and (case.get("judge") or "").strip().lower() == "yes":
                reasons = evaluate.ask_person(case, result)
        except frontdesk.FrontDeskError as e:
            reasons = [f"tool error: {str(e).splitlines()[0]}"]
            output = f"ERROR: {e}"

        run_cost = (in_tok * price[0] + out_tok * price[1]) / 1_000_000
        cost += run_cost
        seconds += secs
        passed += not reasons
        log_case({
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "model": model,
            "case_id": case["id"],
            "input": frontdesk.format_input(case["request"], case.get("name", ""), case.get("contact", ""),
                                            case.get("patient_status") or "unknown"),
            "output": output,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "seconds": round(secs, 2),
            "result": "FAIL" if reasons else "PASS",
        })
        status = "FAIL - " + "; ".join(reasons) if reasons else "PASS"
        out(f"  {case['id']:<4} {status}  [{in_tok:,} in, {out_tok:,} out, {secs:.1f} s, ${run_cost:.4f}]")

    n = len(cases)
    return {"model": model, "passed": f"{passed} of {n}", "per_run": cost / n, "seconds": seconds / n}


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    parser = argparse.ArgumentParser(description="Compare Claude models on the capstone's Week 6 test cases.")
    parser.add_argument("--models", nargs="+", required=True, help="model names from week-07/prices.csv")
    parser.add_argument("--volume", type=int, default=1040, help="requests a month (default 1040)")
    args = parser.parse_args()

    prices = load_prices()
    missing = [m for m in args.models if m not in prices]
    if missing:
        sys.exit(f"No price in {PRICES.name} for: {', '.join(missing)}")

    with evaluate.CASES_FILE.open(encoding="utf-8-sig", newline="") as f:
        cases = list(csv.DictReader(f))

    started = dt.datetime.now()
    lines: list[str] = []

    def out(line: str) -> None:
        print(line, flush=True)
        lines.append(line)

    out(f"Capstone model comparison, {started:%Y-%m-%d %H:%M}: {len(cases)} test cases from "
        f"week-06/test-cases.csv, {args.volume:,} requests a month")
    RUNS.mkdir(parents=True, exist_ok=True)
    try:
        summary = [run_model(m, cases, prices[m], out) for m in args.models]
    finally:
        shutil.rmtree(evaluate.TEMP_DIR, ignore_errors=True)

    w = max(len("Model"), *(len(m) for m in args.models))
    out("")
    out(f"{'Model':<{w}}  {'Passed':>8}  {'Cost/run':>9}  {'Avg sec':>7}  {f'Monthly ({args.volume:,})':>16}")
    for s in summary:
        out(f"{s['model']:<{w}}  {s['passed']:>8}  {f'${s['per_run']:.4f}':>9}  {s['seconds']:>7.2f}  "
            f"{f'${s['per_run'] * args.volume:,.2f}':>16}")
    out("Cost/run and Avg sec are averages over all cases; the emergency cases never reach Claude "
        "($0, 0 s). Monthly = cost per run x volume.")

    path = RUNS / f"capstone-compare-{started:%Y%m%d-%H%M}.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"(saved to {path.relative_to(REPO).as_posix()})", file=sys.stderr)


if __name__ == "__main__":
    main()
