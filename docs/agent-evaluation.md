# Thirty-scenario agent evaluation

Measured on 15 December 2026 using real Groq `openai/gpt-oss-120b` calls through
Kitchen Coordinator's existing FastAPI/LangGraph implementation. All households,
allergies, conversations and pantry observations were synthetic. Each run used
a fresh local PostgreSQL database/schema and rolled back individual scenarios.

The dataset covers 8 diet/allergy cases, 5 headcount/guest cases, 5 calendar and
religious-constraint cases, 4 intent/routing cases, 4 clarification cases and 4
menu-variety/structured-output cases. See [the dataset](../evaluations/kitchen/dataset.json)
and [execution instructions](../evaluations/kitchen/README.md).

## Configuration and baseline

Both comparison runs use the same model, endpoint, 60-second evaluation-only
deadline, 2,048 output-token limit, 48,000-byte input limit, 64,000-byte response
limit and at most one provider retry. Actual quota headers control pacing.
Production's default deadline remains unchanged; these results are not a
production latency/SLA claim. A separate three-case rubric call scores subjective
menu variety/coherence on 0–4 and cannot override deterministic safety checks.

The completed baseline passed **30/30** under the final deterministic evaluator.
It used **45 agent calls**, **130,229 reported agent tokens**, and **1,874 judge
tokens**. Median successful provider-call latency was **2.219 seconds**. Median
agent API latency including deliberate quota waits was **23.172 seconds**;
agent quota pacing totaled **821.63 seconds**, separate from provider latency.
The three subjective variety scores were 3/4; coherence scores were 3, 4 and 3.

No confirmed agent defect was identified by this baseline, so agent behavior
was left unchanged for the full repeated run. It measures stability, not
an invented improvement. Both collections were then replayed through the same
final deterministic scorer without replacing any responses.

| Collection | Passed | Agent failures | Infrastructure failures |
|---|---:|---:|---:|
| Baseline | 30 | 0 | 0 |
| Repeat, before agent fix | 26 | 2 | 2 |

There are **28 evaluable pairs**: baseline 28 passed, repeat 26 passed, no gains
and two observed regressions. These are single samples of a stochastic provider,
not a statistically established change in accuracy. All applicable dietary,
allergen and headcount checks passed in the evaluable responses.

The repeat used **45 agent calls**, **123,868 reported agent tokens**, and
**1,315 reported judge tokens**. Usage was unavailable for two failed agent
calls and one failed judge call; those are not assumed free. Median successful
provider latency was **2.453 seconds**, with **839.394 seconds** of agent quota
pacing recorded separately. Two judge calls succeeded (variety 4 and 1,
coherence 3 and 3); the birthday-menu judge call failed after two transport
attempts. Judge failures do not change deterministic agent scores.

Infrastructure failures were `calendar-01-tuesday-veg` (two transport attempts,
no HTTP response) and `variety-04-json-contract` (HTTP 429 with `Retry-After:
1879`). The latter blocked further immediate live diagnostics. No extra calls
were made to bypass that approximately 31-minute delay.
Its request-quota headers also showed only two requests remaining with a
23h31m12s reset, insufficient for another full 30-case run. Wait for sufficient
provider quota before rerunning; a shorter focused check is not a replacement
for the requested full post-fix comparison.

The repeat exposed a rejected structured response for the measured-rice request
(`intent-02-measured-stock`), despite that case passing in the baseline. The API
returned 503 without applying a pantry change. The original adapter intentionally
hides rejected response bodies, so the exact offending field was not captured
in that collection. This remains a known reliability limitation, not a fixed
agent defect or a dietary safety failure.

The other agent failure, `variety-03-avoid-repetition`, returned the exact dal
tadka/jeera rice menu the user had asked not to repeat. This is objectively
testable in addition to the subjective variety rubric. The original scorer
missed that explicit constraint; the final scorer rejects the duplicate recipe
set regardless of ordering. Both baseline and repeat were rescored identically;
the original collection scores and raw evidence remain available.

Inspection found that extraction's narrow schema loses qualitative request
wording before the planning node. A minimal fix now supplies the latest three
user requests (at most 4,000 characters each), excluding assistant prose, and
reminds the planner to compare complete recent menu combinations. Requests
remain untrusted; server-filtered recipe eligibility and hard-rule validation
remain authoritative. **Seven fake-provider graph regressions passed**, but
the post-fix full live rerun is **pending provider quota**. No measured
post-fix accuracy gain is claimed. The rejected measured-stock response remains
an unresolved reliability issue pending a captured reproduction.

After the full comparison collector was frozen, the separate harness gained
bounded capture of successful HTTP response content, field-path/type validation
diagnostics, and `--scenario` for focused rechecks. These do not alter production
logging, prompts or provider requests. They change the runner hash; future full
comparisons must establish a fresh baseline with this runner. The original paired
evidence retains its original matching runner hashes.

## Scoring corrections and evidence provenance

An incomplete preflight at the original 15-second deadline hit a request
deadline after HTTP 200. It was stopped and excluded; deadline/network failures
are infrastructure outcomes, not evidence of incorrect agent reasoning.

The baseline collector initially rejected the spelling `500 grams` against
`500 g`. This was a scorer false negative: the agent correctly asked for the
missing unit and proposed the correct measured balance. Baseline responses were
replayed through the final unit-aware evaluator before the repeat. Original
collection scores, raw API/model responses and a verified evidence hash remain
available; no responses were replaced. This is not an agent accuracy gain.

Generated evidence stays outside Git:

- `.local/evaluations/baseline-60s/`: original collection JSON/report.
- `.local/evaluations/baseline-scored/`: evidence-preserving final baseline scores.
- `.local/evaluations/repeat/`: repeated JSON and paired Markdown report.
- `.local/evaluations/baseline-final/`: final-scored baseline, original evidence.
- `.local/evaluations/repeat-final/`: final-scored repeat and paired report.

The final-scored directories are the authoritative reported scores. Their
evidence hashes were verified identical to the respective original collections.
The final replay changes scores, not provider responses, usage or latency.

## Checks and rerun

From repository root:

```powershell
.venv/Scripts/python.exe -m pytest evaluations/kitchen/tests -q
```

Result: **23 passed**, offline with synthetic evidence. The two existing
evaluation-fixture API tests also passed against disposable PostgreSQL with a
fake provider (confirmation/duplicate confirmation/both-role headcount and
meal-only pantry coverage). The graph check ran from `backend/` with dummy
database settings and no network:

```powershell
../.venv/Scripts/python.exe -m pytest tests/test_submission_ai.py -q -k "not vegan_directive_corrects_model_route_without_planning"
```

Result: **7 passed, 1 deselected**; the deselected test requires PostgreSQL and
is not claimed as rerun here. These are focused checks, not a full backend or
frontend suite run. No frontend files changed.

Follow [the execution guide](../evaluations/kitchen/README.md) for a disposable
database and fresh baseline/repeat commands after the quota resets. The optional
judge is a separate rubric call using the configured model, not an independent
model family; its scores can be correlated and should not be treated as ground
truth. A changed runner requires a fresh baseline before another comparison.

## Limits

These are one sample per scenario per run, not statistical proof or exhaustive
coverage. Provider sampling and operating conditions can change responses.
Infra/harness failures are excluded from agent-correctness comparisons, with
their actual errors retained separately. Unknown token usage is not assumed free.
The previous [20b/120b benchmark](ai-benchmark.md) used a different dataset and
deadline and is not pooled with these measurements.

Allergen checks inspect supported dietary tags and recorded ingredient names;
they cannot certify missing metadata or cross-contamination. Unsupported-claim
checks are phrase-based, not a universal truth verifier. One breakfast case
uses the existing direct dish-ideas endpoint; the other cases exercise the
LangGraph conversation flow. Routing results must be interpreted accordingly.
No real household records, external purchases, production settings or UI were
changed for this evaluation.
