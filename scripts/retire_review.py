"""Archive completed Buddy reviews from a narrowly scoped preservation commit.

Only handle changes that can be verified as simple checkbox completions. Leave mixed
or ambiguous edits for the ordinary manual-change procedure.
"""

import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import items
from material import rewrite, safe
from notebook import github_url, notebook_time
from turn import dirty, git, head


def require(condition):
    """Stop automatic retirement when a prerequisite cannot be established."""
    if not condition:
        raise SystemExit(
            "Use ordinary manual-change handling. No automatic retirement."
        )


def identify(sha, notes):
    """Return priority and domain pairs for reviews checked in this commit.

    Reconstruct the prior notes to validate links before completion. Reject unrelated
    changes, mode changes, private edits and reviews with multiple domain copies.
    """
    require(
        subprocess.run(
            ["git", "diff", "--quiet", sha + "^", sha, "--", "40-BACKSTAGE/"],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    paths = git(
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        sha + "^",
        sha,
        "--",
        ".",
        ":(exclude)40-BACKSTAGE/**",
    ).split(b"\0")
    require(paths[-1] == b"" and len(paths) > 1)
    prior = notes.copy()
    changed = {}
    for name in paths[:-1]:
        path = Path(os.fsdecode(name))
        require(path in notes and "references" not in path.parts and path.exists())
        modes = [
            git("ls-tree", revision, "--", str(path)).split(b" ", 1)[0]
            for revision in (sha + "^", sha)
        ]
        require(modes[0] == modes[1] and modes[0] in (b"100644", b"100755"))
        before = git("show", f"{sha}^:{path}").decode().splitlines(keepends=True)
        after = git("show", f"{sha}:{path}").decode().splitlines(keepends=True)
        require(after == notes[path])
        require(len(before) == len(after))
        prior[path] = before
        rows = {r.number: r for r in items.entries({path: after})}
        for i, line in enumerate(before):
            if line == after[i]:
                continue
            require(
                line.startswith("- [ ] Review ") and after[i] == "- [x] " + line[6:]
            )
            require(i in rows and rows[i].checked and rows[i].key)
            changed[rows[i].key] = None
    require(changed)
    index = items.validate(prior)
    _, domains = items.group(items.entries(prior))
    pairs = []
    for key in changed:
        domain = domains[key]
        folder = Path(os.environ.get("BUDDY_REVIEW_FOLDER", "buddy-of-mine"))
        require(folder.parts and not folder.is_absolute() and ".." not in folder.parts)
        require(
            len(domain) == 1 and domain[0].path.is_relative_to(items.DOMAINS / folder)
        )
        pair = [index[key], domain[0]]
        verify_pair(prior, pair)
        pairs.append(pair)
    return pairs


def verify_pair(prior, pair):
    """Require matching review text and a PR-specific commit link in both rows.

    Exclude the final reciprocal item links from comparison and reject indented
    continuations that a single-line excerpt would leave behind.
    """
    repo = re.escape(github_url())
    labels = []
    for row in pair:
        lines = prior[row.path]
        label = lines[row.number].rpartition(row.link)[0]
        match = re.search(
            r"\[(?:Standing PR|PR #(?P<label_number>[0-9]+))\]"
            rf"\((?P<url>{repo}/pull/(?P<number>[0-9]+))\), "
            r"\[commit [a-f0-9]{7}\]\((?P=url)/commits/[0-9a-f]{40}\)",
            label,
        )
        require(match and match["label_number"] in (None, match["number"]))
        require(
            not next(
                (line for line in lines[row.number + 1 :] if line.strip()), ""
            ).startswith((" ", "\t"))
        )
        labels.append(label)
    require(labels[0] == labels[1])


def retire(sha):
    """Archive both copies of each verified review and write a manual summary.

    Require a clean, pushed preservation commit on main. Validate the reduced index
    and recheck the checkout before writing. If saving fails, remove only the excerpt
    and summary files created by this attempt.
    """
    require(
        head() == sha
        and not dirty()
        and git("branch", "--show-current").strip() in (b"main", b"")
    )
    require(
        git("show", "-s", "--format=%s", sha).startswith(b"Preserve manual changes (")
    )
    require(git("rev-parse", "origin/main").decode().strip() == sha)
    notes = items.read_notes()
    pairs = identify(sha, notes)
    original = {p: "".join(lines) if p.exists() else None for p, lines in notes.items()}
    stamp = notebook_time(
        datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", sha)), UTC)
    )
    summary = safe(Path(f"manual-changes/{stamp:%Y/%m/%d}/{sha}.md"))
    require(not summary.exists())
    root = Path("10-ARCHIVE") / notebook_time().strftime("%Y/%m/%d")
    archive = {}
    summaries = []
    affected = set()
    for pair in pairs:
        key = pair[0].key
        moves = {
            r.path: safe(root / r.path.with_stem(f"{r.path.stem}-excerpt-{key}"))
            for r in pair
        }
        links = []
        for row in pair:
            target = moves[row.path]
            require(not target.exists())
            lines = notes[row.path]
            heading = next(
                (
                    line.strip()
                    for line in reversed(lines[: row.number])
                    if line.startswith("#")
                ),
                "",
            )
            excerpt = rewrite(lines[row.number], row.path, target, moves)
            archive[target] = (
                f"Source: {row.path} at {sha}, line {row.number + 1}\n{heading}\n\n{excerpt}"
            )
            links.append(items.item_link(row.path.stem, summary, target))
            lines[row.number] = ""
            affected.add(row.path)
        summaries.append(f"- Review {key} completed. Preserved {' and '.join(links)}.")
    for path in affected:
        lines = notes[path]
        items.prune_emptied_sections(lines)
        require(
            any(line.strip() and not line.startswith("#") for line in lines)
            or path == items.UNPLANNED
        )
    items.validate(notes)
    archive[summary] = (
        f"# Manual changes on {stamp:%Y-%m-%d}\n\n[Preservation commit {sha[:7]}]({github_url()}/commit/{sha})\n\nReconciled the checked reviews and retired both copies of each.\n\n"
        + "\n".join(summaries)
        + "\n"
    )
    require(head() == sha and not dirty())
    made = []
    try:
        for path, text in archive.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x") as stream:
                made.append(path)
                stream.write(text)
        items.save_changes(notes, original)
    except BaseException:
        for path in made:
            path.unlink()
        raise
    print("Retired", *(pair[0].key for pair in pairs), "Summary:", summary)


if __name__ == "__main__":
    os.chdir(items.ROOT)
    Path(".cache").mkdir(exist_ok=True)
    with closing(sqlite3.connect(".cache/items.sqlite", timeout=60)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        retire(sys.argv[1])
