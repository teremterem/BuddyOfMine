"""Exercise two detached checkouts against a real bare remote."""

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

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


class TestChats:
    @pytest.fixture(autouse=True)
    def repo(self, tmp_path, monkeypatch, capsys):
        folder = tmp_path
        self.capsys = capsys
        self.printed = ""
        self.setup_tools = MagicMock()
        self.validate = MagicMock()
        monkeypatch.syspath_prepend(scripts)
        monkeypatch.setattr(turn.buddy_tools, "prepare", self.setup_tools)
        monkeypatch.setattr(turn, "validate_preservation", self.validate)
        monkeypatch.setenv("HOME", str(folder))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.chdir(folder)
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

    def log(self):
        """Return everything printed since the test began or last cleared it."""
        self.printed += self.capsys.readouterr().out
        return self.printed

    def clear_log(self):
        self.capsys.readouterr()
        self.printed = ""

    def commit(self, message):
        p.git("add", "--all")
        p.git("commit", "-m", message)

    def open(self, name, edits=None, delivery=None, worktrees="../worktrees"):
        os.chdir(self.root)
        p.begin(
            Namespace(
                chat=chat_id(name),
                new=False,
                model="test",
                edits=edits,
                delivery=delivery,
                worktrees=str(worktrees),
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
            assert not (chat / "node_modules").exists()
            assert not any(
                "core.hooksPath" in call.args[0] for call in commands.call_args_list
            )
            assert all(call.args[0][0] == "git" for call in commands.call_args_list)
        p.git("config", "core.hooksPath", "custom")
        assert self.open("bare") == chat
        assert p.git("config", "core.hooksPath") == "custom"

    def test_generated_id_before_decision_and_reuse_after_interruption(self):
        Path("edit").touch()
        with (
            patch.dict(os.environ, CODEX_THREAD_ID="ignored"),
            pytest.raises(SystemExit),
        ):
            p.begin(
                Namespace(
                    chat=None,
                    new=True,
                    edits=None,
                    delivery=None,
                    worktrees="../worktrees",
                ),
                turn.preserve,
            )
        output = self.log()
        name = output.split("--chat ")[1].split()[0]
        assert uuid.UUID(name).version == 4
        assert "context compaction" in output
        assert "locate this conversation's worktree" in output
        assert (self.root / ".git/buddy" / f"{name}.json").exists()
        chat = self.open(name, "continue")
        Path(".cache").mkdir()
        Path(".cache/finish-pending.json").touch()
        (self.root / "edit").unlink()
        with pytest.raises(SystemExit, match="resume --head pending"):
            self.open(name)
        assert chat == Path.cwd()
        assert self.log().count("--chat " + name) == 3

    def test_worktree_goes_where_the_harness_keeps_them(self):
        name = chat_id("a")
        inside = self.open("a", worktrees=".harness/worktrees")
        assert inside == self.root / ".harness/worktrees" / name / "repo"
        # A nested worktree must not look like a local edit of the regular checkout.
        assert p.git("status", "--porcelain", cwd=self.root) == ""
        Path("draft").touch()
        assert p.git("status", "--porcelain") == "?? draft"
        Path("draft").unlink()
        elsewhere = self.open("b", worktrees="~/harness")
        assert elsewhere == Path.home() / "harness" / chat_id("b") / "repo"
        assert not (elsewhere.parent / ".gitignore").exists()
        # A chat keeps its worktree when a later turn names another folder.
        assert self.open("a", worktrees="~/harness") == inside
        assert not (Path.home() / "harness" / name).exists()

    def test_start_requires_a_worktree_folder(self):
        result = subprocess.run(
            [sys.executable, scripts / "turn.py", "start", "--new"],
            check=False,
            capture_output=True,
        )
        assert result.returncode == 2
        assert b"--worktrees" in result.stderr

    def test_start_requires_exactly_one_identity_option(self):
        for options in ([], ["--new", "--chat", "x"]):
            result = subprocess.run(
                [
                    sys.executable,
                    scripts / "turn.py",
                    "start",
                    "--worktrees",
                    "x",
                    *options,
                ],
                check=False,
                capture_output=True,
            )
            assert result.returncode == 2
            assert b"--new" in result.stderr
        for name in (None, "", "../unsafe", "a.b", "reader"):
            with pytest.raises(SystemExit):
                p.identity(name)
        assert p.identity(None, True) != p.identity(None, True)

    def test_batch_approval_and_change(self):
        source = Path("private-name")
        source.write_text("one")
        for name in ("a", "b"):
            with pytest.raises(SystemExit):
                self.open(name)
        assert "your regular remote checkout on local main" in self.log()
        assert (
            "in this chat or leave them untouched and work from remote main without them."
            in self.log()
        )
        assert "wait for another chat" not in self.log()
        assert (
            "An explicit local pickup request authorizes --edits process" in self.log()
        )
        assert "changed since" not in self.log()
        self.clear_log()
        source.write_text("two")
        with pytest.raises(SystemExit):
            self.open("a", "process")
        assert "changed since the previous decision. Ask again." in self.log()
        assert "authorizes --edits process" not in self.log()
        assert turn.head() == self.base
        self.open("c", "continue")
        assert not source.exists()
        with pytest.raises(SystemExit):
            self.open("b", "process")
        self.open("a", "process")
        assert source.read_text() == "two"
        self.open("d")
        assert "private-name" not in self.log()
        assert self.log().count("Follow Handle") == 1

    def test_disappearing_edits_clear_the_pending_decision(self):
        source = self.root / "manual"
        source.touch()
        with pytest.raises(SystemExit):
            self.open("a")
        source.unlink()
        self.open("a", "process")
        assert turn.head() == self.base
        self.validate.assert_not_called()
        source.touch()
        with pytest.raises(SystemExit):
            self.open("a", "process")

    def test_push_precedes_detached_validation(self):
        Path("new").write_text("saved")
        with pytest.raises(SystemExit):
            self.open("a")
        (self.root / ".git/hooks").mkdir(exist_ok=True)
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)

        def validate(base, commit):
            assert base == self.base
            assert p.git("branch", "--show-current") == ""
            assert p.tip() == commit
            (self.root / "new").write_text("later")
            assert Path("new").read_text() == "saved"

        self.validate.side_effect = validate
        p.begin(
            Namespace(
                chat=chat_id("a"),
                new=False,
                model="test",
                edits="process",
                delivery=None,
                worktrees="../worktrees",
            ),
            turn.preserve,
        )
        self.validate.assert_called_once()
        assert (self.root / "new").read_text() == "later"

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
        assert turn.head() == saved
        assert p.git("show", "HEAD:a file.py") == "import os\nx=missing"
        assert p.git("diff", "--cached", "--name-only") == "a file.py"
        assert Path("a file.py").read_text() == "x = missing\n"
        assert "Record the validation findings" in self.log()

    def test_pickup_preserves_overlapping_newer_edit(self):
        base = self.prepare_checks()
        Path("shared.py").write_text("x=1\n")
        self.commit("preserve")
        saved = turn.head()
        Path("shared.py").write_text("x=2\n")
        self.commit("advance")
        validate_snapshot(base, saved)
        assert "Record the validation findings" in self.log()
        assert Path("shared.py").read_text() == "x=2\n"
        assert p.batch() is None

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
        assert "Record the validation findings" not in self.log()
        assert note.read_text() == "# Title\n\nBody\n"
        other = Path("other.md")
        other.write_bytes(p.run("show", "HEAD:a note.md").stdout)
        p.git("add", "--all")
        other.write_text("unstaged\n")
        subprocess.run([sys.executable, scripts / "pre_commit.py"], check=True)
        assert p.git("show", ":other.md") == note.read_text().strip()
        assert other.read_text() == "unstaged\n"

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
        assert "Record the validation findings" not in self.log()
        assert p.git("show", ":shared") == "later"
        assert p.batch() is None

    def test_divergence_only_merges_in_chat(self):
        chat = self.open("a")
        Path("remote").touch()
        self.commit("concurrent")
        p.git("push", "origin", "HEAD:refs/heads/main")
        (self.root / "local").touch()
        with pytest.raises(SystemExit):
            self.open("a")
        with pytest.raises(SystemExit, match="pending merge"):
            self.open("a", "process")
        assert p.git("rev-parse", "HEAD") == p.git("rev-parse", "origin/main")
        assert Path.cwd() == chat
        saved = p.git("rev-parse", "HEAD", cwd=self.root)
        assert p.git("rev-parse", "MERGE_HEAD") == saved
        assert not (self.root / ".git/MERGE_HEAD").exists()
        assert not (self.root / "remote").exists()
        self.commit("reviewed merge")
        p.git("push", "origin", "HEAD:refs/heads/main")
        self.open("a")
        self.validate.assert_called_once_with(self.base, saved)
        assert turn.head() == p.tip()

    def test_lost_push_response_does_not_block_other_chats(self):
        Path("new").touch()
        for name in ("a", "b"):
            with pytest.raises(SystemExit):
                self.open(name)
        with (
            patch.object(p, "tip", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            self.open("a", "process")
        assert "delivery unknown" in self.log()
        saved = p.git("rev-parse", "HEAD", cwd=self.root)
        assert p.batch() is None
        self.open("b")
        assert turn.head() == saved
        self.validate.assert_not_called()
        self.open("a")
        assert turn.head() == saved
        assert self.log().count("Follow Handle") == 1

    def test_delivery_rejection_pause_and_detached_retry(self):
        Path("manual").touch()
        with pytest.raises(SystemExit):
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
            with pytest.raises(SystemExit):
                self.open("a", "process")
            saved = p.git("rev-parse", "HEAD", cwd=self.root)
            assert "delivery unpublished" in self.log()
            assert pushes == [self.root, Path.cwd()]
            with pytest.raises(SystemExit):
                self.open("a")
            self.open("a", delivery="continue")
            assert not Path("manual").exists()
            assert turn.head() == self.base
            self.validate.assert_not_called()
            assert len(pushes) == 2
            self.open("a", delivery="recover")
            assert pushes[2] == Path.cwd()
            assert Path.cwd() != self.root
            assert p.tip() == saved
            self.validate.assert_called_once_with(self.base, saved)

    def test_continue_keeps_conflicted_merge_intact(self):
        chat = self.open("a")
        Path("shared").write_text("remote edit")
        self.commit("remote")
        p.git("push", "origin", "HEAD:refs/heads/main")
        (self.root / "shared").write_text("manual edit")
        with pytest.raises(SystemExit):
            self.open("a")
        with pytest.raises(SystemExit, match="pending merge"):
            self.open("a", "process")
        assert "delivery conflict" in self.log()
        unresolved = p.git("ls-files", "-u")
        assert unresolved
        assert self.open("a", delivery="continue") != chat
        assert Path("shared").read_text() == "remote edit"
        assert p.git("ls-files", "-u", cwd=chat) == unresolved
        assert (self.root / "shared").read_text() == "manual edit"
        self.validate.assert_not_called()

    def test_failed_commit_can_be_left_alone(self):
        Path("manual").touch()
        with pytest.raises(SystemExit):
            self.open("a")
        with pytest.raises(SystemExit):
            p.begin(
                Namespace(
                    chat=chat_id("a"),
                    new=False,
                    model="test",
                    edits="process",
                    delivery=None,
                    worktrees="../worktrees",
                ),
                lambda *_: sys.exit(1),
            )
        assert "delivery uncommitted" in self.log()
        self.open("a", "continue")
        assert (self.root / "manual").exists()
        assert p.tip() == self.base

    def test_transient_fetch_recovers_without_another_push(self):
        Path("manual").touch()
        with pytest.raises(SystemExit):
            self.open("a")
        original = p.tip

        def retry():
            if not getattr(retry, "failed", False):
                retry.failed = True
                raise SystemExit
            return original()

        with patch.object(p, "tip", retry):
            self.open("a", "process")
        assert turn.head() == p.tip()
        assert "delivery unknown" not in self.log()

    def test_start_and_finish_hold_same_lock_during_pull(self):
        run = p.run
        pulls = []

        def check_lock(*args, **kwargs):
            if args[0] == "pull":
                lock = self.root / ".git" / "buddy-refresh.lock"
                with (
                    pytest.raises(TimeoutError, match="taken"),
                    p.locked(lock, wait=0, busy="taken"),
                ):
                    pass
                pulls.append(args)
            return run(*args, **kwargs)

        with patch.object(p, "run", check_lock):
            self.open("reader")
            p.end()
        assert len(pulls) == 2

    def test_a_busy_checkout_stops_start_and_only_skips_the_final_refresh(self):
        def give_up(path, *, wait, busy):
            raise TimeoutError(busy)

        with patch.object(p, "locked", give_up):
            with pytest.raises(SystemExit, match="for 10 minutes. Ask me"):
                self.open("reader")
            os.chdir(self.root)
            assert p.refresh() == ("skipped", p.BUSY)

    def test_buddy_pull_and_status_precede_connected_startup(self):
        operations = []
        run = p.run

        def trace(*args, **kwargs):
            if args[0] in ("pull", "fetch"):
                operations.append(args[0])
            return run(*args, **kwargs)

        def connected(root):
            assert root == self.root
            assert "remote: main pull verified\n" in self.log()
            assert "remote regular checkout:\n# branch.oid" in self.log()
            assert "remote chat worktree:\n# branch.oid" in self.log()
            assert self.log().count("changes: clean") == 2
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
                    worktrees="../worktrees",
                    model="test",
                )
            )
            self.setup_tools.assert_called_once_with()
        assert operations == ["pull", "fetch", "connected"]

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
                    chat=None,
                    new=True,
                    edits=None,
                    delivery=None,
                    worktrees="../worktrees",
                    model="test model",
                )
            )
            output = self.log()
            assert "read-only question needs a journal entry" in output
            assert (
                f"uv run python system/scripts/turn.py finish --head {turn.head()} "
                "--model 'test model' --subject " in output
            )
            assert uuid.UUID(Path.cwd().parent.name).version == 4
            connected.assert_called_once_with(self.root)
            assert Path("incoming").exists()
            assert p.git("branch", "--show-current") == ""
            assert p.git("branch", "--show-current", cwd=self.root) == "session"
            assert (self.root / "shared").read_text() == "local"
            assert "startup pull skipped " + p.OFF_MAIN in self.log()
            p.end()
            assert not (self.root / "incoming").exists()
        (self.root / "shared").write_text("before\n")
        p.git("switch", "main", cwd=self.root)
        p.end()
        assert (self.root / "incoming").exists()

    def test_detached_regular_and_branch_change_before_refresh(self):
        self.open("reader")
        p.git("switch", "--detach", cwd=self.root)
        with patch.object(p, "manual", side_effect=AssertionError):
            p.end()
            self.open("reader")
            assert "refresh skipped " + p.OFF_MAIN in self.log()
            Path("local").touch()
            with pytest.raises(SystemExit, match="unfinished chat"):
                self.open("reader")

    def test_start_pulls_before_detached_fetch(self):
        self.open("writer")
        Path("incoming").touch()
        self.commit("incoming")
        p.git("push", "origin", "HEAD:refs/heads/main")
        tip = p.tip

        def check_regular():
            assert (self.root / "incoming").exists()
            return tip()

        with patch.object(p, "tip", check_regular):
            self.open("reader")
        assert Path("incoming").exists()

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
        assert turn.head() == self.base
        assert "compare local and remote main" in self.log()
        assert "main pull verified" not in self.log()
        assert "private-name" not in self.log()

    def test_dirty_start_and_finish_offer_choices_without_pulling(self):
        Path("manual").touch()
        with patch.object(p, "run", wraps=p.run) as run:
            self.open("reader", "continue")
            p.end()
        assert not any(call.args[0] == "pull" for call in run.call_args_list)
        assert self.log().count("pick up the edits in this chat") == 2

    def test_name_comes_from_origin_or_folder(self):
        for url in (
            "git@github.com:me/MyBuddy.git",
            "https://github.com/me/MyBuddy",
            "ssh://git@example.org/me/MyBuddy.git/",
        ):
            p.git("remote", "set-url", "origin", url)
            assert p.buddy_name() == "MyBuddy"
        p.git("remote", "remove", "origin")
        assert p.buddy_name() == "repo"

    def test_end_reports_every_checkout_after_refresh(self):
        Path("content/domains").mkdir(parents=True)
        Path("content/domains/README.md").write_text(
            "---\nrepositories:\n  - path: gone\n    remote: git@example.org:me/other.git\n---\n"
        )
        self.commit("registry")
        p.git("push", "origin", "main")
        self.open("reader")
        Path("private-name").touch()
        turn.end()
        report = self.log()
        assert re.search(
            r"remote regular checkout:\n(# .*\n)+changes: clean\n"
            r"remote chat worktree:\n(# .*\n)+changes: untracked\n"
            r"other: status unavailable\. missing checkout",
            report,
        )
        assert "private-name" not in report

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
        assert Path("first").exists() and Path("second").exists()
        assert p.refresh(args.head) is None
        assert p.refresh() is None
        (self.root / "manual").touch()
        assert p.refresh()[0] == "skipped"
        assert (self.root / "manual").exists()
        (self.root / "manual").unlink()
        p.git("remote", "remove", "origin")
        assert p.refresh()[0] == "failed"

    def test_competing_push(self):
        a = self.open("a")
        b = self.open("b")
        for path, name, minute in ((a, "a", "02"), (b, "b", "01")):
            os.chdir(path)
            Path(name).touch()
            Path("journal.md").write_text(
                f"# Day\n\n## 2026-01-01T10:{minute}:00+02:00 — User request\n\n{name}\n"
                f"\n## 2026-01-01T10:{minute}:00+02:00 — Manual change\n\n{name} edits\n"
            )
            self.commit(name)
            state = {"commit": turn.head(), "journal": "journal.md", "message": "test"}
            record = turn.state_path(self.base)
            p.save(record, state)
            p.publish(state, record, self.commit)
            assert not record.exists()
        assert Path("a").exists() and Path("b").exists()
        assert turn.head() == p.tip()
        data = Path("journal.md").read_text()
        assert data.count("## ") == 4
        order = ["\nb\n", "\nb edits\n", "\na\n", "\na edits\n"]
        assert sorted(order, key=data.index) == order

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
        with pytest.raises(SystemExit, match="Review overlapping"):
            p.publish(state, record, self.commit)
        Path("shared").write_text("resolved")
        p.git("add", "--all")
        p.publish(json.loads(record.read_text()), record, self.commit, True)
        assert turn.head() == p.tip()

    def test_refresh_guard_and_unverified_result(self):
        self.open("guard")
        (self.root / ".git" / "CHERRY_PICK_HEAD").write_text(self.base)
        assert p.refresh()[0] == "skipped"
        (self.root / ".git" / "CHERRY_PICK_HEAD").unlink()
        with patch.object(p, "includes", return_value=False):
            assert p.refresh()[0] == "unverified"
        Path("local").touch()
        with pytest.raises(SystemExit, match="unfinished chat"):
            self.open("guard")

    def test_history_change_is_not_an_append(self):
        with pytest.raises(ValueError):
            p.journal_merge(b"old", b"edited", b"old")
