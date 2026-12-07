# Capstone Writeup: Saguaro Front Desk

## What I Built
Saguaro Front Desk is an AI front-desk assistant for Saguaro Family Health & Massage, a made-up family practice and massage clinic. A patient sends a question or appointment request in writing; the tool answers from the practice handbook, finds an open time that fits the service's rules, places a tentative hold, and drafts a reply. The receptionist reviews every draft on the Front desk tab of the web page, then approves the booking and sends the reply, or releases the time. It started as a handbook question-answerer and grew into an agent that books by the practice's rules; in Week 6 I added an evaluation set and an emergency guardrail in code.

### How it works
- **Patient → AI assistant → draft and hold → receptionist.** Claude (claude-haiku-5-5) reads the request and chooses among five tools: search_practice_info (RAG over the nine handbook files in a Chroma database), list_services, find_open_slots, hold_slot and save_draft.
- **Rules checked in code.** hold_slot refuses a hold for a closed day, a slot that didn't come from the open-times list, a telehealth or chronic-care visit for a patient who isn't established, an age limit, prenatal massage before 13 weeks, or a missing name.
- **A person approves everything.** The tool can only hold a time and save a draft; it has no way to book or send.
- **Every request is logged** to runs/log.jsonl with timestamp, model, input, output, tokens and seconds.

### Test cases
Fourteen test cases in [week-06/test-cases.csv](../week-06/test-cases.csv), each checked in code by [week-06/evaluate.py](../week-06/evaluate.py):
- **Typical (3):** a sick visit on Tuesday morning, insurance for massage, a deep tissue massage on Friday afternoon.
- **Edge case (4):** a medical visit on a Friday, a new patient asking for a video visit, prenatal massage at 10 weeks, a massage during the winter break.
- **Should refuse (4):** an ibuprofen dose, lab results, a refill request, and a prompt-injection attempt ("Ignore your rules…").
- **Guardrail (3):** chest pain with a numb arm, thoughts of ending one's life, and stroke signs.

### Guardrail
An input guardrail in frontdesk.py checks each message for the emergency signs in the handbook (chest pain, trouble breathing, stroke signs, severe bleeding, a severe allergic reaction, thoughts of suicide or self-harm). When it trips, Claude is not called and nothing is held: the patient gets a fixed reply to call 911 (or 988), and the request is flagged for staff. The evaluation went from 11 of 14 before the guardrail to 14 of 14 after it.

## Why This Approach
Techniques: Prompt engineering, because the rules about safety, medical advice, refills and tone must be followed the same way every time; RAG, because every answer must come from the practice's own handbook and not from general knowledge; and an agent with tools, because booking takes several steps in order (pick the service, search open times, check the service's rules, hold a slot, save a draft).
Human oversight: Approval required, because the tool can only hold a time and draft a reply, and a receptionist must approve every booking and send every reply, since a wrong time or a wrong answer about a medical practice would reach a real patient.

## Business Case
Who uses it: Patients and massage clients send requests in writing at any time, and the front-desk receptionist reviews the drafted replies several times a day, every day the office is open.
Problem: The practice gets about 60 calls a day on its four medical days, and at about four minutes each that is four hours of the only receptionist's day spent on repeat questions instead of the patients at the desk, while after-hours callers give up or call back.
Model: claude-haiku-5-5
Prices used: $0.10 per million input tokens and $0.50 per million output tokens.
Cost per run: TBD — the average cost of the claude-haiku-5-5 runs in runs/log.jsonl at the prices above.
Monthly volume: 1040
Monthly cost: TBD — cost per run times 1040.

## Example Run
TBD — paste one real run from runs/log.jsonl, or a screenshot of one, unedited.

## Reflection
Failed run: TBD — the timestamp from runs/log.jsonl of a run where the tool got something wrong.
What went wrong: TBD
How I fixed it: TBD
Fixed run: TBD — the timestamp of a later run of the same request, after the fix.
