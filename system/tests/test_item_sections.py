import contextlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import items


class PrioritySectionsTest(unittest.TestCase):
    def test_capture_move_and_manual_sort(self):
        domain = items.DOMAINS / "a folder/work.md"
        other = items.DOMAINS / "other.md"
        nested = items.PRIORITIES / "plans/next list.md"
        notes = {
            domain: ["- [ ] Read [more](more.md)\n"],
            nested: [],
            items.UNPLANNED: [],
            items.CLOSED: [],
        }
        assigned = items.update(notes, "sync", None, None)
        (key,) = items.validate(notes)
        self.assertEqual(assigned, [(key, domain, items.UNPLANNED)])
        self.assertEqual(items.update(notes, "sync", None, None), [])
        self.assertIn(
            f"[{key}](../30-DOMAINS/a%20folder/work.md)", notes[items.UNPLANNED][-1]
        )
        notes[other] = [f"- [ ] Context [{key}](old.md)\n"]
        items.update(notes, "move", key, nested)
        self.assertIn("[more](../../30-DOMAINS/a%20folder/more.md)", notes[nested][-1])
        for path in (domain, other):
            self.assertIn("20-PRIORITIES/plans/next%20list.md)", notes[path][0])
        notes[items.UNPLANNED].append(
            items.relocate(notes[nested].pop(), nested, items.UNPLANNED)
        )
        with self.assertRaisesRegex(ValueError, "must link"):
            items.validate(notes)
        items.update(notes, "sync", None, None)
        self.assertIn("10-UNPLANNED.md)", notes[other][0])

    def test_reports_every_missing_id_even_with_a_duplicate(self):
        priority = items.PRIORITIES / "next.md"
        domain = items.DOMAINS / "work.md"
        row = "- [ ] Existing [ABC12](../30-DOMAINS/work.md)"
        notes = {
            priority: ["- [ ] First", row, row],
            domain: ["# Work", "- [x] Second", "- [ ] Third"],
        }
        with self.assertRaises(ValueError) as error:
            items.validate(notes)
        missing = [
            line.split(": missing ID")[0]
            for line in str(error.exception).splitlines()
            if ": missing ID" in line
        ]
        self.assertEqual(missing, [f"{priority}:1", f"{domain}:2", f"{domain}:3"])
        self.assertIn("ABC12: duplicate", str(error.exception))

    def test_recognize_only_final_id_link_on_checkbox(self):
        path = items.DOMAINS / "work.md"
        for line in (
            "Prose [ABC12](x.md)",
            "* [ ] Test [ABC12](x.md)",
            "- [ ] Test [ABC12]",
            "- [ ] Test [ABC1](x.md)",
            "- [ ] Test [ABCI2](x.md)",
            "- [ ] Test [abc12](x.md)",
            "- [ ] Test [ABC12](x.md) trailing",
            "- [ ] Test `[ABC12](x.md)`",
        ):
            with self.subTest(line=line):
                self.assertFalse(any(row.key for row in items.entries({path: [line]})))

        line = "  - [x] See [DEF34](earlier.md), then [ABC12](x.md) \t\n"
        (row,) = items.entries({path: [line]})
        self.assertEqual(row.key, "ABC12")
        self.assertEqual(row.link, "[ABC12](x.md)")
        self.assertTrue(row.checked)

    def test_set_aside_preserves_ordinary_links(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            contextlib.chdir(folder),
            patch.object(sys, "path", [str(items.ROOT / "scripts"), *sys.path]),
        ):
            items.PRIORITIES.mkdir()
            items.DOMAINS.mkdir()
            domain = items.DOMAINS / "work.md"
            intro = "[Current](../20-PRIORITIES/10-UNPLANNED.md)\n"
            domain.write_text(intro + "- [ ] Next\n- [x] Done\n")
            notes = items.read_notes()
            items.update(notes, "sync", None, None)
            for path, lines in notes.items():
                path.write_text("".join(lines))
            items.set_aside(items.read_notes())
            for path in items.LISTS:
                with self.subTest(path=path):
                    headings = [
                        line
                        for line in path.read_text().splitlines()
                        if line.startswith("## ")
                    ]
                    expected = (
                        [f"## {items.today()}"]
                        if path in (items.UNPLANNED, items.CLOSED)
                        else []
                    )
                    self.assertEqual(headings, expected)
            self.assertTrue((items.PRIORITIES / "20-DO-TODAY.md").is_file())
            self.assertTrue(domain.read_text().startswith(intro))
            self.assertEqual(domain.read_text().count("/set-aside/"), 2)
            self.assertEqual(len(items.validate(items.read_notes())), 2)

    def test_close_move_and_reopen(self):
        source = Path("20-PRIORITIES/do-now.md")
        other = Path("20-PRIORITIES/other.md")
        domain = Path("30-DOMAINS/work.md")
        done = "- [x] Done [ABC12](../30-DOMAINS/work.md)\n"
        todo = "- [ ] Next [DEF34](../30-DOMAINS/work.md)\n"
        notes = {
            source: [
                "# Do now\n",
                "## Today\n",
                "### Work\n",
                done,
                "### Work\n",
                todo,
                "## Placeholder\n",
            ],
            other: ["# Other\n"],
            domain: [
                "- [x] Done [ABC12](../20-PRIORITIES/do-now.md)\n",
                "- [ ] Next [DEF34](../20-PRIORITIES/do-now.md)\n",
            ],
            items.CLOSED: [],
            items.UNPLANNED: [],
        }
        items.update(notes, "sync", None, None)
        self.assertEqual(
            "".join(notes[source]),
            "# Do now\n## Today\n### Work\n" + todo + "## Placeholder\n",
        )
        items.update(notes, "move", "DEF34", other)
        self.assertEqual("".join(notes[source]), "# Do now\n## Placeholder\n")
        items.update(notes, "reopen", "ABC12", None)
        self.assertNotIn("## ", "".join(notes[items.CLOSED]))
        self.assertIn("ABC12", "".join(notes[items.UNPLANNED]))

    def test_keep_sections_with_other_content(self):
        for content in (
            "A note\n",
            "<!-- planning -->\n",
            "### Placeholder\n",
            "~~~\n## Example\n~~~\n",
        ):
            with self.subTest(content=content):
                lines = ["# Title\n", "## Keep\n", "", *content.splitlines(True)]
                items.prune_emptied_sections(lines)
                self.assertEqual("".join(lines), "# Title\n## Keep\n" + content)
