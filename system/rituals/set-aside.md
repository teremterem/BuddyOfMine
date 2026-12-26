# Set aside

[Chat guidance](../../AGENTS.md) applies. Report unresolved item or link failures and whether the lists have already moved.

When the user asks to **set aside**, **restart priorities**, or **start fresh** in the context of planning, run `uv run python system/scripts/items.py set-aside` from the repository root. Discussing or implementing the ritual does not invoke it.

The command moves everything in `priorities/eisenhower/`, including Unplanned (`UNPLANNED.md`), custom lists, attachments and subfolders, directly into `priorities/set-aside/YYYY-MM-DD-HHMMSS/` using the notebook time zone. If that timestamp is occupied, it uses the next available second. Everything else in `priorities/` stays in place. The command adjusts relative Markdown links in the moved notes, leaving anything under a `references/` folder unedited, and creates a new `eisenhower/` with empty Do today, Important, Urgent and Will not do lists, each with a title and purpose paragraph. It does not create an empty Unplanned list. That file comes back by itself when a new item has no list yet. Domain item links follow the saved lists even when fresh lists reuse their names.

Use the reported destination when recording the restart. The helper also repairs incoming public links to moved custom files. Verify the result with the public link checker. To retrieve an open item, move its existing entry by ID to an active list. To resume a closed item, use reopen. See the [item workflow](../docs/item-workflow.md).
