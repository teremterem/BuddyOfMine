# Activate the repository

[Chat guidance](../../AGENTS.md) applies. Run `uv run python system/scripts/turn.py refresh` even for a clean activation. Report a remaining synchronization blocker immediately.

Trigger: “Activate the repository.” This tells the assistant in a cloud environment to find and use this repository as the conversation’s persistent memory. Keep activation quick.

1. Locate the repository and read [AGENTS](../../AGENTS.md). Follow its detached startup instructions.
2. If activation was clean and routine, briefly confirm readiness and skip capture.
3. If activation committed pre-existing changes or encountered a problem worth reporting, follow regular [capture](capture.md). Record what happened and any outstanding blocker. If synchronization is blocked, report it immediately and defer the journal edit, commit, and push until synchronization succeeds.
