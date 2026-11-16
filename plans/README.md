# Plans & Session Management System

This directory maintains the task lifecycle, detailed implementation plans, backlog ordering, and session handoff state for the SupoClip project.

---

## Directory Structure

```text
plans/
├── README.md               # This guide: workflow, lifecycle rules, and templates
├── CURRENT_SESSION.md      # Live session index: active task, in-flight state, handoff notes
├── BACKLOG.md              # Prioritized task backlog maintaining execution order
├── active/                 # Currently active and upcoming implementation plans
│   └── <task-slug>.md
└── archive/                # Completed plans preserved for audit and historical context
    └── <task-slug>.md
```

---

## File Roles & Responsibilities

| File / Folder | Purpose | When to Update |
|---|---|---|
| [`CURRENT_SESSION.md`](CURRENT_SESSION.md) | Single source of truth for current session context, in-flight work, open files, and handoff instructions for new sessions. | **Every session transition**, upon starting/pausing tasks, or when hitting blockers. |
| [`BACKLOG.md`](BACKLOG.md) | Ordered queue of tasks categorized by priority (In Progress, Next Up, Backlog, Completed). | When planning new tasks, re-prioritizing, or completing work items. |
| [`active/`](active) | In-depth implementation plans for tasks actively being designed or built. | During task breakdown, implementation checkpoints, and testing. |
| [`archive/`](archive) | Completed plans. When a plan is done and verified, it is moved here from `active/`. | Immediately after a plan is marked **Completed** and verified. |

---

## Plan Lifecycle

Each plan in `active/` follows a strict progression:

```mermaid
flowchart LR
    Draft["1. Draft"] --> InProgress["2. In Progress"]
    InProgress --> Review["3. Review & Verification"]
    Review --> Completed["4. Completed"]
    Completed --> Archived["5. Move to archive/"]
```

1. **Draft**: Plan is outlined, requirements and scope clarified with user.
2. **In Progress**: Code changes are actively being implemented.
3. **Review & Verification**: Automated tests, manual smoke tests, and lint/type checks executed.
4. **Completed**: Plan goals met, tests pass, changelog updated (if user-facing).
5. **Archived**: Move the markdown file from `plans/active/<name>.md` to `plans/archive/<name>.md`. Update `CURRENT_SESSION.md` and `BACKLOG.md`.

---

## Session Handoff Protocol

Whenever a task inside a plan is completed, or when ending a session / preparing for context transitions:

1. **Update `CURRENT_SESSION.md`**:
   - Record the **Active Task** and link to its plan.
   - List **Work Done in This Session** (itemized files touched and verified tests).
   - Detail **In-Flight State** (working tree, containers, open files).
   - Provide **Priority Note** (critical constraints, container hot-reloads, breaking changes).
   - Provide **Next Task to Handle** (exact top item from `BACKLOG.md` with execution commands).
   - Provide **Handoff Checklist** for incoming sessions.
2. **Commit Working State**:
   - Ensure changes are committed or clearly noted if intentionally dirty.
3. **When Resuming in a New Session**:
   - Run `/continue` (or `/contiune`) in the agent chat interface to trigger the automated continuation skill.
   - Alternatively:
     - Read [`CURRENT_SESSION.md`](CURRENT_SESSION.md) first.
     - Read the referenced active plan in `plans/active/`.
     - Resume directly from the documented "Next Task to Handle" without needing to re-explore the codebase from scratch.

---

## Slash Commands: `/continue` & `/contiune`

The repository provides a built-in slash command to resume development automatically:
- Trigger: `/continue` or `/contiune`
- Customization files:
  - Antigravity Skill: [`.agents/skills/continue/SKILL.md`](../.agents/skills/continue/SKILL.md) (and [`.agents/skills/contiune/SKILL.md`](../.agents/skills/contiune/SKILL.md))
  - Antigravity Workflow: [`.agents/workflows/continue.md`](../.agents/workflows/continue.md)
  - Claude Code Command: [`.claude/commands/continue.md`](../.claude/commands/continue.md)
- What it does:
  1. Inspects `plans/CURRENT_SESSION.md` and `git status`.
  2. If an active plan is in progress, resumes execution from the next pending step.
  3. If idle, initializes the next top priority task from `plans/BACKLOG.md` into `plans/active/<task>.md` and updates `CURRENT_SESSION.md`.
  4. Summarizes active context and begins immediate execution.

---

## Plan Template

Use this template when creating a new plan in `plans/active/<task-slug>.md`:

```markdown
# Plan: [Task Title]

- **Status**: Draft | In Progress | In Review | Completed
- **Created**: YYYY-MM-DD
- **Owner**: [Agent / Developer]
- **Target Branch**: main

## 1. Context & Objectives
Brief explanation of what problem this solves and why it is being built.

## 2. Requirements & Scope
- [ ] Requirement 1
- [ ] Requirement 2
- Non-goals (what is explicitly excluded)

## 3. Architecture & Technical Design
Key components, API endpoints, schema changes, or UI modifications.

## 4. Implementation Steps
- [ ] Step 1: Backend service & schema
- [ ] Step 2: API routes & tests
- [ ] Step 3: Frontend components & UI
- [ ] Step 4: End-to-end integration

## 5. Verification & Testing
- [ ] Automated tests (pytest / vitest)
- [ ] Manual smoke tests & reproduction steps
- [ ] Lint & type checks (`make check`)

## 6. Changelog & Documentation
- [ ] User-facing changes added to `CHANGELOG.md`
- [ ] Internal documentation updated if needed
```
