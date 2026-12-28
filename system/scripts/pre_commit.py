"""Run the same checks on staged changes or a verified manual commit."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import buddy_tools
from notebook import NOT_PRIVATE

CHECKED = ["--", ".", NOT_PRIVATE, ":(exclude,glob)**/references/**"]
MAINTAINED = [*CHECKED, ":(exclude)archive/**", ":(exclude).agents/**"]
SCRIPTS = Path(__file__).resolve().parent


def changed_files(revisions):
    """Return regular destination blobs, including renamed files as additions."""
    raw = subprocess.check_output(
        [
            "git",
            "diff",
            "--raw",
            "-z",
            "--no-abbrev",
            "--no-renames",
            "--diff-filter=AMT",
            *revisions,
            *MAINTAINED,
        ]
    )
    fields = iter(raw.split(b"\0")[:-1])
    for metadata, name in zip(fields, fields):
        _, mode, _, blob, _ = metadata.split()
        if mode in (b"100644", b"100755") and name.endswith((b".md", b".py")):
            yield os.fsdecode(name), mode, blob


def check(files, base, original, env, pickup):
    """Format only selected blobs, then validate the entire resulting index."""
    prettier = None
    updates = bytearray()
    passed = True
    for name, mode, blob in files:
        source = subprocess.check_output(["git", "cat-file", "blob", blob])
        python = name.endswith(".py")
        if not python and prettier is None:
            prettier = buddy_tools.prepare(hook=False) / "prettier"
        command = (
            [sys.executable, SCRIPTS / "format-staged-python.py", name]
            if python
            else [prettier, "--stdin-filepath", name]
        )
        result = subprocess.run(
            command, check=False, input=source, stdout=subprocess.PIPE
        )
        if result.returncode:
            passed = False
            continue
        formatted = result.stdout
        if python:
            lint = subprocess.run(
                ["ruff", "check", "--stdin-filename", name, "-"],
                check=False,
                input=formatted,
            )
            if lint.returncode:
                passed = False
        if formatted != source:
            oid = subprocess.check_output(
                ["git", "hash-object", "-w", "--stdin"], input=formatted
            ).strip()
            updates.extend(mode + b" " + oid + b"\t" + os.fsencode(name) + b"\0")
            print(f"Reformatted {name}", flush=True)

    if updates:
        subprocess.run(
            ["git", "update-index", "-z", "--index-info"],
            input=updates,
            env=env,
            check=True,
        )
        patch = subprocess.check_output(
            [
                "git",
                "diff",
                "--cached",
                "--binary",
                "--no-renames",
                original,
                *MAINTAINED,
            ],
            env=env,
        )
        # Only pickup should also update the real index. During a normal commit
        # it already contains the fixes and the working file may have other edits.
        apply = ["git", "apply", "--whitespace=nowarn"]
        if pickup:
            apply.append("--index")
        if subprocess.run(apply, check=False, input=patch).returncode:
            if pickup:
                print(
                    "Hook fixes did not apply. Reconcile the preserved files with current main before finishing."
                )
                passed = False
            else:
                print(
                    "Formatting is staged. Working files were left untouched because the patch overlaps unstaged edits.",
                    file=sys.stderr,
                )
    snapshot = subprocess.run(
        [sys.executable, SCRIPTS / "check-staged.py"], check=False, env=env
    )
    whitespace = subprocess.run(
        ["git", "diff", "--cached", "--check", *base, *CHECKED], check=False, env=env
    )
    return passed and not snapshot.returncode and not whitespace.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preserved", metavar="COMMIT")
    args = parser.parse_args()
    if not args.preserved:
        tree = subprocess.check_output(["git", "write-tree"]).strip()
        return check(changed_files(["--cached"]), [], tree, os.environ, False)

    commit = (
        subprocess.check_output(
            [
                "git",
                "rev-parse",
                "--verify",
                "--end-of-options",
                args.preserved + "^{commit}",
            ]
        )
        .decode()
        .strip()
    )
    if subprocess.check_output(["git", "branch", "--show-current"]).strip():
        parser.error("Pickup requires a detached checkout.")
    base = commit + "^"
    files = changed_files([base, commit])
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))
        subprocess.run(["git", "read-tree", commit], env=env, check=True)
        return check(files, [base], commit, env, True)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
