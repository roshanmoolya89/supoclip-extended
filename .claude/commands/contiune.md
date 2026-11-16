Alias for `/continue`.

Resume the development session from `plans/CURRENT_SESSION.md` and `plans/README.md`:

1. Read `plans/CURRENT_SESSION.md` and `plans/README.md`.
2. Inspect `git status` to see current working tree and in-flight changes.
3. Check `plans/CURRENT_SESSION.md` Section 1 and Section 4:
   - If an active plan in `plans/active/` is in progress, continue working on its next incomplete step.
   - If idle or previous task was archived, pick up the top task from `plans/BACKLOG.md` (Next Up), create `plans/active/<task>.md`, update `plans/CURRENT_SESSION.md`, and start implementation.
4. Give a brief 3-bullet status summary (Task, Current State, Immediate Next Step) and begin execution.
