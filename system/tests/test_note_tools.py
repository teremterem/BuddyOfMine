"""Check note handling and WebVTT conversions in isolated directories."""

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import discovery
    import material
    import notebook
    import vtt_remove_ids
    import vtt_transcript

    check_links = runpy.run_path(str(scripts / "check-links.py"))["main"]


class TestNoteTools:
    @pytest.fixture(autouse=True)
    def folder(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

    def test_link_errors_and_item_status(self, capsys):
        root = Path.cwd()
        Path("a b.md").touch()
        Path("references").mkdir()
        Path("references/source.md").write_text("[external](missing.md)")
        note = Path("index.md")
        note.write_text(
            "[ok](a%20b.md) `[code](missing.md)` [draft](content/backstage/x.md)"
        )
        with patch.object(subprocess, "call", return_value=0) as items:
            assert not check_links(root)
            assert (
                "1 links checked; 1 private references skipped"
                in capsys.readouterr().out
            )
            items.return_value = 1
            assert check_links(root)
            items.return_value = 0
            note.write_text("[bad](missing.md) [escape](../outside.md)")
            capsys.readouterr()
            assert check_links(root)
            output = capsys.readouterr().out
            assert "missing target or .md extension: missing.md" in output
            assert "destination leaves repository: ../outside.md" in output

    def test_partial_move_reports_restoration_without_private_paths(self):
        source = Path("named.md")
        source.write_text("private text")
        with (
            patch.dict(os.environ, BUDDY_REPORT="events"),
            patch.object(subprocess, "run", side_effect=OSError),
            pytest.raises(OSError),
        ):
            material.place("consume", source, None)
        assert source.exists()
        report = Path("events").read_text()
        assert [json.loads(row)["outcome"] for row in report.splitlines()] == [
            "moved",
            "restored",
        ]
        assert "named.md" not in report
        assert "backstage" not in report

    def test_move_rebases_links_and_leaves_examples_alone(self):
        example = "`[example](other.md)`\n~~~\n[x](other.md)\n~~~\n"
        Path("index.md").write_text("[see](old/note.md)")
        Path("old").mkdir()
        Path("old/note.md").write_text("[read](other.md?q=1#top)\n" + example)
        moves = {Path("old/note.md"): Path("new folder/sub/note.md")}
        edits = {path: text for path, _, text in material.link_edits(moves)}
        assert edits[Path("index.md")] == "[see](new%20folder/sub/note.md)"
        assert (
            edits[Path("new folder/sub/note.md")]
            == "[read](../../old/other.md?q=1#top)\n" + example
        )

    def test_scope_candidates_exclude_private_and_history(self):
        for folder in ("guide", "setup", "backstage", "archive", "references"):
            Path(folder).mkdir(exist_ok=True)
            Path(folder, "copy.md").write_text("same paragraph")
        matches = list(
            discovery.matching_passages({"same paragraph": [(Path("source.md"), 2)]})
        )
        assert len(matches) == 2
        assert "source.md:2 also occurs at setup/copy.md:1" in matches

    def test_discovery_reports_changes_and_opens_the_journal_entry(
        self, capsys, monkeypatch
    ):
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            monkeypatch.delenv(name)

        def commit():
            for args in (
                ("add", "--all"),
                ("config", "user.name", "Test"),
                ("config", "user.email", "test@example.org"),
                ("commit", "--no-gpg-sign", "--quiet", "-m", "fixture"),
            ):
                subprocess.run(["git", *args], check=True)

        subprocess.run(["git", "init", "--quiet"], check=True)
        note = Path("content/domains/note.md")
        private = Path("content/backstage/private-name.md")
        for path in (note, private):
            path.parent.mkdir(parents=True)
            path.write_text("- [ ] Task\nOld text\n")
        Path(".gitignore").write_text(".cache/\n")
        commit()
        for path in (note, private):
            path.write_text("- [x] Task\n")
        commit()
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        discovery.summary(sha[:7])
        output = capsys.readouterr().out
        assert "M content/domains/note.md\n  check completed-task sync\n" in output
        assert "private-name" not in output
        assert not Path("journal").exists()
        ((path, draft),) = discovery.journal_tools.pending()
        assert path.stem == f"manual-{sha}"
        assert draft["commit"] == sha
        assert draft["backstage"]
        assert not draft["text"]

    def test_drafts_stay_private(self):
        assert notebook.is_private(Path("content/backstage/2026/12/28/x.md"))
        assert notebook.NOT_PRIVATE == ":(exclude)content/backstage/**"
        with pytest.raises(ValueError, match="exact private folder name"):
            material.safe(Path("content/Backstage/x.md"))

    @pytest.mark.parametrize("name", ["content", "content/backstage"])
    def test_folders_with_drafts_are_never_archived(self, name):
        Path("content/backstage").mkdir(parents=True)
        with pytest.raises(ValueError):
            material.place("archive", Path(name), None)
        assert Path(name).is_dir()

    @pytest.mark.parametrize(
        ("source", "target"),
        [
            ("content/domains/travel/rail.md", "travel/rail.md"),
            ("content/priorities/old.md", "priorities/old.md"),
        ],
    )
    def test_archive_keeps_the_subject_path(self, monkeypatch, source, target):
        monkeypatch.setattr(material, "today", lambda: "2026-12-28")
        monkeypatch.setattr(material.subprocess, "run", lambda *a, **k: None)
        Path(source).parent.mkdir(parents=True)
        Path(source).write_text("# Old\n")
        material.place("archive", Path(source), None)
        assert Path("archive/2026/12/28", target).is_file()

    def test_pickup_searches_tracked_and_new_notes(self, capsys):
        def git(*args):
            subprocess.run(["git", *args], check=True, capture_output=True)

        git("init", "--quiet")
        discovery.pickup()
        assert capsys.readouterr().out == "0 eligible comment locations.\n"

        comment = "Text\n> @buddy Fix this\n"
        for name in (
            "tracked.md",
            "deleted.md",
            "content/backstage/new draft é.md",
            "ignored/note.md",
            ".hidden/note.md",
            "folder/.hidden/note.md",
            "notes.txt",
        ):
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text(comment)
        Path("example.md").write_text("Write `@buddy` to leave a comment.\n")
        Path("link.md").symlink_to("tracked.md")
        Path(".gitignore").write_text("ignored/\n")
        git("add", "tracked.md", "deleted.md", "link.md")
        git("config", "color.ui", "always")
        Path("deleted.md").unlink()

        discovery.pickup()
        assert sorted(capsys.readouterr().out.splitlines()) == [
            "2 eligible comment locations.",
            "content/backstage/new draft é.md:2-2",
            "tracked.md:2-2",
        ]

    def test_pickup_stops_when_the_search_fails(self):
        # A folder without a repository makes the Git search fail.
        with (
            patch.dict(os.environ, GIT_CEILING_DIRECTORIES=str(Path.cwd().parent)),
            patch.dict(os.environ, GIT_DIR=str(Path.cwd() / "missing")),
            pytest.raises(SystemExit, match="Comment search failed"),
        ):
            discovery.pickup()

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("- Parent\n    - Child @buddy Why?", [(1, 1)]),
            ("- A\n    - B\n        - [ ] C @buddy Why?", [(2, 2)]),
            ("1. A\n\n    - B @buddy Why?", [(2, 2)]),
            ("- A\n\t- B @buddy Why?", [(1, 1)]),
            ("- A\n    - B\n\n        More @buddy Why?", [(3, 3)]),
            ("- A\n    - B\n      > @buddy Why?\n      > More\n    - C", [(2, 3)]),
            ("- A\n    - > @buddy Why?\n      > More", [(1, 2)]),
            ("Text\n    continued @buddy Why?", [(1, 1)]),
        ],
    )
    def test_comments_in_nested_lists_are_eligible(self, text, expected):
        assert list(discovery.comments(text.splitlines())) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "Text\n\n    code @buddy no",
            "# Heading\n    code @buddy no",
            "- A\n\n      code @buddy no",
            "- A\n    - B\n\n          code @buddy no",
            "- A\n\nText\n\n    code @buddy no",
            "- A\n\n~~~\n~~~\n\n    code @buddy no",
            "* * *\n\n    code @buddy no",
            "- A\n    - B\n        ~~~\n        x @buddy no\n        ~~~",
            "- A\n    - Write `x @buddy no` here",
        ],
    )
    def test_code_near_lists_is_not_a_comment(self, text):
        assert list(discovery.comments(text.splitlines())) == []

    def test_discovery_distinguishes_shifted_and_edited_comments(self):
        before = ["> @buddy request", "> details", "text @buddy next"]
        shifted = ["`x @buddy ignore`", "~~~", "x @buddy ignore", "~~~", *before]
        assert list(discovery.comments(shifted)) == [(4, 5), (6, 6)]
        assert discovery.findings(before, shifted) == []
        shifted[5] = "> revised"
        shifted.append("    - [x] done")
        assert discovery.findings(before, shifted) == [
            "comment at line 5",
            "check completed-task sync",
            "inspect edited or removed material",
        ]


def test_only_cue_ids_are_removed():
    timing = "00:01.000 --> 00:02.000 align:start\r\n"
    prefix = "\ufeffWEBVTT\r\n\r\nNOTE example\r\n" + timing + "\r\n"
    cues = timing + "one\r\n\r\n" + timing + "two"
    assert vtt_remove_ids.remove_ids(prefix + "cue-1\r\n" + cues) == prefix + cues
    with pytest.raises(ValueError, match="WEBVTT"):
        vtt_remove_ids.remove_ids(cues)


def test_speaker_changes_entities_and_markdown():
    doc = (
        "WEBVTT\n\nid\n00:01.000 --> 00:02.000\n"
        "<v A_B><i>Hi</i> &amp; &lt;b&gt;</v><v Sam>Bye</v>"
    )
    assert vtt_transcript.transcript(doc) == "A_B: Hi & <b>\nSam: Bye\n"
    assert (
        vtt_transcript.transcript(doc, markdown=True)
        == "**A\\_B:** Hi & <b>\n\n**Sam:** Bye\n"
    )


def test_cli_rejects_output_alias(tmp_path):
    source = tmp_path / "input.vtt"
    source.write_text("WEBVTT\n")
    alias = source.with_name("alias.md")
    alias.symlink_to(source)
    result = subprocess.run(
        [sys.executable, scripts / "vtt_transcript.py", source, alias],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "different from the input" in result.stderr
    assert source.read_text() == "WEBVTT\n"
