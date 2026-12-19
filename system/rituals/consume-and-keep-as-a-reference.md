# Consume and keep as a reference

[Chat guidance](../../AGENTS.md) applies. Ask once across both operations about missing source or placement details before the affected step.

Use this ritual when the user asks to consume a specified backstage file and keep that same file as a reference in one request.

1. Identify the exact file from the request and visible notes. If the path is unclear, ask for it. Access only the named file.
2. Use the visible `references/` folder the user specifies, or follow [Find a subject](find-a-subject.md) to choose a folder beside the relevant note and create it as needed. If placement is unclear, ask. If the destination name is taken, preserve both files and clarify placement before moving.
3. Move the named file directly from its current backstage location to that folder, preserving its name and contents. This also applies to files already in a dated backstage folder. Run `uv run python system/scripts/material.py reference SOURCE REFERENCES_FOLDER` for the move and public link repairs.
4. Read the file at its final location. Capture its substance in the subject note, attributing claims to their source and keeping uncertainty explicit. Link to the original and update any maintained links to its old path.
5. Record the placement and capture in the journal, then commit and push under [Capture](capture.md). Future chats may read and cite the reference. Changes to the source require an explicit request. Keep commentary and corrections in the subject note.
