---
name: continue
description: >-
  Resumes the development session by reading plans/CURRENT_SESSION.md, plans/README.md, and plans/BACKLOG.md, inspecting working tree state, and immediately executing the active or next prioritized task. Use whenever the user runs /continue, /contiune, or asks to continue/resume the session.
---

# Session Continuation Workflow (`/continue`, `/contiune`)

This workflow resumes work seamlessly from the repository's planning and session tracking infrastructure (`plans/`).

## Execution Protocol

Follow these steps in order whenever `/continue` or `/contiune` is invoked:

### 1. Read Current Session State & Planning Rules
1. Read [`plans/CURRENT_SESSION.md`](../../../plans/CURRENT_SESSION.md):
   - **Section 1 (Active Task & Status)**: Check whether an active task is in progress or if the session is idle/ready for the next task.
   - **Section 2 (Work Completed in Latest Session)**: Review the most recent modifications, fixes, and verification checks.
   - **Section 3 (In-Flight State & Open Files)**: Note open files, uncommitted changes, or pending diffs.
   - **Section 4 (Handoff Notes, Priority & Next Task to Handle)**: Read priority constraints and instructions for the next task.
   - **Section 5 (Key Architecture Decisions)**: Keep recent architectural guidelines in mind.
2. Read [`plans/README.md`](../../../plans/README.md) to ensure adherence to plan lifecycle and handoff protocols.

### 2. Check Repository & Environment Health
1. Run `git status` to verify current working tree state against `CURRENT_SESSION.md`.
2. Verify that existing tests pass or containers are healthy before starting or continuing edits.

### 3. Determine and Transition Task State
Evaluate the state from `CURRENT_SESSION.md`:

- **Scenario A: Active Plan In Progress (`plans/active/<task-slug>.md` exists)**
  1. Read the active plan file [`plans/active/<task-slug>.md`].
  2. Identify the first unchecked implementation step or verification checkpoint.
  3. Announce that work is continuing on this plan.

- **Scenario B: Session Idle / Previous Task Completed & Archived**
  1. Read [`plans/BACKLOG.md`](../../../plans/BACKLOG.md).
  2. Select the top item from `## 2. Next Up (High Priority)` (matching `CURRENT_SESSION.md` Section 4).
  3. Initialize the new plan:
     - Create [`plans/active/<task-slug>.md`] using the template from `plans/README.md`.
     - Update [`plans/CURRENT_SESSION.md`](../../../plans/CURRENT_SESSION.md) Section 1: Set `Current Task` name, `Status: In Progress`, and `Reference Plan: plans/active/<task-slug>.md`.
     - Update [`plans/BACKLOG.md`](../../../plans/BACKLOG.md): Move the item into `## 1. In Progress`.

### 4. Provide Immediate Handoff Summary
Output a concise status to the user:
- **Active Task**: Name of the task and link to its plan.
- **Session Context**: Brief recap of current repository state.
- **Immediate Next Step**: The specific file, component, or test being worked on right now.

### 5. Execute & Adhere to Planning Lifecycle
- Implement changes following repository guidelines in `AGENTS.md` and `CLAUDE.md`.
- Run required lint/tests (`make check`, `make test`, or relevant test runners).
- Once all steps in the plan are completed and verified:
  1. Move the plan from `plans/active/<task-slug>.md` to `plans/archive/<task-slug>.md`.
  2. Update `plans/BACKLOG.md` (move from In Progress to Completed Tasks).
  3. Update `plans/CURRENT_SESSION.md` with completed work, priority notes, and next task.
