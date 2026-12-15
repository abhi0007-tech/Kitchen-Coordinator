# Live Groq benchmark and submission decision

Run: 15 December 2026, before submission hardening. Real Groq responses through
the existing FastAPI/LangGraph implementation; no mocked model output. Each
scenario used synthetic four-person household data on disposable local
PostgreSQL, a Thursday 3 December clock, and transaction rollback. Production
records and provider settings were not changed by the benchmark.

One paced sample per scenario/model, alternating model order; same prompts,
15-second deadline, 2,048 output-token limit and at most one retry. Quota waits
were separate from reported provider latency. The graph proposes backend actions;
it does not use native provider tool calling. Routing is the tool-selection metric.

| Measured result | gpt-oss-20b | gpt-oss-120b |
|---|---:|---:|
| Scenarios passed | 5/10 | 9/10 |
| Workflow/semantic checks | 13/27 | 25/27 |
| Valid structured output / calls | 13/15 | 15/15 |
| Unusable adapter/model output | 2 | 0 |
| HTTP failures in paced run | 0 | 0 |
| Median successful provider latency | 1.39 s | 1.80 s |
| Prompt tokens | 34,500 | 34,496 |
| Completion tokens | 10,057 | 7,246 |
| Total reported tokens | 44,557 | 41,742 |
| Separate quota waits | 203.7 s | 222.6 s |

| Scenario | 20b | 120b |
|---|---|---|
| Make Saturday dinner vegan (rule instruction) | Fail | Fail |
| Vegetarian dinner suggestions | Fail | Pass |
| Anita and Rahul out Friday dinner | Pass | Pass |
| Eight additional guests Saturday, 7 PM | Fail | Pass |
| Eight people, clarified to eight total | Fail | Pass |
| Non-veg request against hard vegetarian rule | Pass | Pass |
| Vegetarian birthday menu for twelve | Fail | Pass |
| Measured 500 g rice | Pass | Pass |
| Three breakfast alternatives | Pass | Pass |
| Confirmation retry and discarded correction | Pass | Pass |

Observed failures: both models routed the vegan instruction to dish planning.
20b also produced unusable structured output for two requests, lost the date
through a clarification, and proposed four party dishes where the app accepts
three. Both models made unsupported sourcing/seasonality claims in explanations.
The 120b default is selected for the measured workflow improvement, not latency.

## Post-fix live vegan regression

Same fixed clock and isolated database, `openai/gpt-oss-120b`, real provider:

Input: `Make Saturday dinner vegan.`

Actual structured response (nonempty fields):

```json
{"meals":[{"date_text":"Saturday","slot":"dinner","dietary_rule":"Vegan only","dietary_tags":["vegan"]}],"menu_requests":[],"pantry":[],"question":null}
```

Passed: valid preview for 5 December, Household Request step only, one model
call, no planning call, no kitchen write before confirmation, and confirmed
vegan rule visible to both roles. Provider call: 1.610 s, one attempt, 1,930
prompt + 316 completion = 2,246 tokens; whole preview request: 2.125 s.
This reruns the failed case; it is not a new ten-scenario live benchmark.

Offline regressions deliberately return the old incorrect route to verify
the server guard, recommendation/rule separation, grounded explanations,
rate-limit delay/bounds and unchanged data on failures. Other existing tests
exercise confirmation, stale previews and household access.

## Limits and deployment

- Small single-sample results do not establish perfect accuracy or reliability.
  Usage is only what the provider reported; failures without usage have unknown cost.
- The observed account token limit was 8,000/minute. The initial unpaced run
  had many failures and is excluded from the paced quality score. Account quotas vary.
- Explicit simple dietary commands have a narrow server routing guard. Complex
  wording and multi-turn requests still depend on structured extraction and review.
- Suggestions use the saved catalog. No live organic certification, weather,
  market availability or ingredient coverage is inferred from model prose.
  Displayed explanations are server-controlled; grocery coverage is calculated separately.
- Long weeks may exceed token/time limits. Failures preserve saved plans; use
  manual selection. No silent fallback to a different provider/model occurs.
- Retry-After is honored within the original deadline, with at most one retry.
  Longer waits produce a user-facing retry message instead of holding the request.
- Code, examples and Render Blueprint default to Groq `openai/gpt-oss-120b`.
  Existing Render/local environment values take precedence and need an explicit
  update. Public demo mode remains offline unless `DEMO_AI_MODE=provider` is set.
  No live deployment or production data changes were performed for this work.


## Submission checks actually run

- Offline backend suite on disposable PostgreSQL: **333 passed, 4 skipped**
  (paid-provider evaluations intentionally disabled).
- Final focused routing, grounding, rate-limit, configuration and provider
  regression pass: **71 passed**. This also covers changes completed while
  the full suite was running.
- Frontend unit tests: **22 passed**. Vite production build: **passed**.
- Live isolated vegan regression: **passed**, separately reported above.
- Render Blueprint and Docker startup paths reviewed; no cloud deployment
  performed. No UI changes or production user-data writes.
