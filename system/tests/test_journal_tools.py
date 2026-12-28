"""Check journal entry types, headings and search."""

import io
import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import journal_tools

MOMENT = datetime.fromisoformat("2026-12-24T09:12:40.5+02:00")


def test_entries_share_a_timestamp_and_read_back():
    text = "# Day\n" + journal_tools.compose(
        MOMENT, [("Manual change", "Edits."), ("User request", "Text.\n\n### Detail")]
    )
    assert text == (
        "# Day\n\n## 2026-12-24T09:12:40+02:00 — Manual change\n\nEdits.\n"
        "\n## 2026-12-24T09:12:40+02:00 — User request\n\nText.\n\n### Detail\n"
    )
    entries = list(journal_tools.parse(text))
    assert [(line, kind) for line, _, kind, _ in entries] == [
        (3, "Manual change"),
        (7, "User request"),
    ]
    assert entries[1][3].endswith("Text.\n\n### Detail")


def test_untyped_unknown_and_sample_headings_are_not_entries():
    stamp = "2026-12-24T09:12:40+02:00"
    text = (
        f"## {stamp}\n\nOld\n\n## {stamp} — Something\n\n"
        f"## {stamp} — Checkpoint\n\n~~~\n## {stamp} — User request\n~~~\n"
    )
    ((_, _, kind, body),) = journal_tools.parse(text)
    assert kind == "Checkpoint"
    assert body.endswith("~~~")


@pytest.mark.parametrize("text", ["", " \n", "# Title", "Text\n\n## Section"])
def test_refuses_empty_text_and_entry_level_headings(text):
    with pytest.raises(SystemExit):
        journal_tools.require_text(text)


def test_allows_headings_in_code_samples():
    assert journal_tools.require_text("~~~\n## Sample\n~~~\n")


@pytest.fixture
def notebook(tmp_path, monkeypatch):
    """Write three typed days, an old untyped entry and an unrelated file."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(journal_tools, "ROOT", tmp_path)
    row = "- [x] Book the train. [TR4N7](../../../content/domains/tickets.md)"
    for day, entries in {
        "22": [("User request", "Added TR4N7."), ("Deleted content", "Old list.")],
        "23": [("Manual change", f"Edits.\n\n**Closed**\n\n{row}")],
        "24": [("User request", f"Sample.\n\n~~~\n{row}\n~~~")],
    }.items():
        page = tmp_path / f"journal/2026/12/{day}.md"
        page.parent.mkdir(parents=True, exist_ok=True)
        moment = datetime.fromisoformat(f"2026-12-{day}T10:00:00+02:00")
        page.write_text("# Day\n" + journal_tools.compose(moment, entries))
    with page.open("a") as stream:
        stream.write(f"\n## 2026-12-24T11:00:00+02:00\n\nUntyped\n\n{row}\n")
    other = tmp_path / "journal/manual-changes/2026/12/22/abc.md"
    other.parent.mkdir(parents=True)
    other.write_text(page.read_text())


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize(
    ("options", "found"),
    [
        ([], ["22.md:3", "22.md:7", "23.md:3", "24.md:3"]),
        (["--type", "Deleted content"], ["22.md:7"]),
        (
            ["--type", "Manual change", "--type", "Deleted content"],
            ["22.md:7", "23.md:3"],
        ),
        (["--date", "2026-12-23"], ["23.md:3"]),
        (["--since", "2026-12-23"], ["23.md:3", "24.md:3"]),
        (["--until", "2026-12-22", "--type", "User request"], ["22.md:3"]),
        (["--id", "tr4n7"], ["22.md:3", "23.md:3", "24.md:3"]),
        (["--closed"], ["23.md:3"]),
        (["--id", "TR4N7", "--closed"], ["23.md:3"]),
        (["--id", "ABC12", "--closed"], []),
    ],
)
def test_search_filters(options, found, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["journal_tools.py", "search", *options])
    journal_tools.main()
    lines = capsys.readouterr().out.splitlines()
    assert [line[16:] for line in lines if line.startswith("journal/")] == found
    assert lines[-1] == f"{len(found)} matching journal entries."
    assert "Untyped" not in lines


@pytest.mark.usefixtures("notebook")
def test_search_links_the_commit_that_added_an_entry(monkeypatch, capsys):
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    git = journal_tools.parallel.git
    git("init", "--quiet")
    git("add", "journal/2026/12/22.md", "journal/2026/12/23.md")
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.org")
    git(*identity, "commit", "--no-gpg-sign", "--quiet", "-m", "fixture")
    git("add", "--all")
    monkeypatch.setattr(journal_tools, "github_url", lambda: "https://github.com/a/b")
    monkeypatch.setattr(
        sys, "argv", ["journal_tools.py", "search", "--commit", "--since", "2026-12-23"]
    )
    journal_tools.main()
    output = capsys.readouterr().out
    sha = git("rev-parse", "HEAD")
    assert f"23.md:3\nCommit: https://github.com/a/b/commit/{sha}\n" in output
    assert "24.md:3\nCommit: not committed yet\n" in output


@pytest.fixture
def preserved(tmp_path, monkeypatch):
    """Return the ID of a saved manual commit in a small repository."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    git = journal_tools.parallel.git
    git("init", "--quiet")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    git("config", "commit.gpgsign", "false")
    for text in ("before", "after"):
        Path("note.md").write_text(text)
        git("add", "note.md")
        git("commit", "--quiet", "-m", text)
    monkeypatch.setattr(journal_tools, "github_url", lambda: "https://github.com/a/b")
    return git("rev-parse", "HEAD")


def test_manual_entry_needs_a_description(preserved):
    assert journal_tools.ready() == []
    journal_tools.open_manual(preserved)
    with pytest.raises(SystemExit, match=f"manual {preserved}"):
        journal_tools.ready()
    journal_tools.describe_manual(preserved[:7], "You moved an item.\n")
    # Running discovery again must not lose the description.
    journal_tools.open_manual(preserved)
    ((_, draft),) = journal_tools.ready()
    link = f"[Commit {preserved[:7]}](https://github.com/a/b/commit/{preserved})"
    assert journal_tools.render_manual(draft) == f"{link}\n\nYou moved an item."
    draft["backstage"] = True
    assert journal_tools.render_manual(draft).endswith(
        "\n\nThe commit included changes in backstage."
    )


def test_pending_command_lists_and_discards(preserved, monkeypatch, capsys):
    def run(*args, text=""):
        monkeypatch.setattr(sys, "argv", ["journal_tools.py", *args])
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))
        journal_tools.main()
        return capsys.readouterr().out

    name = f"manual-{preserved}"
    journal_tools.open_manual(preserved)
    assert "needs a description" in run("pending")
    run("manual", preserved, text="Edits.")
    assert f"{name} (Manual change): ready" in run("pending")
    with pytest.raises(SystemExit, match="No pending entry"):
        run("discard", "../other")
    run("discard", name)
    assert run("pending") == ""


def test_refuses_tracked_checkboxes_in_supplied_text():
    row = "- [x] Book the train. [TR4N7](../../../content/domains/tickets.md)"
    with pytest.raises(SystemExit, match="without a checkbox"):
        journal_tools.require_text(f"Done.\n\n{row}")
    for label in ("**Closed**", "**Let go**"):
        with pytest.raises(SystemExit, match="lists closed items"):
            journal_tools.require_text(f"Done.\n\n{label}\n\n- One")
    assert journal_tools.require_text("- [ ] A plain checkbox")


DONE = (
    "- [x] Book the train. [TR4N7](../../../content/domains/tickets.md)\n    - Seat 14"
)
DROPPED = (
    "- [x] Buy a book. Let go: too long. [B00K5](../../../content/domains/books.md)"
)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], "Text."),
        ([DONE], f"Text.\n\n**Closed**\n\n{DONE}"),
        (
            [DROPPED, DONE],
            (
                f"Text.\n\n**Closed**\n\n{DONE}\n\n**Let go**\n\n"
                "- Buy a book. Let go: too long. [B00K5](../../../content/domains/books.md)"
            ),
        ),
    ],
)
def test_items_let_go_are_listed_apart_without_a_checkbox(rows, expected):
    text = journal_tools.with_closed("Text.", rows)
    assert text == expected
    found = list(journal_tools.closed_rows(text))
    assert sorted(found) == sorted((row.split("[")[2][:5], True) for row in rows)


def test_reopened_lines_are_history_and_other_bullets_are_not_closed_items():
    link = "[TR4N7](../../../content/domains/tickets.md)"
    mark = "**Reopened on [26 December 2026](26.md).** "
    text = (
        f"- The user asked about {link}\n\n"
        f"**Closed**\n\n- {mark}Book it. {link}\n    - See {link}\n\n"
        f"**Let go**\n\n- {mark}Skip it. Let go: no time. {link}\n\n"
        f"Afterwards.\n\n- See {link}\n"
    )
    assert list(journal_tools.closed_rows(text)) == [("TR4N7", False)] * 2


@pytest.fixture
def textbooks(preserved):
    """Publish a note with a section to delete and return the last version's ID."""
    git = journal_tools.parallel.git
    note = Path("content/domains/db exam.md")
    note.parent.mkdir(parents=True)
    note.write_text(
        "# Exam\n\nKeep.\n\n## Optional [textbooks]\n\n- One\n- Two\n\n## Topics\n\nSQL\n"
    )
    git("add", "--all")
    git("commit", "--quiet", "-m", "books")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    note.write_text("# Exam\n\nKeep.\n\n## Topics\n\nSQL\n")
    return note, git("rev-parse", "HEAD")


def test_deletion_by_buddy_links_the_last_version_only(textbooks):
    note, revision = textbooks
    journal_tools.describe_deletion(note, [5, 8], None, "Two optional textbooks.")
    # Describing the same passage again replaces the text.
    journal_tools.describe_deletion(note, [5, 8], None, "Two textbooks.")
    ((_, draft),) = journal_tools.ready()
    assert draft["type"] == "Deleted content"
    assert journal_tools.render_deleted([draft]) == (
        "- [Last version of “Optional \\[textbooks\\]”]"
        f"(https://github.com/a/b/blob/{revision}/content/domains/db%20exam.md?plain=1#L5-L8)"
        " in `content/domains/db exam.md`\n\n    Two textbooks."
    )


def test_deletion_by_hand_also_links_its_commit(textbooks):
    note, revision = textbooks
    git = journal_tools.parallel.git
    git("commit", "--quiet", "--all", "-m", "by hand")
    deleted_in = git("rev-parse", "HEAD")
    with pytest.raises(SystemExit, match="Push the last version"):
        journal_tools.describe_deletion(note, [5, 8], deleted_in, "Books.")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    note.write_text("Later edits do not matter.\n")
    journal_tools.describe_deletion(note, [5, 8], deleted_in, "Books.")
    ((_, draft),) = journal_tools.ready()
    first, _, link, *_ = journal_tools.render_deleted([draft]).splitlines()
    assert first == (
        f"Deleted in [commit {deleted_in[:7]}](https://github.com/a/b/commit/{deleted_in})."
    )
    assert f"/blob/{revision}/" in link


def test_whole_file_deletion_uses_its_title(textbooks):
    note, _ = textbooks
    with pytest.raises(SystemExit, match="still there"):
        note.write_text(
            journal_tools.parallel.blob("HEAD", str(note)).decode() + "More\n"
        )
        journal_tools.describe_deletion(note, None, None, "The note.")
    note.unlink()
    journal_tools.describe_deletion(note, None, None, "The note.")
    ((_, draft),) = journal_tools.ready()
    assert journal_tools.render_deleted([draft]).startswith(
        "- [Last version of “Exam”]("
    )
    assert "#L" not in journal_tools.render_deleted([draft])


@pytest.mark.parametrize("by_hand", [False, True])
def test_whole_folder_deletion_takes_one_bullet(textbooks, by_hand):
    note, revision = textbooks
    git = journal_tools.parallel.git
    note.unlink()
    deleted_in = None
    if by_hand:
        git("commit", "--quiet", "--all", "-m", "by hand")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        deleted_in = "HEAD"
    journal_tools.describe_deletion(note.parent, None, deleted_in, "All\n\n- One")
    ((_, draft),) = journal_tools.ready()
    assert journal_tools.render_deleted([draft]).endswith(
        f"- [Last version of “content/domains”](https://github.com/a/b/tree/{revision}/content/domains)"
        "\n\n    All\n\n    - One"
    )


def test_folder_with_remaining_files_is_refused(textbooks):
    note, _ = textbooks
    note.unlink()
    (note.parent / "new.md").write_text("Not in Git yet.\n")
    with pytest.raises(SystemExit, match="still there"):
        journal_tools.describe_deletion(note.parent, None, None, "All notes.")


@pytest.mark.parametrize(
    ("path", "lines", "text", "error"),
    [
        ("content/domains/db exam.md", [5, 8], " ", "description"),
        ("content/domains/db exam.md", [1, 3], "Text.", "still there"),
        ("content/domains/db exam.md", [5, 99], "Text.", "line range"),
        ("content/domains/db exam.md", [4, 4], "Text.", "empty"),
        ("content/domains/missing.md", None, "Text.", "No file or folder"),
        ("content/domains", None, "Text.", "still there"),
        ("content/domains", [1, 2], "Text.", "naming a folder"),
        ("content/backstage/draft.md", None, "Text.", "backstage"),
    ],
)
@pytest.mark.usefixtures("textbooks")
def test_refuses_incomplete_or_private_deletions(path, lines, text, error):
    with pytest.raises(SystemExit, match=error):
        journal_tools.describe_deletion(Path(path), lines, None, text)
    assert journal_tools.pending() == []
