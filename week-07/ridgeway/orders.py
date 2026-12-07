"""Ridgeway Restaurant Supply order reader (GBUS562 Week 7).

Reads one customer email and turns it into order lines. The email address and the email
text go to Claude with the system prompt in order-prompt.txt, followed by
catalog.csv and standing-orders.csv in this folder. Prints Claude's JSON reply, then the
input tokens, output tokens, and how many seconds the call took.

Usage (from the repository folder):
    .venv/Scripts/python.exe week-07/ridgeway/orders.py --from orders@blueherondiner.example \
        --email "Just send our usual order. Thanks!" [--model claude-sonnet-5]

The Anthropic API key is read at runtime from the ANTHROPIC_API_KEY environment variable, or
else from API-Key.txt (or APIKey.txt) in the folder above the repository. It is never printed
or saved.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import anthropic

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE
KEY_DIR = HERE.parent.parent.parent  # the folder above the repository
API_KEY_FILES = [KEY_DIR / "API-Key.txt", KEY_DIR / "APIKey.txt"]

DEFAULT_MODEL = "claude-sonnet-5"
MAX_TOKENS = 16000


def load_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        return key
    for path in API_KEY_FILES:
        try:
            key = path.read_text(encoding="utf-8-sig").strip()
        except OSError:
            continue
        if key:
            return key
    sys.exit(f"No API key found. Set ANTHROPIC_API_KEY or put the key in {API_KEY_FILES[0]}.")


def build_system_prompt() -> str:
    """The order prompt, then the catalog, then the standing orders."""
    prompt = (DATA_DIR / "order-prompt.txt").read_text(encoding="utf-8").strip()
    catalog = (DATA_DIR / "catalog.csv").read_text(encoding="utf-8").strip()
    standing = (DATA_DIR / "standing-orders.csv").read_text(encoding="utf-8").strip()
    return (
        f"{prompt}\n\n"
        f"<catalog>\n{catalog}\n</catalog>\n\n"
        f"<standing_orders>\n{standing}\n</standing_orders>"
    )


def read_order(sender: str, email: str, model: str = DEFAULT_MODEL) -> dict:
    """Send one email to Claude. Returns the reply text, token counts and seconds taken."""
    client = anthropic.Anthropic(api_key=load_api_key())
    user_text = f"From: {sender}\n\n{email}"

    start = time.perf_counter()
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=build_system_prompt(),
        messages=[{"role": "user", "content": user_text}],
    )
    seconds = time.perf_counter() - start

    if response.stop_reason == "refusal":
        reply = '{"error": "Claude declined this request."}'
    else:
        reply = "".join(block.text for block in response.content if block.type == "text").strip()

    return {
        "reply": reply,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "seconds": seconds,
        "stop_reason": response.stop_reason,
    }


def pretty(reply: str) -> str:
    """Indent the reply if it is valid JSON (a code fence around it is allowed); else return it as is."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        return json.dumps(json.loads(text), indent=2)
    except json.JSONDecodeError:
        return reply


def main() -> None:
    parser = argparse.ArgumentParser(description="Turn a customer email into Ridgeway order lines.")
    parser.add_argument("--from", dest="sender", required=True, help="the customer's email address")
    parser.add_argument("--email", required=True, help="the text of the customer's email")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Claude model (default {DEFAULT_MODEL})")
    args = parser.parse_args()

    try:
        result = read_order(args.sender, args.email, args.model)
    except anthropic.APIConnectionError:
        sys.exit("Could not reach the Anthropic API. Check the internet connection.")
    except anthropic.AuthenticationError:
        sys.exit("The API key was rejected.")
    except anthropic.APIStatusError as err:
        sys.exit(f"The API returned an error ({err.status_code}): {err.message}")

    print(pretty(result["reply"]))
    print()
    print(f"Input tokens:  {result['input_tokens']}")
    print(f"Output tokens: {result['output_tokens']}")
    print(f"Seconds:       {result['seconds']:.2f}")


if __name__ == "__main__":
    main()
