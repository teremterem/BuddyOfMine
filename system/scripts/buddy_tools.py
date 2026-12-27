"""Prepare clone-local Git and Node tools from the current checkout."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from locks import locked


def configure_hook():
    result = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"], check=False, capture_output=True
    )
    if result.returncode == 1:
        subprocess.run(
            ["git", "config", "--local", "core.hooksPath", ".githooks"], check=True
        )
    else:
        result.check_returncode()
        if result.stdout.rstrip(b"\n") != b".githooks":
            raise SystemExit(
                "Custom core.hooksPath preserved. Resolve it before using Buddy’s pre-commit hook."
            )
    if not os.access(".githooks/pre-commit", os.X_OK):
        raise SystemExit("Restore execute permission on .githooks/pre-commit.")


def runtime():
    return subprocess.check_output(
        ["node", "-p", "[process.version,process.platform,process.arch].join('/')"]
    )


def ready(folder, versions):
    for name in ("prettier", "squinch"):
        binary = folder / "node_modules/.bin" / name
        if not binary.is_file() or not os.access(binary, os.X_OK):
            return False
        try:
            package = folder / "node_modules" / name / "package.json"
            if json.loads(package.read_bytes())["version"] != versions[name]:
                return False
        except OSError, ValueError, KeyError:
            return False
    return True


def install(root):
    manifests = {
        name: Path(name).read_bytes() for name in ("package.json", "package-lock.json")
    }
    versions = json.loads(manifests["package.json"])["devDependencies"]
    key = hashlib.sha256(b"\0".join([runtime(), *manifests.values()])).hexdigest()
    target = root / key
    if not ready(target, versions):
        with tempfile.TemporaryDirectory(dir=root) as folder:
            stage = Path(folder)
            for name, data in manifests.items():
                (stage / name).write_bytes(data)
            subprocess.run(
                [
                    "npm",
                    "ci",
                    "--include=dev",
                    "--ignore-scripts",
                    "--no-audit",
                    "--no-fund",
                    "--prefer-offline",
                    "--engine-strict",
                ],
                cwd=stage,
                check=True,
            )
            if not ready(stage, versions):
                raise SystemExit(
                    "npm did not install both pinned tools. Check npm bin-links."
                )
            if target.exists():
                target.rename(stage / "obsolete")
            stage.rename(target)
    return target / "node_modules/.bin"


def prepare(*, hook=True):
    """Serialize setup across worktrees. Never run npm in a user's checkout."""
    try:
        common = subprocess.check_output(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            text=True,
        ).rstrip("\n")
        root = Path(common) / "buddy" / "tools"
        root.mkdir(parents=True, exist_ok=True)
        with locked(
            root / "setup.lock",
            wait=600,
            busy="another chat has been installing the tools for 10 minutes",
        ):
            if hook:
                configure_hook()
            return install(root)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(
            f"Buddy setup failed ({exc}). Check Git, Node.js, npm and package access "
            "in system/docs/installation-guide.md, then retry the same step."
        ) from exc


if __name__ == "__main__":
    binary = prepare(hook=False) / "squinch"
    os.execv(binary, [str(binary), *sys.argv[1:]])
