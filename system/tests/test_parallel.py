"""Exercise two detached checkouts against a real bare remote."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import parallel as p
    import turn


prepare_tools = turn.buddy_tools.prepare
validate_snapshot = turn.validate_preservation


def chat_id(name):
    """Give a readable test name a stable chat UUID. Keep real IDs as they are."""
    try:
        return str(uuid.UUID(name))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, name))


class Chats(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(scripts), *sys.path]))
        self.setup_tools = self.enterContext(patch.object(turn.buddy_tools, "prepare"))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, HOME=str(folder), GIT_CONFIG_NOSYSTEM="1")
        )
        self.enterContext(contextlib.chdir(folder))
        self.validate = self.enterContext(patch.object(turn, "validate_preservation"))
        self.log = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        p.git("init", "--bare", "remote")
        p.git("init", "-b", "main", "repo")
        self.root = folder / "repo"
        os.chdir(self.root)
        p.git("config", "user.name", "Test")
        p.git("config", "user.email", "test@example.org")
        p.git("remote", "add", "origin", str(folder / "remote"))
        Path(".gitignore").write_text(".cache/\n")
        Path("shared").write_text("before\n")
        self.commit("base")
        p.git("push", "origin", "main")
        self.base = turn.head()

    def commit(self, message):
        p.git("add", "--all")
        p.git("commit", "-m", message)

    def open(self, name, edits=None, delivery=None):
        os.chdir(self.root)
        p.begin(
            Namespace(
                chat=chat_id(name),
                new=False,
                model="test",
                edits=edits,
                delivery=delivery,
            ),
            lambda base, model: self.commit(
                p.commit_message("Preserve manual changes", model)
            ),
        )
        return Path.cwd()

    def test_checkout_selection_leaves_setup_to_turn(self):
        (self.root / ".git/info/exclude").write_text("node_modules/\n")
        (self.root / "node_modules/.bin").mkdir(parents=True)
        with patch.object(subprocess, "run", wraps=subprocess.run) as commands:
            chat = self.open("bare")
            self.assertFalse((chat / "node_modules").exists())
            self.assertFalse(
                any(
                    "core.hooksPath" in call.args[0] for call in commands.call_args_list
                )
            )
            self.assertTrue(
                all(call.args[0][0] == "git" for call in commands.call_args_list)
            )
        p.git("config", "core.hooksPath", "custom")
        self.assertEqual(self.open("bare"), chat)
        self.assertEqual(p.git("config", "core.hooksPath"), "custom")

    def test_generated_id_before_decision_and_reuse_after_interruption(self):
        Path("edit").touch()
        with (
            patch.dict(os.environ, CODEX_THREAD_ID="ignored"),
            self.assertRaises(SystemExit),
        ):
            p.begin(
                Namespace(chat=None, new=True, edits=None, delivery=None), turn.preserve
            )
        output = self.log.getvalue()
        name = output.split("--chat ")[1].split()[0]
        self.assertEqual(uuid.UUID(name).version, 4)
        self.assertIn("context compaction", output)
        self.assertIn("locate this conversation's worktree", output)
        self.assertTrue((self.root / ".git/buddy" / f"{name}.json").exists())
        chat = self.open(name, "continue")
        Path(".cache").mkdir()
        Path(".cache/finish-pending.json").touch()
        (self.root / "edit").unlink()
        with self.assertRaisesRegex(SystemExit, "resume --head pending"):
            self.open(name)
        self.assertEqual(chat, Path.cwd())
        self.assertEqual(self.log.getvalue().count("--chat " + name), 3)

    def test_start_requires_exactly_one_identity_option(self):
        for options in ([], ["--new", "--chat", "x"]):
            result = subprocess.run(
                [sys.executable, scripts / "turn.py", "start", *options],
                check=False,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--new", result.stderr)
        for name in (None, "", "../unsafe", "a.b", "reader"):
            with self.assertRaises(SystemExit):
                p.identity(name)
        self.assertNotEqual(p.identity(None, True), p.identity(None, True))

    def test_batch_approval_and_change(self):
        source = Path("private-name")
        source.write_text("one")
        for name in ("a", "b"):
            with self.assertRaises(SystemExit):
                self.open(name)
        self.assertIn("your regular remote checkout on local main", self.log.getvalue())
        self.assertIn(
            "in this chat or leave them untouched and work from remote main without them.",
            self.log.getvalue(),
        )
        self.assertNotIn("wait for another chat", self.log.getvalue())
        self.assertIn(
            "An explicit local pickup request authorizes --edits process",
            self.log.getvalue(),
        )
        self.assertNotIn("changed since", self.log.getvalue())
        self.log.seek(0)
        self.log.truncate()
        source.write_text("two")
        with self.assertRaises(SystemExit):
            self.open("a", "process")
        self.assertIn(
            "changed since the previous decision. Ask again.", self.log.getvalue()
        )
        self.assertNotIn("authorizes --edits process", self.log.getvalue())
        self.assertEqual(turn.head(), self.base)
        self.open("c", "continue")
        self.assertFalse(source.exists())
        with self.assertRaises(SystemExit):
            self.open("b", "process")
        self.open("a", "process")
        self.assertEqual(source.read_text(), "two")
        self.open("d")
        self.assertNotIn("private-name", self.log.getvalue())
        self.assertEqual(self.log.getvalue().count("Follow Handle"), 1)

    def test_disappearing_edits_clear_the_pending_decision(self):
        source = self.root / "manual"
        source.touch()
        with self.assertRaises(SystemExit):
            self.open("a")
        source.unlink()
        self.open("a", "process")
        self.assertEqual(turn.head(), self.base)
        self.validate.assert_not_called()
        source.touch()
        with self.assertRaises(SystemExit):
            self.open("a", "process")

    def test_push_precedes_detached_validation(self):
        Path("new").write_text("saved")
        with self.assertRaises(SystemExit):
            self.open("a")
        (self.root / ".git/hooks").mkdir(exist_ok=True)
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)

        def validate(base, commit):
            self.assertEqual(base, self.base)
            self.assertEqual(p.git("branch", "--show-current"), "")
            self.assertEqual(p.tip(), commit)
            (self.root / "new").write_text("later")
            self.assertEqual(Path("new").read_text(), "saved")

        self.validate.side_effect = validate
        p.begin(
            Namespace(
                chat=chat_id("a"),
                new=False,
                model="test",
                edits="process",
                delivery=None,
            ),
            turn.preserve,
        )
        self.validate.assert_called_once()
        self.assertEqual((self.root / "new").read_text(), "later")

    def prepare_checks(self):
        self.open("a")
        Path("system/scripts").mkdir(parents=True)
        Path("system/scripts/check-links.py").write_text("pass\n")
        self.commit("checker")
        return turn.head()

    def test_pickup_formats_saved_files_even_when_lint_fails(self):
        base = self.prepare_checks()
        Path("a file.py").write_text("import os\nx=missing\n")
        Path("references").mkdir()
        Path("references/source.py").write_text("x=2\n")
        self.commit("preserve")
        saved = turn.head()
        validate_snapshot(base, saved)
        self.assertEqual(turn.head(), saved)
        self.assertEqual(p.git("show", "HEAD:a file.py"), "import os\nx=missing")
        self.assertEqual(p.git("diff", "--cached", "--name-only"), "a file.py")
        self.assertEqual(Path("a file.py").read_text(), "x = missing\n")
        self.assertIn("Record the validation findings", self.log.getvalue())

    def test_pickup_preserves_overlapping_newer_edit(self):
        base = self.prepare_checks()
        Path("shared.py").write_text("x=1\n")
        self.commit("preserve")
        saved = turn.head()
        Path("shared.py").write_text("x=2\n")
        self.commit("advance")
        validate_snapshot(base, saved)
        self.assertIn("Record the validation findings", self.log.getvalue())
        self.assertEqual(Path("shared.py").read_text(), "x=2\n")
        self.assertIsNone(p.batch())

    def test_staged_and_saved_markdown_use_same_formatter(self):
        base = self.prepare_checks()
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(scripts.parent.parent / name, name)
        # Use the suite's prepared tools without downloading inside the fixture.
        common = Path(p.git("rev-parse", "--path-format=absolute", "--git-common-dir"))
        cache = common / "buddy/tools"
        cache.mkdir(parents=True)
        with contextlib.chdir(scripts.parent.parent):
            source = prepare_tools(hook=False).parents[1]
        (cache / source.name).symlink_to(source, target_is_directory=True)
        note = Path("a note.md")
        note.write_text("# Title\n\n\n\nBody\n")
        self.commit("preserve")
        validate_snapshot(base, turn.head())
        self.setup_tools.assert_called_once_with()
        self.assertNotIn("Record the validation findings", self.log.getvalue())
        self.assertEqual(note.read_text(), "# Title\n\nBody\n")
        other = Path("other.md")
        other.write_bytes(p.run("show", "HEAD:a note.md").stdout)
        p.git("add", "--all")
        other.write_text("unstaged\n")
        subprocess.run([sys.executable, scripts / "pre_commit.py"], check=True)
        self.assertEqual(p.git("show", ":other.md"), note.read_text().strip())
        self.assertEqual(other.read_text(), "unstaged\n")

    def test_snapshot_validation_after_main_advances(self):
        self.open("a")
        Path("system/scripts").mkdir(parents=True)
        Path("system/scripts/check-links.py").write_text(
            "from pathlib import Path\n"
            "assert (Path(__file__).parents[2] / 'shared').read_text() == 'before\\n'\n"
        )
        self.commit("checker")
        base = turn.head()
        Path("saved.txt").touch()
        self.commit("snapshot")
        saved = turn.head()
        Path("shared").write_text("later\n")
        self.commit("advance")
        validate_snapshot(base, saved)
        self.assertNotIn("Record the validation findings", self.log.getvalue())
        self.assertEqual(p.git("show", ":shared"), "later")
        self.assertIsNone(p.batch())

    def test_divergence_only_merges_in_chat(self):
        chat = self.open("a")
        Path("remote").touch()
        self.commit("concurrent")
        p.git("push", "origin", "HEAD:refs/heads/main")
        (self.root / "local").touch()
        with self.assertRaises(SystemExit):
            self.open("a")
        with self.assertRaisesRegex(SystemExit, "pending merge"):
            self.open("a", "process")
        self.assertEqual(p.git("rev-parse", "HEAD"), p.git("rev-parse", "origin/main"))
        self.assertEqual(Path.cwd(), chat)
        saved = p.git("rev-parse", "HEAD", cwd=self.root)
        self.assertEqual(p.git("rev-parse", "MERGE_HEAD"), saved)
        self.assertFalse((self.root / ".git/MERGE_HEAD").exists())
        self.assertFalse((self.root / "remote").exists())
        self.commit("reviewed merge")
        p.git("push", "origin", "HEAD:refs/heads/main")
        self.open("a")
        self.validate.assert_called_once_with(self.base, saved)
        self.assertEqual(turn.head(), p.tip())

    def test_lost_push_response_does_not_block_other_chats(self):
        Path("new").touch()
        for name in ("a", "b"):
            with self.assertRaises(SystemExit):
                self.open(name)
        with (
            patch.object(p, "tip", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            self.open("a", "process")
        self.assertIn("delivery unknown", self.log.getvalue())
        saved = p.git("rev-parse", "HEAD", cwd=self.root)
        self.assertIsNone(p.batch())
        self.open("b")
        self.assertEqual(turn.head(), saved)
        self.validate.assert_not_called()
        self.open("a")
        self.assertEqual(turn.head(), saved)
        self.assertEqual(self.log.getvalue().count("Follow Handle"), 1)

    def test_delivery_rejection_pause_and_detached_retry(self):
        Path("manual").touch()
        with self.assertRaises(SystemExit):
            self.open("a")
        pushes = []
        original = p.run

        def reject(*args, **kwargs):
            if args[0] == "push":
                pushes.append(Path.cwd())
                if len(pushes) <= 2:
                    return None
            return original(*args, **kwargs)

        with patch.object(p, "run", reject):
            with self.assertRaises(SystemExit):
                self.open("a", "process")
            saved = p.git("rev-parse", "HEAD", cwd=self.root)
            self.assertIn("delivery unpublished", self.log.getvalue())
            self.assertEqual(pushes, [self.root, Path.cwd()])
            with self.assertRaises(SystemExit):
                self.open("a")
            self.open("a", delivery="continue")
            self.assertFalse(Path("manual").exists())
            self.assertEqual(turn.head(), self.base)
            self.validate.assert_not_called()
            self.assertEqual(len(pushes), 2)
            self.open("a", delivery="recover")
            self.assertEqual(pushes[2], Path.cwd())
            self.assertNotEqual(Path.cwd(), self.root)
            self.assertEqual(p.tip(), saved)
            self.validate.assert_called_once_with(self.base, saved)

    def test_continue_keeps_conflicted_merge_intact(self):
        chat = self.open("a")
        Path("shared").write_text("remote edit")
        self.commit("remote")
        p.git("push", "origin", "HEAD:refs/heads/main")
        (self.root / "shared").write_text("manual edit")
        with self.assertRaises(SystemExit):
            self.open("a")
        with self.assertRaisesRegex(SystemExit, "pending merge"):
            self.open("a", "process")
        self.assertIn("delivery conflict", self.log.getvalue())
        unresolved = p.git("ls-files", "-u")
        self.assertTrue(unresolved)
        self.assertNotEqual(self.open("a", delivery="continue"), chat)
        self.assertEqual(Path("shared").read_text(), "remote edit")
        self.assertEqual(p.git("ls-files", "-u", cwd=chat), unresolved)
        self.assertEqual((self.root / "shared").read_text(), "manual edit")
        self.validate.assert_not_called()

    def test_failed_commit_can_be_left_alone(self):
        Path("manual").touch()
        with self.assertRaises(SystemExit):
            self.open("a")
        with self.assertRaises(SystemExit):
            p.begin(
                Namespace(
                    chat=chat_id("a"),
                    new=False,
                    model="test",
                    edits="process",
                    delivery=None,
                ),
                lambda *_: sys.exit(1),
            )
        self.assertIn("delivery uncommitted", self.log.getvalue())
        self.open("a", "continue")
        self.assertTrue((self.root / "manual").exists())
        self.assertEqual(p.tip(), self.base)

    def test_transient_fetch_recovers_without_another_push(self):
        Path("manual").touch()
        with self.assertRaises(SystemExit):
            self.open("a")
        original = p.tip

        def retry():
            if not getattr(retry, "failed", False):
                retry.failed = True
                raise SystemExit
            return original()

        with patch.object(p, "tip", retry):
            self.open("a", "process")
        self.assertEqual(turn.head(), p.tip())
        self.assertNotIn("delivery unknown", self.log.getvalue())

    def test_start_and_finish_hold_same_lock_during_pull(self):
        run = p.run
        pulls = []

        def check_lock(*args, **kwargs):
            if args[0] == "pull":
                with (
                    (self.root / ".git" / "buddy-refresh.lock").open("a") as lock,
                    self.assertRaises(BlockingIOError),
                ):
                    p.fcntl.flock(lock, p.fcntl.LOCK_EX | p.fcntl.LOCK_NB)
                pulls.append(args)
            return run(*args, **kwargs)

        with patch.object(p, "run", check_lock):
            self.open("reader")
            p.end()
        self.assertEqual(len(pulls), 2)

    def test_buddy_pull_and_status_precede_connected_startup(self):
        operations = []
        run = p.run

        def trace(*args, **kwargs):
            if args[0] in ("pull", "fetch"):
                operations.append(args[0])
            return run(*args, **kwargs)

        def connected(root):
            self.assertEqual(root, self.root)
            self.assertIn("remote: main pull verified\n", self.log.getvalue())
            self.assertIn("remote regular checkout:\n# branch.oid", self.log.getvalue())
            self.assertIn("remote chat worktree:\n# branch.oid", self.log.getvalue())
            self.assertEqual(self.log.getvalue().count("changes: clean"), 2)
            operations.append("connected")

        with (
            patch.object(p, "run", trace),
            patch.object(turn, "prepare_connected", connected),
        ):
            turn.start(
                Namespace(
                    chat=chat_id("reader"),
                    new=False,
                    edits=None,
                    delivery=None,
                    model="test",
                )
            )
            self.setup_tools.assert_called_once_with()
        self.assertEqual(operations, ["pull", "fetch", "connected"])

    def test_other_branch_skips_regular_work_until_back_on_main(self):
        self.open("writer")
        Path("incoming").touch()
        self.commit("incoming")
        p.git("push", "origin", "HEAD:refs/heads/main")
        os.chdir(self.root)
        p.git("switch", "-c", "session")
        Path("shared").write_text("local")
        with (
            patch.object(p, "manual", side_effect=AssertionError),
            patch.object(turn, "prepare_connected") as connected,
        ):
            turn.start(
                Namespace(
                    chat=None, new=True, edits=None, delivery=None, model="test model"
                )
            )
            output = self.log.getvalue()
            self.assertIn("read-only question needs a journal entry", output)
            self.assertIn(
                f"uv run python system/scripts/turn.py finish --head {turn.head()} "
                "--model 'test model' --subject ",
                output,
            )
            self.assertEqual(uuid.UUID(Path.cwd().parent.name).version, 4)
            connected.assert_called_once_with(self.root)
            self.assertTrue(Path("incoming").exists())
            self.assertEqual(p.git("branch", "--show-current"), "")
            self.assertEqual(
                p.git("branch", "--show-current", cwd=self.root), "session"
            )
            self.assertEqual((self.root / "shared").read_text(), "local")
            self.assertIn("startup pull skipped " + p.OFF_MAIN, self.log.getvalue())
            p.end()
            self.assertFalse((self.root / "incoming").exists())
        (self.root / "shared").write_text("before\n")
        p.git("switch", "main", cwd=self.root)
        p.end()
        self.assertTrue((self.root / "incoming").exists())

    def test_detached_regular_and_branch_change_before_refresh(self):
        self.open("reader")
        p.git("switch", "--detach", cwd=self.root)
        with patch.object(p, "manual", side_effect=AssertionError):
            p.end()
            self.open("reader")
            self.assertIn("refresh skipped " + p.OFF_MAIN, self.log.getvalue())
            Path("local").touch()
            with self.assertRaisesRegex(SystemExit, "unfinished chat"):
                self.open("reader")

    def test_start_pulls_before_detached_fetch(self):
        self.open("writer")
        Path("incoming").touch()
        self.commit("incoming")
        p.git("push", "origin", "HEAD:refs/heads/main")
        tip = p.tip

        def check_regular():
            self.assertTrue((self.root / "incoming").exists())
            return tip()

        with patch.object(p, "tip", check_regular):
            self.open("reader")
        self.assertTrue(Path("incoming").exists())

    def test_start_pull_failure_has_options_and_independent_fetch(self):
        run = p.run

        def refuse(*args, **kwargs):
            if args[0] == "pull":
                return subprocess.CompletedProcess(
                    args, 1, stderr=b"fast-forward private-name"
                )
            return run(*args, **kwargs)

        with patch.object(p, "run", refuse):
            self.open("reader")
        self.assertEqual(turn.head(), self.base)
        self.assertIn("compare local and remote main", self.log.getvalue())
        self.assertNotIn("main pull verified", self.log.getvalue())
        self.assertNotIn("private-name", self.log.getvalue())

    def test_dirty_start_and_finish_offer_choices_without_pulling(self):
        Path("manual").touch()
        with patch.object(p, "run", wraps=p.run) as run:
            self.open("reader", "continue")
            p.end()
        self.assertFalse(any(call.args[0] == "pull" for call in run.call_args_list))
        self.assertEqual(self.log.getvalue().count("pick up the edits in this chat"), 2)

    def test_name_comes_from_origin_or_folder(self):
        for url in (
            "git@github.com:me/MyBuddy.git",
            "https://github.com/me/MyBuddy",
            "ssh://git@example.org/me/MyBuddy.git/",
        ):
            p.git("remote", "set-url", "origin", url)
            self.assertEqual(p.buddy_name(), "MyBuddy")
        p.git("remote", "remove", "origin")
        self.assertEqual(p.buddy_name(), "repo")

    def test_end_reports_every_checkout_after_refresh(self):
        Path("domains").mkdir()
        Path("domains/README.md").write_text(
            "---\nrepositories:\n  other:\n    path: gone\n---\n"
        )
        self.commit("registry")
        p.git("push", "origin", "main")
        self.open("reader")
        Path("private-name").touch()
        turn.end()
        report = self.log.getvalue()
        self.assertRegex(
            report,
            r"remote regular checkout:\n(# .*\n)+changes: clean\n"
            r"remote chat worktree:\n(# .*\n)+changes: untracked\n"
            r"other: status unavailable\. missing checkout",
        )
        self.assertNotIn("private-name", report)

    def test_refresh_and_preappend(self):
        a = self.open("a")
        b = self.open("b")
        os.chdir(a)
        Path("first").touch()
        self.commit("a")
        p.git("push", "origin", "HEAD:refs/heads/main")
        os.chdir(b)
        Path("second").touch()
        args = Namespace(head=self.base)
        turn.advance(args)
        self.assertTrue(Path("first").exists() and Path("second").exists())
        self.assertIsNone(p.refresh(args.head))
        self.assertIsNone(p.refresh())
        (self.root / "manual").touch()
        self.assertEqual(p.refresh()[0], "skipped")
        self.assertTrue((self.root / "manual").exists())
        (self.root / "manual").unlink()
        p.git("remote", "remove", "origin")
        self.assertEqual(p.refresh()[0], "failed")

    def test_competing_push(self):
        a = self.open("a")
        b = self.open("b")
        for path, name, minute in ((a, "a", "02"), (b, "b", "01")):
            os.chdir(path)
            Path(name).touch()
            Path("journal.md").write_text(
                f"# Day\n\n## 2026-01-01T10:{minute}:00+02:00\n\n{name}\n"
            )
            self.commit(name)
            state = {"commit": turn.head(), "journal": "journal.md", "message": "test"}
            record = turn.state_path(self.base)
            p.save(record, state)
            p.publish(state, record, self.commit)
            self.assertFalse(record.exists())
        self.assertTrue(Path("a").exists() and Path("b").exists())
        self.assertEqual(turn.head(), p.tip())
        data = Path("journal.md").read_text()
        self.assertEqual(data.count("## "), 2)
        self.assertLess(data.index("10:01"), data.index("10:02"))

    def test_overlap_needs_review(self):
        a = self.open("a")
        b = self.open("b")
        for path in (a, b):
            os.chdir(path)
            Path("shared").write_text(str(path))
            self.commit("parallel")
        p.git("push", "origin", "HEAD:refs/heads/main")
        os.chdir(a)
        record = turn.state_path(self.base)
        state = {"commit": turn.head(), "message": "test"}
        p.save(record, state)
        with self.assertRaisesRegex(SystemExit, "Review overlapping"):
            p.publish(state, record, self.commit)
        Path("shared").write_text("resolved")
        p.git("add", "--all")
        p.publish(json.loads(record.read_text()), record, self.commit, True)
        self.assertEqual(turn.head(), p.tip())

    def test_refresh_guard_and_unverified_result(self):
        self.open("guard")
        (self.root / ".git" / "CHERRY_PICK_HEAD").write_text(self.base)
        self.assertEqual(p.refresh()[0], "skipped")
        (self.root / ".git" / "CHERRY_PICK_HEAD").unlink()
        with patch.object(p, "includes", return_value=False):
            self.assertEqual(p.refresh()[0], "unverified")
        Path("local").touch()
        with self.assertRaisesRegex(SystemExit, "unfinished chat"):
            self.open("guard")

    def test_history_change_is_not_an_append(self):
        with self.assertRaises(ValueError):
            p.journal_merge(b"old", b"edited", b"old")
