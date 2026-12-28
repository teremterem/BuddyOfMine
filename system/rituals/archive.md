# Archive specified material

[Chat guidance](../../AGENTS.md) applies. Settle ambiguous identity or active link destinations before moving anything.

Invoke this ritual only when the user explicitly asks to archive identified material. A discussion about archiving, a completed task, or the arrival of a newer reference leaves the material in place. If the intended item is ambiguous, clarify its identity before moving it.

1. Locate the named file or folder. Use [Find a subject](find-a-subject.md) if the user identifies material outside backstage by topic. Limit the move to the material specified by the user.
2. For a backstage file, move it directly into `content/backstage/YYYY/MM/DD/` using the notebook date of archival. Preserve its filename and check for a collision before moving. Keep its contents private. For anything else, move it to `archive/YYYY/MM/DD/` at the repository root using the notebook day of archival. Preserve the subject path beneath the date (for example, `travel/rail/references/`) and retain external sources under `references/`. Preserve file contents and original research dates. If the destination is occupied, resolve the naming collision before moving. Before that move, check incoming links. If an active document would need to refer to the archived material, ask the user how to handle it before running the helper. Repair active links to agreed current destinations first. Run `uv run python system/scripts/material.py archive SOURCE` with the identified source to carry out the move and repair links.
3. After the move, run `uv run python system/scripts/check-links.py` from the repository root. Use its report to repair Markdown links broken by the move, then rerun the checker to verify the repairs. Archiving leaves task status unchanged.
4. Record what moved and why, if known, through [Capture](capture.md).
