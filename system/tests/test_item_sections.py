import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from system.scripts import items


@pytest.fixture
def notebook(tmp_path, monkeypatch):
    """Work in an empty notebook with the helper scripts importable."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(items.ROOT / "system/scripts")
    items.PRIORITIES.mkdir(parents=True)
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
    assert items.UNPLANNED == Path("content/priorities/current-view/UNPLANNED.md")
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
            "- [ ] Waiting [ABC34](../priorities/current-view/UNPLANNED.md)\n",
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


def commit():
    """Commit the notebook, because Set aside requires a saved starting point."""
    for command in (
        ["init", "--quiet"],
        ["add", "--all"],
        ["commit", "--quiet", "--allow-empty", "--no-gpg-sign", "-m", "Notes"],
    ):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
        subprocess.run(["git", *identity, *command], check=True)


def write(files):
    """Write several notes, creating their folders."""
    for path, text in files.items():
        items.write_note(Path(path), text)


def contents():
    """Map every visible file to its contents."""
    return {
        str(path): path.read_bytes()
        for path in Path().rglob("*")
        if path.is_file() and ".git" not in path.parts
    }


MATRIX = items.PRIORITIES / "current-view"
ROW = "- [ ] Plan [ABC12]({})\n"


@pytest.mark.usefixtures("notebook")
def test_set_aside_joins_the_lists_into_one_file(monkeypatch):
    moment = datetime(2026, 12, 28, 11, 52, tzinfo=UTC)
    monkeypatch.setattr(items, "notebook_time", lambda: moment)
    write(
        {
            MATRIX / "a.md": "[Work](../../domains/work.md) [Plan](do-today.md)\n",
            MATRIX / "UNPLANNED.md": "- [ ] Next [DEF34](../../domains/work.md)\n",
            MATRIX / "urgent.md": "",
            MATRIX / "do-today.md": "\n# Mine\n\n---\n\n"
            + ROW.format("../../domains/work.md"),
            MATRIX / ".hidden": "",
            "content/priorities/ideas.md": "[A](current-view/a.md) [Folder](current-view/)\n",
            "content/domains/work.md": "[Today](../priorities/current-view/do-today.md)\n"
            "[Inbox](../priorities/current-view/UNPLANNED.md)\n"
            + ROW.format("../priorities/current-view/do-today.md")
            + "- [ ] Next [DEF34](../priorities/current-view/UNPLANNED.md)\n",
        }
    )
    commit()
    items.set_aside(items.read_notes())
    name = "2026-12-28-115200.md"
    assert [path.name for path in items.SET_ASIDE.iterdir()] == [name]
    assert (
        (items.SET_ASIDE / name).read_text()
        == f"""# Set aside on 2026-12-28 at 11:52:00

---

`content/priorities/current-view/do-today.md`

---

# Mine

---

- [ ] Plan [ABC12](../../domains/work.md)

---

`content/priorities/current-view/urgent.md`

---

---

`content/priorities/current-view/UNPLANNED.md`

---

- [ ] Next [DEF34](../../domains/work.md)

---

`content/priorities/current-view/a.md`

---

[Work](../../domains/work.md) [Plan]({name})
"""
    )
    # Links to a standard list open the fresh one. The others follow the saved text.
    assert Path("content/domains/work.md").read_text() == (
        "[Today](../priorities/current-view/do-today.md)\n"
        f"[Inbox](../priorities/set-aside/{name})\n"
        + ROW.format(f"../priorities/set-aside/{name}")
        + f"- [ ] Next [DEF34](../priorities/set-aside/{name})\n"
    )
    assert Path("content/priorities/ideas.md").read_text() == (
        f"[A](set-aside/{name}) [Folder](current-view/)\n"
    )
    fresh = {path for path in items.LISTS if path != items.UNPLANNED}
    assert set(MATRIX.iterdir()) == fresh | {MATRIX / ".hidden"}
    for path in fresh:
        title, purpose = items.LISTS[path]
        assert path.read_text() == f"# {title}\n\n{purpose}\n"
    assert len(items.validate(items.read_notes())) == 2


@pytest.mark.usefixtures("notebook")
def test_set_aside_asks_about_files_it_cannot_join():
    write(
        {
            MATRIX / "do-today.md": "# Mine\n",
            MATRIX / "photo.png": "",
            MATRIX / "plans/later.md": "[Work](../../../domains/work.md)\n",
            MATRIX / "plans/deep/last.md": "Last\n",
            MATRIX / "sources/references/source.md": "Source\n",
            "content/domains/work.md": "# Work\n",
        }
    )
    commit()
    before = contents()
    with pytest.raises(ValueError, match="Nothing was set aside") as error:
        items.set_aside(items.read_notes())
    assert "photo.png" in str(error.value)
    assert "Subfolders: content/priorities/current-view/plans" in str(error.value)
    with pytest.raises(ValueError, match="cannot be joined") as error:
        items.set_aside(items.read_notes(), subfolders="join")
    assert "references/source.md" in str(error.value)
    with pytest.raises(ValueError, match="Subfolders"):
        items.set_aside(items.read_notes(), leave_others=True)
    assert contents() == before


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("choice", ["leave", "join"])
def test_set_aside_follows_the_choice_for_subfolders(choice):
    kept = {
        str(MATRIX / "photo.png"): "",
        str(MATRIX / "sources/references/source.md"): "[Work](x.md)\n",
    }
    nested = {
        str(MATRIX / "plans/later.md"): ROW.format("../../../domains/work.md"),
        str(MATRIX / "plans/deep/last.md"): "Last\n",
    }
    domain = Path("content/domains/work.md")
    write(
        kept
        | nested
        | {
            MATRIX / "do-today.md": "# Mine\n",
            domain: ROW.format("../priorities/current-view/plans/later.md"),
        }
    )
    commit()
    items.set_aside(items.read_notes(), subfolders=choice, leave_others=True)
    (saved,) = items.SET_ASIDE.iterdir()
    for path, text in kept.items():
        assert Path(path).read_text() == text
    if choice == "leave":
        for path, text in nested.items():
            assert Path(path).read_text() == text
        assert "plans" not in saved.read_text()
    else:
        assert not (MATRIX / "plans").exists()
        assert (
            "`content/priorities/current-view/plans/deep/last.md`" in saved.read_text()
        )
        assert ROW.format("../../domains/work.md") in saved.read_text()
        assert f"set-aside/{saved.name}" in domain.read_text()
    assert len(items.validate(items.read_notes())) == 1


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize(
    "path", ["content/priorities/new.md", "content/domains/work.md"]
)
def test_set_aside_requires_committed_notes(path):
    write({MATRIX / "do-today.md": "# Mine\n", "content/domains/work.md": "# Work\n"})
    commit()
    write({path: "Edited\n"})
    before = contents()
    with pytest.raises(ValueError, match=f"Commit these edits first:\n.*{path}"):
        items.set_aside(items.read_notes())
    assert contents() == before


@pytest.mark.usefixtures("notebook")
def test_set_aside_reports_missing_items():
    # An unclosed code block hides the items in the lists joined after it.
    write(
        {
            MATRIX / "do-today.md": "```\n",
            MATRIX / "urgent.md": ROW.format("../../domains/work.md"),
            "content/domains/work.md": ROW.format(
                "../priorities/current-view/urgent.md"
            ),
        }
    )
    commit()
    with pytest.raises(ValueError, match="began changing files: .*ABC12 missing"):
        items.set_aside(items.read_notes())


@pytest.mark.usefixtures("notebook")
def test_set_aside_needs_a_list():
    commit()
    with pytest.raises(ValueError, match="No lists to set aside"):
        items.set_aside(items.read_notes())


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("extra", ["", "Keep this note.\n"])
def test_sync_removes_an_empty_unplanned_but_keeps_custom_text(extra):
    title, purpose = items.LISTS[items.UNPLANNED]
    items.UNPLANNED.parent.mkdir(parents=True)
    items.UNPLANNED.write_text(f"# {title}\n\n{purpose}\n\n## 2026-12-22\n{extra}")
    notes = items.read_notes()
    originals = items.original_text(notes)
    items.update(notes)
    items.save_changes(notes, originals)
    assert items.UNPLANNED.exists() == bool(extra)


@pytest.mark.usefixtures("notebook")
@pytest.mark.parametrize("state", [" ", "x"])
def test_first_item_after_reset(state):
    write({MATRIX / "do-today.md": "# Mine\n"})
    commit()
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
SOURCE = Path("content/priorities/do-now.md")
WORK = Path("content/domains/work.md")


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
        Path("content/priorities/other.md"): ["# Other\n"],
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
        "ABC12": "- [x] Done with [details](../../../content/domains/more.md)."
        " [ABC12](../../../content/domains/work.md)\n    - The reason."
    }
    assert "".join(notes[SOURCE]) == (
        "# Do now\n## Today\n### Work\n- [ ] Nested [GHJ56](../domains/work.md)\n"
        "### Work\n- [ ] Next [DEF34](../domains/work.md)\n## Placeholder\n"
    )
    assert ("[ABC12](../../journal/2026/12/24.md)" in notes[WORK][0]) == copy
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
    assert "See [ABC12](../../../journal/2026/12/24.md) and [DEF34](" in notes[other][1]
    assert priority in notes[SOURCE]


@pytest.mark.parametrize("copy", [True, False])
def test_mentions_in_priority_lists_open_the_domain_note(copy):
    notes = example()
    if not copy:
        del notes[WORK][0]
    listed = items.PRIORITIES / "plans/list.md"
    source = items.PRIORITIES / "references/source.md"
    plain = (
        "`[DEF34](old.md)` [DEF34](https://example.org/x.md) [READY](old.md) DEF34\n"
    )
    text = "After [ABC12](old.md) and [DEF34](../do-now.md).\n"
    notes[listed] = [text, plain]
    notes[source] = [text]
    # A new item takes its mentions along to Unplanned.
    notes[WORK].append("- [ ] New after [DEF34](../priorities/do-now.md) is done.\n")
    closed = {}
    items.update(notes, closed)
    work = "../../domains/work.md"
    assert notes[listed] == [f"After [ABC12]({work}) and [DEF34]({work}).\n", plain]
    assert f"New after [DEF34]({work}) is done." in notes[items.UNPLANNED][-1]

    # The item's own entry decides which domain note a mention opens.
    moved = items.DOMAINS / "moved.md"
    row = next(n for n, line in enumerate(notes[WORK]) if "- [ ] Next" in line)
    notes[moved] = [notes[WORK].pop(row)]
    items.update(notes, closed)
    assert "[DEF34](../../domains/moved.md)" in notes[listed][0]

    # A closed item opens the journal unless a domain note still has its checkbox.
    items.close(notes, PAGE, closed)
    target = work if copy else "../../../journal/2026/12/24.md"
    assert notes[listed][0].startswith(f"After [ABC12]({target}) and")
    assert notes[source] == [text]
    before = {path: lines.copy() for path, lines in notes.items()}
    items.update(notes, closed)
    assert notes == before


def test_check_reports_wrong_mentions_without_changing_them():
    notes = example()
    closed = {"ZZZZ9": PAGE}
    items.update(notes, closed)
    other = items.DOMAINS / "other.md"
    # Links that only look like item links, or that lead elsewhere on purpose.
    notes[other] = [
        "[READY](work.md) [see DEF34](work.md) [DEF34](https://example.org/x.md)\n",
        "`[DEF34](work.md)` DEF34 [DEF34](../priorities/do-now.md)\n",
        "```\n",
        "[DEF34](work.md)\n",
        "```\n",
        "[ZZZZ9](../../journal/2026/12/24.md)\n",
    ]
    items.validate(notes, closed)
    wrong = [
        "See [DEF34](work.md) here.\n",
        "And [ZZZZ9](../priorities/do-now.md).\n",
        "- [ ] After [DEF34](work.md). [GHJ56](work.md)\n",
    ]
    notes[other] += wrong
    with pytest.raises(ValueError, match="must link") as error:
        items.validate(notes, closed)
    assert sorted(str(error.value).splitlines()) == [
        f"{other}:7: DEF34 must link to {SOURCE}",
        f"{other}:8: ZZZZ9 must link to {PAGE}",
        f"{other}:9: DEF34 must link to {SOURCE}",
        f"{other}:9: GHJ56 must link to {SOURCE}",
    ]
    assert notes[other][6:] == wrong
    # Priority lists follow their own rule.
    del notes[other][6:]
    notes[SOURCE] += [
        "See [DEF34](../domains/work.md) and [ZZZZ9](../../journal/2026/12/24.md).\n"
    ]
    items.validate(notes, closed)
    wrong = "See [DEF34](do-now.md) and [ZZZZ9](../domains/work.md).\n"
    notes[SOURCE][-1] = wrong
    with pytest.raises(ValueError, match="must link") as error:
        items.validate(notes, closed)
    line = len(notes[SOURCE])
    assert str(error.value).splitlines() == [
        f"{SOURCE}:{line}: DEF34 must link to {WORK}",
        f"{SOURCE}:{line}: ZZZZ9 must link to {PAGE}",
    ]
    assert notes[SOURCE][-1] == wrong


@pytest.mark.parametrize(
    ("below", "journal", "left"),
    [
        pytest.param(
            "\n    - Seat 14\n\n    Second [paragraph](../domains/more.md).\n",
            "\n    - Seat 14\n\n    Second [paragraph](../../../content/domains/more.md).",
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
    first = "- [x] Book it [ABC12](../../../content/domains/work.md)"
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
    notes[WORK][0] = "- [ ] Done again [ABC12](../../journal/2026/12/24.md)\n"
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
    other = Path("content/priorities/other.md")
    items.update(notes, {})
    row = notes[SOURCE].pop(-2)
    assert "DEF34" in row
    with pytest.raises(ValueError, match="DEF34 missing from content/priorities"):
        items.update(notes, {})
    notes[other] += [row, row]
    with pytest.raises(ValueError, match="DEF34: duplicate"):
        items.update(notes, {})
    notes[other].pop()
    items.update(notes, {})
    assert "[DEF34](../priorities/other.md)" in "".join(notes[WORK])


def test_unrecorded_unchecked_and_orphaned_items_are_errors():
    notes = {SOURCE: [], WORK: ["- [x] Done [ABC12](../priorities/closed.md)\n"]}
    with pytest.raises(ValueError, match="missing from content/priorities"):
        items.validate(notes, {})
    closed = {"ABC12": PAGE}
    with pytest.raises(ValueError, match="must link to journal"):
        items.validate(notes, closed)
    notes[WORK] = ["- [ ] Done [ABC12](../../journal/2026/12/24.md)\n"]
    with pytest.raises(ValueError, match="to reopen it"):
        items.validate(notes, closed)
    notes = {SOURCE: ["- [x] Done [ABC12](../domains/gone.md)\n"], WORK: []}
    with pytest.raises(ValueError, match="existing domain note"):
        items.validate(notes, {})


@pytest.mark.usefixtures("notebook")
def test_closures_name_the_latest_page_and_skip_reopened_lines():
    row = "[ABC12](../../../content/domains/work.md)"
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
    before = contents()
    letters = iter("AAAAABBBBBCCCCCCCCCCDDDDD")
    monkeypatch.setattr(items.secrets, "choice", lambda _: next(letters))
    monkeypatch.setattr(items, "ROOT", Path.cwd())
    monkeypatch.setattr(
        "sys.argv", ["items.py", "new-id", *([str(count)] * bool(count))]
    )
    items.main()
    assert capsys.readouterr().out.split() == ["CCCCC", "DDDDD"][: count or 1]
    after = {p: v for p, v in contents().items() if not p.startswith(".cache")}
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
    with pytest.raises(ValueError, match="DEF35 missing from content/priorities/"):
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
