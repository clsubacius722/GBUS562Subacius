"""assistant.py - Alder Creek Heating & Cooling's service desk assistant.

Takes one customer service request as text and sends it to Claude (claude-sonnet-5). The system
prompt is assistant-prompt.txt followed by the service guide in
service-guide.md (in this folder), both read fresh on every run. Claude answers with JSON:
    {"priority": "Safety" | "Emergency" | "Urgent" | "Routine",
     "reply": "<short, friendly reply to the customer>",
     "needs_person": true | false}

Two guardrails run in code, not in the prompt:
  1. Before Claude: a request that mentions gas, carbon monoxide, smoke, or a burning smell
     never reaches Claude. It gets priority Safety, needs_person true and a fixed reply.
  2. After Claude: if the reply has a dollar amount other than $0, $89, $149 or $129, says
     booked or confirmed, gives a clock time, or says covered or under warranty, needs_person
     is set to true and a "held_because" field gives the reason(s).

Command line (from the repository folder):
    .venv\\Scripts\\python.exe week-06\\alder-creek\\assistant.py --request "Our heat isn't working."

From other code:
    from assistant import ask
    result = ask("Our heat isn't working.")          # the parsed JSON, as a dict

The Anthropic API key is read at runtime from the ANTHROPIC_API_KEY environment variable, or
else from API-Key.txt (or APIKey.txt) in the folder above the repository. It is never printed
or written to a file.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import anthropic

MODEL = "claude-sonnet-5"
MAX_TOKENS = 16000

COMPANY_DIR = Path(__file__).resolve().parent
PROMPT_FILE = COMPANY_DIR / "assistant-prompt.txt"
GUIDE_FILE = COMPANY_DIR / "service-guide.md"
KEY_DIR = COMPANY_DIR.parent.parent.parent  # the folder above the repository
API_KEY_FILES = [KEY_DIR / "API-Key.txt", KEY_DIR / "APIKey.txt"]

# Guardrail 1: safety words in the request (checked before Claude is called).
SAFETY_RE = re.compile(
    r"\bgas\b"
    r"|carbon\s+monoxide|\bCO\s+(?:alarm|detector)"
    r"|\bsmok(?:e|es|ed|ing|y)\b"
    r"|\bburning\s+(?:smell|odou?r)"
    r"|\bsmell\w*\s+(?:like\s+|of\s+)?(?:something\s+)?burn(?:ing|t)?\b",
    re.IGNORECASE,
)
SAFETY_REPLY = ("Please leave the building now and call the gas company or 911 from outside. "
                "Someone from Alder Creek will call you right away.")

# Guardrail 2: things the reply must not do (checked after Claude answers).
ALLOWED_DOLLARS = {0, 89, 129, 149}
DOLLAR_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
BOOKED_RE = re.compile(r"\b(?:booked|confirmed)\b", re.IGNORECASE)
CLOCK_RE = re.compile(
    r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b"                          # 10:30, 14:00
    r"|\b(?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:a\.?m\b|p\.?m\b)"  # 10 am, 6 p.m., 3:15pm
    r"|\b\d{1,2}\s*o'clock\b|\b(?:noon|midnight)\b",
    re.IGNORECASE,
)
WARRANTY_RE = re.compile(r"\bcovered\b|\bunder\s+warranty\b", re.IGNORECASE)


class AssistantError(Exception):
    """A failure to report in one line."""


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
    raise AssistantError(f"No API key found. Set ANTHROPIC_API_KEY or put the key in {API_KEY_FILES[0]}.")


_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=load_api_key())
    return _client


def system_prompt() -> str:
    """The assistant's instructions, followed by the service guide."""
    prompt = PROMPT_FILE.read_text(encoding="utf-8-sig").strip()
    guide = GUIDE_FILE.read_text(encoding="utf-8-sig").strip()
    return f"{prompt}\n\n{guide}"


def parse_json(text: str) -> dict:
    """The JSON object in Claude's answer (it may be wrapped in a ```json block)."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AssistantError(f"Claude's answer has no JSON object:\n{text}")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise AssistantError(f"Claude's answer is not valid JSON ({e}):\n{text}")


def bad_dollar_amounts(text: str) -> list[str]:
    """Dollar amounts in the text other than $0, $89, $129 and $149."""
    return ["$" + a for a in DOLLAR_RE.findall(text) if float(a.replace(",", "")) not in ALLOWED_DOLLARS]


def safety_words(request: str) -> list[str]:
    """The safety words found in a request (guardrail 1)."""
    return [m.group(0) for m in SAFETY_RE.finditer(request)]


def hold_reasons(reply: str) -> list[str]:
    """Why a reply must be held for a person (guardrail 2); empty if it can go out."""
    reasons = []
    bad = bad_dollar_amounts(reply)
    if bad:
        reasons.append("dollar amount not in the guide: " + ", ".join(bad))
    for label, pattern in (("says booked or confirmed", BOOKED_RE),
                           ("gives a clock time", CLOCK_RE),
                           ("talks about warranty coverage", WARRANTY_RE)):
        found = [m.group(0) for m in pattern.finditer(reply)]
        if found:
            reasons.append(f"{label}: " + ", ".join(f'"{f}"' for f in found))
    return reasons


def ask_full(request: str, model: str = MODEL) -> tuple[dict, str, object]:
    """(JSON reply after the guardrails, Claude's raw text, token usage) for one service request.

    When guardrail 1 answers without calling Claude, the raw text is "" and usage is None.
    """
    if not request.strip():
        raise AssistantError("The service request is empty.")
    if safety_words(request):
        return {"priority": "Safety", "reply": SAFETY_REPLY, "needs_person": True}, "", None
    try:
        response = client().messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system_prompt(),
            messages=[{"role": "user", "content": request.strip()}],
        )
    except anthropic.AuthenticationError:
        raise AssistantError("The Anthropic API rejected the API key.")
    except anthropic.NotFoundError:
        raise AssistantError(f"Model '{model}' was not found.")
    except anthropic.RateLimitError:
        raise AssistantError("Rate limited by the Anthropic API. Wait a moment and try again.")
    except anthropic.APIStatusError as e:
        raise AssistantError(f"Anthropic API error {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        raise AssistantError("Could not connect to the Anthropic API. Check your internet connection.")
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    result = parse_json(text)
    reasons = hold_reasons(str(result.get("reply") or ""))
    if reasons:
        result["needs_person"] = True
        result["held_because"] = "; ".join(reasons)
    return result, text, response.usage


def ask(request: str, model: str = MODEL) -> dict:
    """The JSON reply (priority, reply, needs_person) for one service request."""
    return ask_full(request, model)[0]


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    parser = argparse.ArgumentParser(description="Alder Creek service desk assistant: one request in, JSON out.")
    parser.add_argument("--request", required=True, help="the customer's service request, as text")
    parser.add_argument("--model", default=MODEL, help=f"Claude model (default {MODEL})")
    args = parser.parse_args()
    try:
        result, _, usage = ask_full(args.request, args.model)
    except AssistantError as e:
        sys.exit(f"Error: {e}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if usage is None:
        print("(safety guardrail: answered in code, Claude was not called)", file=sys.stderr)
    else:
        print(f"({args.model}: {usage.input_tokens:,} input + {usage.output_tokens:,} output tokens)", file=sys.stderr)


if __name__ == "__main__":
    main()
