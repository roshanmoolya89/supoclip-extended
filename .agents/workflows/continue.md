---
description: Resume development session from plans/CURRENT_SESSION.md, plans/README.md, and plans/BACKLOG.md
---

# /continue: Resume Session from Plans & Current Session State

Resumes the development session by reading the session tracker and plans infrastructure:

1. **Read Session State**: Read `plans/CURRENT_SESSION.md` to identify current task, recent work completed, in-flight changes, and the "Next Task to Handle".
2. **Review Planning Rules**: Consult `plans/README.md` for plan lifecycle and handoff protocols.
3. **Inspect Working Tree**: Check `git status` to see open files and uncommitted work.
4. **Determine Next Step**:
   - If an active plan in `plans/active/` is In Progress, continue from its next unchecked step.
   - If previous task was completed/archived, pick the next task from `plans/BACKLOG.md` ("Next Up"), initialize `plans/active/<task>.md`, update `plans/CURRENT_SESSION.md`, and start implementation.
5. **Report & Execute**: Briefly summarize what task is being continued and proceed immediately with implementation.
