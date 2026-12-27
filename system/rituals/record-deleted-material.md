# Record deleted material

[Chat guidance](../../AGENTS.md) applies. If recording fails, restore the original text and report the unfinished step.

When an edit outside backstage removes information that isn't kept anywhere else, record it in the journal as a Deleted content entry. Apply this to your own edits and when picking up local changes. Git keeps the text itself, so copy nothing into the archive.

Everything deleted in one commit shares one entry, with a bullet for each deleted thing. The commit decides, not the number of turns or files. If the user deleted something by hand and you delete something else in the same turn, those are two commits and get two entries.

| What happened | What the journal records |
| --- | --- |
| Information was removed and isn't kept anywhere else | A Deleted content entry |
| An open item was removed without being closed | A Deleted content entry, quoting the item without a checkbox |
| An item was completed or let go | Nothing extra, because closing it already leaves a record |
| A completed plan was rewritten as a current note | The ordinary request entry |
| Text was moved or reworded | Nothing extra |

1. Make the edit first. Find the lines the text occupied in the last version that had it, such as with `git show HEAD:PATH`.
2. Pass a description on stdin to `uv run python system/scripts/journal_tools.py deletion PATH --lines FIRST LAST`. Say exactly what was removed and, if known, why. Leave out `--lines` for a whole file. For a folder that is entirely gone, name the folder once instead of each file. Repeat the command for every other deleted thing. If the user deleted the text by hand, add `--commit SHA` with the preservation commit. The [helper](../scripts/README.md) adds the link to the last version, and to the user's commit. The descriptions wait outside Git until the turn finishes, which joins them into one entry per commit.
3. Check the affected section and then its enclosing sections, working outward. Remove a section heading if the edit leaves it with no content or populated subsections. Keep intentional placeholders. Before committing, check the affected outlines for any headings the deletion left dangling.

Never describe backstage deletions. Honor the standing protections for sources, journals and archives. If the user wants something gone for good, tell them that Git history still has it.

Archiving on explicit request is separate and follows [Archive specified material](archive.md).
