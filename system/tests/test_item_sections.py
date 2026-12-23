from pathlib import Path

import pytest

from system.scripts import items


@pytest.fixture
def notebook(tmp_path, monkeypatch):
    """Work in an empty notebook with the helper scripts importable."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(items.ROOT / "system/scripts")
    items.PRIORITIES.mkdir()
    items.DOMAINS.mkdir()


def test_capture_move_and_manual_sort():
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
    assert items.UNPLANNED == Path("priorities/UNPLANNED.md")
    assert notes[items.UNPLANNED][0] == "# Unplanned\n"
    (key,) = items.validate(notes)
    assert assigned == [(key, domain, items.UNPLANNED)]
    assert items.update(notes, "sync", None, None) == []
    assert f"[{key}](../domains/a%20folder/work.md)" in notes[items.UNPLANNED][-1]
    notes[other] = [f"- [ ] Context [{key}](old.md)\n"]
    items.update(notes, "move", key, nested)
    assert "[more](../../domains/a%20folder/more.md)" in notes[nested][-1]
    for path in (domain, other):
        assert "priorities/plans/next%20list.md)" in notes[path][0]
    notes[items.UNPLANNED].append(
        items.relocate(notes[nested].pop(), nested, items.UNPLANNED)
    )
    with pytest.raises(ValueError, match="must link"):
        items.validate(notes)
    items.update(notes, "sync", None, None)
    assert "UNPLANNED.md)" in notes[other][0]


def test_reports_every_missing_id_even_with_a_duplicate():
    priority = items.PRIORITIES / "next.md"
    domain = items.DOMAINS / "work.md"
    row = "- [ ] Existing [ABC12](../domains/work.md)"
    notes = {
        priority: ["- [ ] First", row, row],
        domain: ["# Work", "- [x] Second", "- [ ] Third"],
    }
    with pytest.raises(ValueError) as error:
        items.validate(notes)
    missing = [
        line.split(": missing ID")[0]
        for line in str(error.value).splitlines()
        if ": missing ID" in line
    ]
    assert missing == [f"{priority}:1", f"{domain}:2", f"{domain}:3"]
    assert "ABC12: duplicate" in str(error.value)


@pytest.mark.parametrize(
    "line",
    [
        "Prose [ABC12](x.md)",
        "* [ ] Test [ABC12](x.md)",
        "- [ ] Test [ABC12]",
        "- [ ] Test [ABC1](x.md)",
        "- [ ] Test [ABCI2](x.md)",
        "- [ ] Test [abc12](x.md)",
        "- [ ] Test [ABC12](x.md) trailing",
        "- [ ] Test `[ABC12](x.md)`",
    ],
)
def test_ignore_other_id_text(line):
    path = items.DOMAINS / "work.md"
    assert not any(row.key for row in items.entries({path: [line]}))


def test_recognize_final_id_link_on_checkbox():
    path = items.DOMAINS / "work.md"
    line = "  - [x] See [DEF34](earlier.md), then [ABC12](x.md) \t\n"
    (row,) = items.entries({path: [line]})
    assert row.key == "ABC12"
    assert row.link == "[ABC12](x.md)"
    assert row.checked


@pytest.mark.usefixtures("notebook")
def test_set_aside_lists_and_links(subtests):
    domain = items.DOMAINS / "work.md"
    intro = "[Current](../priorities/eisenhower/do-today.md)\n"
    intro += "[Inbox](../priorities/UNPLANNED.md) [Done](../priorities/closed.md)\n"
    domain.write_text(intro + "- [ ] Next\n- [x] Done\n")
    notes = items.read_notes()
    items.update(notes, "sync", None, None)
    for path, lines in notes.items():
        path.write_text("".join(lines))
    today = items.PRIORITIES / "eisenhower/do-today.md"
    today.parent.mkdir()
    today.write_text("- [ ] Plan [ABC12](../../domains/work.md)\n")
    with domain.open("a") as stream:
        stream.write("- [ ] Plan [ABC12](../priorities/eisenhower/do-today.md)\n")
    custom = today.with_name("custom.md")
    custom.write_text("# Custom\n")
    items.set_aside(items.read_notes())
    (saved,) = items.SET_ASIDE.glob("*/eisenhower/do-today.md")
    assert "ABC12" in saved.read_text()
    assert str(saved) in domain.read_text()
    assert "ABC12" not in today.read_text()
    assert custom.exists()
    for path in items.LISTS:
        with subtests.test(path=path):
            if path in (items.UNPLANNED, items.CLOSED):
                assert not path.exists()
                target = saved.parent.parent / path.name
                assert target.is_file()
                assert f"(../{target})" in domain.read_text()
            else:
                assert path.read_text().splitlines() == [
                    f"# {items.LISTS[path][0]}",
                    "",
                    items.LISTS[path][1],
                ]
    assert domain.read_text().startswith(intro.splitlines()[0])
    assert len(items.validate(items.read_notes())) == 3


@pytest.mark.usefixtures("notebook")
def test_sync_removes_old_reset_templates_but_keeps_custom_notes():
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
    assert not items.UNPLANNED.exists()
    assert items.CLOSED.read_text() == originals[items.CLOSED]


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize(
    ("checked", "target", "absent"),
    [
        pytest.param(" ", items.UNPLANNED, items.CLOSED, id="open"),
        pytest.param("x", items.CLOSED, items.UNPLANNED, id="closed"),
    ],
)
def test_first_item_after_reset(checked, target, absent):
    items.set_aside(items.read_notes())
    assert not target.exists()
    assert not absent.exists()
    domain = items.DOMAINS / "work.md"
    domain.write_text(f"- [{checked}] First item\n")
    notes = items.read_notes()
    originals = {
        p: "".join(lines) if p.exists() else None for p, lines in notes.items()
    }
    items.update(notes, "sync", None, None)
    items.save_changes(notes, originals)
    assert not absent.exists()
    assert f"## {items.today()}\n" in target.read_text()
    assert len(items.validate(items.read_notes())) == 1


def test_close_move_and_reopen():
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
    assert (
        "".join(notes[source])
        == "# Do now\n## Today\n### Work\n" + todo + "## Placeholder\n"
    )
    items.update(notes, "move", "DEF34", other)
    assert "".join(notes[source]) == "# Do now\n## Placeholder\n"
    items.update(notes, "reopen", "ABC12", None)
    assert "## " not in "".join(notes[items.CLOSED])
    assert "ABC12" in "".join(notes[items.UNPLANNED])


@pytest.mark.parametrize(
    "content",
    [
        "A note\n",
        "<!-- planning -->\n",
        "### Placeholder\n",
        "~~~\n## Example\n~~~\n",
    ],
)
def test_keep_sections_with_other_content(content):
    lines = ["# Title\n", "## Keep\n", "", *content.splitlines(True)]
    items.prune_emptied_sections(lines)
    assert "".join(lines) == "# Title\n## Keep\n" + content
