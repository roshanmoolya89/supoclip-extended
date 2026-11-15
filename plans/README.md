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

When ending a session or preparing for context transitions:

1. **Update `CURRENT_SESSION.md`**:
   - Record the **Active Task** and link to its plan.
   - List **Work Done in This Session** (commits, files touched).
   - Detail **In-Flight State** (unfinished code, test failures, open questions).
   - Provide **Immediate Next Steps for Incoming Session** (commands to run, next files to edit).
2. **Commit Working State**:
   - Ensure changes are committed or clearly noted if intentionally dirty.
3. **When Resuming in a New Session**:
   - Read [`CURRENT_SESSION.md`](CURRENT_SESSION.md) first.
   - Read the referenced active plan in `plans/active/`.
   - Resume directly from the documented "Next Steps" without needing to re-explore the codebase from scratch.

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
