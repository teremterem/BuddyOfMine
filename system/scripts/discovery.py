"""Locate Buddy comments and flag manual changes for follow-up.

The comments command reports locations only. The summary command creates a draft from
a preservation commit, keeping private draft contents out of the public report.
"""

import argparse
import os
import re
import subprocess
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

from items import ROOT
from turn import git


def comments(lines):
    """Yield inclusive zero-based line ranges for eligible Buddy comments.

    A quoted marker owns subsequent quoted lines up to the next marker. Inline
    comments occupy one line. Ignore fenced and indented code and mask inline code
    before looking for markers.
    """
    fence = None
    i = 0
    while i < len(lines):
        line = lines[i]
        delimiter = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if delimiter:
            if not fence:
                fence = delimiter[1]
            elif delimiter[1].startswith(fence) and not delimiter[2].strip():
                fence = None
        elif not fence and not line.startswith(("    ", "\t")):
            prose = re.sub(r"(`+).*?\1", lambda m: " " * len(m[0]), line)
            if re.match(r"^> @buddy\s+\S", prose) or prose.strip() == "> @buddy":
                end = i + 1
                while (
                    end < len(lines)
                    and lines[end].startswith(">")
                    and not re.match(r"^> @buddy\b", lines[end])
                ):
                    end += 1
                yield i, end - 1
                i = end
                continue
            if re.search(r"\S.*? @buddy\s+\S", prose):
                yield i, i
        i += 1


def pickup():
    # Search private text for the literal marker first. Only report eligible locations.
    """Print one-based comment ranges and a total for matching Markdown files.

    Use ripgrep to narrow the search to literal markers, skip symlinks and treat an
    empty search result as a successful scan.
    """
    result = subprocess.run(
        [
            "rg",
            "--files-with-matches",
            "--null",
            "--hidden",
            "-g",
            "!**/.*/**",
            "-g",
            "*.md",
            "-F",
            "@buddy",
            ".",
        ],
        check=False,
        capture_output=True,
    )
    if result.returncode not in (0, 1):
        raise SystemExit("Comment search failed.")
    count = 0
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        path = Path(os.fsdecode(raw))
        if path.is_symlink():
            continue
        for first, last in comments(path.read_text().splitlines()):
            print(f"{path}:{first + 1}-{last + 1}")
            count += 1
    print(f"{count} eligible comment locations.")


def blob(rev, path):
    """Read a regular Git blob as decoded lines for a revision comparison.

    Missing sides of additions or deletions and non-regular entries contribute no
    lines. Replace invalid UTF-8 so a single byte cannot abort discovery.
    """
    if path is None:
        return []
    mode = git("ls-tree", "-z", rev, "--", str(path)).split(b" ", 1)[0]
    if mode not in (b"100644", b"100755"):
        return []
    return git("show", f"{rev}:{path}").decode(errors="replace").splitlines()


def findings(before, after):
    """Return follow-up prompts for changes between two public line sequences.

    Map unchanged lines across insertions to distinguish shifted comments from edited
    blocks. Flag changed checked tasks and loss of nonblank text for human inspection.
    """
    old_comments = dict(comments(before)) if any("@buddy" in l for l in before) else {}
    new_comments = dict(comments(after)) if any("@buddy" in l for l in after) else {}
    matches = SequenceMatcher(None, before, after, autojunk=False)
    identical = {
        b + k: a + k
        for a, b, size in matches.get_matching_blocks()
        for k in range(size)
    }
    flags = []
    for start, end in new_comments.items():
        prior = identical.get(start)
        if (
            prior not in old_comments
            or old_comments[prior] - prior != end - start
            or any(identical.get(i) != prior + i - start for i in range(start, end + 1))
        ):
            flags.append(f"comment at line {start + 1}")
    if any(
        i not in identical and re.match(r"^\s*[-*+] \[[xX]\] ", line)
        for i, line in enumerate(after)
    ):
        flags.append("check completed-task sync")
    if any(
        op in ("replace", "delete") and any(line.strip() for line in before[a:b])
        for op, a, b, _, _ in matches.get_opcodes()
    ):
        flags.append("inspect edited or removed material")
    return flags


def matching_passages(removed):
    """Locate exact public copies in one pass, without exposing text or applying edits."""
    from material import public_notes

    if not removed:
        return
    for note in public_notes():
        if note.parts[0] in {"journal", "10-ARCHIVE", "manual-changes", "node_modules"}:
            continue
        for number, line in enumerate(note.read_text().splitlines(), 1):
            for source, old_line in removed.get(line.strip(), ()):
                if source != note:
                    yield f"{source}:{old_line} also occurs at {note}:{number}"


def summary(sha):
    """Draft a dated report for a preservation commit relative to its parent.

    Track renames across the privacy boundary. For private Markdown, report possible
    comment edits separately using changed ranges. Preserve any existing report so
    reruns cannot overwrite a completed explanation.
    """
    if not re.fullmatch("[0-9a-f]{7,40}", sha):
        raise SystemExit("Supply a preservation commit SHA.")
    sha = git("rev-parse", "--verify", sha + "^{commit}").decode().strip()
    parent = sha + "^"
    stamp = int(git("show", "-s", "--format=%ct", sha))
    day = datetime.fromtimestamp(stamp, ZoneInfo("Europe/Kyiv"))
    path = Path(f"manual-changes/{day:%Y/%m/%d}/{sha}.md")
    records = iter(git("diff", "--name-status", "-M", "-z", parent, sha).split(b"\0"))
    lines = [
        f"# Manual changes on {day:%Y-%m-%d}",
        "",
        f"[Preservation commit {sha[:7]}](https://github.com/teremterem/BuddyOfMine/commit/{sha})",
        "",
    ]
    removed = {}
    private_changed = False
    for status in records:
        if not status:
            break
        first = Path(os.fsdecode(next(records)))
        last = Path(os.fsdecode(next(records))) if status.startswith(b"R") else first
        old = None if status == b"A" else first
        new = None if status == b"D" else last
        private = last.parts[0] == "40-BACKSTAGE"
        old_private = first.parts[0] == "40-BACKSTAGE"
        private_changed |= private or old_private
        if not private:
            lines.append(f"- {status.decode()} `{last}`")
        elif not new or last.suffix != ".md":
            continue
        if last.suffix != ".md":
            continue
        if private and status == b"R100" and old_private:
            continue
        if private:
            # Ignore private files without a marker; keep raw Git output private.
            probe = subprocess.run(
                ["git", "grep", "-q", "-F", "@buddy", sha, "--", str(last)],
                check=False,
                capture_output=True,
            )
            if probe.returncode == 1:
                continue
            if probe.returncode:
                raise SystemExit("Private marker check failed.")
        if private:
            # Use zero-context changed ranges. Inspect only marker eligibility
            # and block boundaries in the new file; never render draft text.
            diff = git(
                "diff", "-M", "--unified=0", parent, sha, "--", str(first), str(last)
            )
            ranges = []
            for start, count in re.findall(
                rb"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE
            ):
                begin = int(start) - 1
                size = int(count or 1)
                ranges.append((begin if size else begin + 1, begin + max(1, size)))
            for begin, end in comments(blob(sha, new)):
                changed = any(left <= end and right > begin for left, right in ranges)
                # Deleting the final continuation can leave its start line untouched.
                shortened = any(left == right == end + 1 for left, right in ranges)
                if changed or shortened:
                    print(f"{last}: possible edited comment at line {begin + 1}")
            continue
        before = blob(parent, old) if not old_private else []
        after = blob(sha, new)
        for op, a, b, _, _ in SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes():
            if op in ("replace", "delete"):
                for pos in range(a, b):
                    line = before[pos].strip()
                    if line and not line.startswith(("#", "- [", "```")):
                        removed.setdefault(line, []).append((last, pos + 1))
        for finding in findings(before, after):
            lines.append(f"  - {finding}")
    for match in matching_passages(removed):
        print("Possible scope:", match)
    if private_changed:
        lines.extend(["", "The commit included changes in backstage."])
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("x") as stream:
            stream.write("\n".join(lines) + "\n")
    print("Summary:", path, "(complete the public explanation and check findings)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("comments")
    subs.add_parser("summary").add_argument("commit")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.action == "comments":
        pickup()
    else:
        summary(args.commit)
