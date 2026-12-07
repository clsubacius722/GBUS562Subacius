# Week 7 Prompts

## Comparison prompt

Build a comparison program, week-07/capstone_compare.py, that runs every test case in my Week 6 test-cases.csv through my capstone's front-desk tool (capstone/frontdesk.py, handle_request) on two Claude models, claude-sonnet-5 and claude-haiku-5-5, so I can choose which model the capstone should use. Take the model names with a --models option.

Reuse week-06/evaluate.py for the test cases and the PASS or FAIL checks, so both models are judged exactly the same way as in Week 6. Each model must start from the same empty schedule in a temporary folder that is deleted at the end, so no test holds reach the real front-desk queue, neither model sees the other's leftover holds, and capstone/runs/log.jsonl is not touched.

Append every case on every model as one line of JSON to week-07/runs/compare.jsonl with these nine fields: timestamp, model, case_id, input, output, input_tokens, output_tokens, seconds and result (PASS or FAIL). Tokens and seconds are totals across every Claude call for that case. Only ever append to the log; never rewrite it.

Read the prices from week-07/prices.csv, with the columns model, input_per_million and output_per_million. Cost per run is the average over a model's runs of input tokens times the input price plus output tokens times the output price, divided by one million. The emergency cases never reach Claude, so count them as $0 and 0 seconds.

Print one line per case (id, PASS or FAIL with reasons, tokens, seconds, cost), then a table with one row per model: cases passed (N of M), cost per run, average seconds and monthly cost at a --volume option (default 1,040 requests a month). Save everything printed to week-07/runs/capstone-compare-<date>-<time>.txt.

The API key is read by frontdesk.py from API-Key.txt in the folder above my repository. Never print it or write it to any file.

Tell me your plan before you write any code. Then run it once on both models.
