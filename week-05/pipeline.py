"""pipeline.py - the fixed coordinator for a company's response to one supplier email.

Runs the specialists from specialists.py in the same order for every email:
  1. The supply analyst (agent with the supply tools) writes its brief.
  2. A customer notice for each order at risk (skipped if there are none, or if the supplier
     offered options: a person must choose first).
  3. A reply to the supplier.
Every draft goes through the review step (writer -> reviewer, at most 2 revisions, then a
name check in code) and is saved in week-05/drafts/<company folder>. Nothing is ever sent.
At the end it prints a summary: drafts saved, drafts marked for a person, decisions for a
person, and total tokens.

Usage (from the repository folder):
    .venv\\Scripts\\python.exe week-05\\pipeline.py --email week-05\\brookfield-bikes\\supplier-emails\\01-northgate-controller-delay.eml
    .venv\\Scripts\\python.exe week-05\\pipeline.py --org week-05\\copperline-coffee --email week-05\\copperline-coffee\\supplier-emails\\01-danforth-pump-delay.eml --save week-05\\runs\\copperline-01-pipeline.txt

  --org FOLDER   company folder laid out like week-05/brookfield-bikes (default: week-05/brookfield-bikes)
  --email FILE   one supplier email (.eml)
  --save FILE    also write everything printed to FILE (UTF-8)
"""

import argparse
import asyncio
import sys
from pathlib import Path

import specialists as sp


def step(number: int, title: str) -> None:
    print(f"\n{'#' * 70}\nPIPELINE STEP {number}: {title}\n{'#' * 70}")


async def run_pipeline(email: dict) -> None:
    print(f"PIPELINE for {sp.COMPANY}")
    print(f"Email:   {email['path'].name}")
    print(f"From:    {email['from_name']} <{email['from_address']}>")
    print(f"Subject: {email['subject']}")
    print(f"Model:   {sp.MODEL}")
    print(f"Company: {sp.DATA_DIR.name}, columns worked out from each header row:\n{sp.ORG.columns_report()}")

    step(1, "supply analyst")
    brief = await sp.run_analyst(email)

    drafts: list[sp.Draft] = []
    at_risk = brief.get("orders_at_risk") or []
    if sp.options_pending(brief):
        step(2, "customer notices - skipped")
        print(f"Skipped: {sp.OPTIONS_PENDING}")
    elif at_risk:
        step(2, f"customer notices ({len(at_risk)} order{'s' if len(at_risk) != 1 else ''} at risk)")
        for order in at_risk:
            drafts.append(await sp.reviewed_customer_notice(order, email))
    else:
        step(2, "customer notices - skipped: no orders at risk")

    step(3, "reply to the supplier")
    drafts.append(await sp.reviewed_supplier_reply(email, brief))

    print_summary(brief, drafts)


def print_summary(brief: dict, drafts: list[sp.Draft]) -> None:
    saved = [d for d in drafts if d.path is not None]
    marked = [d for d in saved if d.for_a_person]
    print(f"\n{'=' * 70}\nSUMMARY\n{'=' * 70}")
    print(f"Drafts saved: {len(saved)} (none sent)")
    for d in saved:
        print(f"  - {describe(d)}: {sp.shown_path(d.path)}")
    for d in drafts:
        if d.path is None:
            print(f"  - {describe(d)}: not saved (NO REPLY NEEDED)")
    print(f"Drafts marked for a person: {len(marked)}")
    for d in marked:
        print(f"  - {describe(d)}: {'; '.join(d.reasons)}")
    decisions = brief.get("decisions_for_a_person") or []
    print(f"Decisions for a person: {len(decisions)}")
    for decision in decisions:
        print(f"  - {decision}")
    sp.print_token_report()


def describe(draft: sp.Draft) -> str:
    return "reply to the supplier" if draft.recipient == "supplier" else f"notice to customer {draft.order_id}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a company's response to one supplier email (fixed pipeline).")
    parser.add_argument("--email", required=True, help="path of one supplier email (.eml)")
    parser.add_argument("--org", metavar="FOLDER", default=str(sp.DEFAULT_ORG),
                        help="company folder laid out like week-05/brookfield-bikes (default: week-05/brookfield-bikes)")
    parser.add_argument("--save", metavar="FILE", help="also write everything printed to FILE (UTF-8)")
    args = parser.parse_args()

    save_file = sp.start_output(args.save)
    try:
        sp.set_org(args.org)
        asyncio.run(run_pipeline(sp.read_email(Path(args.email))))
    except sp.SpecialistError as e:
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if save_file is not None:
            sys.stdout.flush()
            save_file.close()
            sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__


if __name__ == "__main__":
    main()
