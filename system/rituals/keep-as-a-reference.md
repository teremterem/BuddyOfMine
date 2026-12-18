# Keep as a reference

[Chat guidance](../../AGENTS.md) applies. Ask about uncertain placement or name collisions before moving. Preserve both copies.

Invoke this ritual by asking “Keep [file] as a reference.”

For a request to both consume a backstage file and keep it as a reference, follow [Consume and keep as a reference](consume-and-keep-as-a-reference.md).

1. Identify the source from the request and existing visible notes. For a backstage source, the request authorizes moving only the specified file. If its path is unclear, ask for it without browsing backstage.
2. Use the visible `references/` folder the user specifies, or follow [Find a subject](find-a-subject.md) to locate the relevant note and create a folder beside it as needed. Move the file with its original name and contents. If two files would share the same destination, preserve both and clarify placement before moving. A source already in its intended location can be linked in place. Use `uv run python system/scripts/material.py reference SOURCE REFERENCES_FOLDER` to place the source and repair public links.
3. Update links to the source in maintained notes and link it from the subject note so future chats can find it. Follow [Capture](capture.md) to record the placement.

The folder name carries the rule at any depth in the visible repository, including the root. Multiple `references/` folders can coexist. Every file beneath one can be read and cited in future chats. Preserve the source unless the user explicitly asks for a particular change. Record later corrections or interpretations in the maintained subject note and link back to the source. The root `backstage/` tree stays private, including any folder named `references/` beneath it.
