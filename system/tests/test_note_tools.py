"""Check public note handling and WebVTT conversions in isolated directories."""

import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(scripts), *sys.path]):
    import discovery
    import material
    import vtt_remove_ids
    import vtt_transcript

    check_links = runpy.run_path(str(scripts / "check-links.py"))["main"]
    preserve = runpy.run_path(str(scripts / "preserve-excerpt.py"))["preserve"]


class NoteToolsTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(folder))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_link_errors_and_item_status(self):
        root = Path.cwd()
        Path("a b.md").touch()
        Path("references").mkdir()
        Path("references/source.md").write_text("[external](missing.md)")
        note = Path("index.md")
        note.write_text(
            "[ok](a%20b.md) `[code](missing.md)` [draft](40-BACKSTAGE/x.md)"
        )
        with patch.object(subprocess, "call", return_value=0) as items:
            self.assertFalse(check_links(root))
            self.assertIn(
                "1 links checked; 1 private references skipped", self.output.getvalue()
            )
            items.return_value = 1
            self.assertTrue(check_links(root))
            items.return_value = 0
            note.write_text("[bad](missing.md) [escape](../outside.md)")
            self.assertTrue(check_links(root))
            self.assertIn(
                "missing target or .md extension: missing.md", self.output.getvalue()
            )
            self.assertIn(
                "destination leaves repository: ../outside.md", self.output.getvalue()
            )

    def test_partial_move_reports_restoration_without_private_paths(self):
        source = Path("named.md")
        source.write_text("private text")
        with (
            patch.dict(os.environ, BUDDY_REPORT="events"),
            patch.object(subprocess, "run", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            material.place("consume", source, None)
        self.assertTrue(source.exists())
        report = Path("events").read_text()
        self.assertEqual(
            [json.loads(row)["outcome"] for row in report.splitlines()],
            ["moved", "restored"],
        )
        self.assertNotIn("named.md", report)
        self.assertNotIn("40-BACKSTAGE", report)

    def test_move_rebases_links_and_leaves_examples_alone(self):
        example = "`[example](other.md)`\n~~~\n[x](other.md)\n~~~\n"
        Path("index.md").write_text("[see](old/note.md)")
        Path("old").mkdir()
        Path("old/note.md").write_text("[read](other.md?q=1#top)\n" + example)
        moves = {Path("old/note.md"): Path("new folder/sub/note.md")}
        edits = {path: text for path, _, text in material.link_edits(moves)}
        self.assertEqual(edits[Path("index.md")], "[see](new%20folder/sub/note.md)")
        self.assertEqual(
            edits[Path("new folder/sub/note.md")],
            "[read](../../old/other.md?q=1#top)\n" + example,
        )

    def test_excerpt_uses_committed_lines_and_preserves_earlier_copy(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.enterContext(patch.dict(os.environ, env, clear=True))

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
        first, second = map(Path, self.output.getvalue().splitlines())
        self.assertNotEqual(first, second)
        self.assertTrue(first.read_text().endswith("## Section\n\nfirst\nlast\n"))
        self.assertTrue(second.read_text().endswith("## Section\n\nfirst\n"))
        with self.assertRaisesRegex(SystemExit, "inclusive"):
            preserve(sha, note, (0, 1))

    def test_scope_candidates_exclude_private_and_history(self):
        for folder in ("guide", "setup", "40-BACKSTAGE", "10-ARCHIVE", "references"):
            Path(folder).mkdir(exist_ok=True)
            Path(folder, "copy.md").write_text("same paragraph")
        matches = list(
            discovery.matching_passages({"same paragraph": [(Path("source.md"), 2)]})
        )
        self.assertEqual(len(matches), 2)
        self.assertIn("source.md:2 also occurs at setup/copy.md:1", matches)

    @patch.object(
        discovery, "github_url", lambda: "https://github.com/example/notebook"
    )
    def test_discovery_summary_labels_the_preservation_commit(self):
        sha = "abcdef0123456789" * 2 + "abcdef01"
        with patch.object(discovery, "git", side_effect=[sha.encode(), b"0", b""]):
            discovery.summary(sha)
        (summary,) = Path("manual-changes").rglob("*.md")
        self.assertIn(
            f"[Preservation commit {sha[:7]}](https://github.com/example/notebook/commit/{sha})",
            summary.read_text(),
        )

    def test_discovery_distinguishes_shifted_and_edited_comments(self):
        before = ["> @buddy request", "> details", "text @buddy next"]
        shifted = ["`x @buddy ignore`", "~~~", "x @buddy ignore", "~~~", *before]
        self.assertEqual(list(discovery.comments(shifted)), [(4, 5), (6, 6)])
        self.assertEqual(discovery.findings(before, shifted), [])
        shifted[5] = "> revised"
        shifted.append("    - [x] done")
        self.assertEqual(
            discovery.findings(before, shifted),
            [
                "comment at line 5",
                "check completed-task sync",
                "inspect edited or removed material",
            ],
        )


class WebVTTTest(unittest.TestCase):
    def test_only_cue_ids_are_removed(self):
        timing = "00:01.000 --> 00:02.000 align:start\r\n"
        prefix = "\ufeffWEBVTT\r\n\r\nNOTE example\r\n" + timing + "\r\n"
        cues = timing + "one\r\n\r\n" + timing + "two"
        self.assertEqual(
            vtt_remove_ids.remove_ids(prefix + "cue-1\r\n" + cues), prefix + cues
        )
        with self.assertRaisesRegex(ValueError, "WEBVTT"):
            vtt_remove_ids.remove_ids(cues)

    def test_speaker_changes_entities_and_markdown(self):
        doc = (
            "WEBVTT\n\nid\n00:01.000 --> 00:02.000\n"
            "<v A_B><i>Hi</i> &amp; &lt;b&gt;</v><v Sam>Bye</v>"
        )
        self.assertEqual(vtt_transcript.transcript(doc), "A_B: Hi & <b>\nSam: Bye\n")
        self.assertEqual(
            vtt_transcript.transcript(doc, markdown=True),
            "**A\\_B:** Hi & <b>\n\n**Sam:** Bye\n",
        )

    def test_cli_rejects_output_alias(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.vtt"
            source.write_text("WEBVTT\n")
            alias = source.with_name("alias.md")
            alias.symlink_to(source)
            result = subprocess.run(
                [sys.executable, scripts / "vtt_transcript.py", source, alias],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("different from the input", result.stderr)
            self.assertEqual(source.read_text(), "WEBVTT\n")
