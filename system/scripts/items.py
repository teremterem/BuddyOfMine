"""Maintain reciprocal item links between priority lists and domain notes.

Check validates the current index. Sync, move and reopen reconcile in-memory rows
before saving. Checked items wait in their list until turn.py records them in the
journal. Set-aside moves the contents of the Eisenhower folder into a dated
folder while retaining item IDs and creates fresh planning lists.
"""

import argparse
import os
import re
import secrets
import sqlite3
import sys
import tempfile
from collections import defaultdict
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

if __package__:
    from .notebook import notebook_time, pages, parse, unfenced_lines
else:
    from notebook import notebook_time, pages, parse, unfenced_lines

ROOT = Path(__file__).resolve().parents[2]
PRIORITIES = Path("priorities")
DOMAINS = Path("domains")
UNPLANNED = PRIORITIES / "eisenhower/UNPLANNED.md"
SET_ASIDE = PRIORITIES / "set-aside"
LISTS = {
    UNPLANNED: (
        "Unplanned",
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
    PRIORITIES / "eisenhower/will-not-do.md": (
        "Will not do (NEITHER urgent NOR important)",
        "Keep open items here that you want to remember but have no current intention of scheduling.",
    ),
}


def today():
    """Return the notebook calendar date in ISO format for priority list headings."""
    return notebook_time().date().isoformat()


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
    and symlinks. Represent an absent Unplanned list with an empty buffer until saving.
    """
    for path in (PRIORITIES, UNPLANNED, DOMAINS):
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
    notes.setdefault(UNPLANNED, [])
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


def closed_rows(text):
    """Yield the ID and line of each checked item in a journal entry."""
    for _, line in unfenced_lines(text.splitlines()):
        match = ITEM_ROW.match(line)
        if match and match[2] != " ":
            yield match["key"], line


def read_closures():
    """Map each item closed in the journal to its latest day and checked line there."""
    return {
        key: (path, line)
        for _, path in pages()
        for _, _, _, text in parse(path.read_text())
        for key, line in closed_rows(text)
    }


def group(records, closed):
    """Index one priority row and all domain copies per ID.

    An open item needs both sides. A checked item waiting to be closed may have lost
    its domain copies, and a closed one may keep checked copies. Reject missing IDs,
    duplicate priority entries and anything else present on only one side.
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
        if key not in closed:
            raise ValueError(
                f"{domains[key][0].location()}: {key} missing from priorities/"
            )
        for ref in domains[key]:
            if not ref.checked:
                raise ValueError(
                    f"{ref.location()}: {key} is closed; use reopen to reopen it"
                )
    for key in sorted(indexed.keys() - domains.keys()):
        if not indexed[key].checked:
            raise ValueError(
                f"{indexed[key].location()}: {key} has no maintained reference under domains/"
            )
    return indexed, domains


def refresh_links(notes, indexed, domains, closed, moves=None):
    """Repair reciprocal links in place, accounting for planned priority moves.

    Point each domain copy at the list holding the item, or at the journal day that
    closed it. Repair an invalid priority destination only when the domain choice is
    unambiguous.
    """
    for key, row in indexed.items():
        choices = {item_link(key, row.path, ref.path) for ref in domains.get(key, ())}
        if row.link not in choices and len(choices) == 1:
            prefix, _, suffix = notes[row.path][row.number].rpartition(row.link)
            notes[row.path][row.number] = prefix + next(iter(choices)) + suffix
    for key, refs in domains.items():
        if key in indexed:
            source = indexed[key].path
            target = (moves or {}).get(source, source)
        else:
            target = closed[key][0]
        for ref in refs:
            link = item_link(key, ref.path, target)
            if ref.link != link:
                lines = notes[ref.path]
                prefix, _, suffix = lines[ref.number].rpartition(ref.link)
                lines[ref.number] = prefix + link + suffix


def link_target(link, source):
    """Resolve the note an item link opens from the note containing it."""
    dest = unquote(LINK.search(link)[2].strip("<>"))
    return Path(os.path.normpath(source.parent / dest))


def validate(notes, closed=None):
    """Return the priority index after checking coverage, links and completion.

    An open priority entry must point to one of its domain copies. A checked one waits
    for the turn to finish and only needs an existing domain note. All copies must
    agree on checkbox state. Copies of a closed item link to the journal day.
    """
    closed = read_closures() if closed is None else closed
    indexed, domains = group(entries(notes), closed)
    errors = []
    for key, row in indexed.items():
        refs = domains.get(key, [])
        if row.checked and not refs:
            target = link_target(row.link, row.path)
            if target not in notes or not target.is_relative_to(DOMAINS):
                errors.append(
                    f"{row.location()}: {key} must link to an existing domain note"
                )
        elif row.link not in {item_link(key, row.path, ref.path) for ref in refs}:
            errors.append(
                f"{row.location()}: {key} must link to a domain note containing it"
            )
        for ref in refs:
            if ref.checked != row.checked:
                errors.append(
                    f"{key}: {ref.location()} and {row.location()} have different checkbox states"
                )
    for key, refs in domains.items():
        target = indexed[key].path if key in indexed else closed[key][0]
        for ref in refs:
            if ref.link != item_link(key, ref.path, target):
                errors.append(f"{ref.location()}: {key} must link to {target}")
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

    Append matching rows to Unplanned, keeping their checkbox state. Never reuse an ID
    that the journal mentions. Return new IDs mapped to their source notes for
    reporting after validation.
    """
    records = list(entries(notes))
    assigned = {}
    used = {row.key for row in records}
    for _, page in pages():
        used.update(re.findall(rf"\b[{ALPHABET}]{{5}}\b", page.read_text(), re.ASCII))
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
        lines[row.number] = f"{original} {item_link(key, row.path, UNPLANNED)}\n"
        text = relocate(original.lstrip(), row.path, UNPLANNED)
        notes[UNPLANNED].append(f"{text} {item_link(key, UNPLANNED, row.path)}\n")
    return assigned


def mark(notes, rows, state):
    """Set the checkbox state of the given entries in place."""
    for row in rows:
        lines = notes[row.path]
        lines[row.number] = BOX.sub(
            lambda m: m[1] + state + m[3], lines[row.number], count=1
        )


def reopen(notes, key, closed, note):
    """Uncheck an item, or restore a closed one to Unplanned from the journal.

    Reuse its remaining domain copies. Without one, add it at the end of the given
    note or the one its journal line links to. The journal keeps the record.
    """
    rows = [row for row in entries(notes) if row.key == key]
    if any(row.path.is_relative_to(PRIORITIES) for row in rows):
        if not any(row.checked for row in rows):
            raise ValueError(f"{key} is already open")
        mark(notes, rows, " ")
        return
    if key not in closed:
        raise ValueError(f"Unknown ID: {key}")
    page, line = closed[key]
    link = ITEM_ROW.match(line)["link"]
    line = BOX.sub(lambda m: m[1] + " " + m[3], line)
    if rows:
        mark(notes, rows, " ")
        homes = [row.path for row in rows]
        home = link_target(link, page)
        note = home if home in homes else homes[0]
    else:
        note = note or link_target(link, page)
        if note not in notes or not note.is_relative_to(DOMAINS):
            raise ValueError(f"{key}: name an existing domain note with --note")
        text = relocate(line, page, note).rpartition("[")[0]
        lines = notes[note]
        if lines:
            lines[-1] = lines[-1].rstrip("\n") + "\n"
            if not BOX.match(lines[-1]) and lines[-1].strip():
                lines.append("\n")
        lines.append(f"{text}{item_link(key, note, UNPLANNED)}\n")
        print(f"Restored {key} at the end of {note}")
    text = relocate(line, page, UNPLANNED).rpartition("[")[0]
    notes[UNPLANNED].append(f"{text}{item_link(key, UNPLANNED, note)}\n")


def update(notes, action, key, destination, closed=None):
    """Reconcile all item copies in memory and apply an optional move or reopen.

    A check in any copy checks the others. The item then waits in its list until the
    turn finishes. Only explicit reopening returns a closed ID to Unplanned. Prepend
    new batches in order, repair links and return new ID, domain and priority triples
    after validation.
    """
    closed = read_closures() if closed is None else closed
    # Append moves beyond these boundaries so existing row numbers stay valid
    # until every source row has been processed.
    original_lengths = {
        path: len(lines)
        for path, lines in notes.items()
        if path.is_relative_to(PRIORITIES)
    }
    if action == "move" and destination not in original_lengths:
        raise ValueError(
            "Move destination must be an existing Markdown list under priorities/"
        )
    if action == "reopen":
        reopen(notes, key, closed, destination)
    assigned = capture(notes)
    indexed, domains = group(entries(notes), closed)
    if action == "move" and key not in indexed:
        raise ValueError(f"{key} is closed" if key in closed else f"Unknown ID: {key}")
    for ident, row in indexed.items():
        copies = [row, *domains.get(ident, ())]
        if any(entry.checked for entry in copies):
            if action == "move" and ident == key:
                raise ValueError(f"{key} is checked; reopen it before moving it")
            mark(notes, copies, "x")
        elif action == "move" and ident == key and destination != row.path:
            line = notes[row.path][row.number]
            notes[row.path][row.number] = ""
            notes[destination].append(
                relocate(line.lstrip(), row.path, destination).rstrip("\n") + "\n"
            )
    for path, start in original_lengths.items():
        lines = notes[path]
        batch = lines[start:]
        del lines[start:]
        if path == UNPLANNED and (lines or batch):
            ensure_intro(path, lines)
        if batch and path == UNPLANNED:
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
    refresh_links(notes, *group(entries(notes), closed), closed)
    final_index = validate(notes, closed)
    return [(key, domain, final_index[key].path) for key, domain in assigned.items()]


def close(notes, page, closed, skip=()):
    """Take checked items out of the priority lists and return their journal lines.

    Run after a sync. Map each ID to its checked line, with links relative to the
    journal page and any indented detail below it. Point remaining domain copies at
    that page. Leave items that skip rejects, given their ID and line.
    """
    indexed, _ = group(entries(notes), closed)
    rows = {}
    for key, row in indexed.items():
        lines = notes[row.path]
        if not row.checked or (skip and skip(key, lines[row.number])):
            continue
        indent = len(lines[row.number]) - len(lines[row.number].lstrip())

        def nested(number, lines=lines, indent=indent):
            """Tell whether a line belongs under this checkbox."""
            if number >= len(lines) or not lines[number].strip():
                return False
            return len(lines[number]) - len(lines[number].lstrip()) > indent

        end = row.number + 1
        while nested(end) and not BOX.match(lines[end]):
            end += 1
        rows[key] = "".join(
            relocate(line[indent:], row.path, page) for line in lines[row.number : end]
        ).rstrip()
        lines[row.number : end] = [""] * (end - row.number)
        # Items nested below stay in the list at the level of the closed one.
        if nested(end):
            shift = len(lines[end]) - len(lines[end].lstrip()) - indent
            while nested(end):
                lines[end] = lines[end][:indent] + lines[end][indent + shift :]
                end += 1
        closed[key] = (page, rows[key].splitlines()[0])
    for lines in notes.values():
        if "" in lines:
            prune_emptied_sections(lines)
    refresh_links(notes, *group(entries(notes), closed), closed)
    validate(notes, closed)
    return rows


def write_note(path, content):
    """Replace a note via a temporary file in its directory, or unlink it for None.

    Create a missing parent folder. Retain the existing mode when replacing a file and
    clean up the temporary path even if replacement fails.
    """
    if content is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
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
    """Move the contents of the Eisenhower folder into a unique timestamped folder and reset lists.

    Everything inside moves, including Unplanned and subfolders, and nothing else in
    priorities does. Unplanned is not recreated, because sync adds it when needed.
    Files under a references folder keep their contents unchanged. Rebase relative symlinks and
    Markdown links, keeping item backlinks with their saved rows. Validate that the ID
    set survived and undo completed file operations on handled I/O or validation errors.
    """
    before = validate(notes)
    if SET_ASIDE.is_symlink():
        raise ValueError(f"Unexpected symlink: {SET_ASIDE}")
    matrix = PRIORITIES / "eisenhower"
    if matrix.is_symlink():
        raise ValueError(f"Unexpected symlink: {matrix}")
    reset_lists = [
        path for path in LISTS if path.parent == matrix and path != UNPLANNED
    ]
    moment = notebook_time()
    while True:
        folder = SET_ASIDE / moment.strftime("%Y-%m-%d-%H%M%S")
        if not os.path.lexists(folder):
            break
        moment += timedelta(seconds=1)
    # Map every path inside the folder so links can follow individual files.
    moves = {
        path: folder / path.relative_to(matrix)
        for path in [matrix, *sorted(matrix.rglob("*"))]
    }
    from material import link_edits, rewrite

    incoming = [
        (path, old, new)
        for path, old, new in link_edits(moves, retained=[matrix, *reset_lists])
        if path not in moves.values()
    ]
    # Ordinary links to the folder and reset lists stay active. Item links follow the saved rows.
    changes = {path: (old, new) for path, old, new in incoming}
    originals = {
        p: "".join(lines) for p, lines in notes.items() if p.is_relative_to(DOMAINS)
    }
    for path, (old, new) in changes.items():
        if path in originals:
            if old != originals[path]:
                raise ValueError(f"{path} changed during set aside")
            notes[path] = new.splitlines(keepends=True)
    closed = read_closures()
    refresh_links(notes, *group(entries(notes), closed), closed, moves=moves)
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
        if (
            path.is_file()
            and path.suffix.lower() == ".md"
            and "references" not in path.parts
        ):
            content = path.read_bytes()
            updated = rewrite(content.decode("utf-8"), path, target, moves)
            if updated.encode() != content:
                originals[path] = content
                rewrites[path] = updated
    SET_ASIDE.mkdir(exist_ok=True)
    existed = matrix.is_dir()
    matrix.mkdir(exist_ok=True)
    moved = False
    created = []
    try:
        # Renaming the folder puts its contents directly in the dated folder.
        matrix.rename(folder)
        moved = True
        for path, (_, destination) in symlinks.items():
            moves[path].unlink()
            moves[path].symlink_to(destination)
        for path, updated in rewrites.items():
            write_note(moves[path], updated)
        matrix.mkdir()
        for path in reset_lists:
            lines = []
            ensure_intro(path, lines)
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
        if moved:
            if matrix.is_dir():
                matrix.rmdir()
            folder.rename(matrix)
        for path, (destination, _) in symlinks.items():
            path.unlink(missing_ok=True)
            path.symlink_to(destination)
        for path, content in originals.items():
            path.write_bytes(content)
        if not existed:
            matrix.rmdir()
        raise
    print(f"Saved priorities in {folder}.")


def planned_changes(notes, originals):
    """Return changed paths with their new text, or None for an emptied Unplanned.

    Preserve custom text in Unplanned and refuse to edit references.
    """
    contents = {path: "".join(lines) for path, lines in notes.items()}
    lines = notes[UNPLANNED]
    # A generated list contains only its intro and dated headings.
    title, purpose = LISTS[UNPLANNED]
    if not any(BOX.match(line) for line in lines) and not any(
        line.strip() not in ("", f"# {title}", purpose)
        and not re.fullmatch(r"## \d{4}-\d{2}-\d{2}", line.strip())
        for line in lines
    ):
        contents[UNPLANNED] = None
    changes = {
        path: value for path, value in contents.items() if value != originals[path]
    }
    for path in changes:
        if "references" in path.parts:
            raise ValueError(f"{path}: sync would edit an external source")
    return changes


def save_changes(notes, originals):
    """Persist changed buffers after checking their originals against disk.

    Restore earlier writes on an I/O failure.
    """
    changes = planned_changes(notes, originals)
    for path in changes:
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


def original_text(notes):
    """Return each note as loaded, with None for an Unplanned list not on disk."""
    return {
        path: "".join(lines) if path.exists() else None for path, lines in notes.items()
    }


@contextmanager
def locked():
    """Hold this checkout's item lock, which SQLite releases even after a crash."""
    cache = Path(".cache")
    cache.mkdir(exist_ok=True)
    with closing(sqlite3.connect(cache / "items.sqlite", timeout=60)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        yield


def report_waiting(notes):
    """Say how many checked items the next finish will record in the journal."""
    waiting = [
        row.key
        for row in entries(notes)
        if row.checked and row.path.is_relative_to(PRIORITIES)
    ]
    if waiting:
        print("Checked and waiting for the turn to finish:", ", ".join(waiting))


def main():
    """Run one item operation under an exclusive checkout-local lock.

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
        if action == "reopen":
            sub.add_argument(
                "--note",
                dest="destination",
                type=Path,
                help="domain note for an item without a copy there",
            )
    args = parser.parse_args()
    os.chdir(ROOT)
    with locked():
        notes = read_notes()
        if args.action == "check":
            indexed = validate(notes)
            if UNPLANNED.exists():
                lines = notes[UNPLANNED].copy()
                ensure_intro(UNPLANNED, lines)
                if lines != notes[UNPLANNED]:
                    raise ValueError(
                        f"{UNPLANNED} needs a title and purpose paragraph; run sync"
                    )
            print(f"{len(indexed)} item IDs checked.")
            report_waiting(notes)
            return
        if args.action == "set-aside":
            set_aside(notes)
            return
        originals = original_text(notes)
        assigned = update(
            notes,
            args.action,
            getattr(args, "id", None),
            getattr(args, "destination", None),
        )
        save_changes(notes, originals)
        for key, domain, priority in assigned:
            print(f"New item {key} | {domain} | {priority}")
        report_waiting(notes)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(str(error))
