# Set aside

[Chat guidance](../../AGENTS.md) applies. Report unresolved item or link failures and whether the lists have already moved.

When the user asks to **set aside**, **restart priorities**, or **start fresh** in the context of planning, run `uv run python system/scripts/items.py set-aside` from the repository root. Discussing or implementing the ritual does not invoke it.

The command moves every direct file in `priorities/`, including Closed, custom lists and attachments, into `priorities/set-aside/YYYY-MM-DD-HHMMSS/` using the notebook time zone. If that timestamp is occupied, it uses the next available second. It also saves the four standard lists under `eisenhower/`, retaining that subfolder in the saved set. Other nested files stay in place. The command adjusts relative Markdown links in the moved notes, creates empty Unplanned, Do today, Important, Urgent, Will never do and Closed lists, each with a title and purpose paragraph. It adds the current date heading only to Unplanned and Closed and checks item coverage. Domain item links follow the saved lists even when fresh lists reuse their names.

Use the reported destination when recording the restart. The helper also repairs incoming public links to moved custom files. Verify the result with the public link checker. To retrieve an open item, move its existing entry by ID to an active list. To resume a closed item, use reopen. See the [item workflow](../../docs/item-workflow.md).
