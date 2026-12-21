"""Maintain reciprocal item links between priority lists and domain notes.

Check validates the current index. Sync, move and reopen reconcile in-memory rows
before saving. Set-aside moves existing lists into a dated set while retaining their
IDs and creates fresh planning lists.
"""

import argparse
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

if __package__:
    from .notebook import notebook_time
else:
    from notebook import notebook_time

ROOT = Path(__file__).resolve().parents[2]
PRIORITIES = Path("priorities")
DOMAINS = Path("domains")
CLOSED = PRIORITIES / "closed.md"
UNPLANNED = PRIORITIES / "unplanned.md"
SET_ASIDE = PRIORITIES / "set-aside"
LISTS = {
    UNPLANNED: (
        "Unplanned items",
        "New and reopened items wait here until you choose where they belong.",
    ),
    PRIORITIES / "eisenhower/do-today.md": (
        "Do today (important AND urgent)",
        "Use this list for important, time-sensitive items you intend to act on next.",
    ),
    PRIORITIES / "eisenhower/important.md": (
        "Important (but NOT urgent)",
        "Keep items here that matter to you and deserve planned time even without an immediate deadline.",
    ),
    PRIORITIES / "eisenhower/urgent.md": (
        "Urgent (but NOT important)",
        "Keep items here that need attention soon because a deadline or consequence is approaching.",
    ),
    PRIORITIES / "eisenhower/will-never-do.md": (
        "Will never do (NEITHER urgent NOR important)",
        "Keep open items here that you want to remember but have no current intention of scheduling.",
    ),
    CLOSED: (
        "Closed items",
        "Completed items and items you explicitly let go of are grouped here by the day they were closed.",
    ),
}


def today():
    """Return the notebook calendar date in ISO format for priority list headings."""
    return notebook_time().date().isoformat()


def is_closed(path):
    """Recognize the active Closed list and its counterpart inside each saved set.

    Set aside moves root files to priorities/set-aside/<set>/ without renaming
    them. Match the parent layout and Closed filename so older and newer set
    names work alike. A custom list elsewhere may use the same filename.
    """
    return path == CLOSED or (
        path.parent.parent == SET_ASIDE and path.name == CLOSED.name
    )


def ensure_intro(path, lines):
    """Insert a missing standard title or purpose into a list in place.

    Keep existing introductory prose and separate generated text from the first
    heading or checkbox.
    """
    title, purpose = LISTS[path]
    if not lines or not lines[0].startswith("# "):
        lines[:0] = [f"# {title}\n", "\n"]
    first = next((i for i in range(1, len(lines)) if lines[i].strip()), len(lines))
    if first == len(lines) or lines[first].startswith("#") or BOX.match(lines[first]):
        lines[1:first] = ["\n", purpose + "\n"] + (["\n"] if first < len(lines) else [])


ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
BOX_PREFIX = r"^([ \t]*- \[)([ xX])(\] )"
BOX = re.compile(BOX_PREFIX + r"(?=.*\S)")
ITEM_ROW = re.compile(
    BOX_PREFIX
    + r".*(?<![!\\])(?P<link>\[(?P<key>["
    + ALPHABET
    + r"]{5})\]\([^\s)]+\))[ \t]*\Z"
)
LINK = re.compile(r"(\]\()(<[^>]+>|[^\s)]+)")


def relocate(line, source, target, moves=None):
    """Rebase links in a checkbox copied between notes.

    Resolve each destination from the original note and apply any explicit path
    mapping before making it relative to the target note.
    """

    def replace(match):
        """Return one rebased link prefix, retaining URL suffixes and folder slashes.

        Leave external and pathless links untouched and encode the rewritten local
        path.
        """
        dest = match[2].strip("<>")
        url = urlsplit(dest)
        if url.scheme or url.netloc or not url.path:
            return match[0]
        old = Path(os.path.normpath(source.parent / unquote(url.path)))
        path = os.path.relpath((moves or {}).get(old, old), target.parent)
        if url.path.endswith("/"):
            path += "/"
        return match[1] + url._replace(path=quote(path, safe="/")).geturl()

    return LINK.sub(replace, line)


def read_notes():
    """Load priority and maintained domain Markdown as mutable lists of lines.

    Traverse in sorted order, retaining line endings and skipping domain references
    and symlinks. Represent absent Unplanned and Closed lists with empty buffers until
    saving.
    """
    for path in (PRIORITIES, UNPLANNED, CLOSED, DOMAINS):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")

    notes = {}
    for root in (PRIORITIES, DOMAINS):
        for folder, dirs, files in os.walk(root):
            base = Path(folder)
            dirs[:] = [
                d
                for d in sorted(dirs)
                if not d.startswith(".")
                and d != "backstage"
                and (d != "references" or root == PRIORITIES)
                and not (base / d).is_symlink()
            ]
            for name in sorted(files):
                path = base / name
                if (
                    path.suffix == ".md"
                    and not name.startswith(".")
                    and not path.is_symlink()
                ):
                    notes[path] = path.read_text().splitlines(keepends=True)
    for path in (UNPLANNED, CLOSED):
        notes.setdefault(path, [])
    return notes


@dataclass
class Entry:
    """Describe one checkbox by source path, zero-based line and parsed item state.

    An empty key and link identify a row without a recognized final ID link.
    """

    path: Path
    number: int
    key: str
    checked: bool
    link: str

    def location(self):
        """Format the source path and one-based line number for diagnostics."""
        return f"{self.path}:{self.number + 1}"


def unfenced_lines(lines):
    """Yield original zero-based positions and text outside Markdown fences.

    Skip both delimiters and their contents so sample tasks and headings stay outside
    the item index.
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


def item_link(key, source, target):
    """Build an ID link from the containing note to a percent-encoded relative path."""
    dest = quote(Path(os.path.relpath(target, source.parent)).as_posix())
    return f"[{key}]({dest})"


def entries(notes):
    """Yield checkbox records in note order, including rows awaiting capture.

    Read the ID only from a valid terminal link so other links in a task description
    cannot supply its identity.
    """
    for path, lines in notes.items():
        for number, line in unfenced_lines(lines):
            box = BOX.match(line)
            if box:
                match = ITEM_ROW.match(line.rstrip("\r\n"))
                yield Entry(
                    path,
                    number,
                    match["key"] if match else "",
                    box[2].lower() == "x",
                    match["link"] if match else "",
                )


def group(records):
    """Index one priority row and all domain copies per ID.

    Reject missing IDs, duplicate priority entries or IDs absent from either side
    before returning the two mappings.
    """
    indexed = {}
    domains = defaultdict(list)
    errors = []
    for entry in records:
        if not entry.key:
            errors.append(
                f"{entry.location()}: missing ID; capture in a domain note and run sync"
            )
            continue
        if entry.path.is_relative_to(PRIORITIES):
            if entry.key in indexed:
                errors.append(
                    f"{entry.key}: duplicate at {indexed[entry.key].location()} and {entry.location()}"
                )
                continue
            indexed[entry.key] = entry
        else:
            domains[entry.key].append(entry)
    if errors:
        raise ValueError("\n".join(errors))
    for key in sorted(domains.keys() - indexed.keys()):
        raise ValueError(
            f"{domains[key][0].location()}: {key} missing from priorities/"
        )
    for key in sorted(indexed.keys() - domains.keys()):
        raise ValueError(
            f"{indexed[key].location()}: {key} has no maintained reference under domains/"
        )
    return indexed, domains


def refresh_links(notes, indexed, domains, moves=None):
    """Repair reciprocal links in place, accounting for planned priority moves.

    Update each domain backlink. Repair an invalid priority destination only when the
    domain choice is unambiguous.
    """
    for key, row in indexed.items():
        target = (moves or {}).get(row.path, row.path)
        choices = {item_link(key, row.path, ref.path) for ref in domains[key]}
        if row.link not in choices and len(choices) == 1:
            prefix, _, suffix = notes[row.path][row.number].rpartition(row.link)
            notes[row.path][row.number] = prefix + next(iter(choices)) + suffix
        for ref in domains[key]:
            link = item_link(key, ref.path, target)
            if ref.link != link:
                lines = notes[ref.path]
                prefix, _, suffix = lines[ref.number].rpartition(ref.link)
                lines[ref.number] = prefix + link + suffix


def validate(notes):
    """Return the priority index after checking coverage, links and completion.

    Each priority entry must point to one of its domain copies. All copies must agree
    on checkbox state and only Closed lists may hold checked entries.
    """
    indexed, domains = group(entries(notes))
    errors = []
    for key, row in indexed.items():
        if row.link not in {item_link(key, row.path, ref.path) for ref in domains[key]}:
            errors.append(
                f"{row.location()}: {key} must link to a domain note containing it"
            )
        closed = is_closed(row.path)
        if row.checked != closed:
            errors.append(f"{row.location()}: {key} needs sync or explicit reopen")
        for ref in domains[key]:
            if ref.link != item_link(key, ref.path, row.path):
                errors.append(f"{ref.location()}: {key} must link to {row.path}")
            if ref.checked != row.checked:
                errors.append(
                    f"{key}: {ref.location()} and {row.location()} have different checkbox states"
                )
    if errors:
        raise ValueError("\n".join(errors))
    return indexed


def insert_batch(lines, start, batch):
    """Insert ordered rows at a line offset and separate adjacent prose or headings."""
    if start and lines[start - 1].strip():
        lines[start - 1] = lines[start - 1].rstrip("\n") + "\n"
        batch = ["\n", *batch]
    if start < len(lines) and lines[start].startswith("##"):
        batch = [*batch, "\n"]
    lines[start:start] = batch


def prepend_batch(lines, batch):
    """Place a batch after the list introduction and before its first section or item."""
    start = next(
        (i for i, line in enumerate(lines) if BOX.match(line) or line.startswith("##")),
        len(lines),
    )
    insert_batch(lines, start, batch)


def prune_emptied_sections(lines):
    """Remove nested headings emptied by moved rows, working from children upward.

    Empty strings mark removals and preserve line offsets during traversal. Keep top-
    level headings and deliberately empty sections without removal markers.
    """
    headings = []
    for number, line in unfenced_lines(lines):
        match = re.match(r"^ {0,3}(#{1,6})(?:[ \t]|$)", line)
        if match:
            headings.append((number, len(match[1])))
    stack = []
    for end, level in [*headings, (len(lines), 0)]:
        while stack and stack[-1][1] >= level:
            start, depth = stack.pop()
            body = lines[start + 1 : end]
            if depth > 1 and "" in body and not any(line.strip() for line in body):
                # Keep offsets stable and propagate the removal to enclosing sections.
                lines[start:end] = [""] * (end - start)
        stack.append((end, level))
    while lines and not lines[-1].strip():
        lines.pop()


def capture(notes):
    """Assign unused five-character IDs to unlinked domain tasks in memory.

    Append matching rows to Closed or Unplanned according to checkbox state. Return
    new IDs mapped to their source notes for reporting after validation.
    """
    records = list(entries(notes))
    assigned = {}
    used = {row.key for row in records}
    for row in records:
        if row.key or row.path.is_relative_to(PRIORITIES):
            continue
        while True:
            key = "".join(secrets.choice(ALPHABET) for _ in range(5))
            if key not in used:
                used.add(key)
                break
        assigned[key] = row.path
        lines = notes[row.path]
        original = lines[row.number].rstrip()
        target = CLOSED if row.checked else UNPLANNED
        lines[row.number] = f"{original} {item_link(key, row.path, target)}\n"
        text = relocate(original.lstrip(), row.path, target)
        notes[target].append(f"{text} {item_link(key, target, row.path)}\n")
    return assigned


def update(notes, action, key, destination):
    """Reconcile all item copies in memory and apply an optional move or reopen.

    A check in any open copy closes the item. Only explicit reopening returns a closed
    ID to Unplanned. Prepend new batches in order, repair links and return new ID,
    domain and priority triples after validation.
    """
    # Append moves beyond these boundaries so existing row numbers stay valid
    # until every source row has been processed.
    original_lengths = {
        path: len(lines)
        for path, lines in notes.items()
        if path.is_relative_to(PRIORITIES)
    }
    if action == "move" and (
        destination not in original_lengths or is_closed(destination)
    ):
        raise ValueError(
            "Move destination must be an open Markdown list under priorities/"
        )
    assigned = capture(notes)
    indexed, domains = group(entries(notes))
    if action in ("move", "reopen") and key not in indexed:
        raise ValueError(f"Unknown ID: {key}")
    for ident, row in indexed.items():
        target = row.path
        if action == "reopen" and ident == key:
            if not is_closed(row.path):
                raise ValueError(f"{key} is already open")
            target = UNPLANNED
        elif is_closed(row.path):
            # Keep checked rows in their original set. Only explicit reopen
            # above moves a closed row to active Unplanned, preserving its ID.
            if not row.checked or any(not ref.checked for ref in domains[ident]):
                raise ValueError(f"{ident}: use reopen to reopen a closed item")
            if action == "move" and ident == key:
                raise ValueError(f"{key} is closed")
        elif row.checked or any(ref.checked for ref in domains[ident]):
            target = CLOSED
            if action == "move" and ident == key:
                raise ValueError(f"{key}: sync the checked item before moving it")
        elif action == "move" and ident == key:
            target = destination
        if target != row.path:
            state = "x" if target == CLOSED else " "
            line = notes[row.path][row.number]
            notes[row.path][row.number] = ""
            line = BOX.sub(lambda m, state=state: m[1] + state + m[3], line)
            notes[target].append(
                relocate(line.lstrip(), row.path, target).rstrip("\n") + "\n"
            )
            for ref in domains[ident]:
                lines = notes[ref.path]
                lines[ref.number] = BOX.sub(
                    lambda m, state=state: m[1] + state + m[3], lines[ref.number]
                )
    for path, start in original_lengths.items():
        lines = notes[path]
        batch = lines[start:]
        del lines[start:]
        if path in (UNPLANNED, CLOSED) and (lines or batch):
            ensure_intro(path, lines)
        if batch and path in (UNPLANNED, CLOSED):
            heading = f"## {today()}\n"
            if heading in lines:
                pos = lines.index(heading) + 1
                while pos < len(lines) and not lines[pos].strip():
                    pos += 1
                insert_batch(lines, pos, batch)
            else:
                prepend_batch(lines, [heading, "\n", *batch])
        elif batch:
            prepend_batch(lines, batch)
        if "" in lines:
            prune_emptied_sections(lines)
    refresh_links(notes, *group(entries(notes)))
    final_index = validate(notes)
    return [(key, domain, final_index[key].path) for key, domain in assigned.items()]


def write_note(path, content):
    """Replace a note via a temporary file in its directory, or unlink it for None.

    Retain the existing mode when replacing a file and clean up the temporary path
    even if replacement fails.
    """
    if content is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        try:
            temp.write(content)
            temp.flush()
            temp.close()
            os.chmod(temp.name, path.stat().st_mode if path.exists() else 0o644)
            os.replace(temp.name, path)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def set_aside(notes):
    """Move top-level files and standard Eisenhower lists into a unique timestamped set and reset lists.

    Rebase relative symlinks and Markdown links, keeping item backlinks with their
    saved rows. Validate that the ID set survived and undo completed file operations
    on handled I/O or validation errors.
    """
    before = validate(notes)
    if SET_ASIDE.is_symlink():
        raise ValueError(f"Unexpected symlink: {SET_ASIDE}")
    if any(path.is_dir() for path in LISTS):
        raise ValueError("A directory occupies a standard priority list path")
    sources = sorted(
        path
        for path in PRIORITIES.iterdir()
        if path.is_file() or (path.is_symlink() and not path.is_dir())
    )
    matrix = PRIORITIES / "eisenhower"
    if matrix.is_symlink():
        raise ValueError(f"Unexpected symlink: {matrix}")
    sources.extend(
        path for path in LISTS if path.parent == matrix and os.path.lexists(path)
    )
    moment = notebook_time()
    day = moment.date().isoformat()
    while True:
        folder = SET_ASIDE / moment.strftime("%Y-%m-%d-%H%M%S")
        if not os.path.lexists(folder):
            break
        moment += timedelta(seconds=1)
    moves = {path: folder / path.relative_to(PRIORITIES) for path in sources}
    from material import link_edits, rewrite

    incoming = [
        (path, old, new)
        for path, old, new in link_edits(moves, retained=LISTS)
        if path not in moves.values()
    ]
    # Ordinary links to reset lists stay active. Item links follow the saved rows.
    changes = {path: (old, new) for path, old, new in incoming}
    originals = {
        p: "".join(lines) for p, lines in notes.items() if p.is_relative_to(DOMAINS)
    }
    for path, (old, new) in changes.items():
        if path in originals:
            if old != originals[path]:
                raise ValueError(f"{path} changed during set aside")
            notes[path] = new.splitlines(keepends=True)
    refresh_links(notes, *group(entries(notes)), moves=moves)
    for path, old in originals.items():
        new = "".join(notes[path])
        if old != new:
            changes[path] = (old, new)
    incoming = [(path, *pair) for path, pair in changes.items()]
    repaired = []
    originals = {}
    rewrites = {}
    symlinks = {}
    for path, target in moves.items():
        if path.is_symlink():
            old = path.readlink()
            if not old.is_absolute():
                dest = Path(os.path.normpath(path.parent / old))
                symlinks[path] = (
                    old,
                    os.path.relpath(moves.get(dest, dest), target.parent),
                )
            continue
        if path.suffix.lower() == ".md":
            content = path.read_bytes()
            updated = rewrite(content.decode("utf-8"), path, target, moves)
            if updated.encode() != content:
                originals[path] = content
                rewrites[path] = updated
    folder.mkdir(parents=True)
    moved = []
    created = []
    try:
        for path, target in moves.items():
            target.parent.mkdir(exist_ok=True)
            path.rename(target)
            moved.append(path)
            if path in symlinks:
                target.unlink()
                target.symlink_to(symlinks[path][1])
            if path in rewrites:
                write_note(target, rewrites[path])
        matrix.mkdir(exist_ok=True)
        for path in LISTS:
            lines = []
            ensure_intro(path, lines)
            if path in (UNPLANNED, CLOSED):
                lines.extend(["\n", f"## {day}\n"])
            write_note(path, "".join(lines))
            created.append(path)
        for path, old, new in incoming:
            if path.read_bytes().decode() != old:
                raise ValueError("A note changed during link repair.")
            write_note(path, new)
            repaired.append((path, old))
        after = validate(read_notes())
        if before.keys() != after.keys():
            raise ValueError("Set aside changed the set of tracked IDs")
    except ValueError, OSError:
        for path, old in reversed(repaired):
            write_note(path, old)
        for path in created:
            path.unlink()
        for path in reversed(moved):
            if path in symlinks:
                moves[path].unlink(missing_ok=True)
                path.symlink_to(symlinks[path][0])
            else:
                moves[path].rename(path)
            if path in originals:
                path.write_bytes(originals[path])
        if (folder / "eisenhower").exists():
            (folder / "eisenhower").rmdir()
        folder.rmdir()
        raise
    print(f"Moved {len(moved)} files to {folder} and created six fresh lists.")


def fresh_empty(path, lines):
    """Determine whether a blank dated list is an intentional reset template.

    Match its exact introduction and date to a saved set. Consult HEAD to distinguish
    a fresh reset from a previously populated list that just lost its last item.
    """
    title, purpose = LISTS[path]
    match = (
        re.fullmatch(r"## (\d{4}-\d{2}-\d{2})", lines[-1].strip()) if lines else None
    )
    if not match:
        return False
    day = match[1]
    if "".join(lines).strip() != f"# {title}\n\n{purpose}\n\n## {day}":
        return False
    snapshots = sorted(SET_ASIDE.glob(f"{day}-[0-9][0-9][0-9][0-9][0-9][0-9]"))
    if not snapshots:
        return False
    # A manual move can leave exactly the blank template. If the snapshot was
    # already committed and the list held items at HEAD, that list just emptied.
    snapshot = subprocess.run(
        ["git", "cat-file", "-e", f"HEAD:{snapshots[-1]}"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if snapshot.returncode:
        return True
    prior = subprocess.run(
        ["git", "show", f"HEAD:{path}"], check=False, capture_output=True, text=True
    )
    return not any(BOX.match(line) for line in prior.stdout.splitlines())


def save_changes(notes, originals):
    """Persist changed buffers after checking their originals against disk.

    Remove empty generated lists unless protected as fresh templates. Preserve custom
    text, refuse reference edits and restore earlier writes on an I/O failure.
    """
    contents = {path: "".join(lines) for path, lines in notes.items()}
    for path in (UNPLANNED, CLOSED):
        lines = notes[path]
        if any(BOX.match(line) for line in lines):
            continue
        # Preserve custom notes. A generated list contains only its intro and dated headings.
        title, purpose = LISTS[path]
        if any(
            line.strip() not in ("", f"# {title}", purpose)
            and not re.fullmatch(r"## \d{4}-\d{2}-\d{2}", line.strip())
            for line in lines
        ):
            continue
        if (
            not originals[path]
            or originals[path] != contents[path]
            or not fresh_empty(path, lines)
        ):
            contents[path] = None
    changes = {
        path: value for path, value in contents.items() if value != originals[path]
    }
    for path in changes:
        if "references" in path.parts:
            raise ValueError(f"{path}: sync would edit an external source")
        if (path.read_text() if path.exists() else None) != originals[path]:
            raise ValueError(f"{path} changed during sync; retry")
    saved = []
    try:
        for path, content in changes.items():
            write_note(path, content)
            saved.append(path)
    except OSError:
        for path in reversed(saved):
            write_note(path, originals[path])
        raise
    print(f"Updated {len(changes)} item and domain files.")


def main():
    """Run one item operation under an exclusive checkout-local SQLite lock.

    Check validates without rewriting notes. Set-aside manages its own file moves.
    Other actions save reconciled buffers before printing newly assigned IDs.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "sync", "move", "reopen", "set-aside"):
        sub = actions.add_parser(action)
        if action in ("move", "reopen"):
            sub.add_argument("id")
        if action == "move":
            sub.add_argument("destination", type=Path)
    args = parser.parse_args()
    os.chdir(ROOT)
    # SQLite releases the checkout lock even if the process exits unexpectedly.
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    with closing(sqlite3.connect(cache / "items.sqlite", timeout=60)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        notes = read_notes()
        if args.action == "check":
            indexed = validate(notes)
            for path in (UNPLANNED, CLOSED):
                if not path.exists():
                    continue
                lines = notes[path].copy()
                ensure_intro(path, lines)
                if lines != notes[path]:
                    raise ValueError(
                        f"{path} needs a title and purpose paragraph; run sync"
                    )
            print(f"{len(indexed)} item IDs checked.")
            return
        if args.action == "set-aside":
            set_aside(notes)
            return
        originals = {path: "".join(lines) for path, lines in notes.items()}
        for path in (UNPLANNED, CLOSED):
            if not path.exists():
                originals[path] = None
        assigned = update(
            notes,
            args.action,
            getattr(args, "id", None),
            getattr(args, "destination", None),
        )
        save_changes(notes, originals)
        for key, domain, priority in assigned:
            print(f"New item {key} | {domain} | {priority}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(str(error))
