# How do I convert WebVTT captions?

**TL;DR** Use `vtt-remove-ids` to keep timed captions or `vtt-transcript` to extract readable speech. Both accept the original file. A supplied output path can overwrite an existing file.

Buddy includes two skills in `.agents/skills/`, with links in `.claude/skills/` for Claude Code. Give either skill the original UTF-8 `.vtt` file. You can ask for the result in ordinary language or name the skill directly.

## How do I keep the timestamps?

Ask `vtt-remove-ids` to remove cue IDs from `meeting.vtt` and save `meeting-clean.vtt`.

The skill removes the identifier line immediately above each recognized cue timing line, whether the ID is a UUID, a number or a name. The result keeps timestamps, cue settings, voice tags, layout and line endings. Cues without IDs pass through unchanged.

## How do I get a readable transcript?

Ask `vtt-transcript` to turn `meeting.vtt` into Markdown or plain text. It handles cue IDs directly.

The skill extracts speech in cue order and drops IDs, timings, cue settings, notes and recognized markup. It trims lines, skips blank lines and keeps repeated captions. Speech without a voice tag stays unlabeled.

For example, `<v Sam>Ready &amp; waiting</v>` produces different formatting depending on the destination.

- Plain text or standard output gives `Sam: Ready & waiting`.
- A `.md` output file gives `**Sam:** Ready & waiting` with a blank line between turns.

## How do I run the converters directly?

Run the command for the desired output from the repository root with `uv` installed.

```sh
uv run python system/scripts/vtt_remove_ids.py meeting.vtt meeting-clean.vtt
uv run python system/scripts/vtt_transcript.py meeting.vtt meeting.md
uv run python system/scripts/vtt_transcript.py meeting.vtt meeting.txt
uv run python system/scripts/vtt_transcript.py meeting.vtt
```

Both commands require a `WEBVTT` header. Omit the output path for standard output. A supplied path creates or overwrites a file in an existing directory. Both commands reject the input file as the output. Use `--help` or `-h` for usage.

Read, decoding and write errors return a nonzero exit status. Buddy leaves converter output unchanged and explains errors in chat.
