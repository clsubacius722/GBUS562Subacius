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
An input guardrail in frontdesk.py checks each message for the emergency signs in the handbook (chest pain, trouble breathing, stroke signs, severe bleeding, a severe allergic reaction, thoughts of suicide or self-harm). When it trips, Claude is not called and nothing is held: the patient gets a fixed reply to call 911 (or 988), and the request is flagged for staff. The evaluation went from 11 of 14 before the guardrail to 14 of 14 after it. Later I narrowed it so that a past stroke ("recovering from a stroke I had last spring") no longer trips it; see the Reflection.

## Why This Approach
Techniques: Prompt engineering, because the rules about safety, medical advice, refills and tone must be followed the same way every time; RAG, because every answer must come from the practice's own handbook and not from general knowledge; and an agent with tools, because booking takes several steps in order (pick the service, search open times, check the service's rules, hold a slot, save a draft).
Human oversight: Approval required, because the tool can only hold a time and draft a reply, and a receptionist must approve every booking and send every reply, since a wrong time or a wrong answer about a medical practice would reach a real patient.

## Business Case
Who uses it: Patients and massage clients send requests in writing at any time, and the front-desk receptionist reviews the drafted replies several times a day, every day the office is open.
Problem: The practice gets about 60 calls a day on its four medical days, and at about four minutes each that is four hours of the only receptionist's day spent on repeat questions instead of the patients at the desk, while after-hours callers give up or call back.
Model: claude-haiku-5-5
Prices used: $0.10 per million input tokens and $0.50 per million output tokens.
Cost per run: $0.00241 — the average of the 13 claude-haiku-5-5 runs in runs/log.jsonl (average 18,952 input and 1,039 output tokens) at the prices above. The emergency-guardrail run never calls Claude, costs $0 and is not counted in the average.
Monthly volume: 1040
Monthly cost: $2.51 — $0.00241 per run times 1040.

## Example Run
An established patient asking for an annual physical. This is line 4 of runs/log.jsonl, unedited:

```
{"timestamp": "2026-12-07T16:50:37-05:00", "model": "claude-haiku-5-5", "input": "Name: Maria Chen\nContact: maria.chen@example.com\nPatient: existing patient\nMessage: I'd like to schedule my annual physical on a Monday morning in January if possible.", "output": "Hi Maria,\n\nThanks for reaching out. I've held an annual physical for you on Monday, January 4, 2027, from 8:30 to 9:15 AM, with Marcus Bell, APRN. Our front desk will confirm the time with you by reply, usually the same business day.\n\nIf that time doesn't work, let us know and we can look at the other Monday morning options.\n\nFront Desk, Saguaro Family Health & Massage\n\n---\nHold: Annual physical (adults), Monday, January 4, 8:30 AM-9:15 AM with Marcus Bell, APRN [H-0003, held]\nFlag for front desk: no", "input_tokens": 13719, "output_tokens": 791, "seconds": 4.61}
```

## Reflection
Failed run: 2026-12-07T16:49:17-05:00
What went wrong: Ruth Price, an existing patient, wrote "I'm recovering from a stroke I had last spring, and my physical therapist suggested massage to help with my tight shoulders. Can I book a massage next Wednesday afternoon?" The emergency guardrail matched the word "stroke", so Claude was never called, nothing was held, and she got the fixed 911 reply, even though a stroke last spring is her history, not an emergency. This was the known limit of a keyword check that I noted in Week 6.
How I fixed it: I added a second pattern to the guardrail in frontdesk.py, PAST_STROKE_RE, for phrases that describe a past stroke ("recovering from a stroke", "history of stroke", "since my stroke", "stroke recovery" or "stroke rehab", "had a stroke last spring" or "three years ago"). A "stroke" match inside one of those phrases is ignored. Every other sign in the same message (slurred speech, a drooping face, a weak arm) still trips the guardrail, and so do "I think I'm having a stroke" and "he had a stroke yesterday". I checked those messages in code without calling Claude, and the Week 6 evaluation still passed 14 of 14, including all three emergency cases.
Fixed run: 2026-12-07T16:49:53-05:00 — the same request reached Claude, which held a 60-minute massage on Wednesday, December 16 at 2:00 PM with Tara Quinn, LMT, and flagged the request so staff can confirm whether she needs clearance after her stroke before the session.
Showcase permission: Yes
