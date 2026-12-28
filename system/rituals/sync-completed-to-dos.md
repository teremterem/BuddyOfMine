# Sync completed to-dos

[Chat guidance](../../AGENTS.md) applies. Ask whether uncertain matches represent the same outcome. Keep them open and sync confirmed matches.

Use this ritual when the user asks to sync completed to-dos or reconcile checked tasks, or when the uncommitted changes ritual finds newly checked tasks.

1. Follow [Find a subject](find-a-subject.md) to locate related items. For a repository-wide sync, visit every domain. For newly checked items, start with the changed notes and follow every plausible route across domains. Include the [priority lists](../../content/priorities/) and nested checkboxes. Record which occurrences were already checked before making changes.
2. For each checked item, ask where else someone might look for that outcome. Follow item links in both directions. Read the surrounding notes for open copies, including those without IDs. Compare the action, subject and intended outcome even when the wording differs. Use dates and context to distinguish recurring tasks, later steps and reopened work. Make this judgment by reading the notes.
3. Run `uv run python system/scripts/items.py check` to locate conflicts between copies with the same ID. Invoking this ritual authorizes marking confirmed copies complete throughout maintained notes. Preserve their wording. Split mixed bullets only as needed to keep outstanding actions open. Leave uncertain matches open. Respect the [protections for private drafts, external sources and historical records](../../AGENTS.md).
4. Run [item sync](../docs/item-workflow.md) to reconcile exact IDs and check matching copies. Completed items wait in their priority lists until the turn’s finish closes them. Verify each newly checked occurrence against a checked copy recorded in step 1. Report unresolved matches and follow [Capture](capture.md).
