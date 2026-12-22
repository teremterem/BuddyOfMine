"""Pull connected checkouts and report Git status without filenames."""

import os
import subprocess
import tomllib
from pathlib import Path


def registry(root):
    with (root / "domains/repositories.toml").open("rb") as stream:
        entries = tomllib.load(stream)
    local = root / ".cache/repository-paths.toml"
    if local.exists():
        with local.open("rb") as stream:
            overrides = tomllib.load(stream)
        for name, path in overrides.items():
            if name not in entries:
                print(
                    f"{name}: unknown local override. Check the registry name or remove the override."
                )
            else:
                entries[name]["path"] = path
    return entries


def blocker(output):
    """Describe common Git failures without exposing paths or remote diagnostics."""
    output = output.lower()
    for patterns, reason in (
        (
            ("no tracking information", "no upstream", "no such ref"),
            "missing upstream. Check remote branches or configure tracking",
        ),
        (
            ("not currently on a branch",),
            "detached HEAD. Inspect the checkout or select the intended branch",
        ),
        (
            (
                "would be overwritten",
                "unstaged changes",
                "uncommitted changes",
                "index contains",
            ),
            "local edits block the pull. Review the edits or save them before retrying",
        ),
        (
            ("conflict", "unmerged", "merge_head", "rebase-"),
            "unresolved Git operation. Inspect status or resolve conflicts before retrying",
        ),
        (
            ("diverg", "fast-forward"),
            "histories diverged. Compare the histories or choose a pull strategy",
        ),
        (
            (
                "permission denied",
                "authentication",
                "could not read",
                "repository not found",
            ),
            "access failed. Check credentials or the remote address",
        ),
        (
            ("resolve host", "resolve hostname", "connect", "timed out"),
            "network failure. Check connectivity or retry later",
        ),
    ):
        if any(pattern in output for pattern in patterns):
            return reason
    return "Git could not pull. Inspect local status or check remote access"


def status_summary(data):
    """Keep Git's branch headers and collapse NUL-delimited path records."""
    headers = []
    changes = set()
    records = iter(data.split(b"\0"))
    for record in records:
        if not record:
            continue
        if record.startswith(b"# branch."):
            headers.append(record.decode(errors="replace"))
        elif record.startswith((b"1 ", b"2 ")):
            if record[2:3] != b".":
                changes.add("staged")
            if record[3:4] != b".":
                changes.add("unstaged")
            # The original path can itself look like a status record.
            if record.startswith(b"2 ") and next(records, None) is None:
                return "status unavailable"
        elif record.startswith(b"u "):
            changes.add("conflicts")
        elif record.startswith(b"? "):
            changes.add("untracked")
        else:
            return "status unavailable"
    if not headers:
        return "status unavailable"
    labels = ("staged", "unstaged", "untracked", "conflicts")
    summary = ", ".join(label for label in labels if label in changes) or "clean"
    return "\n".join([*headers, "changes: " + summary])


def report_status(path):
    try:
        result = subprocess.run(
            [
                "git",
                "status",
                "--porcelain=v2",
                "--branch",
                "--ahead-behind",
                "--untracked-files=normal",
                "--ignore-submodules=none",
                "-z",
            ],
            cwd=path,
            capture_output=True,
            check=False,
        )
    except OSError:
        return "status unavailable"
    return (
        status_summary(result.stdout) if not result.returncode else "status unavailable"
    )


def checkout(root, name, entry):
    location = entry.get("path") if isinstance(entry, dict) else None
    if not isinstance(location, str) or not location.strip():
        raise ValueError(
            "invalid checkout path. Correct the registry or local override"
        )
    path = (root / location).resolve()
    if not path.is_dir():
        raise ValueError(
            "missing checkout. Check the local path or leave it unavailable"
        )
    # Avoid accidentally pulling a parent repository for a misplaced entry.
    identity = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        check=False,
        cwd=path,
        capture_output=True,
    )
    if (
        identity.returncode
        or Path(os.fsdecode(identity.stdout).rstrip("\n")).resolve() != path
    ):
        raise ValueError("invalid checkout root. Check the path or Git access")
    try:
        result = subprocess.run(
            ["git", "pull"],
            check=False,
            cwd=path,
            capture_output=True,
            text=True,
            errors="replace",
            env={**os.environ, "LC_ALL": "C"},
        )
    except OSError:
        print(f"{name}: pull blocked. Check Git access or retry.")
        pulled = False
    else:
        pulled = result.returncode == 0
        if pulled:
            print(f"{name}: pull succeeded")
        else:
            print(
                f"{name}: pull FAILED (exit {result.returncode}). Hint: {blocker(result.stderr + result.stdout)}."
            )
    print(report_status(path))
    return pulled


def prepare(names=None, root=Path(".")):
    """A failed pull does not block other checkouts or Buddy startup."""
    try:
        entries = registry(root)
    except OSError, ValueError, TypeError:
        print(
            "Connected pulls blocked. Check domains/repositories.toml and local path overrides or retry after repair."
        )
        return False
    ok = True
    for name in entries if names is None else dict.fromkeys(names):
        try:
            if name not in entries:
                raise ValueError("unknown repository. Check the name or registry")
            if not checkout(root, name, entries[name]):
                ok = False
        except OSError, RuntimeError:
            print(f"{name}: pull blocked. Check the checkout path or Git permissions.")
            ok = False
        except ValueError as error:
            print(f"{name}: pull blocked. {error}.")
            ok = False
    return ok
