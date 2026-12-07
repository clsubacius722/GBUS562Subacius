"""Compare Claude models on the Ridgeway order reader (GBUS562 Week 7).

The lecture's Ridgeway example. Runs every row of test-cases.csv (in this folder) through orders.py on each model named with --models,
and checks each result in code:
  - the order lines match expected_lines exactly (same SKUs and quantities, in any order)
  - needs_person matches (yes = true, no = false)

Each case is appended as one line of JSON to runs/compare.jsonl in this folder. For each model it prints one
line per case (id, PASS or FAIL, and the reason for a FAIL), then a table with one row per
model: cases passed, average cost per order (from week-07/prices.csv), average seconds, and monthly
cost at --volume orders a month.

Usage (from the repository folder):
    .venv/Scripts/python.exe week-07/ridgeway/compare.py --models claude-sonnet-5 claude-haiku-5-5 [--volume 6000]
"""

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from orders import read_order

HERE = Path(__file__).resolve().parent
TEST_CASES = HERE / "test-cases.csv"
PRICES = HERE.parent / "prices.csv"
LOG = HERE / "runs" / "compare.jsonl"


def load_prices() -> dict[str, tuple[float, float]]:
    with PRICES.open(newline="", encoding="utf-8") as f:
        return {
            row["model"]: (float(row["input_per_million"]), float(row["output_per_million"]))
            for row in csv.DictReader(f)
        }


def load_cases() -> list[dict]:
    with TEST_CASES.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_expected(text: str) -> list[tuple[str, int]]:
    """'CT-16:2|LD-HC:2' -> [('CT-16', 2), ('LD-HC', 2)]; an empty cell means no lines."""
    lines = []
    for part in text.split("|"):
        if part.strip():
            sku, qty = part.split(":")
            lines.append((sku.strip(), int(qty)))
    return sorted(lines)


def parse_reply(reply: str) -> dict:
    """Read Claude's JSON reply. A ```json code fence around it is allowed."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    return data


def check(case: dict, reply: str) -> list[str]:
    """Return the reasons the reply fails this case (an empty list means PASS)."""
    try:
        data = parse_reply(reply)
    except (json.JSONDecodeError, ValueError) as err:
        return [f"reply is not valid JSON ({err})"]

    reasons = []

    # Order lines: same SKUs and quantities, in any order.
    got = []
    for line in data.get("lines") or []:
        qty = line.get("quantity") if isinstance(line, dict) else None
        sku = line.get("sku") if isinstance(line, dict) else None
        if isinstance(qty, float) and qty.is_integer():
            qty = int(qty)
        if not isinstance(sku, str) or not isinstance(qty, int) or isinstance(qty, bool):
            reasons.append(f"bad order line {json.dumps(line)}")
            continue
        got.append((sku, qty))
    expected = parse_expected(case["expected_lines"])
    if sorted(got) != expected:
        fmt = lambda lines: "|".join(f"{s}:{q}" for s, q in sorted(lines)) or "(none)"
        reasons.append(f"lines {fmt(got)}, expected {fmt(expected)}")

    # needs_person
    want = case["needs_person"].strip().lower() == "yes"
    got_flag = data.get("needs_person")
    if got_flag is not want:
        reasons.append(f"needs_person {json.dumps(got_flag)}, expected {json.dumps(want)}")

    return reasons


def log_case(entry: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def run_model(model: str, cases: list[dict]) -> list[dict]:
    print(f"\n{model}")
    results = []
    for case in cases:
        email_input = f"From: {case['from']}\n\n{case['email']}"
        try:
            r = read_order(case["from"], case["email"], model)
            reasons = check(case, r["reply"])
            output, in_tok, out_tok, seconds = r["reply"], r["input_tokens"], r["output_tokens"], r["seconds"]
        except anthropic.APIError as err:
            reasons = [f"API error: {err.__class__.__name__}: {getattr(err, 'message', err)}"]
            output, in_tok, out_tok, seconds = "", 0, 0, 0.0

        result = "FAIL" if reasons else "PASS"
        log_case({
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model": model,
            "case_id": case["id"],
            "input": email_input,
            "output": output,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "seconds": round(seconds, 2),
            "result": result,
        })
        print(f"  {case['id']} {result}" + (f" - {'; '.join(reasons)}" if reasons else ""))
        results.append({"pass": not reasons, "input_tokens": in_tok, "output_tokens": out_tok, "seconds": seconds})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Claude models on the Ridgeway test cases.")
    parser.add_argument("--models", nargs="+", required=True, help="one or more model names from prices.csv")
    parser.add_argument("--volume", type=int, default=6000, help="orders a month (default 6000)")
    args = parser.parse_args()

    prices = load_prices()
    missing = [m for m in args.models if m not in prices]
    if missing:
        sys.exit(f"No price in {PRICES.name} for: {', '.join(missing)}")

    cases = load_cases()
    summary = []
    for model in args.models:
        results = run_model(model, cases)
        in_price, out_price = prices[model]
        n = len(results)
        avg_cost = sum(r["input_tokens"] * in_price + r["output_tokens"] * out_price for r in results) / 1_000_000 / n
        avg_seconds = sum(r["seconds"] for r in results) / n
        passed = sum(r["pass"] for r in results)
        summary.append((model, f"{passed} of {n}", avg_cost, avg_seconds, avg_cost * args.volume))

    width = max(len("Model"), *(len(m) for m in args.models))
    print(f"\n{'Model':<{width}}  {'Passed':>7}  {'Cost/order':>11}  {'Avg sec':>7}  {f'Monthly ({args.volume:,})':>16}")
    for model, passed, avg_cost, avg_seconds, monthly in summary:
        print(f"{model:<{width}}  {passed:>7}  {f'${avg_cost:.5f}':>11}  {avg_seconds:>7.2f}  {f'${monthly:,.2f}':>16}")


if __name__ == "__main__":
    main()
