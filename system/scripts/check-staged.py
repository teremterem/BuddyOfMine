"""Check Markdown links in the public files staged for the next commit.

The pre-commit hook runs this helper so validation uses the Git index (the
content actually being committed), not working-tree edits that may be unstaged.
It copies staged regular public files into a temporary directory and runs the
staged system/scripts/check-links.py there. The snapshot includes unchanged tracked
files so relative links can be checked against their staged destinations.
Staged .gitkeep files preserve public directories without copying the markers.

Backstage and hidden paths are excluded before their contents are read; symlinks
and submodules are not followed. An unmerged public path, a missing staged link
checker, or link-check failure returns a nonzero exit status and blocks the
commit. Temporary files are cleaned up on exit; the index and working tree are
not modified. Run from the repository root with uv and Git available.

The staged item checker also validates IDs, coverage and checkbox state. The hook runs staged whitespace validation separately with
`git diff --cached --check`, excluding backstage.
"""

import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter


def copy_blob(batch, object_id, target, relative):
    """Stream one staged blob from a shared Git batch process into target.

    Validate the requested ID, type, byte count and trailing delimiter. Stop on a
    malformed or short response because the next request would start out of alignment.
    """
    batch.stdin.write(object_id + b"\n")
    batch.stdin.flush()
    header = batch.stdout.readline().split()
    if (
        len(header) != 3
        or header[:2] != [object_id, b"blob"]
        or not header[2].isdigit()
    ):
        sys.exit(f"Cannot read staged blob for {relative}")
    remaining = int(header[2])
    with target.open("wb") as output:
        while remaining:
            chunk = batch.stdout.read(min(remaining, 1024 * 1024))
            if not chunk:
                sys.exit(f"Truncated staged blob for {relative}")
            output.write(chunk)
            remaining -= len(chunk)
    if batch.stdout.read(1) != b"\n":
        sys.exit(f"Invalid batch delimiter for {relative}")


def main():
    """Build a temporary public index snapshot and return its checker status.

    Read stage-zero regular files through one Git batch process. Abort on conflicts,
    batch failure or a missing checker. The temporary directory owns all copied files
    and cleans them up on exit.
    """
    entries = subprocess.check_output(
        [
            "git",
            "ls-files",
            "--stage",
            "-z",
            "--",
            ".",
            ":(exclude)backstage/**",
            ":(exclude).*",
            ":(exclude,glob)**/.*/**",
        ]
    ).split(b"\0")
    with tempfile.TemporaryDirectory(prefix="buddy-public-index-") as folder:
        snapshot = Path(folder)
        # Request only eligible index blobs. Read each size-framed response
        # before sending another request so neither pipe can fill up.
        with subprocess.Popen(
            ["git", "cat-file", "--batch"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as batch:
            for entry in entries:
                if not entry:
                    continue
                metadata, raw_path = entry.split(b"\t", 1)
                mode, object_id, stage = metadata.split()
                relative = Path(raw_path.decode("utf-8"))
                if any(
                    part == "backstage" or part.startswith(".")
                    for part in relative.parent.parts
                ):
                    continue
                if relative.name.startswith(".") and relative.name != ".gitkeep":
                    continue
                if stage != b"0":
                    print(f"Unmerged public path: {relative}", file=sys.stderr)
                    return 1
                if mode not in (b"100644", b"100755"):
                    continue  # Do not follow symlinks or submodules.
                target = snapshot / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if relative.name != ".gitkeep":
                    copy_blob(batch, object_id, target, relative)
            batch.stdin.close()
        if batch.returncode:
            return 1
        checker = snapshot / "system/scripts/check-links.py"
        if not checker.is_file():
            print("The staged public link checker is missing.", file=sys.stderr)
            return 1
        return subprocess.call([sys.executable, str(checker)])


if __name__ == "__main__":
    started = perf_counter()
    result = main()
    print(f"Staged validation {perf_counter() - started:.2f}s")
    sys.exit(result)
