import contextlib
import io
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from system.scripts.repositories import (
    prepare,
    registry,
    report_connected,
    status_summary,
)


class RegisteredCheckoutsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "source"
        self.clone = self.root / "clone"
        self.git(self.root, "init", "-b", "main", str(self.source))
        self.commit(self.source)
        self.git(self.root, "clone", str(self.source), str(self.clone))
        (self.root / "domains").mkdir()
        self.register(
            "personal:\n"
            "  path: not-here\n"
            f"  remote: {self.source.as_posix()}\n"
            "  description: Personal notes\n"
        )

    def register(self, entries):
        (self.root / "domains/README.md").write_text(
            "---\ntags: [guide]\nrepositories:\n"
            + textwrap.indent(entries, "  ")
            + "---\n\n# Domains\n\n```yaml\nother: 1\n```\n\n---\n"
        )

    def git(self, path, *args):
        return subprocess.run(
            ["git", "-C", path, *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    def commit(self, path):
        self.git(
            path,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=t@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-m",
            "change",
        )

    def override(self, value="clone"):
        cache = self.root / ".cache"
        cache.mkdir(exist_ok=True)
        (cache / "repository-paths.yaml").write_text(f"personal: {value}\n")

    def check(self, names, expected, message):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(prepare(names, self.root), expected)
        self.assertIn(message, out.getvalue())

    def test_empty_or_commented_registry_allows_standalone_use(self):
        for entries in ("", "# No connections\n"):
            self.register(entries)
            self.assertTrue(prepare(None, self.root))

    def test_unreadable_registry_reports_location(self):
        note = self.root / "domains/README.md"
        text = note.read_text()
        for broken in (
            "# Domains\n",
            "\n" + text,
            "```yaml\nrepositories:\n```\n",
            "---\nrepositories:\n",
            "---\n---\n",
            "---\ntags: [guide]\n---\n",
            "---\n- repositories\n---\n",
            "---\nrepositories:\n  - item\n---\n",
            "---\nrepositories: [\n---\n",
        ):
            with self.subTest(broken):
                note.write_text(broken)
                self.check(None, False, "Check the header of domains/README.md")
        note.unlink()
        self.check(None, False, "Check the header of domains/README.md")

    def test_folded_description_and_override(self):
        self.register("personal:\n  path: x\n  description: >-\n    One\n    line.\n")
        self.override()
        self.assertEqual(
            registry(self.root),
            {"personal": {"path": "clone", "description": "One line."}},
        )

    def test_status_report_covers_every_entry_without_pulling(self):
        self.register("personal:\n  path: clone\ngone:\n  path: not-here\nbad:\n")
        before = self.git(self.clone, "rev-parse", "HEAD")
        self.commit(self.source)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            report_connected(self.root)
        report = out.getvalue()
        self.assertIn("personal:\n# branch.oid " + before, report)
        self.assertIn("changes: clean\ngone: status unavailable. missing", report)
        self.assertIn("bad: status unavailable. invalid checkout path", report)
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), before)

    def test_startup_pulls_available_checkout_after_missing_one(self):
        self.register("personal:\n  path: not-here\nsecond:\n  path: clone\n")
        self.commit(self.source)
        self.check(None, False, "personal: pull blocked. missing checkout")
        self.assertEqual(
            self.git(self.clone, "rev-parse", "HEAD"),
            self.git(self.source, "rev-parse", "HEAD"),
        )

    def test_pull_uses_current_branch_and_keeps_nonoverlapping_edits(self):
        self.override()
        self.git(self.clone, "switch", "-c", "ticket", "--track", "origin/main")
        edit = self.clone / "mine"
        edit.write_text("pending")
        self.commit(self.source)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(prepare(root=self.root))
        self.assertIn("personal: pull succeeded", out.getvalue())
        self.assertIn("# branch.head ticket", out.getvalue())
        self.assertIn("# branch.upstream origin/main", out.getvalue())
        self.assertIn("# branch.ab +0 -0", out.getvalue())
        self.assertIn("changes: untracked", out.getvalue())
        self.assertNotIn("mine", out.getvalue())
        self.assertEqual(self.git(self.clone, "branch", "--show-current"), "ticket")
        self.assertEqual(
            self.git(self.clone, "rev-parse", "HEAD"),
            self.git(self.source, "rev-parse", "HEAD"),
        )
        self.assertEqual(edit.read_text(), "pending")

    def test_git_reports_missing_tracking_and_detached_head(self):
        self.override()
        self.git(self.clone, "branch", "--unset-upstream")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(prepare(root=self.root))
        report = out.getvalue()
        self.assertRegex(report, r"^personal: pull FAILED \(exit [1-9][0-9]*\)")
        self.assertIn("missing upstream", report)
        self.assertTrue(report.endswith("changes: clean\n"))
        self.git(self.clone, "switch", "--detach")
        self.check(None, False, "detached HEAD")

    def test_overlapping_edit_reports_options_without_filename(self):
        self.override()
        private = "sensitive-name"
        (self.source / private).write_text("incoming")
        self.git(self.source, "add", private)
        self.commit(self.source)
        (self.clone / private).write_text("mine")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(prepare(root=self.root))
        self.assertIn("Review the edits", out.getvalue())
        self.assertIn("changes: untracked", out.getvalue())
        self.assertIn("# branch.ab +0 -1", out.getvalue())
        self.assertNotIn(private, out.getvalue())
        self.assertEqual((self.clone / private).read_text(), "mine")

    def test_pull_honors_configured_merge(self):
        self.override()
        self.git(self.clone, "config", "pull.rebase", "false")
        self.git(self.clone, "config", "pull.ff", "true")
        self.git(self.clone, "config", "user.name", "Test")
        self.git(self.clone, "config", "user.email", "t@example.org")
        self.git(self.clone, "config", "commit.gpgsign", "false")
        self.commit(self.source)
        (self.clone / "local").touch()
        self.git(self.clone, "add", "local")
        self.commit(self.clone)
        self.assertTrue(prepare(root=self.root))
        self.assertEqual(
            self.git(self.clone, "rev-parse", "HEAD^2"),
            self.git(self.source, "rev-parse", "HEAD"),
        )

    def test_invalid_override_and_nested_path(self):
        self.override("42")
        self.check(None, False, "invalid checkout path")
        (self.clone / "nested").mkdir()
        self.override("clone/nested")
        self.check(None, False, "invalid checkout root")

    def test_buddy_startup_decision_still_pulls_connected_checkout(self):
        import sys
        from unittest.mock import patch

        self.override()
        self.commit(self.source)
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        with patch.object(sys, "path", [str(scripts), *sys.path]):
            import turn

            with (
                patch.object(turn.parallel, "regular", return_value=self.root),
                patch.object(turn.parallel, "begin", side_effect=SystemExit("pending")),
                patch.object(turn, "report_buddy") as report,
                self.assertRaisesRegex(SystemExit, "pending"),
            ):
                turn.start(None)
            report.assert_called_once_with()
        self.assertEqual(
            self.git(self.clone, "rev-parse", "HEAD"),
            self.git(self.source, "rev-parse", "HEAD"),
        )

    def test_clean_then_mixed_changes_without_paths(self):
        self.override()
        self.check(None, True, "changes: clean")
        edit = self.clone / "private\nname"
        edit.write_text("staged")
        self.git(self.clone, "add", "--", edit.name)
        edit.write_text("more edits")
        (self.clone / "unlisted").touch()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(prepare(root=self.root))
        self.assertIn("changes: staged, unstaged, untracked", out.getvalue())
        self.assertNotIn("private", out.getvalue())
        self.assertNotIn("unlisted", out.getvalue())

    def test_rename_source_cannot_become_header_and_conflicts_are_distinct(self):
        data = (
            b"# branch.head ticket\0"
            b"2 R. N... 100644 100644 100644 a b R100 new\0"
            b"# branch.head sensitive\0"
            b"u UU N... private\0"
        )
        self.assertEqual(
            status_summary(data), "# branch.head ticket\nchanges: staged, conflicts"
        )

    def test_status_failure_does_not_relabel_successful_pull(self):
        from unittest.mock import patch

        self.override()
        run = subprocess.run

        def fail_status(args, **kwargs):
            if "status" in args:
                return subprocess.CompletedProcess(args, 1, b"", b"private")
            return run(args, **kwargs)

        with patch("subprocess.run", side_effect=fail_status):
            self.check(None, True, "personal: pull succeeded\nstatus unavailable")
