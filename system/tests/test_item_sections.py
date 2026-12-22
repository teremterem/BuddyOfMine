import contextlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from system.scripts import items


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
        self.assertEqual(items.UNPLANNED, Path("priorities/UNPLANNED.md"))
        self.assertEqual(notes[items.UNPLANNED][0], "# Unplanned\n")
        (key,) = items.validate(notes)
        self.assertEqual(assigned, [(key, domain, items.UNPLANNED)])
        self.assertEqual(items.update(notes, "sync", None, None), [])
        self.assertIn(
            f"[{key}](../domains/a%20folder/work.md)", notes[items.UNPLANNED][-1]
        )
        notes[other] = [f"- [ ] Context [{key}](old.md)\n"]
        items.update(notes, "move", key, nested)
        self.assertIn("[more](../../domains/a%20folder/more.md)", notes[nested][-1])
        for path in (domain, other):
            self.assertIn("priorities/plans/next%20list.md)", notes[path][0])
        notes[items.UNPLANNED].append(
            items.relocate(notes[nested].pop(), nested, items.UNPLANNED)
        )
        with self.assertRaisesRegex(ValueError, "must link"):
            items.validate(notes)
        items.update(notes, "sync", None, None)
        self.assertIn("UNPLANNED.md)", notes[other][0])

    def test_reports_every_missing_id_even_with_a_duplicate(self):
        priority = items.PRIORITIES / "next.md"
        domain = items.DOMAINS / "work.md"
        row = "- [ ] Existing [ABC12](../domains/work.md)"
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

    def test_set_aside_lists_and_links(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            contextlib.chdir(folder),
            patch.object(sys, "path", [str(items.ROOT / "system/scripts"), *sys.path]),
        ):
            items.PRIORITIES.mkdir()
            items.DOMAINS.mkdir()
            domain = items.DOMAINS / "work.md"
            intro = "[Current](../priorities/eisenhower/do-today.md)\n"
            intro += (
                "[Inbox](../priorities/UNPLANNED.md) [Done](../priorities/closed.md)\n"
            )
            domain.write_text(intro + "- [ ] Next\n- [x] Done\n")
            notes = items.read_notes()
            items.update(notes, "sync", None, None)
            for path, lines in notes.items():
                path.write_text("".join(lines))
            today = items.PRIORITIES / "eisenhower/do-today.md"
            today.parent.mkdir()
            today.write_text("- [ ] Plan [ABC12](../../domains/work.md)\n")
            with domain.open("a") as stream:
                stream.write(
                    "- [ ] Plan [ABC12](../priorities/eisenhower/do-today.md)\n"
                )
            custom = today.with_name("custom.md")
            custom.write_text("# Custom\n")
            items.set_aside(items.read_notes())
            (saved,) = items.SET_ASIDE.glob("*/eisenhower/do-today.md")
            self.assertIn("ABC12", saved.read_text())
            self.assertIn(str(saved), domain.read_text())
            self.assertNotIn("ABC12", today.read_text())
            self.assertTrue(custom.exists())
            for path in items.LISTS:
                with self.subTest(path=path):
                    if path in (items.UNPLANNED, items.CLOSED):
                        self.assertFalse(path.exists())
                        target = saved.parent.parent / path.name
                        self.assertTrue(target.is_file())
                        self.assertIn(f"(../{target})", domain.read_text())
                    else:
                        self.assertEqual(
                            path.read_text().splitlines(),
                            [f"# {items.LISTS[path][0]}", "", items.LISTS[path][1]],
                        )
            self.assertTrue(domain.read_text().startswith(intro.splitlines()[0]))
            self.assertEqual(len(items.validate(items.read_notes())), 3)

    def test_sync_removes_old_reset_templates_but_keeps_custom_notes(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            items.PRIORITIES.mkdir()
            items.DOMAINS.mkdir()
            (items.SET_ASIDE / "2026-12-22-120000").mkdir(parents=True)
            for path in (items.UNPLANNED, items.CLOSED):
                title, purpose = items.LISTS[path]
                path.write_text(f"# {title}\n\n{purpose}\n\n## 2026-12-22\n")
            with items.CLOSED.open("a") as stream:
                stream.write("Keep this note.\n")
            notes = items.read_notes()
            originals = {p: "".join(lines) for p, lines in notes.items()}
            items.update(notes, "sync", None, None)
            items.save_changes(notes, originals)
            self.assertFalse(items.UNPLANNED.exists())
            self.assertEqual(items.CLOSED.read_text(), originals[items.CLOSED])

    def test_first_item_after_reset(self):
        for checked, target, absent in (
            (" ", items.UNPLANNED, items.CLOSED),
            ("x", items.CLOSED, items.UNPLANNED),
        ):
            with (
                self.subTest(target=target),
                tempfile.TemporaryDirectory() as folder,
                contextlib.chdir(folder),
                patch.object(
                    sys, "path", [str(items.ROOT / "system/scripts"), *sys.path]
                ),
            ):
                items.PRIORITIES.mkdir()
                items.DOMAINS.mkdir()
                items.set_aside(items.read_notes())
                self.assertFalse(target.exists())
                self.assertFalse(absent.exists())
                domain = items.DOMAINS / "work.md"
                domain.write_text(f"- [{checked}] First item\n")
                notes = items.read_notes()
                originals = {
                    p: "".join(lines) if p.exists() else None
                    for p, lines in notes.items()
                }
                items.update(notes, "sync", None, None)
                items.save_changes(notes, originals)
                self.assertFalse(absent.exists())
                self.assertIn(f"## {items.today()}\n", target.read_text())
                self.assertEqual(len(items.validate(items.read_notes())), 1)

    def test_close_move_and_reopen(self):
        source = Path("priorities/do-now.md")
        other = Path("priorities/other.md")
        domain = Path("domains/work.md")
        done = "- [x] Done [ABC12](../domains/work.md)\n"
        todo = "- [ ] Next [DEF34](../domains/work.md)\n"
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
                "- [x] Done [ABC12](../priorities/do-now.md)\n",
                "- [ ] Next [DEF34](../priorities/do-now.md)\n",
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
