"""Render WebVTT speech as plain text or Markdown in cue order.

Discard timing and recognized cue markup, decode entities and label voice changes. A
Markdown output filename selects bold speaker labels and paragraph spacing.
"""

import re
from html import unescape

from vtt_remove_ids import TIMESTAMP, blocks, run

# Tokenize before decoding entities so escaped literal markup stays in the speech.
TAG = re.compile(rf"<(?:{TIMESTAMP}|/?(?:b|i|u|c|ruby|rt|lang|v)(?=[.\s/>])[^>]*)>")


def cue_turns(payload):
    """Yield speaker and decoded text segments from one cue payload.

    Each opening voice tag starts a segment. Text before the first voice has a None
    speaker and may be empty. Strip recognized tags before decoding literal entities.
    """
    speaker = None
    parts = []
    start = 0
    for tag in TAG.finditer(payload):
        parts.append(unescape(payload[start : tag.start()]))
        voice = re.fullmatch(r"<v(?:\.[^\s.>]+)*\s+([^>]+)>", tag.group())
        if voice:
            yield speaker, "".join(parts)
            speaker = unescape(voice[1]).strip()
            parts = []
        start = tag.end()
    parts.append(unescape(payload[start:]))
    yield speaker, "".join(parts)


def transcript(document, *, markdown=False):
    """Join nonempty cue turns into a newline-terminated transcript.

    Trim individual speech lines and skip blocks without timing. Markdown mode escapes
    speaker labels and separates turns with blank lines. Return an empty string when
    no turns remain.
    """
    turns = []
    for block, timing in blocks(document):
        if timing is None:
            continue
        for speaker, speech in cue_turns("".join(block[timing + 1 :])):
            if speaker is not None:
                if markdown:
                    speaker = re.sub(r"([\\*_`\[\]<>])", r"\\\1", speaker)
                    label = f"**{speaker}:**"
                else:
                    label = f"{speaker}:"
                speech = f"{label} {speech}"
            text = "\n".join(
                line.strip() for line in speech.splitlines() if line.strip()
            )
            if text:
                turns.append(text)
    separator = "\n\n" if markdown else "\n"
    return separator.join(turns) + ("\n" if turns else "")


if __name__ == "__main__":
    run(
        transcript,
        __doc__,
        markdown_transform=lambda doc: transcript(doc, markdown=True),
    )
