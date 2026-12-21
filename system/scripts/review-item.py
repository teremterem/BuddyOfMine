"""Link a Buddy implementation review to verified standing PR commits.

Resolve requested revisions against the open PR before taking the item lock. Record
one review covering all requested diffs and verify both Markdown copies.
"""

import argparse
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import items
from checkpoint import output, standing


def record(args, pr, shas):
    """Insert or extend a review in the selected note and synchronize its index entry.

    Reuse an unambiguous review matching any requested diff. For a new item, require
    one completed anchor or one exact heading. Check the resulting description and
    URLs before saving changes.
    """
    notes = items.read_notes()
    if args.note not in notes or not args.note.is_relative_to(items.DOMAINS):
        raise SystemExit("Choose an existing maintained domain note.")
    original = {
        path: "".join(lines) if path.exists() else None for path, lines in notes.items()
    }
    url = pr["url"]
    overview = f"[PR #{pr['number']}]({url})"
    diffs = [f"{url}/commits/{sha}" for sha in shas]
    diff = diffs[0]
    matches = [
        r
        for r in items.entries(notes)
        if not r.path.is_relative_to(items.PRIORITIES)
        and any(link in notes[r.path][r.number] for link in diffs)
        and "review" in notes[r.path][r.number].lower()
    ]
    commit_links = [f"[commit {sha[:7]}]({diff})" for sha, diff in zip(shas, diffs)]
    text = f"{args.description} {overview}, {', '.join(commit_links)}."
    if matches:
        if len(matches) != 1 or matches[0].path != args.note:
            raise SystemExit("Existing review found at another or ambiguous location.")
        row = matches[0]
        index = items.validate(notes)[row.key]
        for target in (row, index):
            line, overview_count = re.subn(
                rf"\[[^\]\n]*\]\({re.escape(url)}\)",
                overview,
                notes[target.path][target.number],
            )
            additions = []
            if args.description not in line:
                additions.append(args.description)
            for diff_url, commit_link in zip(diffs, commit_links):
                line, commit_count = re.subn(
                    rf"\[[^\]\n]*\]\({re.escape(diff_url)}\)", commit_link, line
                )
                if not commit_count:
                    additions.append(commit_link)
            if not overview_count:
                additions.append(overview)
            if additions:
                prefix, _, suffix = line.rpartition(target.link)
                line = prefix + " ".join([*additions, target.link]) + suffix
            notes[target.path][target.number] = line
    else:
        lines = notes[args.note]
        if args.after:
            anchors = [
                r
                for r in items.entries({args.note: lines})
                if r.key == args.after and r.checked
            ]
            if len(anchors) != 1:
                raise SystemExit("Expected one completed checkbox for --after.")
            pos = anchors[0].number + 1
        else:
            headings = [
                n for n, line in enumerate(lines) if line.strip() == args.heading
            ]
            if len(headings) != 1:
                raise SystemExit("Expected one matching Markdown heading.")
            pos = headings[0] + 1
            lines.insert(pos, "\n")
            pos += 1
        lines.insert(pos, f"- [ ] {text}\n")
    items.update(notes, "sync", None, None)
    records = [
        r
        for r in items.entries(notes)
        if r.path == args.note
        and diff in notes[r.path][r.number]
        and args.description in notes[r.path][r.number]
    ]
    if len(records) != 1:
        raise SystemExit("Unable to verify domain review.")
    index = items.validate(notes)[records[0].key]
    if not all(
        value in notes[row.path][row.number]
        for row in (records[0], index)
        for value in (overview, *commit_links, args.description)
    ):
        raise SystemExit("Unable to verify both copies of the review links.")
    items.save_changes(notes, original)
    print("Verified review", index.key, url, diff)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("commit")
parser.add_argument(
    "--also", action="append", default=[], help="Additional implementation SHA"
)
parser.add_argument("note", type=Path)
parser.add_argument("description", help="One sentence describing what to review")
place = parser.add_mutually_exclusive_group(required=True)
place.add_argument("--after", help="Completed item ID")
place.add_argument("--heading", help="Exact Markdown heading in note")
if __name__ == "__main__":
    args = parser.parse_args()
    os.chdir(items.ROOT)
    commits_requested = [args.commit, *args.also]
    if (
        not all(re.fullmatch("[0-9a-f]{7,40}", c) for c in commits_requested)
        or "review" not in args.description.lower()
        or "\n" in args.description
    ):
        parser.error(
            "Provide a commit SHA and a single-line review description containing ‘review’."
        )
    shas = [
        output("git", "rev-parse", "--verify", c + "^{commit}")
        for c in commits_requested
    ]
    prs = standing()
    if len(prs) != 1:
        parser.error("Expected one standing PR.")
    pr = prs[0]
    repo = pr["url"].split("github.com/")[1].split("/pull/")[0]
    commits = output(
        "gh",
        "api",
        "--paginate",
        f"repos/{repo}/pulls/{pr['number']}/commits",
        "--jq",
        ".[].sha",
    ).splitlines()
    if not set(shas).issubset(commits):
        parser.error("Commit could not be verified in the standing PR.")
    Path(".cache").mkdir(exist_ok=True)
    with closing(sqlite3.connect(".cache/items.sqlite", timeout=60)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        record(args, pr, shas)
