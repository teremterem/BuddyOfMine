"""Exercise shared setup in temporary Git repositories with a local npm stand-in."""

import contextlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import buddy_tools


class Setup(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(base))
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(base),
                GIT_CONFIG_NOSYSTEM="1",
                PATH=str(base) + os.pathsep + os.environ["PATH"],
            )
        )
        self.git("init", "-b", "main", "repo")
        os.chdir("repo")
        Path(".githooks").mkdir()
        hook = Path(".githooks/pre-commit")
        hook.write_text("#!/bin/sh\nexit 0\n")
        hook.chmod(0o755)
        Path("package.json").write_text(
            '{"devDependencies":{"prettier":"1","squinch":"1"}}'
        )
        Path("package-lock.json").write_text("{}")
        self.git("add", "--all")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-m",
            "fixture",
        )
        npm = base / "npm"
        npm.write_text("""#!/bin/sh
set -eu
echo "$@" >> "$HOME/log"
test -f package-lock.json
test ! -f "$HOME/fail"
mkdir -p node_modules/.bin
for tool in prettier squinch; do
    mkdir -p node_modules/$tool
    echo '{"version":"1"}' > node_modules/$tool/package.json
    echo '#!/bin/sh' > node_modules/.bin/$tool
    chmod +x node_modules/.bin/$tool
done
""")
        npm.chmod(0o755)

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], text=True, stderr=subprocess.PIPE
        ).strip()

    def test_concurrent_worktrees_and_manifest_change(self):
        other = Path.home() / "other"
        self.git("worktree", "add", "--detach", str(other))
        code = "import buddy_tools; print(buddy_tools.prepare())"
        with contextlib.ExitStack() as stack:
            jobs = [
                stack.enter_context(
                    subprocess.Popen(
                        [sys.executable, "-c", code],
                        cwd=path,
                        env=dict(os.environ, PYTHONPATH=str(scripts)),
                        stdout=subprocess.PIPE,
                        text=True,
                    )
                )
                for path in (Path.cwd(), other)
            ]
            paths = [job.communicate(timeout=30)[0].strip() for job in jobs]
            self.assertEqual([job.returncode for job in jobs], [0, 0])
        self.assertEqual(paths[0], paths[1])
        self.assertEqual(self.git("config", "--local", "core.hooksPath"), ".githooks")
        log = (Path.home() / "log").read_text().splitlines()
        self.assertEqual(len(log), 1)
        self.assertIn("--ignore-scripts", log[0])
        Path("package-lock.json").write_text("{}\n")
        self.assertNotEqual(str(buddy_tools.prepare()), paths[0])
        self.assertTrue((Path(paths[0]) / "prettier").is_file())

    def test_failure_retry_and_repair(self):
        fail = Path.home() / "fail"
        fail.touch()
        with self.assertRaisesRegex(SystemExit, "retry"):
            buddy_tools.prepare()
        self.assertEqual(
            [p.name for p in Path(".git/buddy/tools").iterdir()], ["setup.lock"]
        )
        fail.unlink()
        binary = buddy_tools.prepare() / "squinch"
        binary.unlink()
        buddy_tools.prepare()
        self.assertTrue(binary.is_file())

    def test_preserves_custom_hook_and_modules(self):
        self.git("config", "core.hooksPath", "custom")
        with self.assertRaisesRegex(SystemExit, "Custom"):
            buddy_tools.prepare()
        self.assertEqual(self.git("config", "core.hooksPath"), "custom")
        Path("node_modules").symlink_to(Path.home())
        buddy_tools.prepare(hook=False)
        self.assertEqual(Path("node_modules").readlink(), Path.home())
