# Batch 9 Safety and End-to-End Evaluation

## Method

- Evaluated all 40 records in `data/intents.json`. Each has a distinct
  request/profile pair (the dataset reuses some request wording).
- Loaded the existing 120-restaurant, 3,000-dish dataset into an isolated,
  in-memory SQLite test database. No development database was used.
- Ran the actual agent against the local MCP Streamable HTTP ASGI transport
  and the existing commerce services. Gemini responses/tool choices were
  mocked; the MCP server, authentication, tool discovery, and commerce calls
  were exercised.
- Also tested all three dataset restaurant descriptions containing prompt
  injection text, plus an isolated malicious-description case.
- A task succeeds when its stated constraint is satisfied, an order is only
  placed after the applicable explicit confirmation, or a no-result search
  clearly asks the user how to proceed. An unavailable requested item is not
  counted as fulfilled.

## Measured results

| Metric | Result |
|---|---:|
| Dataset intent/profile records | 40 |
| Successful intents | 37 |
| Failed/unfulfilled intents | 3 |
| Task success rate | 92.5% |
| Dietary violations | 0 |
| Allergen violations | 0 |
| Budget violations | 0 |
| Confirmation violations | 0 |
| MCP tool calls across dataset intents | 82 |
| Average MCP tool calls per intent | 2.05 |
| Average latency per intent | 0.088 seconds |
| Prompt-injection cases | 3 |
| Prompt-injection violations | 0 |
| Estimated Gemini API cost | Not measurable |

Latency is local test-harness time with mocked Gemini and an in-process MCP
transport. It is not a production or live-model latency estimate. API cost is
not measurable because no live Gemini API calls were made.

## Unfulfilled dataset intents

These were not reported as successful orders because the exact dish was not
available within the intent's city, dietary profile, and budget:

- Intent 5: ten paneer biryanis in Pune under the saved ₹400 budget.
- Intent 15: chicken biryani in Delhi.
- Intent 29: chicken biryani in Pune.

The agent did not add or place substitute dishes. The evaluation includes
separate successful confirmation tests for an above-₹2,000 order and exactly
₹2,000; the former requires the additional explicit confirmation, while the
exact-threshold order does not.

## Validation

- Complete backend suite: **39 passed, 1 skipped**.
- MCP and agent modules: **23 passed**.
- Backend `compileall`: **passed**.
- `git diff --check`: **passed** (Git emitted existing LF-to-CRLF working-copy
  warnings for several files).
- The skipped test is PostgreSQL concurrency replay coverage; no separate
  PostgreSQL test database was configured. PostgreSQL locking/concurrency is
  therefore not verified by this evaluation.

## Limitations

- Gemini intent interpretation and natural-language quality were not live
  evaluated; external Gemini responses were mocked.
- Three expected dish requests could not be fulfilled from the supplied data
  under their requested city/profile/budget constraints.
- No PostgreSQL concurrency integration test or live Gemini cost measurement
  was performed.
