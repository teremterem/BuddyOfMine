"""Exercise retry, review, merge and formatting behavior without a live remote."""

import contextlib
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import checkpoint_merge
    import items
    import turn

    record = runpy.run_path(str(scripts / "review-item.py"))["record"]


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.setup_tools = self.enterContext(patch.object(turn.buddy_tools, "prepare"))
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(folder))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_start_checks_moved_guides_for_changes_and_instruction_version(self):
        self.enterContext(patch.object(sys, "path", [str(scripts), *sys.path]))
        self.enterContext(patch("repositories.prepare"))
        git = self.enterContext(patch.object(turn, "git", return_value=b""))
        self.enterContext(
            patch.object(turn.parallel, "begin", return_value=("base", Path(".")))
        )
        self.enterContext(patch.object(turn, "report_buddy"))
        turn.start(Namespace(model="test"))
        for command in ("diff", "ls-tree"):
            (args,) = [
                call.args for call in git.call_args_list if call.args[0] == command
            ]
            self.assertIn("system/docs/structure.md", args)
            self.assertIn("system/docs/item-workflow.md", args)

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
            self.assertIn(overview, path.read_text())

        for _ in range(2):
            record(args, pr, [first, second])
        self.assertEqual(list(items.validate(items.read_notes())), [key])
        for path in (note, items.UNPLANNED):
            text = path.read_text()
            self.assertEqual(text.count("Review tests."), 1)
            self.assertEqual(text.count(overview), 1)
            for sha in (first, second):
                link = f"[commit {sha[:7]}]({url}/commits/{sha})"
                self.assertEqual(text.count(link), 1)

    def test_commit_message_keeps_the_model_identity_unchanged(self):
        self.assertEqual(
            turn.commit_message("Fix it", "Claude Opus 5.6 (claude-opus-5-6)"),
            "Fix it — Claude Opus 5.6 (claude-opus-5-6)",
        )

    def test_every_turn_commit_uses_the_shared_message_format(self):
        model = "Claude Opus 5.6 (claude-opus-5-6)"
        suffix = " — Claude Opus 5.6 (claude-opus-5-6)"
        base = "a" * 40
        args = Namespace(head=base, model=model, subject="Fix it")
        self.enterContext(patch.object(turn, "head", return_value=base))
        self.enterContext(patch.object(turn, "dirty", return_value=True))
        self.enterContext(patch.object(turn, "advance"))
        self.enterContext(patch.object(turn, "resume"))
        git = self.enterContext(patch.object(turn, "git"))

        turn.preserve(base, model)
        self.assertEqual(
            git.call_args_list[-1].args[-1], "Preserve manual changes" + suffix
        )

        state = turn.state_path(base)
        turn.followup(args)
        self.assertEqual(json.loads(state.read_text())["message"], "Fix it" + suffix)
        state.unlink()

        self.enterContext(patch.object(sys, "stdin", io.StringIO("Entry.")))
        self.enterContext(
            patch.object(
                turn.subprocess, "run", return_value=Namespace(stdout=b"Entry.")
            )
        )
        self.setup_tools.return_value = Path("tools")
        turn.finish(args)
        self.assertEqual(json.loads(state.read_text())["message"], "Fix it" + suffix)

    def test_resume_after_failed_push_does_not_repeat_commit(self):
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
        head = self.enterContext(patch.object(turn, "head", return_value=base))

        def commit(message):
            head.return_value = revision

        commit_turn = self.enterContext(
            patch.object(turn, "commit_turn", side_effect=commit)
        )
        git = self.enterContext(patch.object(turn, "git"))
        self.enterContext(patch.object(turn, "dirty", return_value=False))
        self.enterContext(
            patch.object(turn.parallel, "run", return_value=Namespace(returncode=0))
        )
        self.enterContext(patch.object(turn.parallel, "git", return_value=revision))
        self.enterContext(patch.object(turn.parallel, "batch", return_value=None))
        self.enterContext(patch.object(turn.parallel, "includes", return_value=True))
        self.enterContext(
            patch.object(
                turn.parallel,
                "tip",
                side_effect=[subprocess.CalledProcessError(1, "push"), revision],
            )
        )
        with self.assertRaises(subprocess.CalledProcessError):
            turn.resume(args)
        self.assertTrue(state.exists())
        turn.resume(args)
        commit_turn.assert_called_once_with("subject")
        self.assertEqual(journal.read_text(), "before\nentry\n")
        git.assert_not_called()
        self.assertFalse(state.exists())

    def test_formatter_only_changes_stdin(self):
        filename = Path("example.py")
        filename.write_bytes(b"unstaged = True\n")
        for source, expected in [
            (b"import os\nx=1", b"x = 1\n"),
            (b"import os\n", b"\n"),
        ]:
            result = subprocess.run(
                [sys.executable, scripts / "format-staged-python.py", filename],
                input=source,
                capture_output=True,
                check=True,
            )
            self.assertEqual(result.stdout, expected)
            self.assertEqual(filename.read_bytes(), b"unstaged = True\n")


class MergeReadinessTest(unittest.TestCase):
    def setUp(self):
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
        self.snapshot = self.enterContext(
            patch.object(checkpoint_merge.checkpoint, "snapshot")
        )
        self.sleep = self.enterContext(patch.object(checkpoint_merge.time, "sleep"))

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
        with self.assertRaisesRegex(SystemExit, "PR changed"):
            checkpoint_merge.ready(7, self.pr)

    def test_failed_check_stops_immediately(self):
        self.pr["statusCheckRollup"] = [{"context": "lint", "state": "FAILURE"}]
        with self.assertRaisesRegex(SystemExit, "lint .*FAILURE"):
            checkpoint_merge.ready(7, self.pr)
        self.snapshot.assert_not_called()
        self.sleep.assert_not_called()
