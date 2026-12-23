"""Check public note handling and WebVTT conversions in isolated directories."""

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
    import vtt_remove_ids
    import vtt_transcript

    check_links = runpy.run_path(str(scripts / "check-links.py"))["main"]
    preserve = runpy.run_path(str(scripts / "preserve-excerpt.py"))["preserve"]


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
        note.write_text("[ok](a%20b.md) `[code](missing.md)` [draft](backstage/x.md)")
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

    def test_excerpt_uses_committed_lines_and_preserves_earlier_copy(
        self, capsys, monkeypatch
    ):
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            monkeypatch.delenv(name)

        def git(*args):
            return subprocess.check_output(["git", *args], text=True).strip()

        git("init", "-q")
        note = Path("note.md")
        note.write_text("# Title\n## Section\nfirst\nlast\nextra\n")
        git("add", "--all")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "--no-gpg-sign",
            "-qm",
            "fixture",
        )
        sha = git("rev-parse", "HEAD")
        note.write_text("changed")
        preserve(sha, note, (3, 4))
        preserve(sha, note, (3, 3))
        first, second = map(Path, capsys.readouterr().out.splitlines())
        assert first != second
        assert first.read_text().endswith("## Section\n\nfirst\nlast\n")
        assert second.read_text().endswith("## Section\n\nfirst\n")
        with pytest.raises(SystemExit, match="inclusive"):
            preserve(sha, note, (0, 1))

    def test_scope_candidates_exclude_private_and_history(self):
        for folder in ("guide", "setup", "backstage", "archive", "references"):
            Path(folder).mkdir(exist_ok=True)
            Path(folder, "copy.md").write_text("same paragraph")
        matches = list(
            discovery.matching_passages({"same paragraph": [(Path("source.md"), 2)]})
        )
        assert len(matches) == 2
        assert "source.md:2 also occurs at setup/copy.md:1" in matches

    def test_discovery_summary_labels_the_preservation_commit(self, monkeypatch):
        monkeypatch.setattr(
            discovery, "github_url", lambda: "https://github.com/example/notebook"
        )
        sha = "abcdef0123456789" * 2 + "abcdef01"
        with patch.object(discovery, "git", side_effect=[sha.encode(), b"0", b""]):
            discovery.summary(sha)
        (summary,) = Path("journal/manual-changes").rglob("*.md")
        assert (
            f"[Preservation commit {sha[:7]}](https://github.com/example/notebook/commit/{sha})"
            in summary.read_text()
        )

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
