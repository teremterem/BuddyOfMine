"""Notebook clock and GitHub links shared by the command-line helpers."""

import os
import re
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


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
