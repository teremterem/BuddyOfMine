# Pick up file comments

[Chat guidance](../../AGENTS.md) applies. Keep ambiguous comments open while resolving independent ones. For propagation of manual edits follow [scope decisions](handle-uncommitted-changes.md).

When the user asks to “pick up my file comments” or explicitly asks to address comments left in the notes, or when [Handle uncommitted changes](handle-uncommitted-changes.md) invokes this ritual, search all repository Markdown files for the literal marker `@buddy`, including files outside the current Git diff. Include Markdown under `content/backstage/`, including dated folders. For private drafts, search for the literal marker and return only matching locations. Once an eligible comment is found, read its containing file in full if needed to address the comment on this occasion. Other drafts stay private. A marker authorizes handling that comment on this occasion. Consuming the draft or moving it out of backstage requires an explicit request for that action. Follow the [agent instructions](../../AGENTS.md) for edits to protected material. Read each eligible match in context. Skip markers in code spans, code blocks, and examples.

Use `uv run python system/scripts/discovery.py comments` to find eligible locations for this invocation.

## Recognizing a comment

- **Beside a passage.** A blockquote beginning with `> @buddy` refers to the passage immediately above it. Consecutive lines prefixed with `>` continue the comment. A line containing just `>` separates paragraphs inside it. The first unquoted line, including an ordinary blank line, ends the comment. A fresh `> @buddy` starts another comment.
- **At the end of a line.** A space followed by `@buddy` and a message after existing note text starts a comment about that text. It ends at the next actual newline or the end of the file. Visual line wrapping has no effect.

```markdown
Pick up the parcel on Friday. @buddy Which Friday?

Visit the bank and pick up the parcel.
> @buddy Could you split these two errands?
> I can pick up the parcel on my way home.
>
> The bank visit has to wait until Friday.
```

## Addressing a batch

- Apply clear edits to the relevant passage. If a comment concerns another topic, use [Find a subject](find-a-subject.md) to locate the relevant note. For factual questions, write the supported answer in the appropriate note and cite the source when applicable.
- Remove a resolved comment in the same commit as its resolution. For a same-line comment, remove the suffix and its separating space, preserving the preceding text except for requested edits. For a blockquote, remove only the lines belonging to that comment.
- If a comment needs the user's judgment or more information, leave it in place, ask the specific question, and continue with independent comments.
- Follow [Capture](capture.md). In chat, link the affected notes and identify any open questions. If the search finds no comments, say so.
