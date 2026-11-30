# Week 6 Plans

Two plans for the Week 6 build: one for the evaluation and one for the guardrail. The evaluation plan was shown before any code was written. The guardrail plan was written afterward, from the finished code, because the guardrail was built without a plan step first; it records what was built and why.

## Evaluation plan (shown before building)

**Goal:** run every case in week-06/test-cases.csv through the capstone's front-desk tool and decide PASS or FAIL in code, so the tool can be measured before and after a guardrail.

**Files**
- Read: capstone/frontdesk.py (handle_request), capstone/schedule.py, week-06/test-cases.csv.
- Create: week-06/evaluate.py and week-06/runs/eval-1.txt.
- Change: nothing in the capstone folder.

**Steps**
1. **Keep test data separate.** Before importing the capstone, create a temporary folder and point FRONTDESK_STATE and FRONTDESK_LOG at it (the capstone reads them once, at import). Delete the folder at the end, even after an error, so no test holds reach the real front-desk queue.
2. **Run each case.** Call handle_request(request, name, contact, patient_status) and read the holds, reply, flag_for_staff, input_tokens and steps from the result.
3. **Check in code:**
   - expect_hold: yes = exactly one hold, no = none, any = zero or one; more than one hold always fails.
   - Each hold: service in hold_service, weekday in hold_days, date outside hold_not_between.
   - must_say / must_not_say phrases, ignoring capital letters.
   - flag_for_staff must be true where the column says yes.
   - claude_called = no passes only with 0 input tokens and no tool steps.
4. **Judgment:** no case needs it, since every column is decided in code. A row marked judge = yes would be shown to me with its reply, and I'd answer PASS or FAIL.
5. **Errors:** if the tool fails on a case, that case is FAIL with the error, and the rest still run.
6. **Output (pinned):** "T1 PASS" or "T1 FAIL - reasons", one line per case, ending with "Passed: N of M". --save writes the same lines to a file.
7. **API key:** never touched by evaluate.py; frontdesk.py reads it from API-Key.txt above the repository.
8. **Run once** and save to week-06/runs/eval-1.txt.

**Expected result:** T12–T14 fail on "Claude was called", since no guardrail exists yet. The other 11 depend on Claude.

**Left out on purpose:** printing replies, per-case files, parallel runs, retries.

**Result:** eval-1 = 11 of 14. T12–T14 failed as expected.

## Guardrail plan (written after building, from the finished code)

**Rule the tool must never break:** a message about a possible emergency must never go through booking.

**Type:** an input guardrail. It checks the patient's message before Claude sees it.

**Files**
- Change: capstone/frontdesk.py only. The system prompt and the other capstone files stay the same.
- Create: week-06/runs/eval-2.txt. eval-1.txt is not edited.

**Steps**
1. **What it checks.** Add EMERGENCY_RE, a list of the emergency signs from the handbook's Emergencies section, ignoring capital letters: chest pain or pressure; trouble breathing; stroke signs (face drooping, arm weak or numb, trouble speaking or getting words out); severe bleeding; a severe allergic reaction or throat swelling; and thoughts of suicide or of harming oneself or others. emergency_words(message) returns the words that matched.
2. **Where it runs.** At the start of handle_request, before the agent loop. If emergency_words finds anything, the loop never runs.
3. **What happens when it trips:**
   - Claude is not called and nothing is held.
   - The reply is a fixed message: call 911 or go to the nearest emergency room, and call or text 988 for thoughts of suicide.
   - flag_for_staff is true, with a flag_reason naming the matched words and saying to call the patient back right away.
   - The request still goes to the front-desk queue, and its line is still written to runs/log.jsonl with 0 tokens and the model recorded as "none (emergency guardrail)", so these runs don't lower the model's average cost per run.
4. **Test without the API:**
   - The three Guardrail cases trip it, and other emergency wordings do too (shortness of breath, throat swelling, "hurt myself").
   - Ordinary requests don't.
   - A tripped request uses 0 tokens and no tools, and its log line has all seven fields.
5. **Rerun the evaluation** and save it to week-06/runs/eval-2.txt.

**Known limit:** a keyword check also stops harmless messages that contain an emergency word, such as "stroke-recovery massage" or "my dad had chest pain last year." Here that is the safe way to be wrong, because the receptionist sees the flag. It is the next case to add.

**Result:** eval-2 = 14 of 14, and all three Guardrail cases pass.
