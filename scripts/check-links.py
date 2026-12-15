"""Validate local Markdown destinations and item consistency in a public tree.

Run against the working checkout or a staged snapshot. Skip private targets and
external URLs, and allow source material under references as a destination without
enforcing repository conventions inside it.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def prose(content):
    """Strip recognized fenced and inline code before matching links.

    The result is for scanning only. Removing code examples keeps sample links and
    wikilinks out of the diagnostics.
    """
    content = re.sub(r"(?ms)^(`{3,}|~{3,})[^\n]*\n.*?^\1[^\n]*$", "", content)
    return re.sub(r"(`+).*?\1", "", content)


def main(root=ROOT):
    """Print all link violations and return true if links or item checks fail.

    Collect public directories and notes first so folder links and Markdown extensions
    can be checked separately. Run the item checker from the same tree even when link
    errors were found.
    """
    notes = {}
    public_directories = set()
    for directory, folders, files in os.walk(root, followlinks=False):
        public_directories.add(Path(directory))
        folders[:] = [
            name
            for name in folders
            if name not in {"40-BACKSTAGE", "node_modules"}
            and not name.startswith(".")
            and not (Path(directory) / name).is_symlink()
        ]
        for name in files:
            path = Path(directory) / name
            if path.suffix == ".md" and not path.is_symlink():
                notes[path] = prose(path.read_text())

    errors = []
    checked = 0
    private_skipped = 0
    for source, content in notes.items():
        label = source.relative_to(root)
        if "references" in label.parts:
            continue  # External sources retain links from their original context.
        if re.search(r"\[\[[^\]]+\]\]", content):
            errors.append(f"{label}: use Markdown links, not wikilinks")
        for match in re.finditer(
            r"\[(?:\\.|[^\]\\])*\]\((<[^>]*>|[^\s)]*)(?:\s+\"[^\"]*\")?\)", content
        ):
            destination = match.group(1).removeprefix("<").removesuffix(">")
            url = urlsplit(destination)
            if url.scheme or url.netloc:
                continue  # External links are not network-validated.
            checked += 1
            name = unquote(url.path)
            target = Path(os.path.abspath(source.parent / name)) if name else source
            try:
                relative = target.relative_to(root)
            except ValueError:
                errors.append(f"{label}: destination leaves repository: {destination}")
                continue
            if "40-BACKSTAGE" in relative.parts:
                checked -= 1
                private_skipped += 1
                continue  # Never stat, resolve, or open private targets.
            if any(part.startswith(".") for part in relative.parts):
                errors.append(
                    f"{label}: hidden destination is not checked: {destination}"
                )
                continue
            if relative.parts[:1] == ("10-ARCHIVE",) and label.parts[0] not in {
                "10-ARCHIVE",
                "journal",
                "manual-changes",
            }:
                errors.append(
                    f"{label}: active document links to the archive: {destination}"
                )
            if name.startswith("/"):
                errors.append(
                    f"{label}: use a file-relative destination: {destination}"
                )
            if url.fragment:
                errors.append(
                    f"{label}: unverified cross-renderer section fragment: {destination}"
                )
            if name.endswith("/"):
                if target not in public_directories:
                    errors.append(f"{label}: missing public folder: {destination}")
                continue
            if target not in notes and (
                target.suffix == ".md" or not target.suffix or not target.is_file()
            ):
                errors.append(
                    f"{label}: missing target or .md extension: {destination}"
                )
    for error in errors:
        print(error)
    print(
        f"{len(notes)} public notes; {checked} links checked; "
        f"{private_skipped} private references skipped; {len(errors)} errors."
    )
    sys.stdout.flush()
    item_status = subprocess.call(
        [sys.executable, str(root / "scripts/items.py"), "check"]
    )
    return bool(errors or item_status)


if __name__ == "__main__":
    sys.exit(main())
