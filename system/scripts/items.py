"""Maintain reciprocal item links between priority lists and domain notes.

Check validates the current index. Sync reconciles in-memory rows before saving. AI
or the user moves and reopens items by hand, and sync repairs the links afterwards.
New-id prints unused IDs for items that AI writes straight into a chosen list. Checked
items wait in their list until turn.py records them in the journal. Set-aside joins the
Eisenhower lists into one dated file while retaining item IDs and creates fresh lists.
"""

import argparse
import os
import re
import secrets
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

if __package__:
    from . import locks
    from .notebook import CONTENT, notebook_time, pages, parse, unfenced_lines
else:
    import locks
    from notebook import CONTENT, notebook_time, pages, parse, unfenced_lines

ROOT = Path(__file__).resolve().parents[2]
PRIORITIES = CONTENT / "priorities"
DOMAINS = CONTENT / "domains"
CURRENT = PRIORITIES / "current-view"
UNPLANNED = CURRENT / "UNPLANNED.md"
SET_ASIDE = PRIORITIES / "set-aside"
LISTS = {
    UNPLANNED: (
        "Unplanned",
        "New and reopened items wait here until you choose where they belong.",
    ),
    CURRENT / "do-today.md": (
        "Do today (important AND urgent)",
        "Use this list for important, time-sensitive items you intend to act on next.",
    ),
    CURRENT / "important.md": (
        "Important (but NOT urgent)",
        "Keep items here that matter to you and deserve planned time even without an immediate deadline.",
    ),
    CURRENT / "urgent.md": (
        "Urgent (but NOT important)",
        "Keep items here that need attention soon because a deadline or consequence is approaching.",
    ),
    CURRENT / "will-not-do.md": (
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
FINAL_LINK = (
    r".*(?<![!\\])(?P<link>\[(?P<key>[" + ALPHABET + r"]{5})\]\([^\s)]+\))[ \t]*\Z"
)
ITEM_ROW = re.compile(BOX_PREFIX + FINAL_LINK)
# The journal lists closed items under these labels. Only completed ones have a box.
CLOSED = "**Closed**"
LET_GO = "**Let go**"
CLOSED_ROW = re.compile(
    r"^- (?P<box>\[[xX]\] )?(?P<reopened>\*\*Reopened on )?" + FINAL_LINK
)
# Match inline code first, so sample links inside it are left alone. A link to another
# site is deliberate, such as one to an old version of a list.
ID_LINK = re.compile(
    r"(?P<code>`+).*?(?P=code)|(?<![!\\])\[(?P<key>["
    + ALPHABET
    + r"]{5})\]\((?!\w+:)[^\s)]+\)"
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
    """Yield the ID of each item a journal entry closed and whether it still counts.

    A line marked as reopened is history. Without a checkbox, a line only counts below
    one of the two labels, because any other bullet may end with a link to an item.
    """
    listed = False
    for _, line in unfenced_lines(text.splitlines()):
        if line.strip() in (CLOSED, LET_GO):
            listed = True
        elif line.strip() and not line.startswith(("- ", " ", "\t")):
            listed = False
        elif (match := CLOSED_ROW.match(line)) and (listed or match["box"]):
            yield match["key"], not match["reopened"]


def read_closures():
    """Map each item closed in the journal to the latest page that closed it.

    Leave out lines marked as reopened.
    """
    return {
        key: path
        for _, path in pages()
        for _, _, _, text in parse(path.read_text())
        for key, current in closed_rows(text)
        if current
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
                f"{domains[key][0].location()}: {key} missing from {PRIORITIES.as_posix()}/"
            )
        for ref in domains[key]:
            if not ref.checked:
                raise ValueError(
                    f"{ref.location()}: {key} is closed; to reopen it, also add it to a priority list"
                )
    for key in sorted(indexed.keys() - domains.keys()):
        if not indexed[key].checked:
            raise ValueError(
                f"{indexed[key].location()}: {key} has no maintained reference under {DOMAINS.as_posix()}/"
            )
    return indexed, domains


def link_target(link, source):
    """Resolve the note an item link opens from the note containing it."""
    dest = unquote(LINK.search(link)[2].strip("<>"))
    return Path(os.path.normpath(source.parent / dest))


def expected_links(notes, indexed, domains, closed, moves=None):
    """Yield each note's path and lines with the note every known ID should open there.

    In a domain note, an ID opens the list holding the item or the journal day that
    closed it. In a priority list, it opens the domain note that the item's own entry
    links to. After closing, that is a domain note that still has the item's checkbox,
    or else the journal day. Leave out external sources.
    """
    moves = moves or {}
    lists = closed | {
        key: moves.get(row.path, row.path) for key, row in indexed.items()
    }
    subjects = (
        closed
        | {key: refs[0].path for key, refs in domains.items()}
        | {key: link_target(row.link, row.path) for key, row in indexed.items()}
    )
    for path, lines in notes.items():
        if "references" not in path.parts:
            yield path, lines, lists if path.is_relative_to(DOMAINS) else subjects


def refresh_links(notes, indexed, domains, closed, moves=None):
    """Repair item links in place, accounting for planned priority moves.

    Cover links in the text as well as those at the end of a checkbox. Repair an invalid
    destination of a priority entry only when the domain choice is unambiguous.
    """
    for key, row in indexed.items():
        choices = {item_link(key, row.path, ref.path) for ref in domains.get(key, ())}
        if row.link not in choices and len(choices) == 1:
            (link,) = choices
            prefix, _, suffix = notes[row.path][row.number].rpartition(row.link)
            notes[row.path][row.number] = prefix + link + suffix
            row.link = link
    for path, lines, targets in expected_links(notes, indexed, domains, closed, moves):

        def refresh(match, path=path, targets=targets):
            """Return the ID link with its current destination, or anything else as is."""
            key = match["key"]
            return item_link(key, path, targets[key]) if key in targets else match[0]

        for number, line in list(unfenced_lines(lines)):
            lines[number] = ID_LINK.sub(refresh, line)


def validate(notes, closed=None):
    """Return the priority index after checking coverage, links and completion.

    An open priority entry must point to one of its domain copies. A checked one waits
    for the turn to finish and only needs an existing domain note. All copies must
    agree on checkbox state. Every ID link, also in the middle of a text, opens the note
    that expected_links names. Skip links whose label is not a known ID. An item in a
    priority list must not look closed in the journal.
    """
    closed = read_closures() if closed is None else closed
    indexed, domains = group(entries(notes), closed)
    errors = []
    for key, row in indexed.items():
        if key in closed:
            errors.append(
                f"{closed[key]}: {key} is open again in {row.path}; "
                "mark its line in the journal as reopened"
            )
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
        target = indexed[key].path if key in indexed else closed[key]
        for ref in refs:
            if ref.link != item_link(key, ref.path, target):
                errors.append(f"{ref.location()}: {key} must link to {target}")
    for path, lines, targets in expected_links(notes, indexed, domains, closed):
        for number, line in unfenced_lines(lines):
            for match in ID_LINK.finditer(line):
                key = match["key"]
                target = targets.get(key)
                if target and match[0] != item_link(key, path, target):
                    errors.append(f"{path}:{number + 1}: {key} must link to {target}")
    if errors:
        # A wrong link at the end of a checkbox is found twice.
        raise ValueError("\n".join(dict.fromkeys(errors)))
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


def used_ids(notes):
    """Collect the IDs of all items in the notes and every ID the journal mentions."""
    used = {row.key for row in entries(notes)}
    for _, page in pages():
        used.update(re.findall(rf"\b[{ALPHABET}]{{5}}\b", page.read_text(), re.ASCII))
    return used


def new_id(used):
    """Pick a random ID that is not in use and add it to the used ones."""
    while True:
        key = "".join(secrets.choice(ALPHABET) for _ in range(5))
        if key not in used:
            used.add(key)
            return key


def capture(notes):
    """Assign unused five-character IDs to unlinked domain tasks in memory.

    Append matching rows to Unplanned, keeping their checkbox state. Indent a row below
    its parent only if the parent is new too, since any other parent may be in another
    list. Never reuse an ID that the journal mentions. Return new IDs mapped to their
    source notes for reporting after validation.
    """
    records = list(entries(notes))
    assigned = {}
    # New items that may contain the next row, outermost first, with where each one ends.
    parents = []
    used = used_ids(notes)
    for row in records:
        if row.key or row.path.is_relative_to(PRIORITIES):
            continue
        key = new_id(used)
        assigned[key] = row.path
        lines = notes[row.path]
        while parents and (row.path != parents[-1][0] or row.number >= parents[-1][1]):
            parents.pop()
        indent = "    " * len(parents)
        parents.append((row.path, block_end(lines, row.number)))
        original = lines[row.number].rstrip()
        lines[row.number] = f"{original} {item_link(key, row.path, UNPLANNED)}\n"
        text = relocate(original.lstrip(), row.path, UNPLANNED)
        notes[UNPLANNED].append(
            f"{indent}{text} {item_link(key, UNPLANNED, row.path)}\n"
        )
    return assigned


def mark(notes, rows, state):
    """Set the checkbox state of the given entries in place."""
    for row in rows:
        lines = notes[row.path]
        lines[row.number] = BOX.sub(
            lambda m: m[1] + state + m[3], lines[row.number], count=1
        )


def update(notes, closed=None):
    """Reconcile all item copies in memory after edits to the notes.

    A check in any copy checks the others. The item then waits in its list until the
    turn finishes. Prepend new batches to Unplanned in order, repair links and return
    new ID, domain and priority triples after validation.
    """
    closed = read_closures() if closed is None else closed
    # Capture appends new rows here so existing row numbers stay valid until then.
    lines = notes[UNPLANNED]
    start = len(lines)
    assigned = capture(notes)
    indexed, domains = group(entries(notes), closed)
    for ident, row in indexed.items():
        copies = [row, *domains.get(ident, ())]
        if any(entry.checked for entry in copies):
            mark(notes, copies, "x")
    batch = lines[start:]
    del lines[start:]
    if lines or batch:
        ensure_intro(UNPLANNED, lines)
    if batch:
        heading = f"## {today()}\n"
        if heading in lines:
            pos = lines.index(heading) + 1
            while pos < len(lines) and not lines[pos].strip():
                pos += 1
            insert_batch(lines, pos, batch)
        else:
            prepend_batch(lines, [heading, "\n", *batch])
    refresh_links(notes, *group(entries(notes), closed), closed)
    final_index = validate(notes, closed)
    return [(key, domain, final_index[key].path) for key, domain in assigned.items()]


def depth(line):
    """Count the characters a line is indented by."""
    return len(line) - len(line.lstrip())


def block_end(lines, start):
    """Return the position after everything indented below a list item.

    Blank lines belong to the item only if more of its text follows them.
    """
    end = start + 1
    for number in range(end, len(lines)):
        if lines[number].strip():
            if depth(lines[number]) <= depth(lines[start]):
                break
            end = number + 1
    return end


def close(notes, page, closed, skip=()):
    """Take checked items out of the priority lists and return their journal lines.

    Run after a sync. Map each ID to its checked line, with links relative to the
    journal page and everything indented below it. Open items nested there stay in the
    list. Point remaining domain copies at that page. Leave items that skip rejects,
    given their ID and line.
    """
    indexed, _ = group(entries(notes), closed)
    rows = {}
    for key, row in indexed.items():
        lines = notes[row.path]
        if not row.checked or (skip and skip(key, lines[row.number])):
            continue
        end = block_end(lines, row.number)
        indent = depth(lines[row.number])
        block = lines[row.number + 1 : end]
        prose = dict(unfenced_lines(block))
        # Items nested below stay in the list, with their details, at the level of the
        # closed one. Map each of their lines to the extra indentation to remove.
        kept = {}
        for number, line in prose.items():
            if BOX.match(line) and number not in kept:
                extra = depth(line) - indent
                kept |= dict.fromkeys(range(number, block_end(block, number)), extra)
        # A code block keeps its text, including any sample links.
        details = [
            relocate(line[indent:], row.path, page)
            if number in prose
            else line[indent:]
            for number, line in enumerate(block)
            if number not in kept
        ]
        first = relocate(lines[row.number][indent:], row.path, page)
        rows[key] = "".join([first, *(line or "\n" for line in details)]).rstrip()
        # Empty strings keep the line numbers of the remaining items valid.
        lines[row.number : end] = [
            "",
            *(
                (line[:indent] + line[indent + kept[number] :] or "\n")
                if number in kept
                else ""
                for number, line in enumerate(block)
            ),
        ]
        closed[key] = page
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


def require_committed(*folders):
    """Refuse to continue if any of the folders has edits that Git can't restore."""
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", *folders],
        capture_output=True,
        check=False,
        text=True,
    )
    if status.returncode:
        raise ValueError(f"Could not check for uncommitted edits: {status.stderr}")
    if status.stdout:
        raise ValueError(f"Commit these edits first:\n{status.stdout.rstrip()}")


def lists_to_join(matrix, subfolders, leave_others):
    """Return the Markdown files to set aside in their final order.

    Stop on subfolders and on files that cannot be joined, unless the user has chosen
    what to do with them. External sources and symlinks cannot be joined. Ignore hidden
    files, such as those an operating system adds.
    """
    visible = [
        path
        for path in sorted(matrix.rglob("*"))
        if not any(part.startswith(".") for part in path.relative_to(matrix).parts)
    ]
    folders = [path for path in visible if path.is_dir() and not path.is_symlink()]
    files = [
        path
        for path in visible
        if path not in folders and (subfolders != "leave" or path.parent == matrix)
    ]
    joined = [
        path
        for path in files
        if path.suffix.lower() == ".md"
        and not path.is_symlink()
        and "references" not in path.parts
    ]
    others = [path for path in files if path not in joined]
    problems = []
    if others and not leave_others:
        problems.append(("Files that cannot be joined", others))
    if folders and not subfolders:
        problems.append(("Subfolders", folders))
    if problems:
        raise ValueError(
            "Nothing was set aside. Ask the user what to do.\n"
            + "\n".join(
                f"{label}: {', '.join(map(str, paths))}" for label, paths in problems
            )
        )
    if not joined:
        raise ValueError(f"No lists to set aside in {matrix}.")
    order = [*(path for path in LISTS if path != UNPLANNED), UNPLANNED]
    return sorted(
        joined,
        key=lambda path: (order.index(path) if path in order else len(order), path),
    )


def set_aside(notes, subfolders=None, leave_others=False):
    """Join the Eisenhower lists into one dated file and start fresh ones.

    Each list follows a heading with its original path. Unplanned is not recreated,
    because sync adds it when needed. This only handles a normal run. It requires a
    committed starting point and stops on any problem, so that AI can repair the rest.
    """
    before = validate(notes)
    require_committed(PRIORITIES, DOMAINS)
    joined = lists_to_join(CURRENT, subfolders, leave_others)
    moment = notebook_time()
    target = SET_ASIDE / f"{moment:%Y-%m-%d-%H%M%S}.md"
    if target.exists():
        raise ValueError(f"{target} already exists. Try again.")
    moves = dict.fromkeys(joined, target)
    fresh = [path for path in LISTS if path != UNPLANNED]
    from material import link_edits, rewrite

    parts = [f"# Set aside on {moment:%Y-%m-%d} at {moment:%H:%M:%S}"]
    for path in joined:
        text = rewrite(path.read_text(), path, target, moves).strip("\n")
        parts += ["---", f"`{path.as_posix()}`", "---", *([text] if text else [])]
    changes = {target: "\n\n".join(parts) + "\n"}
    # Ordinary links to the four standard lists stay active. Item links follow the saved rows.
    for path, _, new in link_edits(moves, retained=fresh):
        if path != target:
            changes[path] = new
            if path in notes:
                notes[path] = new.splitlines(keepends=True)
    originals = {path: "".join(lines) for path, lines in notes.items()}
    closed = read_closures()
    refresh_links(notes, *group(entries(notes), closed), closed, moves=moves)
    for path, old in originals.items():
        text = "".join(notes[path])
        if path.is_relative_to(DOMAINS) and text != old:
            changes[path] = text
    for path in fresh:
        lines = []
        ensure_intro(path, lines)
        changes[path] = "".join(lines)
    try:
        for path, text in changes.items():
            write_note(path, text)
        for path in joined:
            if path not in fresh:
                path.unlink()
        if subfolders == "join":
            for folder in sorted({path.parent for path in joined}, reverse=True):
                while folder.exists() and not any(folder.iterdir()):
                    folder.rmdir()
                    folder = folder.parent
        after = validate(read_notes())
        if before.keys() != after.keys():
            lost = ", ".join(sorted(before.keys() ^ after.keys()))
            raise ValueError(f"These item IDs went missing or appeared: {lost}")
    except (OSError, ValueError) as error:
        raise ValueError(
            f"Set aside stopped after it began changing files: {error}"
        ) from error
    print(f"Saved {len(joined)} lists in {target}.")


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
    """Let one script at a time change the items in this checkout."""
    cache = Path(".cache")
    cache.mkdir(exist_ok=True)
    with locks.locked(
        cache / "items.sqlite",
        wait=60,
        busy="Another script has been changing items in this checkout for a minute. "
        "Wait for it to finish, then retry.",
    ):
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

    Check and new-id leave the notes unchanged. Set-aside writes its own files.
    Other actions save reconciled buffers before printing newly assigned IDs.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "sync"):
        actions.add_parser(action)
    aside = actions.add_parser("set-aside")
    aside.add_argument(
        "--subfolders",
        choices=("leave", "join"),
        help="leave subfolders untouched or also join the lists in them",
    )
    aside.add_argument(
        "--leave-other-files",
        action="store_true",
        help="leave files that cannot be joined untouched",
    )
    ids = actions.add_parser("new-id")
    ids.add_argument("count", type=int, nargs="?", default=1, help="how many to print")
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
        if args.action == "new-id":
            used = used_ids(notes)
            for _ in range(args.count):
                print(new_id(used))
            return
        if args.action == "set-aside":
            set_aside(notes, args.subfolders, args.leave_other_files)
            return
        originals = original_text(notes)
        assigned = update(notes)
        save_changes(notes, originals)
        for key, domain, priority in assigned:
            print(f"New item {key} | {domain} | {priority}")
        report_waiting(notes)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
