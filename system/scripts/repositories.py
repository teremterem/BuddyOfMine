"""Pull connected checkouts and report Git status without filenames.

The registry is under `repositories` in the front matter of domains/README.md.
"""

import os
import re
import subprocess
from pathlib import Path

import yaml

REGISTRY = Path("domains/README.md")
OVERRIDES = Path(".cache/repository-paths.yaml")


def mapping(text):
    """Parse a YAML mapping of names. Treat empty or fully commented text as empty."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError("invalid YAML") from error
    if data is None:
        return {}
    if not isinstance(data, dict) or not all(isinstance(name, str) for name in data):
        raise ValueError("expected a mapping of names")
    return data


def names(root, entries):
    """Name each entry after its remote repository, or its folder without a remote.

    Entries that would share a name all use their full registry path instead.
    """
    found = []
    for position, entry in enumerate(entries, 1):
        remote, path = (
            value.strip() if isinstance(value, str) else ""
            for value in (entry.get("remote"), entry.get("path"))
        )
        # Resolve dots without following a link, whose target may be named differently.
        folder = Path(os.path.abspath(root / path)).name if path else ""
        repository = re.split(r"[/:\\]", remote.rstrip("/"))[-1].removesuffix(".git")
        found.append((repository or folder or f"entry {position}", path))
    short = [name for name, _ in found]
    return [path if path and short.count(name) > 1 else name for name, path in found]


def registry(root):
    """Map each repository name to its entry in registry order."""
    text = (root / REGISTRY).read_text(encoding="utf-8")
    header = re.match(r"---\n(.*?)^---$", text, re.MULTILINE | re.DOTALL)
    # Without the key, Buddy can't tell an empty registry from a lost one.
    if not header or "repositories" not in (data := mapping(header[1])):
        raise ValueError("expected repositories in the front matter")
    entries = data["repositories"] or []
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("expected a list of repositories")
    # Name entries before overrides so names are the same on every machine.
    named = dict(zip(names(root, entries), entries, strict=True))
    local = root / OVERRIDES
    if local.exists():
        for name, path in mapping(local.read_text(encoding="utf-8")).items():
            if name in named:
                named[name] = {**named[name], "path": path}
            else:
                print(
                    f"{name}: unknown local override. Check the repository name or remove the override."
                )
    return named


def load(root):
    """Return the registry, or None after reporting that it cannot be read."""
    try:
        return registry(root)
    except OSError, ValueError, TypeError:
        print(
            "Connected repositories blocked. Check the header of domains/README.md and local path overrides or retry after repair."
        )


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
                "--no-optional-locks",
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


def locate(root, entry):
    """Return the verified checkout root for a registry entry."""
    location = entry.get("path")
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
    return path


def checkout(root, name, entry):
    path = locate(root, entry)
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


def prepare(selected=None, root=Path(".")):
    """A failed pull does not block other checkouts or Buddy startup."""
    entries = load(root)
    if entries is None:
        return False
    ok = True
    for name in entries if selected is None else dict.fromkeys(selected):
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


def report_connected(root):
    """Report every registered checkout without pulling."""
    for name, entry in (load(root) or {}).items():
        try:
            print(f"{name}:\n{report_status(locate(root, entry))}")
        except OSError, RuntimeError:
            print(f"{name}: status unavailable")
        except ValueError as error:
            print(f"{name}: status unavailable. {error}.")
