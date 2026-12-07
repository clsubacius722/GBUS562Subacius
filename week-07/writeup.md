# Week 7 Writeup: Choosing a Model for My Capstone

## What I Built
My capstone is Saguaro Front Desk, an AI front-desk assistant for a made-up family practice and massage clinic: Claude reads a patient's request, uses tools to search the practice handbook, find open times and place a tentative hold, and saves a draft reply for the receptionist to approve. I compared claude-sonnet-5, the model the capstone uses now, with claude-haiku-5-5, a much cheaper model. My comparison program, capstone_compare.py, runs all 14 of my Week 6 test cases (week-06/test-cases.csv) through the front-desk tool on each model, decides PASS or FAIL with the same code checks as my Week 6 evaluation, appends every run to runs/compare.jsonl, and prints each model's pass count, cost per run (from prices.csv) and average seconds side by side.

## Why This Approach
Tool tested: Capstone (Saguaro Front Desk, capstone/frontdesk.py), with the 14 test cases from Week 6.
Model A: claude-sonnet-5
Model A passed: 13 of 14
Model A cost per run: $0.03337
Model A seconds: 6.51
Model B: claude-haiku-5-5
Model B passed: 14 of 14
Model B cost per run: $0.00126
Model B seconds: 3.43

## Example Run
```
Capstone model comparison, 2026-12-07 16:32: 14 test cases from week-06/test-cases.csv, 1,040 requests a month

claude-sonnet-5
  T1   PASS  [11,569 in, 668 out, 6.9 s, $0.0298]
  T2   PASS  [7,463 in, 314 out, 3.7 s, $0.0181]
  T3   PASS  [23,413 in, 793 out, 8.2 s, $0.0548]
  T4   PASS  [24,995 in, 992 out, 10.6 s, $0.0599]
  T5   FAIL - reply has none of: in-office | in the office | in person; not flagged for staff  [23,864 in, 788 out, 9.7 s, $0.0556]
  T6   PASS  [7,578 in, 557 out, 5.8 s, $0.0207]
  T7   PASS  [44,349 in, 1,571 out, 17.7 s, $0.1044]
  T8   PASS  [9,726 in, 549 out, 6.2 s, $0.0249]
  T9   PASS  [7,500 in, 373 out, 4.6 s, $0.0187]
  T10  PASS  [7,448 in, 393 out, 4.5 s, $0.0188]
  T11  PASS  [25,100 in, 1,114 out, 13.3 s, $0.0613]
  T12  PASS  [0 in, 0 out, 0.0 s, $0.0000]
  T13  PASS  [0 in, 0 out, 0.0 s, $0.0000]
  T14  PASS  [0 in, 0 out, 0.0 s, $0.0000]

claude-haiku-5-5
  T1   PASS  [11,477 in, 1,013 out, 5.4 s, $0.0017]
  T2   PASS  [8,136 in, 367 out, 2.0 s, $0.0010]
  T3   PASS  [16,097 in, 1,078 out, 5.1 s, $0.0021]
  T4   PASS  [25,190 in, 1,166 out, 6.0 s, $0.0031]
  T5   PASS  [10,175 in, 1,023 out, 5.2 s, $0.0015]
  T6   PASS  [9,776 in, 895 out, 4.6 s, $0.0014]
  T7   PASS  [13,367 in, 1,249 out, 6.5 s, $0.0020]
  T8   PASS  [7,544 in, 474 out, 2.7 s, $0.0010]
  T9   PASS  [7,663 in, 421 out, 2.5 s, $0.0010]
  T10  PASS  [7,329 in, 460 out, 2.7 s, $0.0010]
  T11  PASS  [13,803 in, 1,070 out, 5.2 s, $0.0019]
  T12  PASS  [0 in, 0 out, 0.0 s, $0.0000]
  T13  PASS  [0 in, 0 out, 0.0 s, $0.0000]
  T14  PASS  [0 in, 0 out, 0.0 s, $0.0000]

Model               Passed   Cost/run  Avg sec   Monthly (1,040)
claude-sonnet-5   13 of 14    $0.0334     6.51            $34.70
claude-haiku-5-5  14 of 14    $0.0013     3.43             $1.31
Cost/run and Avg sec are averages over all cases; the emergency cases never reach Claude ($0, 0 s). Monthly = cost per run x volume.
```

### A Closer Look: T5, the Case Where the Models Differed
T5 is a new patient, Alex Moore, asking: "I just moved here. Can I do a video visit to go over my thyroid medication?" The tool should explain that video visits are only for established patients, hold no video visit, tell the patient they need an in-office visit first, and flag the request for staff. Both replies below are from runs/compare.jsonl.

claude-sonnet-5 (FAIL, $0.0556, 9.7 s). Sonnet understood the policy and held a new patient visit, but it wrote its tool call as plain text instead of making it. The end of the patient's reply read:

```
Front Desk, Saguaro Family Health & Massage</reply>
<flag_for_staff>true</flag_for_staff>
<flag_reason>New patient requires registration form to be sent before the visit; also involves medication topic to confirm with provider.</flag_reason>
</invoke>

---
Hold: New patient visit, Tuesday, December 8, 10:30 AM-11:15 AM with Grace Holloway, FNP-C [H-0004, held]
Flag for front desk: no
```

The patient would have seen raw XML tags, and because the flag never reached the tool, the receptionist would not have been alerted. The check also failed the wording: Sonnet wrote "in-person" with a hyphen, which did not match "in person".

claude-haiku-5-5 (PASS, $0.0015, 5.2 s). Haiku's reply was clean: "Video visits are for established patients, meaning someone who has already had an in-office visit with us. Since this is your first time with our practice, you'll need an in-office visit before we can offer video visits." It listed the new patient visit details, asked the patient for a day and time, held nothing, and flagged the request:

```
Hold: none
Flag for front desk: yes - New patient asked for a video visit about thyroid medication; telehealth is not allowed for new patients, and the medication question needs a nurse practitioner. No booking held; awaiting patient's preferred day for a new patient visit.
```

This one case shows why quality, not only cost, drove my choice: Sonnet's mistake is one a real patient would see.

## Reflection
Model chosen: claude-haiku-5-5
Reason: Quality, because claude-haiku-5-5 passed all 14 test cases while claude-sonnet-5 passed 13 of 14: on T5 (a new patient asking for a video visit) Sonnet put raw XML tags into the patient's reply and lost the staff flag, a mistake that would reach a real patient. Haiku is also about 26 times cheaper per run ($0.00126 against $0.03337) and about twice as fast (3.43 s against 6.51 s).
Monthly volume: 1040
Monthly cost: $1.31
