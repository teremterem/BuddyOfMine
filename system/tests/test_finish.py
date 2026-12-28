"""Finish turns against a real remote and check what the journal records."""

import io
import os
import re
import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import pytest

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import items
    import journal_tools
    import notebook
    import parallel
    import turn

git = parallel.git
TODAY = Path("content/priorities/current-view/do-today.md")
WORK = Path("content/domains/work.md")


def check(path, key):
    """Check one item in one file, as the user or Buddy would."""
    lines = path.read_text().splitlines(keepends=True)
    path.write_text(
        "".join(
            line.replace("- [ ]", "- [x]") if f"[{key}]" in line else line
            for line in lines
        )
    )


def commit_turn(message):
    """Commit like the real helper, without its subprocesses and hook."""
    notes = items.read_notes()
    originals = items.original_text(notes)
    items.update(notes)
    items.save_changes(notes, originals)
    git("add", "--all")
    git("commit", "--quiet", "-m", message)


class TestFinish:
    @pytest.fixture(autouse=True)
    def chats(self, tmp_path, monkeypatch):
        """Give two chats their own detached checkouts of one published notebook."""
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            monkeypatch.delenv(name)
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "config"))
        monkeypatch.chdir(tmp_path)
        git("config", "--global", "user.name", "Test")
        git("config", "--global", "user.email", "test@example.org")
        git("init", "--quiet", "--bare", "-b", "main", "remote")
        git("init", "--quiet", "-b", "main", "first")
        os.chdir("first")
        Path(".gitignore").write_text(".cache/\n")
        TODAY.parent.mkdir(parents=True)
        WORK.parent.mkdir(parents=True)
        keys = ("AAAA1", "BBBB2", "CCCC3")
        TODAY.write_text(
            "# Do today\n\n"
            + "".join(f"- [ ] Item {k} [{k}](../../domains/work.md)\n" for k in keys)
        )
        WORK.write_text(
            "# Work\n\nOld plan.\n\n"
            + "".join(
                f"- [ ] Item {k} [{k}](../priorities/current-view/{TODAY.name})\n"
                for k in keys
            )
        )
        git("add", "--all")
        git("commit", "--quiet", "-m", "base")
        git("remote", "add", "origin", str(tmp_path / "remote"))
        git("push", "--quiet", "origin", "main")
        git("switch", "--quiet", "--detach")
        git("clone", "--quiet", str(tmp_path / "remote"), str(tmp_path / "second"))
        git("switch", "--quiet", "--detach", cwd=tmp_path / "second")
        self.first, self.second = tmp_path / "first", tmp_path / "second"

        formatter = tmp_path / "prettier"
        formatter.write_text("#!/bin/sh\ncat\n")
        formatter.chmod(0o755)
        monkeypatch.setattr(turn.buddy_tools, "prepare", lambda: tmp_path)
        monkeypatch.setattr(turn, "commit_turn", commit_turn)
        monkeypatch.setattr(
            journal_tools, "github_url", lambda: "https://github.com/a/b"
        )

    def finish(self, text, **options):
        with patch.object(sys, "stdin", io.StringIO(text)):
            return turn.finish(
                Namespace(head=turn.head(), model="test", subject="Turn", **options)
            )

    def preserve(self):
        """Publish the current edits the way a manual batch is saved."""
        git("add", "--all")
        git("commit", "--quiet", "-m", parallel.commit_message(parallel.PRESERVED, "t"))
        git("push", "--quiet", "origin", "HEAD:refs/heads/main")
        journal_tools.open_manual("HEAD")
        return turn.head()

    def entries(self):
        """Return today's typed entries as pairs of type and text."""
        ((_, page),) = notebook.pages()
        return [(kind, text) for _, _, kind, text in notebook.parse(page.read_text())]

    def test_each_closed_item_lands_in_the_entry_that_closed_it(self):
        check(TODAY, "AAAA1")
        with WORK.open("a") as stream:
            stream.write("- [x] Already [done](more.md)\n")
        sha = self.preserve()
        with pytest.raises(SystemExit, match="Describe the manual changes"):
            self.finish("Request.")
        assert not Path("journal").exists()
        journal_tools.describe_manual(sha, "You checked an item.")
        # Buddy completes another item, drops its domain copy and deletes a passage.
        check(TODAY, "BBBB2")
        WORK.write_text(
            "".join(
                line
                for line in WORK.read_text().splitlines(keepends=True)
                if "BBBB2" not in line and "Old plan" not in line
            )
        )
        journal_tools.describe_deletion(WORK, [3, 3], None, "The old plan.")
        self.finish("Request.")

        manual, request, deleted = self.entries()
        assert [kind for kind, _ in (manual, request, deleted)] == [
            "Manual change",
            "User request",
            "Deleted content",
        ]
        assert f"[Commit {sha[:7]}]" in manual[1]
        assert (
            "**Closed**\n\n- [x] Item AAAA1 [AAAA1](../../../content/domains/work.md)\n"
            in (manual[1])
        )
        assert "- [x] Already [done](../../../content/domains/more.md) [" in manual[1]
        assert "BBBB2" not in manual[1]
        assert request[1].endswith(
            "Request.\n\n**Closed**\n\n- [x] Item BBBB2 [BBBB2](../../../content/domains/work.md)"
        )
        assert f"/blob/{sha}/content/domains/work.md?plain=1#L3-L3)" in deleted[1]
        assert re.findall(r"\[([ABC]{4}[123])\]", TODAY.read_text()) == ["CCCC3"]
        assert not items.UNPLANNED.exists()
        assert "[AAAA1](../../journal/" in WORK.read_text()
        assert list(items.validate(items.read_notes())) == ["CCCC3"]
        assert parallel.tip() == turn.head()
        assert parallel.batch() is None
        assert journal_tools.pending() == []

    def test_deletions_share_one_entry_per_commit(self):
        for name in ("first", "second", "third", "fourth"):
            Path(f"content/domains/{name}.md").write_text(f"# The {name}\n\nText.\n")
        git("add", "--all")
        git("commit", "--quiet", "-m", "notes")
        git("push", "--quiet", "origin", "HEAD:refs/heads/main")
        Path("content/domains/first.md").unlink()
        Path("content/domains/second.md").unlink()
        sha = self.preserve()
        journal_tools.describe_manual(sha, "You deleted two notes.")
        Path("content/domains/third.md").unlink()
        Path("content/domains/fourth.md").unlink()
        # The order in which they are described must not split a commit's entry.
        for name, commit in (
            ("first", sha),
            ("third", None),
            ("second", sha),
            ("fourth", None),
        ):
            journal_tools.describe_deletion(
                Path(f"content/domains/{name}.md"), None, commit, f"All of {name}."
            )
        self.finish("Request.")

        entries = self.entries()
        assert [kind for kind, _ in entries] == [
            "Manual change",
            "User request",
            "Deleted content",
            "Deleted content",
        ]
        by_hand, by_buddy = entries[2][1], entries[3][1]
        assert f"Deleted in [commit {sha[:7]}]" in by_hand
        assert by_hand.count("- [Last version of") == 2
        assert by_hand.index("All of first.") < by_hand.index("All of second.")
        assert "Deleted in" not in by_buddy
        assert by_buddy.count("- [Last version of") == 2
        assert by_buddy.index("All of third.") < by_buddy.index("All of fourth.")

    @pytest.mark.parametrize("step", ["write_items", "commit_turn"])
    def test_interrupted_finish_records_each_item_once(self, step, monkeypatch):
        base = turn.head()
        check(WORK, "AAAA1")
        with WORK.open("a") as stream:
            stream.write("- [x] New and done\n")
        with (
            patch.object(turn, step, side_effect=SystemExit("Interrupted")),
            pytest.raises(SystemExit, match="Interrupted"),
        ):
            self.finish("Request.")
        with pytest.raises(SystemExit, match="finish is pending"):
            self.finish("Request.")
        turn.resume(Namespace(head=base))
        ((_, text),) = self.entries()
        assert text.count("- [x] ") == 2
        assert text.count("New and done") == 1
        assert len(items.validate(items.read_notes())) == 2
        assert parallel.tip() == turn.head()

    def test_windows_line_endings_do_not_stop_the_finish(self):
        TODAY.write_bytes(TODAY.read_bytes().replace(b"\n", b"\r\n"))
        git("add", "--all")
        git("commit", "--quiet", "-m", "crlf")
        git("push", "--quiet", "origin", "HEAD:refs/heads/main")
        check(TODAY, "AAAA1")
        TODAY.write_bytes(TODAY.read_bytes().replace(b"\n", b"\r\n"))
        assert b"\r\n" in TODAY.read_bytes()
        self.finish("Request.")
        ((_, text),) = self.entries()
        assert "- [x] Item AAAA1" in text
        assert "AAAA1" not in TODAY.read_text()
        assert b"\r" not in TODAY.read_bytes()

    def test_an_edit_made_during_the_finish_still_stops_it(self):
        base = turn.head()
        check(TODAY, "AAAA1")
        with (
            patch.object(turn, "write_items", side_effect=SystemExit("Interrupted")),
            pytest.raises(SystemExit, match="Interrupted"),
        ):
            self.finish("Request.")
        edited = TODAY.read_bytes().replace(b"\n", b"\r\n") + b"Mine\r\n"
        TODAY.write_bytes(edited)
        with pytest.raises(SystemExit, match="changed since the finish was prepared"):
            turn.resume(Namespace(head=base))
        assert TODAY.read_bytes() == edited

    def test_items_checked_by_hand_wait_for_the_chat_describing_them(self, capsys):
        check(TODAY, "AAAA1")
        sha = self.preserve()
        os.chdir(self.second)
        git("fetch", "--quiet")
        git("merge", "--quiet", "--ff-only", "origin/main")
        check(TODAY, "BBBB2")
        self.finish("Second chat.")
        assert "waiting for the turn to finish: AAAA1" in capsys.readouterr().out
        ((_, text),) = self.entries()
        assert "BBBB2" in text
        assert "AAAA1" not in text
        os.chdir(self.first)
        journal_tools.describe_manual(sha, "You checked an item.")
        self.finish("First chat.")
        manual = self.entries()[1]
        assert manual[0] == "Manual change"
        assert "- [x] Item AAAA1" in manual[1]
        assert "AAAA1" not in TODAY.read_text()

    def test_two_chats_finishing_together_keep_both_records(self):
        check(TODAY, "AAAA1")
        self.finish("First chat.")
        os.chdir(self.second)
        Path("content/domains/other.md").write_text("# Other\n")
        # The first chat publishes after this one has checked for newer work.
        with patch.object(turn, "advance"):
            self.finish("Second chat.")
        assert [text.splitlines()[2] for _, text in self.entries()] == [
            "First chat.",
            "Second chat.",
        ]
        assert "AAAA1" not in TODAY.read_text()
        assert parallel.tip() == turn.head()

    def test_checkpoint_records_leave_pending_entries_alone(self):
        check(TODAY, "AAAA1")
        sha = self.preserve()
        self.finish("Merged checkpoint.", type=notebook.CHECKPOINT)
        assert [kind for kind, _ in self.entries()] == ["Checkpoint"]
        assert "- [x] Item AAAA1" in TODAY.read_text()
        assert len(journal_tools.pending()) == 1
        journal_tools.describe_manual(sha, "You checked an item.")
        self.finish("Next request.")
        assert "- [x] Item AAAA1" in self.entries()[1][1]
