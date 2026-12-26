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
    }
    assigned = items.update(notes, "sync", None, None)
    assert items.UNPLANNED == Path("priorities/eisenhower/UNPLANNED.md")
    assert notes[items.UNPLANNED][0] == "# Unplanned\n"
    (key,) = items.validate(notes)
    assert assigned == [(key, domain, items.UNPLANNED)]
    assert items.update(notes, "sync", None, None) == []
    assert f"[{key}](../../domains/a%20folder/work.md)" in notes[items.UNPLANNED][-1]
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
    intro += "[Inbox](../priorities/eisenhower/UNPLANNED.md)\n"
    domain.write_text(intro + "- [ ] Next\n")
    notes = items.read_notes()
    items.update(notes, "sync", None, None)
    for path, lines in notes.items():
        items.write_note(path, "".join(lines))
    today = items.PRIORITIES / "eisenhower/do-today.md"
    today.write_text("- [ ] Plan [ABC12](../../domains/work.md)\n")
    with domain.open("a") as stream:
        stream.write("- [ ] Plan [ABC12](../priorities/eisenhower/do-today.md)\n")
    custom = today.with_name("custom.md")
    custom.write_text("[Work](../../domains/work.md) [Plan](do-today.md)\n")
    nested = today.parent / "plans/later.md"
    nested.parent.mkdir()
    nested.write_text("[Custom](../custom.md)\n")
    source = today.parent / "references/source.md"
    source.parent.mkdir()
    source.write_text("[Work](../../../domains/work.md)\n")
    alias = today.with_name("alias.md")
    alias.symlink_to("../../domains/work.md")
    outside = items.PRIORITIES / "plans/stays.md"
    outside.parent.mkdir()
    outside.write_text("[Custom](../eisenhower/custom.md) [Folder](../eisenhower/)\n")
    root_file = items.PRIORITIES / "ideas.md"
    root_file.write_text("[Work](../domains/work.md)\n")
    kept = root_file.read_text()
    items.set_aside(items.read_notes())
    assert root_file.read_text() == kept
    (saved,) = items.SET_ASIDE.glob("*/do-today.md")
    assert "ABC12" in saved.read_text()
    assert str(saved) in domain.read_text()
    assert "ABC12" not in today.read_text()
    folder = saved.parent
    unplanned = folder / items.UNPLANNED.name
    assert "- [ ] Next [" in unplanned.read_text()
    assert not items.UNPLANNED.exists()
    assert {path.name for path in folder.iterdir()} == {
        "UNPLANNED.md",
        "do-today.md",
        "custom.md",
        "alias.md",
        "plans",
        "references",
    }
    assert {path.name for path in today.parent.iterdir()} == {
        "do-today.md",
        "important.md",
        "urgent.md",
        "will-not-do.md",
    }
    assert (folder / "custom.md").read_text() == (
        "[Work](../../../domains/work.md) [Plan](do-today.md)\n"
    )
    assert (folder / "plans/later.md").read_text() == "[Custom](../custom.md)\n"
    assert (folder / "references/source.md").read_text() == (
        "[Work](../../../domains/work.md)\n"
    )
    assert (folder / "alias.md").samefile(domain)
    assert outside.read_text() == (
        f"[Custom](../{folder.relative_to(items.PRIORITIES)}/custom.md)"
        " [Folder](../eisenhower/)\n"
    )
    for path in items.LISTS:
        with subtests.test(path=path):
            if path == items.UNPLANNED:
                # Both the ordinary link and the item link follow the saved Unplanned.
                assert domain.read_text().count(f"(../{unplanned})") == 2
            else:
                assert path.read_text().splitlines() == [
                    f"# {items.LISTS[path][0]}",
                    "",
                    items.LISTS[path][1],
                ]
    assert domain.read_text().startswith(intro.splitlines()[0])
    assert len(items.validate(items.read_notes())) == 2


def snapshot(root):
    """Map every path below a folder to its link target, contents or None for a folder."""
    return {
        path: path.readlink()
        if path.is_symlink()
        else path.read_bytes()
        if path.is_file()
        else None
        for path in root.rglob("*")
    }


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("failure", ["rename", "write", "validate"])
@pytest.mark.parametrize("matrix_exists", [True, False])
def test_set_aside_restores_everything_after_a_failure(
    monkeypatch, failure, matrix_exists
):
    matrix = items.PRIORITIES / "eisenhower"
    (items.PRIORITIES / "ideas.md").write_text("[Work](../domains/work.md)\n")
    (items.DOMAINS / "work.md").write_text("[Ideas](../priorities/ideas.md)\n")
    if matrix_exists:
        (matrix / "plans").mkdir(parents=True)
        (matrix / "do-today.md").write_text("# Mine\n")
        (matrix / "plans/later.md").write_text("[Work](../../../domains/work.md)\n")
        (matrix / "alias.md").symlink_to("../../domains/work.md")
    items.SET_ASIDE.mkdir()
    before = snapshot(Path())
    notes = items.read_notes()

    def fail_on(original, call):
        """Raise on the numbered call and pass every other call through."""
        count = 0

        def wrapper(*args):
            nonlocal count
            count += 1
            if count == call:
                raise OSError("Simulated failure")
            return original(*args)

        return wrapper

    if failure == "rename":
        monkeypatch.setattr(Path, "rename", fail_on(Path.rename, 1))
    elif failure == "write":
        # Fail on the last fresh list, after one moved note is rewritten if there is one.
        call = 5 if matrix_exists else 4
        monkeypatch.setattr(items, "write_note", fail_on(items.write_note, call))
    else:
        monkeypatch.setattr(items, "validate", fail_on(items.validate, 2))
    with pytest.raises(OSError, match="Simulated failure"):
        items.set_aside(notes)
    assert snapshot(Path()) == before


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("extra", ["", "Keep this note.\n"])
def test_sync_removes_an_empty_unplanned_but_keeps_custom_text(extra):
    title, purpose = items.LISTS[items.UNPLANNED]
    items.UNPLANNED.parent.mkdir()
    items.UNPLANNED.write_text(f"# {title}\n\n{purpose}\n\n## 2026-12-22\n{extra}")
    notes = items.read_notes()
    originals = items.original_text(notes)
    items.update(notes, "sync", None, None)
    items.save_changes(notes, originals)
    assert items.UNPLANNED.exists() == bool(extra)


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("state", [" ", "x"])
def test_first_item_after_reset(state):
    items.set_aside(items.read_notes())
    assert not items.UNPLANNED.exists()
    domain = items.DOMAINS / "work.md"
    domain.write_text(f"- [{state}] First item\n")
    notes = items.read_notes()
    originals = items.original_text(notes)
    items.update(notes, "sync", None, None)
    items.save_changes(notes, originals)
    text = items.UNPLANNED.read_text()
    assert f"## {items.today()}\n" in text
    assert f"- [{state}] First item [" in text
    assert len(items.validate(items.read_notes())) == 1


PAGE = Path("journal/2026/12/24.md")
SOURCE = Path("priorities/do-now.md")
WORK = Path("domains/work.md")


def example():
    """Return one checked and one open item in the same section, with an old link."""
    return {
        SOURCE: [
            "# Do now\n",
            "## Today\n",
            "### Work\n",
            "- [x] Done with [details](../domains/more.md). [ABC12](../domains/work.md)\n",
            "    - The reason.\n",
            "    - [ ] Nested [GHJ56](../domains/work.md)\n",
            "### Work\n",
            "- [ ] Next [DEF34](../domains/work.md)\n",
            "## Placeholder\n",
        ],
        Path("priorities/other.md"): ["# Other\n"],
        WORK: [
            "- [ ] Done [ABC12](../priorities/do-now.md)\n",
            "- [ ] Next [DEF34](../priorities/do-now.md)\n",
            "- [ ] Nested [GHJ56](../priorities/do-now.md)\n",
        ],
        items.UNPLANNED: [],
    }


@pytest.mark.parametrize("copy", [True, False])
def test_checked_item_waits_then_closes_into_the_journal(copy):
    notes = example()
    if not copy:
        del notes[WORK][0]
    closed = {}
    items.update(notes, "sync", None, None, closed)
    assert "- [x] Done" in "".join(notes[SOURCE])
    assert ("- [x] Done" in notes[WORK][0]) == copy
    with pytest.raises(ValueError, match="checked"):
        items.update(notes, "move", "ABC12", Path("priorities/other.md"), closed)
    rows = items.close(notes, PAGE, closed)
    assert rows == {
        "ABC12": "- [x] Done with [details](../../../domains/more.md)."
        " [ABC12](../../../domains/work.md)\n    - The reason."
    }
    assert "".join(notes[SOURCE]) == (
        "# Do now\n## Today\n### Work\n- [ ] Nested [GHJ56](../domains/work.md)\n"
        "### Work\n- [ ] Next [DEF34](../domains/work.md)\n## Placeholder\n"
    )
    assert ("[ABC12](../journal/2026/12/24.md)" in notes[WORK][0]) == copy
    # Later syncs leave the closed copy alone.
    before = {path: lines.copy() for path, lines in notes.items()}
    items.update(notes, "sync", None, None, closed)
    assert notes == before


@pytest.mark.parametrize("copy", [True, False])
def test_reopen_restores_a_closed_item_under_its_id(copy):
    notes = example()
    closed = {}
    items.update(notes, "sync", None, None, closed)
    items.close(notes, PAGE, closed)
    if copy:
        notes[WORK][0] = notes[WORK][0].replace("[ ]", "[x]")
    else:
        del notes[WORK][0]
    items.update(notes, "reopen", "ABC12", None, closed)
    assert notes[items.UNPLANNED][-1] == (
        "- [ ] Done with [details](../../domains/more.md). [ABC12](../../domains/work.md)\n"
    )
    (row,) = [line for line in notes[WORK] if "ABC12" in line]
    assert row.startswith("- [ ] Done")
    assert row.endswith("[ABC12](../priorities/eisenhower/UNPLANNED.md)\n")
    # It is open again whatever the journal says, so it can move and close again.
    items.update(notes, "move", "ABC12", Path("priorities/other.md"), closed)
    with pytest.raises(ValueError, match="already open"):
        items.update(notes, "reopen", "ABC12", None, closed)
    with pytest.raises(ValueError, match="Unknown ID"):
        items.update(notes, "reopen", "ZZZZZ", None, closed)


def test_reopen_unchecks_a_waiting_item_and_needs_an_existing_note():
    notes = example()
    items.update(notes, "reopen", "ABC12", None, {})
    assert "- [ ] Done with" in "".join(notes[SOURCE])
    notes = {SOURCE: [], items.UNPLANNED: [], WORK: ["# Work\n"]}
    line = "- [x] Old [ABC12](../../../domains/gone.md)"
    with pytest.raises(ValueError, match="--note"):
        items.update(notes, "reopen", "ABC12", None, {"ABC12": (PAGE, line)})
    items.update(notes, "reopen", "ABC12", WORK, {"ABC12": (PAGE, line)})
    assert notes[WORK][-1].startswith("- [ ] Old [ABC12](../priorities/")


def test_unrecorded_unchecked_and_orphaned_items_are_errors():
    notes = {SOURCE: [], WORK: ["- [x] Done [ABC12](../priorities/closed.md)\n"]}
    with pytest.raises(ValueError, match="missing from priorities"):
        items.validate(notes, {})
    closed = {"ABC12": (PAGE, "")}
    with pytest.raises(ValueError, match="must link to journal"):
        items.validate(notes, closed)
    notes[WORK] = ["- [ ] Done [ABC12](../journal/2026/12/24.md)\n"]
    with pytest.raises(ValueError, match="use reopen"):
        items.validate(notes, closed)
    notes = {SOURCE: ["- [x] Done [ABC12](../domains/gone.md)\n"], WORK: []}
    with pytest.raises(ValueError, match="existing domain note"):
        items.validate(notes, {})


@pytest.mark.usefixtures("notebook")
def test_new_ids_avoid_every_id_in_the_journal(monkeypatch):
    PAGE.parent.mkdir(parents=True)
    PAGE.write_text("## Old untyped entry\n\nAAAAA was removed.\n")
    letters = iter("AAAAABBBBB")
    monkeypatch.setattr(items.secrets, "choice", lambda _: next(letters))
    notes = {items.UNPLANNED: [], WORK: ["- [ ] New\n"]}
    ((key, _, _),) = items.update(notes, "sync", None, None)
    assert key == "BBBBB"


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
