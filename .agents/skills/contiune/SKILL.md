---
name: contiune
description: >-
  Resumes the development session by reading plans/CURRENT_SESSION.md, plans/README.md, and plans/BACKLOG.md, inspecting working tree state, and immediately executing the active or next prioritized task. Alias for /continue.
---

# Session Continuation Workflow (`/contiune` alias for `/continue`)

This is an alias for the `/continue` command to seamlessly resume work from `plans/CURRENT_SESSION.md` and `plans/README.md`.

Please refer to and execute the complete protocol defined in [`plans/README.md`](../../../plans/README.md) and [`.agents/skills/continue/SKILL.md`](../continue/SKILL.md).

## Quick Protocol
1. Read [`plans/CURRENT_SESSION.md`](../../../plans/CURRENT_SESSION.md) and [`plans/README.md`](../../../plans/README.md).
2. Check `git status` and working tree state.
3. If an active plan exists in `plans/active/`, continue its next unchecked step.
4. If idle or completed, pull the next task from `plans/BACKLOG.md`, create `plans/active/<task>.md`, update `plans/CURRENT_SESSION.md`, and begin execution.
5. Provide a brief status recap to the user and proceed with the task.
