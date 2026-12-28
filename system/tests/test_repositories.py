import re
import subprocess
import sys
import textwrap
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from system.scripts.repositories import (
    prepare,
    registry,
    report_connected,
    status_summary,
)


class TestRegisteredCheckouts:
    @pytest.fixture(autouse=True)
    def checkouts(self, tmp_path, capsys):
        self.capsys = capsys
        self.root = tmp_path
        self.source = self.root / "source"
        self.clone = self.root / "clone"
        self.git(self.root, "init", "-b", "main", str(self.source))
        self.commit(self.source)
        self.git(self.root, "clone", str(self.source), str(self.clone))
        (self.root / "content/domains").mkdir(parents=True)
        self.register(
            "- path: not-here\n"
            "  remote: git@example.org:me/personal.git\n"
            "  description: Personal notes\n"
        )

    def register(self, entries):
        (self.root / "content/domains/README.md").write_text(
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
        assert prepare(names, self.root) == expected
        assert message in self.capsys.readouterr().out

    def test_empty_or_commented_registry_allows_standalone_use(self):
        for entries in ("", "# No connections\n"):
            self.register(entries)
            assert prepare(None, self.root)

    def test_unreadable_registry_reports_location(self, subtests):
        note = self.root / "content/domains/README.md"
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
            "---\nrepositories:\n  name:\n    path: x\n---\n",
            "---\nrepositories: [\n---\n",
        ):
            with subtests.test(broken):
                note.write_text(broken)
                self.check(None, False, "Check the header of content/domains/README.md")
        note.unlink()
        self.check(None, False, "Check the header of content/domains/README.md")

    def test_folded_description_and_override(self):
        self.register("- path: x/personal\n  description: >-\n    One\n    line.\n")
        self.override()
        assert registry(self.root) == {
            "personal": {"path": "clone", "description": "One line."}
        }

    def test_names_come_from_remote_then_folder(self, subtests):
        for entries, expected in (
            ("- path: ../x\n  remote: git@example.org:me/App.git\n", ["App"]),
            ("- path: ../x\n  remote: https://example.org/me/App/\n", ["App"]),
            ("- path: ../x/\n", ["x"]),
            ("- path: ../x\n  remote:\n", ["x"]),
            # The same repository twice, then two repositories with one name.
            (
                "- path: ../a\n  remote: h:me/App.git\n- path: ../b\n  remote: h:me/App.git\n",
                ["../a", "../b"],
            ),
            (
                "- path: ../a\n  remote: h:me/App.git\n- path: ../b\n  remote: h:you/App\n",
                ["../a", "../b"],
            ),
            (
                "- path: ../a\n  remote: h:me/App.git\n- path: ../App\n",
                ["../a", "../App"],
            ),
            # Entries without a collision keep the short name.
            ("- path: a/x\n- path: y\n- path: b/x\n", ["a/x", "y", "b/x"]),
            ("- description: No path\n", ["entry 1"]),
        ):
            with subtests.test(entries):
                self.register(entries)
                assert list(registry(self.root)) == expected

    def test_override_and_retry_use_the_path_after_a_collision(self):
        self.register("- path: a/x\n- path: b/x\n")
        cache = self.root / ".cache"
        cache.mkdir()
        (cache / "repository-paths.yaml").write_text("x: clone\nb/x: clone\n")
        assert prepare(["b/x"], self.root)
        report = self.capsys.readouterr().out
        assert "x: unknown local override" in report
        assert "b/x: pull succeeded" in report
        assert "a/x" not in report

    def test_selected_and_unknown_names(self):
        self.register("- path: clone\n- path: not-here\n")
        self.check(["clone"], True, "clone: pull succeeded")
        assert not prepare(["clone", "typo"], self.root)
        report = self.capsys.readouterr().out
        assert "typo: pull blocked. unknown repository" in report
        assert "clone: pull succeeded" in report
        assert "not-here" not in report

    def test_status_report_covers_every_entry_without_pulling(self):
        self.register(
            "- path: clone\n  remote: h:me/personal\n- path: gone\n- remote: h:me/bad\n"
        )
        before = self.git(self.clone, "rev-parse", "HEAD")
        self.commit(self.source)
        report_connected(self.root)
        report = self.capsys.readouterr().out
        assert "personal:\n# branch.oid " + before in report
        assert "changes: clean\ngone: status unavailable. missing" in report
        assert "bad: status unavailable. invalid checkout path" in report
        assert self.git(self.clone, "rev-parse", "HEAD") == before

    def test_startup_pulls_available_checkout_after_missing_one(self):
        self.register("- path: personal\n- path: clone\n")
        self.commit(self.source)
        self.check(None, False, "personal: pull blocked. missing checkout")
        assert self.git(self.clone, "rev-parse", "HEAD") == self.git(
            self.source, "rev-parse", "HEAD"
        )

    def test_pulls_run_at_the_same_time_and_report_in_registry_order(self):
        self.git(self.root, "clone", str(self.source), str(self.root / "other"))
        self.register("- path: clone\n- path: gone\n- path: other\n")
        run = subprocess.run
        # Neither pull can go on until both have started.
        started = threading.Barrier(2, timeout=30)
        second_done = threading.Event()

        def meet(args, **kwargs):
            if args != ["git", "pull"]:
                return run(args, **kwargs)
            started.wait()
            if kwargs["cwd"].name == "clone":
                assert second_done.wait(30)
            result = run(args, **kwargs)
            if kwargs["cwd"].name == "other":
                second_done.set()
            return result

        with patch("subprocess.run", side_effect=meet):
            assert not prepare(root=self.root)
        report = self.capsys.readouterr().out
        assert re.findall(r"^(\w+): pull (\w+)", report, re.MULTILINE) == [
            ("clone", "succeeded"),
            ("gone", "blocked"),
            ("other", "succeeded"),
        ]
        assert report.count("changes: clean") == 2

    def test_checkouts_of_one_repository_take_turns(self):
        self.git(self.clone, "worktree", "add", "-b", "side", str(self.root / "side"))
        self.git(self.clone, "branch", "--set-upstream-to=origin/main", "side")
        self.register("- path: clone\n- path: side\n")
        self.commit(self.source)
        run = subprocess.run
        busy = threading.Lock()

        def alone(args, **kwargs):
            if args != ["git", "pull"]:
                return run(args, **kwargs)
            assert busy.acquire(blocking=False)
            try:
                return run(args, **kwargs)
            finally:
                busy.release()

        with patch("subprocess.run", side_effect=alone):
            assert prepare(root=self.root)
        assert self.capsys.readouterr().out.count("pull succeeded") == 2

    def test_pull_uses_current_branch_and_keeps_nonoverlapping_edits(self):
        self.override()
        self.git(self.clone, "switch", "-c", "ticket", "--track", "origin/main")
        edit = self.clone / "mine"
        edit.write_text("pending")
        self.commit(self.source)
        assert prepare(root=self.root)
        report = self.capsys.readouterr().out
        assert "personal: pull succeeded" in report
        assert "# branch.head ticket" in report
        assert "# branch.upstream origin/main" in report
        assert "# branch.ab +0 -0" in report
        assert "changes: untracked" in report
        assert "mine" not in report
        assert self.git(self.clone, "branch", "--show-current") == "ticket"
        assert self.git(self.clone, "rev-parse", "HEAD") == self.git(
            self.source, "rev-parse", "HEAD"
        )
        assert edit.read_text() == "pending"

    def test_git_reports_missing_tracking_and_detached_head(self):
        self.override()
        self.git(self.clone, "branch", "--unset-upstream")
        assert not prepare(root=self.root)
        report = self.capsys.readouterr().out
        assert re.search(r"^personal: pull FAILED \(exit [1-9][0-9]*\)", report)
        assert "missing upstream" in report
        assert report.endswith("changes: clean\n")
        self.git(self.clone, "switch", "--detach")
        self.check(None, False, "detached HEAD")

    def test_overlapping_edit_reports_options_without_filename(self):
        self.override()
        private = "sensitive-name"
        (self.source / private).write_text("incoming")
        self.git(self.source, "add", private)
        self.commit(self.source)
        (self.clone / private).write_text("mine")
        assert not prepare(root=self.root)
        report = self.capsys.readouterr().out
        assert "Review the edits" in report
        assert "changes: untracked" in report
        assert "# branch.ab +0 -1" in report
        assert private not in report
        assert (self.clone / private).read_text() == "mine"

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
        assert prepare(root=self.root)
        assert self.git(self.clone, "rev-parse", "HEAD^2") == self.git(
            self.source, "rev-parse", "HEAD"
        )

    def test_invalid_override_and_nested_path(self):
        self.override("42")
        self.check(None, False, "invalid checkout path")
        (self.clone / "nested").mkdir()
        self.override("clone/nested")
        self.check(None, False, "invalid checkout root")

    def test_buddy_startup_decision_still_pulls_connected_checkout(self):
        self.override()
        self.commit(self.source)
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        with patch.object(sys, "path", [str(scripts), *sys.path]):
            import turn

            with (
                patch.object(turn.parallel, "regular", return_value=self.root),
                patch.object(turn.parallel, "begin", side_effect=SystemExit("pending")),
                patch.object(turn, "report_buddy") as report,
                pytest.raises(SystemExit, match="pending"),
            ):
                turn.start(None)
            report.assert_called_once_with()
        assert self.git(self.clone, "rev-parse", "HEAD") == self.git(
            self.source, "rev-parse", "HEAD"
        )

    def test_clean_then_mixed_changes_without_paths(self):
        self.override()
        self.check(None, True, "changes: clean")
        edit = self.clone / "private\nname"
        edit.write_text("staged")
        self.git(self.clone, "add", "--", edit.name)
        edit.write_text("more edits")
        (self.clone / "unlisted").touch()
        assert prepare(root=self.root)
        report = self.capsys.readouterr().out
        assert "changes: staged, unstaged, untracked" in report
        assert "private" not in report
        assert "unlisted" not in report

    def test_rename_source_cannot_become_header_and_conflicts_are_distinct(self):
        data = (
            b"# branch.head ticket\0"
            b"2 R. N... 100644 100644 100644 a b R100 new\0"
            b"# branch.head sensitive\0"
            b"u UU N... private\0"
        )
        assert (
            status_summary(data) == "# branch.head ticket\nchanges: staged, conflicts"
        )

    def test_status_failure_does_not_relabel_successful_pull(self):
        self.override()
        run = subprocess.run

        def fail_status(args, **kwargs):
            if "status" in args:
                return subprocess.CompletedProcess(args, 1, b"", b"private")
            return run(args, **kwargs)

        with patch("subprocess.run", side_effect=fail_status):
            self.check(None, True, "personal: pull succeeded\nstatus unavailable")
