---
name: vtt-transcript
description: Extract a readable Markdown or plain-text transcript from WebVTT (.vtt) captions when the user wants speech without timestamps, retaining available speaker labels.
metadata:
  short-description: Extract Markdown or plain text from WebVTT captions
---

# WebVTT Transcript

Run one command from the active BuddyOfMine checkout on the original UTF-8 WebVTT file. Cue IDs need no separate cleanup. Use a fresh destination unless replacement was requested.

```sh
uv run python system/scripts/vtt_transcript.py "meeting.vtt" "meeting.md"
uv run python system/scripts/vtt_transcript.py "meeting.vtt" "meeting.txt"
uv run python system/scripts/vtt_transcript.py "meeting.vtt"
```

Only a Markdown output filename ending in `.md` selects bold speaker labels and paragraph spacing. Stdout is plain text even when redirected. For Markdown in chat, use a temporary `.md` file and read the result.

Check cue order and voice labels. Keep repeated captions and unlabeled speech as converted. Report failures or an empty transcript without inferring missing words or speakers.

For timed captions with only cue IDs removed, use the `vtt-remove-ids` skill.
