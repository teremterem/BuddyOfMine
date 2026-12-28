"""Place named material and repair relative links outside backstage.

Archive, consume and reference actions choose different destinations. Plan link
changes before moving the source and check the resulting tree afterwards.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from items import DOMAINS, ROOT, today, write_note
from notebook import BACKSTAGE, CONTENT, is_private
from parallel import report_status


def public_notes():
    """Yield Markdown paths outside backstage eligible for automatic link repair.

    Prune private, hidden and reference directories during traversal and skip symlinks
    so a move cannot redirect edits through an alias.
    """
    for base, dirs, files in os.walk("."):
        base = Path(base)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in {"backstage", "references"}
            and not (base / d).is_symlink()
        ]
        for name in files:
            path = base / name
            if (
                path.suffix == ".md"
                and not name.startswith(".")
                and not path.is_symlink()
            ):
                yield path


def mapped(path, moves):
    """Translate a path using the most specific matching move.

    Preserve the suffix below a moved directory and return unmatched paths unchanged.
    """
    for parent in (path, *path.parents):
        if parent in moves:
            return moves[parent] / path.relative_to(parent)
    return path


# Preserve code examples verbatim when rewriting prose.
TOKENS = re.compile(
    r"(?m)^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[^\n]*\n[\s\S]*?^[ \t]*(?P=fence)[`~]*[ \t]*$"
    r"|(?P<ticks>`+)[^\n]*?(?P=ticks)|\]\((?P<dest><[^>\n]+>|[^\s)]+)"
)


def rewrite(content, source, target, moves):
    """Rebase local prose links when a note or its destinations move.

    Resolve paths relative to the original note and emit them relative to its new
    location. Leave code spans and fenced examples intact.
    """

    def replace(match):
        """Rewrite one relative destination while preserving query and fragment.

        Decode the path before mapping it, then encode the new path and retain a
        trailing slash for directory links.
        """
        dest = match["dest"]
        if not dest:
            return match[0]
        url = urlsplit(dest.strip("<>"))
        if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
            return match[0]
        old = Path(os.path.normpath(source.parent / unquote(url.path)))
        new = mapped(old, moves)
        if new == old and source.parent == target.parent:
            return match[0]
        path = os.path.relpath(new, target.parent)
        if url.path.endswith("/"):
            path += "/"
        return "](" + url._replace(path=quote(path, safe="/")).geturl()

    return TOKENS.sub(replace, content)


def link_edits(moves, retained=()):
    """Plan changed notes as triples of final path, original text and revised text.

    Stationary notes can keep pointing at retained originals. Moved notes use the full
    mapping so links among copies follow the new layout.
    """
    edits = []
    for source in public_notes():
        target = mapped(source, moves)
        if is_private(target) or "references" in target.parts:
            continue
        mapping = (
            moves
            if target != source
            else {a: b for a, b in moves.items() if a not in retained}
        )
        content = source.read_bytes().decode()
        updated = rewrite(content, source, target, mapping)
        if content != updated:
            edits.append((target, content, updated))
    return edits


def safe(path):
    """Return a repository-relative path after checking each component.

    Reject hidden or parent components, symlinks and alternate capitalization of the
    private root. The destination need not exist yet.
    """
    if (
        path.is_absolute()
        or not path.parts
        or any(p.startswith(".") for p in path.parts)
    ):
        raise ValueError(
            "Use an exact repository-relative path without hidden or parent components."
        )
    if is_private(Path(str(path).lower())) and not is_private(path):
        raise ValueError(f"Use the exact private folder name: {BACKSTAGE.as_posix()}")
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Select a path without symlink components.")
    return path


def place(action, source, folder):
    """Move the selected source, repair affected notes and validate links.

    Leave dated private inputs and existing references in place when consuming them.
    Reject collisions and overlapping moves. On handled failures restore saved notes
    in reverse order and move the source back.
    """
    source = safe(source)
    private = is_private(source)
    if not source.exists():
        raise ValueError("Named source does not exist.")
    if source.is_dir() and (action != "archive" or private):
        raise ValueError("This operation requires one named file.")
    day = today().replace("-", "/")
    if action == "reference":
        if (
            folder is None
            or "references" not in safe(folder).parts
            or is_private(folder)
        ):
            raise ValueError("Choose the intended references folder outside backstage.")
        target = folder / source.name
    elif action == "consume":
        if (not private and "references" in source.parts) or (
            private
            and re.match(
                rf"^{BACKSTAGE.as_posix()}/\d{{4}}/\d{{2}}/\d{{2}}/", source.as_posix()
            )
        ):
            print("Read named source in place:", source)
            return
        target = BACKSTAGE / day / source.name
    else:
        target = (
            BACKSTAGE / day / source.name
            if private
            else Path("archive")
            / day
            / next(
                (
                    source.relative_to(root)
                    for root in (DOMAINS, CONTENT)
                    if source.is_relative_to(root)
                ),
                source,
            )
        )
    safe(target)
    if target == source:
        print("Already placed:", target)
        return
    if (
        os.path.lexists(target)
        or target.is_relative_to(source)
        or BACKSTAGE.is_relative_to(source)
        or source == DOMAINS
    ):
        report_status("placement", "decision", reason="Collision or overlapping paths")
        raise ValueError("Destination collision or overlapping paths.")
    edits = link_edits({source: target})
    target.parent.mkdir(parents=True, exist_ok=True)
    source.rename(target)
    report_status("placement", "moved", reason="Link verification pending")
    saved = []
    try:
        for path, original, updated in edits:
            if path.read_bytes().decode() != original:
                raise ValueError("A note changed during link repair.")
            write_note(path, updated)
            saved.append((path, original))
        subprocess.run([sys.executable, "system/scripts/check-links.py"], check=True)
    except OSError, ValueError, subprocess.CalledProcessError:
        for path, original in reversed(saved):
            write_note(path, original)
        target.rename(source)
        report_status("placement", "restored", reason="Verification failed")
        raise
    report_status("placement", "verified")
    print("Placed", target, "and repaired links in", len(saved), "notes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("archive", "consume", "reference"):
        sub = commands.add_parser(name)
        sub.add_argument("source", type=Path)
        if name == "reference":
            sub.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.chdir(ROOT)
    try:
        place(args.action, args.source, getattr(args, "folder", None))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
