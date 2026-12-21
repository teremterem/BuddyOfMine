"""Copy a selected public Git blob or Markdown passage into the dated archive.

Use the pre-edit revision even if the working file has already changed. Mirror the
source path and allocate a new filename on collisions.
"""

import argparse
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from material import safe
from turn import git


def preserve(revision, source, span):
    """Write a regular file from revision and print the archive path.

    With an inclusive, one-based Markdown span, prepend source coordinates and the
    nearest preceding heading. Otherwise copy the exact blob bytes. Use exclusive
    creation to protect earlier copies.
    """
    safe(source)
    if source.parts[0] == "40-BACKSTAGE" or not re.fullmatch(
        r"[0-9a-f]{7,40}", revision
    ):
        raise SystemExit("Select a public repository path and the pre-edit commit SHA.")
    mode = git("ls-tree", "-z", revision, "--", str(source)).split(b" ", 1)[0]
    if mode not in {b"100644", b"100755"}:
        raise SystemExit("Expected one regular file at the selected revision.")
    data = git("show", f"{revision}:{source}")
    if span:
        first, last = span
        lines = data.splitlines(keepends=True)
        if source.suffix != ".md" or not 1 <= first <= last <= len(lines):
            raise SystemExit("Choose a valid inclusive Markdown line range.")
        heading = next(
            (
                line.strip()
                for line in reversed(lines[:first])
                if re.match(rb"^#{1,6} ", line)
            ),
            b"",
        )
        data = (
            f"Source: {source} at {revision}, lines {first}–{last}\n".encode()
            + heading
            + b"\n\n"
            + b"".join(lines[first - 1 : last])
        )
    day = datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%Y/%m/%d")
    target = safe(Path("10-ARCHIVE") / day / source)
    target.parent.mkdir(parents=True, exist_ok=True)
    name = target.stem + ("-excerpt" if span else "")
    for i in range(1, 10000):
        candidate = target.with_name(name + (f"-{i}" if i > 1 else "") + target.suffix)
        try:
            with candidate.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            continue
        print(candidate)
        return
    raise SystemExit("No available archive name.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("source", type=Path)
    parser.add_argument("--lines", type=int, nargs=2, metavar=("FIRST", "LAST"))
    args = parser.parse_args()
    preserve(args.revision, args.source, args.lines)
