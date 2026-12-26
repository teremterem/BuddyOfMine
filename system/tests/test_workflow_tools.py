"""Exercise retry, review, merge and formatting behavior without a live remote."""

import io
import json
import runpy
import subprocess
import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import checkpoint_merge
    import items
    import turn

    record = runpy.run_path(str(scripts / "review-item.py"))["record"]


class TestWorkflow:
    @pytest.fixture(autouse=True)
    def notebook(self, tmp_path, monkeypatch):
        self.setup_tools = MagicMock()
        monkeypatch.setattr(turn.buddy_tools, "prepare", self.setup_tools)
        monkeypatch.chdir(tmp_path)

    def test_start_checks_moved_guides_for_changes_and_instruction_version(
        self, monkeypatch
    ):
        monkeypatch.syspath_prepend(scripts)
        monkeypatch.setattr("repositories.prepare", MagicMock())
        git = MagicMock(return_value=b"")
        monkeypatch.setattr(turn, "git", git)
        monkeypatch.setattr(turn.parallel, "begin", lambda *_: ("base", Path(".")))
        monkeypatch.setattr(turn, "report_buddy", MagicMock())
        turn.start(Namespace(model="test"))
        for command in ("diff", "ls-tree"):
            (args,) = [
                call.args for call in git.call_args_list if call.args[0] == command
            ]
            assert "system/docs/structure.md" in args
            assert "system/docs/item-workflow.md" in args

    def test_review_reuses_id_and_extends_both_copies(self):
        note = items.DOMAINS / "project.md"
        note.parent.mkdir()
        items.PRIORITIES.mkdir()
        note.write_text("# Project\n")
        args = Namespace(
            note=note, heading="# Project", after=None, description="Review tests."
        )
        url = "https://github.com/example/project/pull/1"
        first, second = "a" * 40, "b" * 40
        pr = {"number": 1, "url": url}
        overview = f"[PR #1]({url})"
        record(args, pr, [first])
        (key,) = items.validate(items.read_notes())
        for path in (note, items.UNPLANNED):
            assert overview in path.read_text()

        for _ in range(2):
            record(args, pr, [first, second])
        assert list(items.validate(items.read_notes())) == [key]
        for path in (note, items.UNPLANNED):
            text = path.read_text()
            assert text.count("Review tests.") == 1
            assert text.count(overview) == 1
            for sha in (first, second):
                link = f"[commit {sha[:7]}]({url}/commits/{sha})"
                assert text.count(link) == 1

    def test_commit_message_keeps_the_model_identity_unchanged(self):
        assert (
            turn.commit_message("Fix it", "Claude Opus 5.6 (claude-opus-5-6)")
            == "Fix it — Claude Opus 5.6 (claude-opus-5-6)"
        )

    def test_every_turn_commit_uses_the_shared_message_format(self, monkeypatch):
        model = "Claude Opus 5.6 (claude-opus-5-6)"
        suffix = " — Claude Opus 5.6 (claude-opus-5-6)"
        base = "a" * 40
        args = Namespace(head=base, model=model, subject="Fix it")
        git = MagicMock()
        monkeypatch.setattr(turn, "head", lambda: base)
        monkeypatch.setattr(turn, "dirty", lambda *_: True)
        monkeypatch.setattr(turn, "advance", MagicMock())
        monkeypatch.setattr(turn, "resume", MagicMock())
        monkeypatch.setattr(turn, "git", git)
        monkeypatch.setattr(
            turn.journal_tools, "handled_elsewhere", MagicMock(return_value=set())
        )

        turn.preserve(base, model)
        assert git.call_args_list[-1].args[-1] == "Preserve manual changes" + suffix

        state = turn.state_path(base)
        turn.followup(args)
        assert json.loads(state.read_text())["message"] == "Fix it" + suffix
        state.unlink()

        monkeypatch.setattr(sys, "stdin", io.StringIO("Entry."))
        formatted = MagicMock(return_value=Namespace(stdout=b"Entry."))
        monkeypatch.setattr(turn.subprocess, "run", formatted)
        self.setup_tools.return_value = Path("tools")
        turn.finish(args)
        assert json.loads(state.read_text())["message"] == "Fix it" + suffix

    def test_resume_after_failed_push_does_not_repeat_commit(self, monkeypatch):
        base = "a" * 40
        revision = "b" * 40
        args = Namespace(head=base)
        state = turn.state_path(base)
        state.parent.mkdir()
        journal = Path("journal.md")
        journal.write_text("before\n")
        state.write_text(
            json.dumps(
                {
                    "journal": str(journal),
                    "entry": "entry\n",
                    "before": turn.digest(journal.read_bytes()),
                    "formatted": turn.digest(b"before\nentry\n"),
                    "message": "subject",
                }
            )
        )
        head = MagicMock(return_value=base)

        def commit(message):
            head.return_value = revision

        commit_turn = MagicMock(side_effect=commit)
        git = MagicMock()
        monkeypatch.setattr(turn, "head", head)
        monkeypatch.setattr(turn, "commit_turn", commit_turn)
        monkeypatch.setattr(turn, "git", git)
        monkeypatch.setattr(turn, "dirty", MagicMock(return_value=False))
        for name, stub in {
            "run": MagicMock(return_value=Namespace(returncode=0)),
            "git": MagicMock(return_value=revision),
            "batch": MagicMock(return_value=None),
            "includes": MagicMock(return_value=True),
            "tip": MagicMock(
                side_effect=[subprocess.CalledProcessError(1, "push"), revision]
            ),
        }.items():
            monkeypatch.setattr(turn.parallel, name, stub)
        with pytest.raises(subprocess.CalledProcessError):
            turn.resume(args)
        assert state.exists()
        turn.resume(args)
        commit_turn.assert_called_once_with("subject")
        assert journal.read_text() == "before\nentry\n"
        git.assert_not_called()
        assert not state.exists()

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(b"import os\nx=1", b"x = 1\n", id="code"),
            pytest.param(b"import os\n", b"\n", id="emptied"),
        ],
    )
    def test_formatter_only_changes_stdin(self, source, expected):
        filename = Path("example.py")
        filename.write_bytes(b"unstaged = True\n")
        result = subprocess.run(
            [sys.executable, scripts / "format-staged-python.py", filename],
            input=source,
            capture_output=True,
            check=True,
        )
        assert result.stdout == expected
        assert filename.read_bytes() == b"unstaged = True\n"


class TestMergeReadiness:
    @pytest.fixture(autouse=True)
    def pull_request(self, monkeypatch):
        self.pr = {
            "state": "OPEN",
            "isDraft": False,
            "isCrossRepository": False,
            "url": "url",
            "title": "title",
            "headRefOid": "head",
            "baseRefOid": "base",
            "headRefName": "main",
            "baseRefName": "curated",
            "mergeable": "MERGEABLE",
            "statusCheckRollup": [{"name": "tests", "status": "IN_PROGRESS"}],
        }
        self.snapshot = MagicMock()
        self.sleep = MagicMock()
        monkeypatch.setattr(checkpoint_merge.checkpoint, "snapshot", self.snapshot)
        monkeypatch.setattr(checkpoint_merge.time, "sleep", self.sleep)

    def test_waits_for_success_on_same_revision(self):
        self.snapshot.return_value = dict(
            self.pr, statusCheckRollup=[{"conclusion": "SUCCESS"}]
        )
        checkpoint_merge.ready(7, self.pr)
        self.sleep.assert_called_once_with(1)
        self.snapshot.assert_called_once_with(7)

    def test_rejects_changed_head_even_with_green_checks(self):
        self.snapshot.return_value = dict(
            self.pr, headRefOid="new", statusCheckRollup=[]
        )
        with pytest.raises(SystemExit, match="PR changed"):
            checkpoint_merge.ready(7, self.pr)

    def test_failed_check_stops_immediately(self):
        self.pr["statusCheckRollup"] = [{"context": "lint", "state": "FAILURE"}]
        with pytest.raises(SystemExit, match="lint .*FAILURE"):
            checkpoint_merge.ready(7, self.pr)
        self.snapshot.assert_not_called()
        self.sleep.assert_not_called()
