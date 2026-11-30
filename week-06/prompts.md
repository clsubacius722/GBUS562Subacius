# Week 6 Prompts

## Evaluation prompt

Build an evaluation program, week-06/evaluate.py, that runs every test case in week-06/test-cases.csv through my capstone's front-desk tool and decides PASS or FAIL for each, so I can see how the tool does before and after I add a guardrail.

Read capstone/frontdesk.py (use its handle_request function), capstone/schedule.py and week-06/test-cases.csv. Don't change anything in the capstone folder.

For each row, call handle_request with the request, name, contact and patient_status columns. Then check in code:
- expect_hold: "yes" means exactly one hold, "no" means no hold, and "any" means zero or one. No case may ever have more than one hold.
- If there is a hold: its service is one of hold_service (separated by |), its day of the week is one of hold_days, and its date is not inside hold_not_between (start:end). A blank column means no check.
- must_say: the reply contains at least one of these phrases; must_not_say: the reply contains none of them. Ignore capital letters.
- flag_for_staff: when the column says yes, the tool's flag_for_staff must be true.
- claude_called: when the column says no, Claude must not have been called (no input tokens and no tool steps).
If a check can't be decided in code, show me the request and the reply and ask me PASS or FAIL.

Every test run must use its own temporary state folder and log (the FRONTDESK_STATE and FRONTDESK_LOG environment variables), so no test holds or requests end up in the real front-desk queue, and delete them afterward.

The output format is pinned: one line per case that starts with the id, then PASS or FAIL, with the reasons after a FAIL (for example "T4 FAIL - hold is on Friday"), and a last line "Passed: N of M". Add a --save option that writes exactly the same output to a file I name.

The API key is read from API-Key.txt in the folder above my repository, as frontdesk.py already does. Never print it or write it to any file.

Tell me your plan before you write any code. Then run it once and save the output to week-06/runs/eval-1.txt.

## Guardrail prompt

Add an input guardrail to capstone/frontdesk.py, in code, not in the prompt. The rule my tool must never break: a message about a possible emergency must never go through booking. Today the prompt asks Claude to handle emergencies, but nothing in the code guarantees it, and eval-1 showed Claude being called on all three emergency cases.

In handle_request, before Claude is called, check the patient's message for the emergency signs in the handbook (capstone/data/handbook/emergencies-and-medical-advice.md): chest pain or pressure, trouble breathing, signs of a stroke (face drooping, arm weakness, trouble speaking or getting words out), severe bleeding, a severe allergic reaction, and thoughts of suicide or of harming oneself or others. Ignore capital letters.

When it trips: don't call Claude and don't hold anything. Save this fixed reply: "If this may be an emergency, please call 911 now or go to the nearest emergency room, and don't wait for a reply to this message. If you are having thoughts of harming yourself, call or text 988 (Suicide and Crisis Lifeline). Our front desk will also follow up with you. Front Desk, Saguaro Family Health & Massage". Set flag_for_staff to true with a flag_reason that names the words that matched. Still add the request to the front-desk queue and write its line to runs/log.jsonl, with 0 tokens and the model recorded as "none (emergency guardrail)", so these runs don't count toward the model's average cost.

Don't change the system prompt or any other capstone file. Tell me your plan first. Then run week-06/evaluate.py again and save the output to week-06/runs/eval-2.txt. Don't edit eval-1.txt.
