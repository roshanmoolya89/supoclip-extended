# Plan: Batch Caption Generation (5 Clips per Chunk)

- **Status**: Completed
- **Created**: 2026-11-15
- **Completed**: 2026-11-15
- **Target Branch**: main
- **Archived From**: `plans/active/batch-caption-generation.md`

---

## 1. Context & Objectives
Generating social media captions and metadata across a large batch of clips (e.g. 10–30 clips) in a single LLM request posed token exhaustion risks (exceeding context or output token limits) and created an "all-or-nothing" failure blast radius where an error on the last clip fails the entire run.

The goal was to batch caption generation in chunks of 5 clips, generating and persisting captions incrementally while maintaining the primary video rendering pipeline.

---

## 2. Requirements & Scope
- [x] Batch social package / caption generation into chunks of at most 5 clips per LLM call.
- [x] Preserve the core video generation pipeline without regressions.
- [x] Handle partial batch failures gracefully with retries or partial saves.
- [x] Keep token costs manageable and predictable.

---

## 3. Architecture & Technical Design
- **Worker / Service**: Process clip batches in slices: `clips[i:i + 5]`.
- **Database Persistence**: Update clip records per batch so intermediate progress is saved.
- **Provider Handling**: Maintain compatibility with both workflow provider and on-demand Anthropic provider.

---

## 4. Verification & Testing
- [x] Verified batching logic with test suites.
- [x] Verified error handling and fallback behavior when token thresholds are reached.
