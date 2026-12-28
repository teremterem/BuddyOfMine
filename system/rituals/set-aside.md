# Set aside

[Chat guidance](../../AGENTS.md) applies. Report unresolved item or link failures and whether the lists have already changed.

When the user asks to **set aside**, **restart priorities**, or **start fresh** in the context of planning, run `uv run python system/scripts/items.py set-aside` from the repository root. Discussing or implementing the ritual does not invoke it.

The command joins the Markdown files in `content/priorities/current-view/`, including Unplanned (`UNPLANNED.md`) and custom lists, into one file named `content/priorities/set-aside/YYYY-MM-DD-HHMMSS.md` in the notebook time zone. The original path stands above the content of each file. Then it creates empty Do today, Important, Urgent and Will not do lists, each with a title and purpose paragraph. It does not create an empty Unplanned list. That file comes back by itself when a new item has no list yet. Everything else in `content/priorities/` stays in place. Items stay open under their IDs, and links to them follow the saved file. Ordinary links to the four standard lists open the fresh ones.

## Before it changes anything

The command refuses to start if `content/priorities/` or `content/domains/` has uncommitted edits, so that Git can restore the state from before the run. Run it before other note edits in the turn, or commit those first.

It also stops if it finds something it cannot simply join. Tell the user what it found and ask, with these options in this order. Ask about both together if both apply.

- **Files that cannot be joined**, such as images, symlinks and anything in a `references/` folder:
    1. Set aside only the Markdown files and leave the others untouched: add `--leave-other-files`.
    2. Cancel, so that the user can sort them out first.
- **Subfolders:**
    1. Set aside only the files directly in `current-view/` and leave the subfolders untouched: add `--subfolders leave`.
    2. Also join the Markdown files in the subfolders: add `--subfolders join`.
    3. Cancel, so that the user can sort them out first.

## If a run fails

The script handles only a normal run and has no code to undo a failed one. If it stops after it began changing files, look at the error and at what changed in Git. Either finish the job by hand, or restore only what this run changed, fix the cause and run it again. Every item must still be there exactly once.

## Afterwards

The command prints the path of the new dated file. Link to that file in the journal entry about this run. Verify the result with the link checker.
