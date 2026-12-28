"""Notebook clock, journal format and GitHub links shared by the helpers."""

import os
import re
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CONTENT = Path("content")
BACKSTAGE = CONTENT / "backstage"
NOT_PRIVATE = f":(exclude){BACKSTAGE.as_posix()}/**"

USER_REQUEST = "User request"
MANUAL_CHANGE = "Manual change"
DELETED = "Deleted content"
CHECKPOINT = "Checkpoint"
TYPES = (USER_REQUEST, MANUAL_CHANGE, DELETED, CHECKPOINT)
HEADING = re.compile(rf"^## (\d{{4}}-\d\d-\d\dT\S+) — ({'|'.join(TYPES)})\s*$")


def unfenced_lines(lines):
    """Yield original zero-based positions and text outside Markdown fences.

    Skip both delimiters and their contents so sample tasks and headings are not
    mistaken for real ones.
    """
    fence = ""
    for number, line in enumerate(lines):
        match = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = ""
        elif match:
            fence = match[1]
        else:
            yield number, line


def is_private(path):
    """Say whether a repository-relative path is the drafting folder or inside it."""
    return path.is_relative_to(BACKSTAGE)


def pages():
    """Yield each journal day and its path in date order."""
    for path in sorted(Path("journal").glob("[0-9]*/[0-9]*/[0-9]*.md")):
        try:
            yield date(*map(int, (*path.parts[1:3], path.stem))), path
        except ValueError:
            continue


def parse(text):
    """Yield typed entries as line number, timestamp, type and full text.

    Skip entries without a known type. Line numbers start at one.
    """
    lines = text.splitlines()
    starts = [i for i, line in unfenced_lines(lines) if re.match(r"## ", line)]
    for start, end in zip(starts, [*starts[1:], len(lines)]):
        if match := HEADING.match(lines[start]):
            yield start + 1, match[1], match[2], "\n".join(lines[start:end]).strip()


def notebook_time(instant=None):
    """Convert an aware instant (default now) using the offset in effect then."""
    name = os.environ.get("BUDDY_TIMEZONE")
    try:
        zone = ZoneInfo(name) if name else None
    except ZoneInfoNotFoundError, ValueError:
        raise SystemExit(
            "Set BUDDY_TIMEZONE to an IANA time zone such as Europe/Paris."
        )
    return (instant or datetime.now().astimezone()).astimezone(zone)


def github_url():
    """Return the browser URL of origin without copying credentials into notes."""
    result = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        check=False,
        capture_output=True,
        text=True,
    )
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
        r"([\w-]+)/([\w.-]+?)(?:\.git)?/?",
        result.stdout.strip(),
        re.ASCII,
    )
    if result.returncode or not match or match[2] in (".", ".."):
        raise SystemExit(
            "Set origin to a GitHub SSH or HTTPS URL before linking a review or commit."
        )
    return f"https://github.com/{match[1]}/{match[2]}"
