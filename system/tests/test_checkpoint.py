import contextlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import checkpoint
    import checkpoint_finish as finish
    import retire_review

    reports = runpy.run_path(str(scripts / "ritual-reports.py"))


def git(*args):
    return subprocess.check_output(
        ["git", *args], text=True, stderr=subprocess.PIPE
    ).strip()


class RitualReportTest(unittest.TestCase):
    def test_rejects_task_matches(self):
        result = subprocess.run(
            [sys.executable, scripts / "ritual-reports.py", "task-matches"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice", result.stderr)


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                BUDDY_TIMEZONE="Etc/GMT-2",
            )
        )
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(root))
        git("init", "--bare", "remote")
        git("init", "-b", "main", "local")
        self.enterContext(contextlib.chdir(root / "local"))
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        git("config", "commit.gpgsign", "false")
        git("remote", "add", "origin", str(root / "remote"))
        self.commit("base")
        git("branch", "curated")
        self.commit("main")
        self.main = git("rev-parse", "HEAD")
        git("switch", "curated")
        git("merge", "--no-ff", "main", "-m", "fixture")
        self.merge = git("rev-parse", "HEAD")
        git("switch", "main")
        git("push", "origin", "main", "curated")
        self.drafts = []
        self.pr = {
            "state": "MERGED",
            "headRefName": "main",
            "baseRefName": "curated",
            "isCrossRepository": False,
            "headRefOid": self.main,
            "mergeCommit": {"oid": self.merge},
            "title": "2026-12-12T143921+0200",
            "createdAt": "2026-12-12T12:39:21Z",
            "url": "https://github.com/test/repo/pull/1",
            "mergeable": "UNKNOWN",
            "statusCheckRollup": [],
        }
        self.enterContext(
            patch.object(
                checkpoint, "github_url", return_value="https://github.com/test/repo"
            )
        )
        self.enterContext(patch.object(checkpoint, "output", self.output))
        self.enterContext(patch.object(finish, "output", self.output))
        self.enterContext(patch.object(finish, "record", self.record))

    def commit(self, message):
        git("add", "--all")
        git("commit", "--allow-empty", "-m", message)

    def record(self, subject, body, model):
        Path("journal").mkdir(exist_ok=True)
        with Path("journal/day.md").open("a") as stream:
            stream.write(body + "\n")
        self.commit(subject)
        git("push", "origin", "main")

    def output(self, *args):
        if args[:2] == ("git", "remote"):
            return "git@github.com:test/repo.git"
        if args[0] == "git":
            return git(*args[1:])
        if args[:3] == ("gh", "repo", "view"):
            self.assertEqual(args[3], "test/repo")
            return json.dumps({"nameWithOwner": "test/repo", "isPrivate": True})
        if args[:3] == ("gh", "pr", "view"):
            self.assertEqual(args[args.index("--repo") + 1], "test/repo")
            return json.dumps(self.pr)
        if "GET" in args:
            for draft in self.drafts:
                draft["head"]["sha"] = git("rev-parse", "origin/main")
            return json.dumps(self.drafts)
        if "PATCH" in args:
            self.drafts[0]["title"] = args[args.index("-f") + 1].split("=")[1]
            return ""
        if args[2].endswith("/pulls"):

            def ref(name):
                return {
                    "ref": name,
                    "sha": git("rev-parse", "origin/" + name),
                    "repo": {"full_name": "test/repo"},
                }

            self.drafts.append(
                {
                    "number": 2,
                    "state": "open",
                    "draft": True,
                    "head": ref("main"),
                    "base": ref("curated"),
                    "created_at": "2026-12-12T12:50:21Z",
                    "title": "Checkpoint after #1",
                    "html_url": "https://github.com/test/repo/pull/2",
                }
            )
            raise SystemExit("Lost response")
        return json.dumps(self.drafts[0])

    def run_finish(self):
        finish.complete(1, "test", checkpoint.inspect)

    def test_manual_summary_is_not_a_checkpoint_record(self):
        marker = f"Merged checkpoint [PR #1]({self.pr['url']})"
        summary = Path("journal/manual-changes/2026/12/17/example.md")
        summary.parent.mkdir(parents=True)
        summary.write_text(marker)
        self.commit("summary only")
        self.assertFalse(finish.recorded(marker))
        entry = Path("journal/2026/12/17.md")
        entry.parent.mkdir(parents=True)
        entry.write_text(marker)
        self.commit("journal entry")
        self.assertTrue(finish.recorded(marker))

    def test_lost_creation_response_and_completed_retry(self):
        with self.assertRaisesRegex(SystemExit, "Lost response"):
            self.run_finish()
        self.run_finish()
        self.run_finish()
        self.assertEqual(len(self.drafts), 1)
        self.assertEqual(self.drafts[0]["title"], "2026-12-12T145021+0200")
        entries = Path("journal/day.md").read_text().splitlines()
        self.assertEqual(len(entries), 2)
        self.assertIn(f"[PR #1]({self.pr['url']})", entries[0])
        self.assertIn(f"[PR #2]({self.drafts[0]['html_url']})", entries[1])
        self.assertEqual(git("rev-parse", self.pr["title"]), self.merge)
        self.assertEqual(git("rev-list", "--count", self.merge + "..origin/main"), "2")

    def test_descriptive_title_uses_only_creation_timestamp(self):
        tag = self.pr["title"]
        self.pr["title"] += " — Changes to approval rules"
        opened = dict(self.pr, state="OPEN", mergeCommit=None, baseRefOid=self.merge)
        self.assertEqual(
            checkpoint.inspect(1, False, preparing=True, current=opened), opened
        )
        with self.assertRaisesRegex(SystemExit, "Lost response"):
            self.run_finish()
        self.run_finish()
        self.assertEqual(git("rev-parse", tag), self.merge)
        self.assertIn(self.merge, git("ls-remote", "origin", "refs/tags/" + tag))

    def test_wrong_timestamp_blocks_completion(self):
        self.pr["title"] += "0 extra digit"
        with self.assertRaisesRegex(SystemExit, "title"):
            self.run_finish()
        self.assertFalse(git("tag", "--list"))

    def test_collision(self):
        git("tag", self.pr["title"], self.main)
        with self.assertRaisesRegex(SystemExit, "collision"):
            self.run_finish()
        self.assertEqual(git("rev-parse", "HEAD"), self.main)

    def test_tree_difference(self):
        Path("new.md").write_text("new work")
        self.commit("new work")
        tip = git("rev-parse", "HEAD")
        git("push", "origin", "main")
        report = Path(".git/status.jsonl")
        with (
            patch.dict(os.environ, BUDDY_REPORT=str(report)),
            patch.object(finish, "pull", return_value={"html_url": "review"}) as pull,
        ):
            finish.synchronize("test/repo", "url", "tag", tip, self.merge)
            self.assertEqual(pull.call_args.args[1:3], ("main", "curated"))
        self.assertEqual(
            json.loads(report.read_text()),
            {
                "step": "synchronization",
                "outcome": "decision",
                "url": "review",
                "merged": self.merge,
            },
        )
        self.assertEqual(git("rev-parse", "HEAD"), tip)

    def test_recovery_resumes_only_this_checkpoint(self):
        saved = Path(".cache/finish-test.json")
        saved.parent.mkdir(exist_ok=True)
        self.enterContext(patch.object(finish.turn, "dirty", return_value=False))
        for message, resumes in [
            (finish.turn.commit_message("Record checkpoint #1", "test"), 1),
            (finish.turn.commit_message("Record successor of #1", "test"), 1),
            (finish.turn.commit_message("Record checkpoint #12", "test"), 0),
        ]:
            saved.write_text(json.dumps({"message": message, "head": "a" * 40}))
            with (
                self.subTest(message),
                patch.object(finish.subprocess, "run") as run,
            ):
                finish.recover(1)
                self.assertEqual(run.call_count, resumes)

    def test_interrupted_main_push(self):
        real = finish.turn.git

        def interrupt(*args):
            if args == ("push", "origin", "HEAD:refs/heads/main"):
                raise SystemExit("Interrupted push")
            return real(*args)

        with (
            patch.object(finish.turn, "git", interrupt),
            self.assertRaisesRegex(SystemExit, "Interrupted push"),
        ):
            self.run_finish()
        self.assertEqual(git("rev-parse", "HEAD"), self.merge)
        with self.assertRaisesRegex(SystemExit, "Lost response"):
            self.run_finish()
        self.assertEqual(git("rev-list", "--count", self.merge + "..origin/main"), "1")

    def test_mixed_changes(self):
        for name in ("one.md", "two.md"):
            Path(name).write_text("other")
        self.commit(finish.turn.commit_message("Preserve manual changes", "test"))
        git("push", "origin", "main")
        with self.assertRaisesRegex(SystemExit, "ordinary manual-change"):
            retire_review.retire(git("rev-parse", "HEAD"))
        self.assertFalse(Path("archive").exists())

    def test_review_in_nested_domain(self):
        self.check_review(Path("domains/tools/reviews/example.md"))

    def test_review_at_domain_root(self):
        self.check_review(Path("domains/example.md"))

    def check_review(self, domain):
        items = retire_review.items
        domain.parent.mkdir(parents=True)
        index = items.UNPLANNED
        index.parent.mkdir()
        self.enterContext(
            patch.object(
                retire_review,
                "github_url",
                return_value="https://github.com/example/notebook",
            )
        )
        url = "https://github.com/example/notebook/pull/94"
        label = f"- [ ] Review the rename. [PR #94]({url}), [commit {self.main[:7]}]({url}/commits/{self.main}). "
        for src, target in [(domain, index), (index, domain)]:
            src.write_text(
                "# Title\n\nIntro\n\n"
                + label
                + items.item_link("ABCDE", src, target)
                + "\n"
            )
        notes = items.read_notes()
        entries = list(items.entries(notes))
        for pr_label in ("Standing PR", "PR #93"):
            with self.subTest(pr_label=pr_label):
                alternate = {
                    path: [line.replace("[PR #94]", f"[{pr_label}]") for line in lines]
                    for path, lines in notes.items()
                }
                with self.assertRaisesRegex(SystemExit, "ordinary manual-change"):
                    retire_review.verify_pair(alternate, entries)
        with (
            patch.object(
                retire_review,
                "github_url",
                return_value="https://github.com/example/other",
            ),
            self.assertRaises(SystemExit),
        ):
            retire_review.verify_pair(notes, entries)
        self.commit("review")
        index.write_text(index.read_text().replace("[ ]", "[x]"))
        self.commit(finish.turn.commit_message("Preserve manual changes", "test"))
        git("push", "origin", "main")
        sha = git("rev-parse", "HEAD")
        retire_review.retire(sha)
        files = list(Path("archive").rglob("*.md"))
        self.assertEqual(len(files), 2)
        for src, target in [files, files[::-1]]:
            self.assertIn(items.item_link("ABCDE", src, target), src.read_text())
        self.assertNotIn("ABCDE", domain.read_text() + index.read_text())
        (summary,) = Path("journal/manual-changes").rglob("*.md")
        self.assertIn(f"[Preservation commit {sha[:7]}]", summary.read_text())


class FeedbackTest(unittest.TestCase):
    def test_parallel_and_head_guard(self):
        barrier = Barrier(5, timeout=5)

        def api(*args):
            if args[2].endswith("/pulls/1"):
                return json.dumps(
                    {
                        "state": "open",
                        "base": {"ref": "curated", "repo": {"full_name": "test/repo"}},
                        "head": {
                            "ref": "main",
                            "sha": "changed",
                            "repo": {"full_name": "test/repo"},
                        },
                    }
                )
            barrier.wait()
            return ""

        with (
            patch.dict(
                reports["feedback"].__globals__,
                output=api,
                private_repo=lambda: "test/repo",
            ),
            self.assertRaisesRegex(SystemExit, "revision changed"),
        ):
            reports["feedback"](1, "original")


class TargetTest(unittest.TestCase):
    @patch.object(checkpoint, "github_url", return_value="https://github.com/test/repo")
    def test_rejects_public_or_redirected_origin_before_pr_lookup(self, _url):
        for repo, private in (("test/repo", False), ("test/other", True)):
            data = json.dumps({"nameWithOwner": repo, "isPrivate": private})
            with patch.object(checkpoint, "output", return_value=data) as call:
                with self.assertRaisesRegex(SystemExit, "private notebook"):
                    checkpoint.standing()
                call.assert_called_once_with(
                    "gh",
                    "repo",
                    "view",
                    "test/repo",
                    "--json",
                    "nameWithOwner,isPrivate",
                )

    @patch.object(checkpoint, "private_repo", return_value="test/repo")
    def test_explicit_target_and_wrong_response(self, _repo):
        row = {
            "number": 1,
            "url": "https://github.com/test/repo/pull/1",
            "isCrossRepository": False,
        }
        with patch.object(checkpoint, "output", return_value=json.dumps([row])) as call:
            self.assertEqual(checkpoint.standing(), [row])
            args = call.call_args.args
            self.assertEqual(args[args.index("--repo") + 1], "test/repo")
        row["url"] = "https://github.com/test/other/pull/1"
        for command, data in (
            (checkpoint.standing, [row]),
            (lambda: checkpoint.snapshot(1), row),
        ):
            with (
                patch.object(checkpoint, "output", return_value=json.dumps(data)),
                self.assertRaisesRegex(SystemExit, "not match"),
            ):
                command()
