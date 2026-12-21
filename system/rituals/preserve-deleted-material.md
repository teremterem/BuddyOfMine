# Preserve deleted material

[Chat guidance](../../AGENTS.md) applies. If preservation fails, protect the original and report the unfinished step.

When an edit removes substantive public material, keep a recoverable copy under `archive/YYYY/MM/DD/` using the notebook date of the removal. Apply this both to the agent’s own edits and when picking up local changes. Moves, ordinary rewording that retains the information, and removal of an empty list need no copy.

For a selected pre-edit public file, run `uv run python system/scripts/preserve-excerpt.py PRE_EDIT_SHA PATH`. For a Markdown passage add `--lines FIRST LAST` using inclusive line numbers from that revision. Record the reported path and repair any broken links.

- Preserve the original file format whenever possible. Most source files are Markdown, so archive those files and their excerpts as `.md`. Mirror the original repository-relative path beneath the date. For a whole file, preserve its contents. For a passage, copy the removed text verbatim into an excerpt beside where the file would have been, with the original path and heading for context.
- Keep earlier copies intact. If the destination already exists, use a distinct filename. Link the archived copy from the journal or manual-change summary. For a moved Markdown file, repair any relative links that broke.
- Keep backstage material private. Honor explicit requests to erase material without retaining a copy and the standing protections for sources, journals, and archives.
- After removing material from a maintained Markdown note, check the affected section and then its enclosing sections, working outward. Remove a section heading if the edit leaves it with no content or populated subsections. Keep intentional placeholders. Before committing, check the affected outlines for any headings the deletion left dangling.
