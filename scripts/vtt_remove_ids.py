"""Remove WebVTT cue identifiers while preserving timing and formatting.

Share block detection and UTF-8 file handling with the transcript converter. Keep
original line endings and pass through blocks without recognized cue timing.
"""

import argparse
import re
import sys
from pathlib import Path

TIMESTAMP = r"(?:[0-9]{2,}:)?[0-5][0-9]:[0-5][0-9]\.[0-9]{3}"
TIMING = re.compile(rf"{TIMESTAMP}[ \t]+-->[ \t]+{TIMESTAMP}(?:[ \t].*)?")


def blocks(document):
    """Yield original lines and a zero-based timing offset for each block.

    Require a WebVTT header. Recognize timing only in the first two lines of a
    candidate cue. Emit separators, headers, comments and unrecognized blocks with a
    None offset.
    """
    lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", document)
    if not lines or not re.fullmatch(
        r"\ufeff?WEBVTT(?:[ \t].*)?", lines[0].rstrip("\r\n")
    ):
        raise ValueError("expected a WEBVTT header")
    start = 0
    for index in range(len(lines) + 1):
        if index < len(lines) and lines[index].strip(" \t\r\n"):
            continue
        if start < index:
            block = lines[start:index]
            timing = None
            if start and not re.match(r"^NOTE(?:[ \t\r\n]|$)", block[0]):
                for offset, line in enumerate(block[:2]):
                    if TIMING.fullmatch(line.rstrip("\r\n")):
                        timing = offset
                        break
            yield block, timing
        if index < len(lines):
            yield [lines[index]], None
        start = index + 1


def remove_ids(document):
    """Return the document with only lines immediately before cue timing removed.

    A timing offset of one identifies the optional ID. Both zero and None retain the
    entire block, including its original line endings.
    """
    return "".join(
        line for block, timing in blocks(document) for line in block[timing or 0 :]
    )


def run(transform, description, *, markdown_transform=None):
    """Apply a text transform to a UTF-8 file and write bytes to a file or stdout.

    Select the optional Markdown transform for .md output. Reject aliases of the input
    file and report file or conversion errors through the CLI.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("input", type=Path, help="UTF-8 WebVTT file")
    parser.add_argument(
        "output", type=Path, nargs="?", help="output file (default: stdout)"
    )
    args = parser.parse_args()
    try:
        if args.output and args.output.exists() and args.output.samefile(args.input):
            raise ValueError("choose an output file different from the input")
        if markdown_transform and args.output and args.output.suffix.lower() == ".md":
            transform = markdown_transform
        result = transform(args.input.read_bytes().decode("utf-8")).encode("utf-8")
        if args.output:
            args.output.write_bytes(result)
        else:
            sys.stdout.buffer.write(result)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    run(remove_ids, __doc__)
