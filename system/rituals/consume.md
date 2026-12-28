# Consume specified material

[Chat guidance](../../AGENTS.md) applies. Clarify an ambiguous source or collision without listing private candidates.

Trigger: the user explicitly names material and requests consumption on this occasion. General repository work does not authorize backstage browsing.

For a request to both consume a backstage file and keep it as a reference, follow [Consume and keep as a reference](consume-and-keep-as-a-reference.md).

1. Work only with the specified paths. Do not list or search siblings or other dated backstage material.
2. Outside the `content/backstage/` tree, read any file beneath a folder named exactly `references/` in place, including files in nested subfolders. Also read material already under `content/backstage/YYYY/MM/DD/` in place. In either case, proceed directly to step 4.
3. For any other file, obtain the consumption date from an actual clock in the notebook time zone and move the named file to `content/backstage/YYYY/MM/DD/` **before reading it**. Preserve its name and contents. If a destination already exists, preserve both files and resolve the collision explicitly. A request merely to look at a file does not authorize a move. Use `uv run python system/scripts/material.py consume SOURCE` for this move.
4. Use [Find a subject](find-a-subject.md) to locate the maintained note for the material. Capture substantive contents outside backstage, distinguishing user statements from assistant interpretation, and link the exact source as useful. Record the turn and commit/push under [capture](capture.md).

Permission to inspect backstage material ends with this occasion. Dated consumed material is private too. Read previously consumed files in place when the user requests them again.
