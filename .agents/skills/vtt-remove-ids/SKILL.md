---
name: vtt-remove-ids
description: Remove cue identifiers such as UUIDs, numbers or names from WebVTT captions when the user wants a timed .vtt file with timestamps and speaker tags intact.
metadata:
  short-description: Strip cue IDs while keeping timed WebVTT captions
---

# Remove WebVTT Cue IDs

Run from the active BuddyOfMine checkout with the requested UTF-8 source and a separate output path. Omit the output for stdout. A supplied path overwrites existing content, so use a fresh file unless replacement was requested.

```sh
uv run python system/scripts/vtt_remove_ids.py "meeting.vtt" "meeting-clean.vtt"
```

Check that only identifier lines immediately above recognized cue timings disappeared. Preserve settings, voice tags, line endings and cues without IDs. An unchanged file is valid if there were no IDs. Report conversion failures without rewriting the source.

For speech without timestamps, use the `vtt-transcript` skill directly on the original.
