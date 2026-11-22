# Provider-aware AI validation and batching

- **Status** In progress
- **Started** 2026-11-21

## Scope

SupoClip currently routes language-model work through Gemini (the `google` and `google-gla` aliases), OpenAI, Anthropic, OpenRouter, and Ollama. Most interactive calls already use typed PydanticAI agents. Social captions use a separate agent, and the AI editor and cancellation reviews also have direct provider calls. The shared YouTube highlight workflow is the first batch entry point. Only Gemini currently has a native batch transport in the app. Speech-to-text providers continue to validate their timed transcript payloads through the transcription pipeline.

## Phase 1 — Shared response validation

- [x] Normalize incomplete generation, output-limit stops, and refusals before an interactive result is used. Keep the existing typed schemas, timeout behavior, and application validation.
- [x] Apply the same response checks to captions, the editor, and cancellation reviews. Preserve their current error and retry paths.
- [x] Validate batch items against the same schema as the interactive request. Match by stable request ID, reject ambiguous duplicates, and checkpoint each validated result.

The interactive runner checks SDK completion metadata after schema handling. If schema parsing raises, it checks the last model response and reports truncation or refusal without displaying the payload. The shared batch collector saves typed results by request ID and counts failures. Gemini retains its compatibility parser for complete legacy replies and uses response order only for a full, entirely unkeyed reply list.

Phase 1 passed 174 focused unit tests, 13 PostgreSQL integration tests, and four changelog tests. The new changelog entry renders locally.

## Phase 2 — Model limits and batch job lifecycle

- [x] Keep workload budgets separate from the selected model's limits. Use provider metadata where available and documented model capabilities where metadata omits the limit. Account for reasoning tokens, context and output budgets, request counts, and serialized payload limits independently.
- [x] Move submit, poll, cancel, result collection, and retry into the existing durable job flow with the provider and model stored on the job. Continue polling existing Gemini checkpoints after the change.
- [x] Keep provider selection explicit and scoped to the configured credentials. Record intent before submission and recover an ambiguous submission before retrying paid work. Resume only missing request IDs after restart.

Phase 2 added `backend/src/model_capabilities.py` (provider metadata, documented family limits, a conservative default, and a separate `BatchBudget`) and `backend/src/ai_batch.py` (explicit `AI_BATCH_PROVIDER` selection, a provider-neutral `ai_batch` job, and adapter dispatch). Output tokens, context size, request count, and serialized payload bytes are planned independently; reasoning stays bounded by the explicit low thinking level and the shared output cap. Jobs now record `provider`, `model`, `state`, `intent_at`, and the planned `budget` before the paid submission. `pending_batch_job` also reads legacy `gemini_batch` checkpoints, so a pending Gemini job keeps polling after the change. The batch page exposes `waiting_for_batch` and keeps `waiting_for_gemini` as a compatibility alias. Gemini remains the only adapter; the provider must match the model in `LLM`, and a mismatched or unsupported `AI_BATCH_PROVIDER` fails before planning. Unit tests cover capability budgets, provider selection, legacy job reads, and dispatch; the shared-transcript integration suite still passes.

## Phase 3 — Provider adapters

| Configuration | Planned handling |
| --- | --- |
| Gemini | Reuse the native Batch adapter and model metadata lookup. |
| OpenAI | Use native Batch with a JSONL input file and Responses API structured output. Read output and error files by request ID. |
| Anthropic | Use native Message Batches and retrieve per-request message outcomes. Verify the model and schema support before submitting. |
| OpenRouter | Use its native Batch API for supported models and endpoints. Respect the configured routing and data policies and use the routed model's capability limits. |
| Ollama | Use SupoClip's durable queue to process groups of requests with bounded concurrency against the selected local endpoint. Reuse the same validation and retry rules. |

For a hosted model that lacks native Batch support, keep the work on the same provider using checkpointed requests. Provider changes need an explicit configuration change.

### OpenAI checkpoint (2026-11-22)

- [x] Add OpenAI to provider resolution and dispatch.
- [x] Build JSONL Responses API requests with stable custom IDs and strict structured output.
- [x] Persist provider-neutral job intent, upload/batch IDs, model, budget, and request keys.
- [x] Poll completed output, collect only keyed results, preserve mixed-success retries, and dispatch cancellation.
- [x] Verify lost submission replies, paged recovery, strict schema shape, duplicate and malformed output, and separate per-request error files with a hermetic OpenAI transport.
- [ ] Exercise the adapter against an OpenAI test account and verify ambiguous submission recovery.
- [x] Implement and hermetically verify Anthropic Message Batches with keyed outcomes, partial checkpoints, and ambiguous submission lookup.
- [x] Implement and hermetically verify OpenRouter native Batches with model endpoint limits, routing policy, mixed outcomes, and ambiguous submission lookup.
- [x] Implement and hermetically verify Ollama's bounded local queue with persisted prompts and per-tick checkpoints.
- [ ] Verify Anthropic and OpenRouter against test accounts, and Ollama against a running local model.

The hermetic checkpoint found and fixed an invalid strict schema: every object now requires all declared fields, disallows extra fields, and omits Pydantic defaults. OpenAI's separate error file is collected by request ID, and duplicate IDs invalidate a window. A lost create response resumes from the saved intent and searches later batch-list pages without resubmitting. Live-account verification remains before enabling the adapter outside opt-in configuration.

The other adapters are now wired into provider dispatch and the worker's waiting/error paths. Anthropic uses the SDK's schema transformation and Message Batches results stream. OpenRouter reads eligible endpoint limits before planning and keeps the current routing/data policy; its API does not expose cancellation, so cancelling locally cannot stop accepted remote work. Ollama runs two windows per worker tick and saves each tick's valid output. The batch page and worker message use provider-neutral waiting copy. No hosted provider keys or reachable Ollama server are configured locally, so live verification remains open for all four adapters.

## Phase 4 — Workload rollout and verification

- [x] Start with independent transcript windows and other independent fan-out stages such as outline and topic extraction. Keep dependent stages such as cross-window reranking, critique and repair in their current order.
- [x] Apply model-aware budgets to short interactive calls, including edits and captions, while preserving their response times and deadlines.
- [x] Exercise full success, mixed success, malformed or truncated outputs, cancellation, resume after restart, and ambiguous submission for every adapter in hermetic unit tests, and verify the existing Retry generation path and saved output across every adapter against PostgreSQL.
- [ ] Run bounded live canaries against real OpenAI, Anthropic, and OpenRouter test accounts and a local Ollama server before enabling any new adapter outside explicit opt-in configuration.

Phase 4 unified batch exception plumbing (`BatchPending` and `BatchError` base classes in `backend/src/ai_batch.py`) so `ai.get_most_relevant_parts_by_transcript` and `TaskService` preserve waiting deferral and safe `analysis_error` handling for every provider rather than only Gemini. `backend/src/model_capabilities.py` added `InteractiveBudget`, `plan_interactive_budget`, `interactive_budget_for_model` (zero network latency, with OpenRouter vendor-family fallback), and `fanout_concurrency`, wired into transcript/workflow agents (`ai.py`, `workflows/llm.py`), studio AI edits (`ai_edit_service.py`), social captions (`social_caption_service.py`, `social_content/generation.py`), and cancellation review judging (`cancellation_reviews/judging.py`). Independent map stages (`workflows/outline.py` `_long_outline` and `workflows/topic.py` `_extract`) now run through `workflows.llm.run_independent_fanout` with per-window schema-validated checkpointing and bounded Ollama concurrency while keeping `outline_reduce`, `TopicFinish`, `TopicRanking`, cross-window rerank, and repair strictly sequential. `tests/unit/test_ai_batch_matrix.py` exercises all five adapters across all six failure/recovery scenarios, and `tests/integration/test_shared_youtube_transcript.py` verifies Retry generation, saved-window reuse, `waiting_for_batch`, polling/tick dispatch, and sibling dispatch for all five providers against disposable PostgreSQL.

## Provider references

- [Gemini Batch and model metadata](https://ai.google.dev/gemini-api/docs/batch-api)
- [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch)
- [Claude Message Batches](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [OpenRouter Batch](https://openrouter.ai/docs/batch-quickstart)
- [Ollama API compatibility](https://docs.ollama.com/api/anthropic-compatibility)
