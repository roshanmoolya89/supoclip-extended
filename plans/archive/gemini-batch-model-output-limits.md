# Respect Gemini model output limits in Batch

- **Status** Complete
- **Started** 2026-11-21

- [x] Look up the configured model's output limit once per new submission and fit the requested JSON to that budget.
- [x] Verify lower and higher model limits, retry behavior, and the local worker rollout.

Each new Gemini batch uses the smaller of Google's advertised `outputTokenLimit` and SupoClip's 8,192-token per-window budget. Smaller budgets allow fewer candidates per window. The worker records the actual budget alongside the submitted job and keeps the existing retry, polling, and saved-window behavior.

Passed 31 focused backend tests and four changelog tests. A read-only lookup for the configured Gemini 3 Flash Preview model returned 65,536 output tokens. The pending retry will be the first live submission using the model limit.
