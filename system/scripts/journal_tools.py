"""Compose typed journal entries for the turn helpers and find them again.

Each entry has its type in the heading, so an outline shows it and a plain text
search finds it. Callers supply only the text. The search command prints entries in
full and skips older ones without a type.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import textwrap
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

import parallel
from items import (
    BOX,
    CLOSED,
    DOMAINS,
    ITEM_ROW,
    LET_GO,
    LINK,
    PRIORITIES,
    ROOT,
    closed_rows,
    entries,
)
from material import safe
from notebook import (
    BACKSTAGE,
    DELETED,
    MANUAL_CHANGE,
    TYPES,
    github_url,
    is_private,
    pages,
    parse,
    unfenced_lines,
)

# Entries prepared during a turn wait here, outside Git, until it finishes.
PENDING = Path(".cache/journal")
HEADING = re.compile(rf"^## (\d{{4}}-\d\d-\d\dT\S+) — ({'|'.join(TYPES)})\s*$")


def require_text(text):
    """Return supplied entry text, refusing anything that would break the format.

    Level 1 and 2 headings belong to the day and to entries. A checkbox with an item ID
    or a list of closed items would read as closing them, and only the scripts record that.
    """
    text = text.strip()
    if not text:
        raise SystemExit("A journal entry needs a description.")
    for _, line in unfenced_lines(text.splitlines()):
        if re.match(r"^ {0,3}#{1,2}(\s|$)", line):
            raise SystemExit("Use level 3 headings or lower inside a journal entry.")
        if BOX.match(line) and ITEM_ROW.match(line):
            raise SystemExit("Mention items without a checkbox in a journal entry.")
        if line.strip() in (CLOSED, LET_GO):
            raise SystemExit("The finish lists closed items. Leave out that label.")
    return text


def compose(moment, entries):
    """Join pairs of type and text into consecutive entries sharing one timestamp."""
    stamp = moment.isoformat(timespec="seconds")
    return "".join(f"\n## {stamp} — {kind}\n\n{text}\n" for kind, text in entries)


def save(name, draft):
    """Store a pending entry, keeping its place in the order when it is revised."""
    path = PENDING / f"{name}.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    draft["created"] = previous.get("created", time.time_ns())
    parallel.save(path, draft)
    return path


def pending():
    """Return paths and contents of the entries waiting for this turn to finish."""
    found = [(path, json.loads(path.read_text())) for path in PENDING.glob("*.json")]
    return sorted(found, key=lambda pair: pair[1]["created"])


def open_manual(commit):
    """Prepare the entry for a preservation commit, leaving only its text to supply.

    Keep a description that was already written. Look up whether private files changed
    without reading or naming them.
    """
    sha = parallel.git("rev-parse", "--verify", commit + "^{commit}")
    path = PENDING / f"manual-{sha}.json"
    if not path.exists():
        private = parallel.run(
            "diff",
            "--quiet",
            f"{sha}^",
            sha,
            "--",
            BACKSTAGE.as_posix(),
        )
        if private.returncode > 1:
            raise SystemExit("Cannot check the preservation commit.")
        draft = {
            "type": MANUAL_CHANGE,
            "commit": sha,
            "backstage": bool(private.returncode),
            "text": "",
        }
        save(path.stem, draft)
    return path


def describe_manual(commit, text):
    """Add the description to the entry for a preservation commit."""
    path = open_manual(commit)
    draft = json.loads(path.read_text())
    draft["text"] = require_text(text)
    save(path.stem, draft)
    return path


def committed_lines(revision, path):
    """Read a regular file at a revision, or return None if it has none there."""
    mode = parallel.git("ls-tree", revision, "--", str(path)).split(" ", 1)[0]
    if mode not in ("100644", "100755"):
        return None
    return parallel.blob(revision, str(path)).decode(errors="replace").splitlines()


def folder_files(revision, path):
    """List the files Git keeps in a folder at a revision, or in the checkout now."""
    if revision:
        found = parallel.git("ls-tree", "-r", "-z", "--name-only", revision, "--", path)
    else:
        found = parallel.git(
            "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", path
        )
    names = [name for name in found.split("\0") if name]
    return names if revision else [name for name in names if Path(name).exists()]


def describe_deletion(source, span, commit, text):
    """Prepare the bullet for deleted text or a folder and return its pending file.

    Link the last version that had the text. That is HEAD for Buddy's own deletions,
    which are not committed yet, or the parent of the commit that deleted it by hand.
    Refuse private paths, unpublished versions and text that is still there. The finish
    joins everything deleted in the same commit into one entry.
    """
    source = safe(source)
    if is_private(source):
        raise SystemExit("Never describe backstage deletions.")
    text = require_text(text)
    deleted_in = commit and parallel.git("rev-parse", "--verify", commit + "^{commit}")
    revision = parallel.git("rev-parse", f"{deleted_in}^" if deleted_in else "HEAD")
    if not parallel.includes("origin/main", deleted_in or revision):
        raise SystemExit("Push the last version first so its link works.")
    before = committed_lines(revision, source)
    folder = before is None and bool(folder_files(revision, f"{source}/"))
    if folder:
        if span:
            raise SystemExit("Leave out the lines when naming a folder.")
        if folder_files(deleted_in, f"{source}/"):
            raise SystemExit("Files are still there. Name only what was deleted.")
        before = after = []
    elif before is None:
        raise SystemExit("No file or folder at this path in the last version.")
    elif deleted_in:
        after = committed_lines(deleted_in, source) or []
    else:
        after = (
            source.read_text(errors="replace").splitlines() if source.is_file() else []
        )
    first, last = span or (1, len(before))
    if span and not 1 <= first <= last <= len(before):
        raise SystemExit("Choose a valid inclusive line range from the last version.")
    removed = [line.strip() for line in before[first - 1 : last] if line.strip()]
    if span and not removed:
        raise SystemExit("The selected lines are empty.")
    if removed and set(removed) <= {line.strip() for line in after}:
        raise SystemExit("The selected text is still there. Delete it first.")
    title = str(source) if folder else source.name
    if source.suffix == ".md":
        headings = [
            match[1]
            for number, line in unfenced_lines(before)
            if number < (first if span else len(before))
            and (match := re.match(r"^ {0,3}#{1,6}\s+(.+?)\s*#*$", line))
        ]
        if headings:
            title = headings[-1] if span else headings[0]
    draft = {
        "type": DELETED,
        "title": title,
        "path": str(source),
        "folder": folder,
        "lines": span and [first, last],
        "revision": revision,
        "commit": deleted_in,
        "text": text,
    }
    key = json.dumps([draft["path"], draft["lines"], revision]).encode()
    return save(f"deleted-{hashlib.sha256(key).hexdigest()[:12]}", draft)


def label(line):
    """Reduce a checkbox to its wording, without its ID or link destinations."""
    match = ITEM_ROW.match(line.strip())
    text = line.strip().removesuffix(match["link"]) if match else line
    return LINK.sub(r"\1", BOX.sub("", text)).strip()


def checked_by_hand(sha):
    """Return the items a commit newly checked in priority lists and domain notes.

    Name each by its ID, or by its wording if it had no ID yet.
    """
    names = parallel.git(
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        f"{sha}^",
        sha,
        "--",
        PRIORITIES.as_posix(),
        DOMAINS.as_posix(),
    )
    found = {}
    for revision in (f"{sha}^", sha):
        found[revision] = set()
        for name in names.split("\0"):
            if name.endswith(".md"):
                lines = committed_lines(revision, name) or []
                found[revision] |= {
                    row.key or label(lines[row.number])
                    for row in entries({Path(name): lines})
                    if row.checked
                }
    return found[sha] - found[f"{sha}^"]


def handled_elsewhere(drafts):
    """Return items checked in manual commits that another chat is still describing.

    Its finish records them. A manual commit is finished once the journal names it.
    """
    commits = parallel.git(
        "log", "--format=%H", "-n", "20", f"--grep=^{parallel.PRESERVED}"
    ).split()
    recorded = "".join(path.read_text() for _, path in pages())
    own = {draft["commit"] for _, draft in drafts}
    return set().union(
        *(
            checked_by_hand(sha)
            for sha in commits
            if sha not in own and sha not in recorded
        )
    )


def with_closed(text, rows):
    """Add the lines of closed items below an entry's text.

    Items the user let go get their own list without checkboxes, because a checked box
    says that something was done.
    """
    done, dropped = [], []
    for row in rows:
        if re.search(r"\bLet go: ", row.splitlines()[0]):
            dropped.append(re.sub(r"^- \[[xX]\] ", "- ", row))
        else:
            done.append(row)
    parts = [text]
    for label, group in ((CLOSED, done), (LET_GO, dropped)):
        if group:
            parts += [label, "\n".join(group)]
    return "\n\n".join(parts)


def ready():
    """Return the pending entries, or stop if one still lacks its description."""
    drafts = pending()
    for _, draft in drafts:
        if not draft["text"]:
            raise SystemExit(
                "Describe the manual changes before finishing: "
                f"journal_tools.py manual {draft['commit']}"
            )
    return drafts


def render_deleted(drafts):
    """Return one entry's text for everything deleted in the same commit.

    Give each deleted thing a bullet with a link to its last version and its
    description. Name the commit only if the user made it, because a commit by Buddy
    contains this entry and cannot include its own hash.
    """
    parts = []
    if sha := drafts[0]["commit"]:
        parts.append(f"Deleted in [commit {sha[:7]}]({github_url()}/commit/{sha}).")
    for draft in drafts:
        view = "tree" if draft["folder"] else "blob"
        url = f"{github_url()}/{view}/{draft['revision']}/{quote(draft['path'])}"
        # Show Markdown as text on GitHub, where lines have numbers.
        if draft["path"].endswith(".md") and not draft["folder"]:
            url += "?plain=1"
        if draft["lines"]:
            url += "#L{}-L{}".format(*draft["lines"])
        title = re.sub(r"([\[\]\\`*_<])", r"\\\1", draft["title"])
        link = f"- [Last version of “{title}”]({url})"
        if not draft["folder"]:
            link += f" in `{draft['path']}`"
        parts.append(f"{link}\n\n{textwrap.indent(draft['text'], '    ')}")
    return "\n\n".join(parts)


def render_manual(draft):
    """Return the text of a Manual change entry, including its commit link."""
    sha = draft["commit"]
    parts = [f"[Commit {sha[:7]}]({github_url()}/commit/{sha})", draft["text"]]
    if draft["backstage"]:
        parts.append("The commit included changes in backstage.")
    return "\n\n".join(parts)


def commit_link(path, line):
    """Link the commit that added a journal line, which made the entry's edits too."""
    blame = parallel.git("blame", "--porcelain", "-L", f"{line},{line}", "--", path)
    sha = blame.split()[0]
    if not sha.strip("0"):
        return "not committed yet"
    return f"{github_url()}/commit/{sha}"


def search(args):
    """Print matching entries oldest first, with their locations and a total.

    Every filter must match. Several types match any one of them. With both an ID and
    the closed filter, that ID must be an item the entry closed, even if it was
    reopened later.
    """
    count = 0
    for day, path in pages():
        if (args.since and day < args.since) or (args.until and day > args.until):
            continue
        for line, _, kind, text in parse(path.read_text()):
            if args.type and kind not in args.type:
                continue
            closed = {key for key, _ in closed_rows(text)}
            if args.closed and not closed:
                continue
            if args.id and not (
                args.id in closed
                if args.closed
                else re.search(rf"\b{args.id}\b", text, re.ASCII)
            ):
                continue
            count += 1
            print(f"{path}:{line}")
            if args.commit:
                print(f"Commit: {commit_link(str(path), line)}")
            print(f"\n{text}\n")
    print(f"{count} matching journal entries.")


def report_pending():
    """List waiting entries by name and say which still need a description."""
    for path, draft in pending():
        state = "ready" if draft["text"] else "needs a description"
        print(f"Pending journal entry {path.stem} ({draft['type']}): {state}")


def item_id(text):
    """Accept an item ID in either case for the command line."""
    if not re.fullmatch("[0-9A-Z]{5}", text.upper()):
        raise argparse.ArgumentTypeError("expected a five-character item ID")
    return text.upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("search", help="print entries matching every filter")
    find.add_argument(
        "--type", action="append", choices=TYPES, help="repeat for several types"
    )
    find.add_argument("--date", type=date.fromisoformat, help="one day, YYYY-MM-DD")
    find.add_argument("--since", type=date.fromisoformat, help="first day")
    find.add_argument("--until", type=date.fromisoformat, help="last day")
    find.add_argument("--id", type=item_id, help="entries mentioning this item")
    find.add_argument(
        "--closed", action="store_true", help="only entries that closed an item"
    )
    find.add_argument(
        "--commit", action="store_true", help="link the commit that added each entry"
    )
    manual = commands.add_parser(
        "manual", help="describe a preservation commit, with the text on stdin"
    )
    manual.add_argument("commit")
    deletion = commands.add_parser(
        "deletion",
        help="describe one deleted text, file or folder, with the text on stdin",
    )
    deletion.add_argument("path", type=Path)
    deletion.add_argument(
        "--lines",
        type=int,
        nargs=2,
        metavar=("FIRST", "LAST"),
        help="inclusive lines in the last version, or leave out for a whole file or folder",
    )
    deletion.add_argument("--commit", help="the user's commit that deleted the text")
    commands.add_parser("pending", help="list entries waiting for the finish")
    drop = commands.add_parser("discard", help="drop a pending entry made by mistake")
    drop.add_argument("name", help="name shown by pending")
    args = parser.parse_args()
    if args.action != "search":
        # Pending entries belong to the checkout that will finish the turn.
        if parallel.git("rev-parse", "--show-prefix"):
            raise SystemExit("Run from the repository root.")
        if args.action == "manual":
            path = describe_manual(args.commit, sys.stdin.read())
            print("Waiting for the finish:", path.stem)
        elif args.action == "deletion":
            path = describe_deletion(
                args.path, args.lines, args.commit, sys.stdin.read()
            )
            print("Waiting for the finish:", path.stem)
        elif args.action == "discard":
            if args.name not in {path.stem for path, _ in pending()}:
                raise SystemExit("No pending entry has this name.")
            (PENDING / f"{args.name}.json").unlink()
            print("Discarded", args.name)
        else:
            report_pending()
        return
    if args.date:
        if args.since or args.until:
            parser.error("Use --date alone or --since and --until.")
        args.since = args.until = args.date
    os.chdir(ROOT)
    search(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
