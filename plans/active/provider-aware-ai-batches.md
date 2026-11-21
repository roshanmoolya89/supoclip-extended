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

- [ ] Keep workload budgets separate from the selected model's limits. Use provider metadata where available and documented model capabilities where metadata omits the limit. Account for reasoning tokens, context and output budgets, request counts, and serialized payload limits independently.
- [ ] Move submit, poll, cancel, result collection, and retry into the existing durable job flow with the provider and model stored on the job. Continue polling existing Gemini checkpoints after the change.
- [ ] Keep provider selection explicit and scoped to the configured credentials. Record intent before submission and recover an ambiguous submission before retrying paid work. Resume only missing request IDs after restart.

## Phase 3 — Provider adapters

| Configuration | Planned handling |
| --- | --- |
| Gemini | Reuse the native Batch adapter and model metadata lookup. |
| OpenAI | Use native Batch with a JSONL input file and Responses API structured output. Read output and error files by request ID. |
| Anthropic | Use native Message Batches and retrieve per-request message outcomes. Verify the model and schema support before submitting. |
| OpenRouter | Use its native Batch API for supported models and endpoints. Respect the configured routing and data policies and use the routed model's capability limits. |
| Ollama | Use SupoClip's durable queue to process groups of requests with bounded concurrency against the selected local endpoint. Reuse the same validation and retry rules. |

For a hosted model that lacks native Batch support, keep the work on the same provider using checkpointed requests. Provider changes need an explicit configuration change.

## Phase 4 — Workload rollout and verification

- [ ] Start with independent transcript windows and other independent fan-out stages such as outline and topic extraction. Keep dependent stages such as cross-window reranking, critique and repair in their current order.
- [ ] Apply model-aware budgets to short interactive calls, including edits and captions, while preserving their response times and deadlines.
- [ ] Exercise full success, mixed success, malformed or truncated outputs, cancellation, resume after restart, and ambiguous submission for every adapter. Verify the existing Retry generation path and saved output on a local task before enabling each adapter.

## Provider references

- [Gemini Batch and model metadata](https://ai.google.dev/gemini-api/docs/batch-api)
- [OpenAI Batch](https://developers.openai.com/api/docs/guides/batch)
- [Claude Message Batches](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [OpenRouter Batch](https://openrouter.ai/docs/batch-quickstart)
- [Ollama API compatibility](https://docs.ollama.com/api/anthropic-compatibility)
