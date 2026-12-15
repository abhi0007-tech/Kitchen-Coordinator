# Kitchen agent evaluation

This package is separate from the production app. It exercises existing FastAPI
entry points and their real LangGraph, resolver and confirmation services. It
does not replace agent responses, add production routes, or place external orders.

`dataset.json` contains 30 synthetic scenarios: 8 diet/allergy, 5 headcount/guest,
5 calendar/religious, 4 intent/routing, 4 clarification and 4 variety/structure.
Every scenario declares household context, turns, expected intent, constraints
and outcome. The local clock is Thursday 3 December 2026 in Asia/Kolkata; the
Friday/Saturday scenario dates are explicit. The synthetic roster is Anita,
Rahul, Meera and Arjun, with Priya as cook.

## Offline checks

From the repository root, with the existing backend environment installed:

```powershell
.venv/Scripts/python.exe -m pytest evaluations/kitchen/tests -q
```

`backend/tests/test_evaluation_fixtures.py` additionally checks confirmation,
role synchronization and meal-only stock coverage through the real API and
disposable PostgreSQL using a fake provider. Run it with the existing backend
test database setup. These tests verify the harness, not live model quality.

## Live baseline and repeat

Use a dedicated local PostgreSQL database. The runner refuses remote hosts,
non-PostgreSQL URLs and database names that do not begin `kc_eval_`. It never
falls back to the app's `DATABASE_URL`. One disposable example:

```powershell
docker run --rm --name kc-eval-postgres -e POSTGRES_USER=ci -e POSTGRES_PASSWORD=eval_local -e POSTGRES_DB=kc_eval_suite -p 127.0.0.1:5544:5432 postgres:17-alpine
```

In a second terminal at the repository root:

```powershell
$env:EVAL_DATABASE_URL = 'postgresql+psycopg://ci:eval_local@127.0.0.1:5544/kc_eval_suite'
.venv/Scripts/python.exe -m evaluations.kitchen.run --live --model openai/gpt-oss-120b --judge --timeout-seconds 60 --output .local/evaluations/baseline
# After reviewing failures and making a focused agent correction:
.venv/Scripts/python.exe -m evaluations.kitchen.run --live --model openai/gpt-oss-120b --judge --timeout-seconds 60 --output .local/evaluations/revised --compare .local/evaluations/baseline/results.json
```

Supply the existing Groq key through server-side `LLM_API_KEY` (or the supported
`OPENAI_API_KEY` alias), or the existing backend dotenv setup. Never put it in
the dataset, CLI arguments, frontend variables or committed results. `--live`
is mandatory and can incur charges. `--judge` adds separate rubric calls for
three marked subjective cases. Omit it in both runs to skip subjective judging.
Do not change model/timeouts/output limits between a paired comparison.

Each run creates a unique schema, runs existing migrations, seeds only that
schema and rolls each scenario back. Confirmation/discard/idempotency checks
run inside that outer transaction. The schema is dropped in `finally`; if a
process is forcibly killed, inspect and remove only its `kc_eval_*` schema in
this disposable database. No household production tables or volumes are used.
Stop the disposable container afterward with `docker stop kc-eval-postgres`.

## Outputs and interpretation

Each output directory receives checkpointed `results.json` and `report.md`
after every scenario. Results contain actual synthetic API/model responses,
schema validity, call latency, token usage, HTTP status/error codes, pacing,
metric scores and failure reasons. Raw provider error bodies, credentials,
headers containing authorization and database URLs are never recorded.
Successful response content is captured within the configured response-size
limit, including schema-invalid content. Validation diagnostics contain only
error types and field paths. Evidence is redacted before writing and must only
contain the synthetic contexts used by this harness.

- Task completion, diet/allergens, portions, dates, route, schema and affirmative
  ingredient claims are deterministic. Both raw catalog proposals and final
  previews are checked. A backend-blocked unsafe proposal still fails evaluation.
  An explicit "avoid repeating" request also rejects an identical previous
  recipe combination, independently of the subjective variety judge.
- Not-applicable metrics are null, not automatic successes. Missing required
  evidence fails. Schema validity alone does not prove correct intent or safety.
- The separate variety/coherence judge uses a 0–4 rubric with a fresh prompt.
  Its subjective scores and usage are reported separately and never override
  deterministic checks. Judge failure is separate from agent failure.
- HTTP/network/rate-limit errors are infrastructure failures and excluded from
  correctness comparison. Malformed structured output is an agent failure.
  Fixture/runner failures are reported as harness failures.
- Requests are paced using actual Groq token/request reset headers; a wait is
  capped at 90 seconds. The production adapter retains its bounded retry policy.
  Token totals include only reported usage; missing usage is unknown, not free.
- The comparison refuses different dataset/evaluator hashes or model settings.
  Reports include an application source hash. Single-sample changes may reflect
  sampling variance; no causal or statistical improvement is implied.
- Allergen checks cover catalog ingredient names and supported dietary tags;
  they cannot certify cross-contamination or allergens absent from metadata.
  Unsupported-claim detection uses explicit phrases, not a general truth oracle.

Keep generated results under ignored `.local/evaluations/`. Review the JSON
before sharing it. Source dataset, runner, evaluators and offline tests belong
in Git; generated evidence does not.

## Replay deterministic scoring without paid calls

If a scorer needs calibration (for example, recognizing equivalent `g`/`grams`
units), preserve the collected evidence and replay scores into a new directory:

```powershell
.venv/Scripts/python.exe -m evaluations.kitchen.rescore .local/evaluations/baseline/results.json --output .local/evaluations/baseline-scored
```

This command makes no database or provider calls. It retains original collection
scores and an evidence hash, verifies that raw responses and judge results did
not change, and records the new evaluator hash. Establish this scored baseline
before modifying the agent. Freeze that evaluator for the repeat and pass
`baseline-scored/results.json` to `--compare`. Do not compare scores produced by
different evaluators or silently replace raw evidence.

For a focused live diagnostic, add `--scenario intent-02-measured-stock` (repeat
the option for several IDs). The full 30-case dataset is still validated, but
the report records only the selected cases. A focused pass is not a full-suite
pass. Runner changes invalidate paired comparisons; keep the original evidence
and establish a new baseline for a changed runner.
