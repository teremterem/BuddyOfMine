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


def test_capture_and_manual_sort():
    domain = items.DOMAINS / "a folder/work.md"
    other = items.DOMAINS / "other.md"
    nested = items.PRIORITIES / "plans/next list.md"
    notes = {
        domain: ["- [ ] Read [more](more.md)\n"],
        nested: [],
        items.UNPLANNED: [],
    }
    assigned = items.update(notes)
    assert items.UNPLANNED == Path("priorities/eisenhower/UNPLANNED.md")
    assert notes[items.UNPLANNED][0] == "# Unplanned\n"
    (key,) = items.validate(notes)
    assert assigned == [(key, domain, items.UNPLANNED)]
    assert items.update(notes) == []
    assert f"[{key}](../../domains/a%20folder/work.md)" in notes[items.UNPLANNED][-1]
    notes[other] = [f"- [ ] Context [{key}](old.md)\n"]
    notes[nested].append(
        items.relocate(notes[items.UNPLANNED].pop(), items.UNPLANNED, nested)
    )
    items.update(notes)
    assert "[more](../../domains/a%20folder/more.md)" in notes[nested][-1]
    for path in (domain, other):
        assert "priorities/plans/next%20list.md)" in notes[path][0]
    notes[items.UNPLANNED].append(
        items.relocate(notes[nested].pop(), nested, items.UNPLANNED)
    )
    with pytest.raises(ValueError, match="must link"):
        items.validate(notes)
    items.update(notes)
    assert "UNPLANNED.md)" in notes[other][0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "- [ ] A\n    - [ ] B\n        - [ ] C\n    - [ ] D\n- [ ] E\n",
            ["- [ ] A", "    - [ ] B", "        - [ ] C", "    - [ ] D", "- [ ] E"],
            id="several levels",
        ),
        pytest.param(
            "- [ ] A\n\n  Prose\n\n  - Plain bullet\n    - [ ] B\n\nText\n\n- [ ] C\n",
            ["- [ ] A", "    - [ ] B", "- [ ] C"],
            id="text and a plain bullet in between",
        ),
        pytest.param(
            "- [ ] A\n\t- [x] B\n",
            ["- [ ] A", "    - [x] B"],
            id="tab and a checked sub-item",
        ),
        pytest.param(
            "- [ ] Old [ABC12](../priorities/next.md)\n    - [ ] A\n        - [ ] B\n    - [ ] C\n",
            ["- [ ] A", "    - [ ] B", "- [ ] C"],
            id="parent already in a list",
        ),
        pytest.param(
            "- Plain bullet\n    - [ ] A\n    - [ ] B\n",
            ["- [ ] A", "- [ ] B"],
            id="no parent item",
        ),
    ],
)
def test_new_sub_items_stay_below_a_new_parent(text, expected):
    domain = items.DOMAINS / "work.md"
    later = items.DOMAINS / "zoo.md"
    waiting = "- [ ] Waiting [ABC34](../../domains/zoo.md)\n"
    notes = {
        items.PRIORITIES / "next.md": ["- [ ] Old [ABC12](../domains/zoo.md)\n"],
        items.UNPLANNED: [f"## {items.today()}\n", "\n", waiting],
        domain: text.splitlines(keepends=True),
        later: [
            "- [ ] Old [ABC12](../priorities/next.md)\n",
            "- [ ] Waiting [ABC34](../priorities/eisenhower/UNPLANNED.md)\n",
            "    - [ ] Last\n",
        ],
    }
    before = [line[: line.find("- [")] for line in notes[domain]]
    items.update(notes)
    rows = [line for line in notes[items.UNPLANNED] if items.BOX.match(line)]
    assert [row.rpartition(" [")[0] for row in rows] == [
        *expected,
        "- [ ] Last",
        "- [ ] Waiting",
    ]
    assert [line[: line.find("- [")] for line in notes[domain]] == before
    assert items.update(notes) == []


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
    items.update(notes)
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
    items.update(notes)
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
    items.update(notes)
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
    items.update(notes, closed)
    assert "- [x] Done" in "".join(notes[SOURCE])
    assert ("- [x] Done" in notes[WORK][0]) == copy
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
    items.update(notes, closed)
    assert notes == before


def test_mentions_in_domain_notes_follow_their_item():
    notes = example()
    old = "../priorities/old.md"
    other = items.DOMAINS / "sub/other.md"
    plain = (
        f"`[DEF34]({old})` [DEF34](https://example.org/x.md) [ZZZZ9]({old}) DEF34\n"
        f"```\n[DEF34]({old})\n```\n"
    )
    notes[other] = [
        f"# After [DEF34]({old})\n",
        f"See [ABC12]({old}) and [DEF34]({old}), `code`, then [DEF34]({old}).\n",
        f"- [ ] Wait for [DEF34]({old}) first. [GHJ56]({old})\n",
        *plain.splitlines(True),
    ]
    notes[SOURCE].append("After [GHJ56](../domains/work.md) more.\n")
    priority = notes[SOURCE][-1]
    closed = {}
    items.update(notes, closed)
    now = "../../priorities/do-now.md"
    assert notes[other][0] == f"# After [DEF34]({now})\n"
    assert notes[other][1] == (
        f"See [ABC12]({now}) and [DEF34]({now}), `code`, then [DEF34]({now}).\n"
    )
    assert notes[other][2] == f"- [ ] Wait for [DEF34]({now}) first. [GHJ56]({now})\n"
    assert "".join(notes[other][3:]) == plain
    # Closing one item sends only its mentions to the journal.
    items.close(notes, PAGE, closed)
    assert "See [ABC12](../../journal/2026/12/24.md) and [DEF34](" in notes[other][1]
    assert priority in notes[SOURCE]


@pytest.mark.parametrize(
    ("below", "journal", "left"),
    [
        pytest.param(
            "\n    - Seat 14\n\n    Second [paragraph](../domains/more.md).\n",
            "\n    - Seat 14\n\n    Second [paragraph](../../../domains/more.md).",
            "",
            id="detail after a blank line",
        ),
        pytest.param(
            "\n    - [ ] Nested [GHJ56](../domains/work.md)\n\n        - Its detail\n",
            "",
            "- [ ] Nested [GHJ56](../domains/work.md)\n\n    - Its detail\n",
            id="nested open item after a blank line",
        ),
        pytest.param(
            "    - [ ] Nested [GHJ56](../domains/work.md)\n        - Its detail\n"
            "    - Seat 14\n",
            "    - Seat 14",
            "- [ ] Nested [GHJ56](../domains/work.md)\n    - Its detail\n",
            id="detail after a nested open item",
        ),
        pytest.param(
            "    ```\n    - [ ] Sample [link](x.md)\n\n    ```\n    - Seat 14\n",
            "    ```\n    - [ ] Sample [link](x.md)\n\n    ```\n    - Seat 14",
            "",
            id="checkbox example in a code block",
        ),
    ],
)
@pytest.mark.parametrize("indent", ["", "    "])
def test_details_go_to_the_journal_with_their_item(below, journal, left, indent):
    def shift(text):
        """Nest the whole example below another open item."""
        return "".join(
            indent + line if line.strip() else line for line in text.splitlines(True)
        )

    row = "- [x] Book it [ABC12](../domains/work.md)\n"
    before = "- [ ] Pack [DEF34](../domains/work.md)\n"
    after = "- [ ] Leave [JKM78](../domains/work.md)\n"
    notes = {
        items.UNPLANNED: [],
        SOURCE: (before + shift(row + below) + after).splitlines(True),
        WORK: [
            f"- [ ] Item [{key}](../priorities/do-now.md)\n"
            for key in ("DEF34", "JKM78", *(["GHJ56"] if left else []))
        ],
    }
    closed = {}
    items.update(notes, closed)
    rows = items.close(notes, PAGE, closed)
    first = "- [x] Book it [ABC12](../../../domains/work.md)"
    assert rows == {"ABC12": f"{first}\n{journal}".rstrip()}
    assert "".join(notes[SOURCE]) == before + shift(left) + after
    assert items.update(notes, closed) == []


def test_reopening_by_hand_restores_a_closed_item_under_its_id():
    notes = example()
    closed = {}
    items.update(notes, closed)
    items.close(notes, PAGE, closed)
    row = "- [ ] Done again [ABC12](../domains/work.md)\n"
    # An unchecked domain copy alone is not enough.
    notes[WORK][0] = "- [ ] Done again [ABC12](../journal/2026/12/24.md)\n"
    with pytest.raises(ValueError, match="also add it to a priority list"):
        items.update(notes, closed)
    notes[SOURCE].append(row)
    with pytest.raises(ValueError, match="as reopened"):
        items.update(notes, closed)
    closed.clear()
    items.update(notes, closed)
    assert notes[WORK][0].endswith("[ABC12](../priorities/do-now.md)\n")
    # It can close again.
    notes[SOURCE][-1] = row.replace("[ ]", "[x]")
    items.update(notes, closed)
    assert "ABC12" in items.close(notes, PAGE, closed)


def test_moving_by_hand_is_checked():
    notes = example()
    other = Path("priorities/other.md")
    items.update(notes, {})
    row = notes[SOURCE].pop(-2)
    assert "DEF34" in row
    with pytest.raises(ValueError, match="DEF34 missing from priorities"):
        items.update(notes, {})
    notes[other] += [row, row]
    with pytest.raises(ValueError, match="DEF34: duplicate"):
        items.update(notes, {})
    notes[other].pop()
    items.update(notes, {})
    assert "[DEF34](../priorities/other.md)" in "".join(notes[WORK])


def test_unrecorded_unchecked_and_orphaned_items_are_errors():
    notes = {SOURCE: [], WORK: ["- [x] Done [ABC12](../priorities/closed.md)\n"]}
    with pytest.raises(ValueError, match="missing from priorities"):
        items.validate(notes, {})
    closed = {"ABC12": PAGE}
    with pytest.raises(ValueError, match="must link to journal"):
        items.validate(notes, closed)
    notes[WORK] = ["- [ ] Done [ABC12](../journal/2026/12/24.md)\n"]
    with pytest.raises(ValueError, match="to reopen it"):
        items.validate(notes, closed)
    notes = {SOURCE: ["- [x] Done [ABC12](../domains/gone.md)\n"], WORK: []}
    with pytest.raises(ValueError, match="existing domain note"):
        items.validate(notes, {})


@pytest.mark.usefixtures("notebook")
def test_closures_name_the_latest_page_and_skip_reopened_lines():
    row = "[ABC12](../../../domains/work.md)"
    mark = "**Reopened on [25 December 2026](25.md).** "
    stamp = "2026-12-{}T10:00:00+02:00 — User request"
    PAGE.parent.mkdir(parents=True)
    later = PAGE.with_name("26.md")
    PAGE.write_text(f"## {stamp.format(24)}\n\n**Closed**\n\n- {mark}Done. {row}\n")
    assert items.read_closures() == {}
    later.write_text(
        f"## {stamp.format(26)}\n\n**Let go**\n\n- Done. Let go: no. {row}\n"
    )
    assert items.read_closures() == {"ABC12": later}


@pytest.mark.usefixtures("notebook")
def test_new_ids_avoid_every_id_in_the_journal(monkeypatch):
    PAGE.parent.mkdir(parents=True)
    PAGE.write_text("## Old untyped entry\n\nAAAAA was removed.\n")
    letters = iter("AAAAABBBBB")
    monkeypatch.setattr(items.secrets, "choice", lambda _: next(letters))
    notes = {items.UNPLANNED: [], WORK: ["- [ ] New\n"]}
    ((key, _, _),) = items.update(notes)
    assert key == "BBBBB"


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("count", [None, 2])
def test_print_unused_ids_without_changing_notes(monkeypatch, capsys, count):
    PAGE.parent.mkdir(parents=True)
    PAGE.write_text("## Old untyped entry\n\nAAAAA was removed.\n")
    # A line without an ID, such as one the user typed, must not stop the command.
    (items.PRIORITIES / "next.md").write_text("- [ ] Typed by hand\n")
    WORK.write_text("- [ ] Old [BBBBB](../priorities/next.md)\n")
    before = snapshot(Path())
    letters = iter("AAAAABBBBBCCCCCCCCCCDDDDD")
    monkeypatch.setattr(items.secrets, "choice", lambda _: next(letters))
    monkeypatch.setattr(items, "ROOT", Path.cwd())
    monkeypatch.setattr(
        "sys.argv", ["items.py", "new-id", *([str(count)] * bool(count))]
    )
    items.main()
    assert capsys.readouterr().out.split() == ["CCCCC", "DDDDD"][: count or 1]
    after = {p: v for p, v in snapshot(Path()).items() if p.parts[0] != ".cache"}
    assert after == before


def test_items_with_a_new_id_stay_where_they_were_written():
    later = items.PRIORITIES / "later.md"
    notes = {
        items.UNPLANNED: [],
        later: [
            "- [ ] Parent [ABC12](../domains/work.md)\n",
            "    - [ ] Sub-item [DEF34](../domains/work.md)\n",
            "- [ ] Typed by hand [GHJ56](../domains/work.md)\n",
        ],
        WORK: [
            "- [ ] Parent [ABC12](../priorities/later.md)\n",
            "    - [ ] Sub-item [DEF34](../priorities/later.md)\n",
            "- [ ] Typed by hand [GHJ56](../priorities/later.md)\n",
        ],
    }
    before = {path: lines.copy() for path, lines in notes.items()}
    assert items.update(notes) == []
    assert notes == before
    notes[WORK][1] = notes[WORK][1].replace("DEF34", "DEF35")
    with pytest.raises(ValueError, match="DEF35 missing from priorities/"):
        items.update(notes)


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
