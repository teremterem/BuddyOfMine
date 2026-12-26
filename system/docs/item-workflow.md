# Items

**TL;DR** Each tracked item has a five-character ID linking its priority entry to its domain context. Organize the priority list around what needs attention and keep the details in the domain note. Sync checks the links and reconciles completion across copies. When an item closes, the journal keeps its checked line and the priority list lets it go.

An item is something you want to keep in view, even if it has no next action. Organize the Markdown files under `priorities/` as you choose. These priority lists collectively form the priority index. The helper finds entries recursively. Unplanned lives beside the Eisenhower lists in `priorities/eisenhower/UNPLANNED.md`. Sync creates it when needed and removes it when its last item leaves. Other open Markdown lists can be named and organized freely. The [Set aside ritual](../rituals/set-aside.md) saves everything in `priorities/eisenhower/`, including Unplanned, in a dated folder and creates the four Eisenhower lists afresh. Lists kept elsewhere under `priorities/` stay in place.

An item closes when you complete it or explicitly let it go. A deliberately deferred item stays open.

## Capture and sort

Add new entries at the top of the destination list. In a named section, insert before its first item. For a batch, insert the entire block in its original order and preserve the order of existing items. In Unplanned, place additions under a single `## YYYY-MM-DD` heading for today in the notebook time zone, newest day first. A reopened item receives its new Unplanned placement date. In other lists the helper places unsectioned additions above the first section heading. When a batch spans several domain notes or separate move commands, check the result against the supplied order before staging.

When capturing an item the user already placed in a priority list, keep its position. Record its list, section, indentation and neighboring items before sync. Once it has an ID, return the linked checkbox to that spot and verify its backlink and order. Apply this to batches in their original order.

Write a checkbox in the relevant domain note, then run `uv run python system/scripts/items.py sync` from the repository root. Sync gives each new item a permanent ID and puts it in Unplanned with a link to its domain note. An already checked domain item waits there too and closes when the turn finishes. Sync never gives a new item an ID that is in use or appears anywhere in the journal. It serializes local writers while assigning them.

Each permanent ID has five uppercase letters or digits from `0123456789ABCDEFGHJKMNPQRSTVWXYZ`. Use the ID alone as the label of the final Markdown link on each checkbox. Start the line with `- [ ] ` for open items or `- [x] ` for completed items. The helper accepts leading and trailing whitespace. For example, a reminder to book the return train has the same ID in both places.

- In `priorities/eisenhower/do-today.md`, `[TR4N7](../../domains/travel/rail/tickets.md)` opens the chosen domain note containing that ID.
- In the domain note, `[TR4N7](../../../priorities/eisenhower/do-today.md)` opens the list currently holding that ID.

Use relative paths from each note. To add context elsewhere, copy the domain-side link with the same ID and run sync to adjust its path. Keep the priority link pointing to one of the matching notes. Sync refreshes every backlink after a move or reopening and repairs the forward link when only one domain note matches. If several notes match and the original destination is gone, choose the destination manually. Never add an HTML comment for the ID.

Use a checkbox to register a matching item in another domain. When an item’s wording changes, search for its exact ID in the priority index and maintained domain notes, excluding external references. Read each occurrence and carry the change wherever the old wording would now misstate the item. Preserve useful local detail, concise planning labels and the original ID.

To sort an item, ask Buddy to move it by name or ID, or move its entire checkbox line to another open list, adjusting relative links when moving between folders. Pass a repository-relative Markdown path to `uv run python system/scripts/items.py move 7K3MX <destination>`. Create a new destination note before moving an entry into it.

## Close and reopen

Check the item in its priority list or in its domain note. Sync checks the other copies. Letting an item go means closing it without doing it. Check it and add the reason to its line in the priority list, because otherwise the journal would look as if it had been done. For example: `- [x] Book the return train. Let go: driving instead.`, followed by the usual ID link.

The checked item stays in its list until the turn finishes. Finish then does the following in one commit:

- It writes the checked line, with any indented detail below it, under **Closed** in the journal. An item you checked by hand goes in that Manual change entry. Anything else goes in the User request entry.
- It removes the item from the priority list.
- If a checked copy is still in a domain note, it points that copy’s ID link at the journal day. Buddy normally removes the copy while updating the note in the same turn. A copy is optional.

Leave a checked item in its priority list until the turn finishes, even if its checkbox is already gone from the domain note. Finish copies that line into the journal, so its link must still open an existing domain note.

If you checked an item by hand, the chat that committed your edits records it. Until that chat’s finish describes those edits in the journal, other chats leave the item checked in its list. This way the journal shows it with your edits and not under an unrelated request. (For this to work, no chat needs to know what another is doing. Finish simply looks in Git for recent “Preserve manual changes” commits that the journal doesn’t mention yet, and skips the items checked in them.)

To reopen an item, use `uv run python system/scripts/items.py reopen 7K3MX`. It returns to Unplanned under its original ID, using its latest checked line in the journal. If no domain copy is left, the helper adds one at the end of the note the line links to, so move it to the right section. Use `--note domains/NOTE.md` if that note is gone. The journal line stays, because the item really was closed that day. An ID in a priority list always means that the item is open or waiting for the finish, whatever the journal says. To undo a check before the finish, reopen the item the same way or uncheck every copy.

To see when an item was closed, search the journal with `uv run python system/scripts/journal_tools.py search --id 7K3MX --closed`.

## Delete a tracked item

When deletion of a tracked item is authorized, identify it by ID across the priority lists and maintained domain notes. Record the removed item under the [deletion ritual](../rituals/record-deleted-material.md). Remove its matching priority list entry and checkbox copies, while retaining independent information. Respect protections for historical material and sources. For a manual removal, first settle its scope under [Handle uncommitted changes](../rituals/handle-uncommitted-changes.md). Run sync and verify the ID is absent from the priority lists and domain notes.

## Verify

Run `uv run python system/scripts/items.py check` for a read-only check. The pre-commit hook runs the same check on the staged version of the notes. Every open item’s ID appears exactly once under `priorities/` and at least once in maintained Markdown under `domains/`. A closed item’s ID is in the journal and no longer under `priorities/`. The check lists checked items still waiting for a finish without treating them as errors. A mention in the journal, the archive, a private draft or an external source doesn’t count as the domain copy. Sync assigns IDs to new domain checkboxes. Repeated domain references are valid. Sync reports missing entries and duplicates for repair before it writes changes.

In `uv run python system/scripts/items.py sync`, uv starts a Python interpreter compatible with [pyproject.toml](../../pyproject.toml), and the script updates the Markdown checkboxes in the domain notes and priority lists. The script uses SQLite from Python’s standard library to keep two helper runs from updating the same checkout at once. The items themselves live in Markdown. Using uv makes the command consistent across machines. Replacing the old Unix-only lock was a separate portability decision. Git and uv must be available to the hook. See [Install or repair Buddy’s environment](installation-guide.md) for hook setup.

The check verifies both link labels and destinations against the actual locations of matching IDs. It reports each ID-linked domain checkbox that differs from its priority list checkbox, with both file locations. It also reports domain copies of a closed item that are unchecked or don’t link to the journal day that closed it. Resolve missing IDs first. Only links in the final position on a checkbox line register an item ID. Unlinked paraphrases still require judgment.

A move transfers one checkbox line and rewrites its relative Markdown links. Keep the ID and the checkbox on that line. Introductory prose and section headings can be edited. The helper inserts moved items above the first checkbox or section heading. Indented children, continuation paragraphs and section membership stay at the source. A table or a custom marker can put an item outside the recognized list format. Inspect the diff after moving a multiline or nested item.

The hook checks links and items across the full eligible staged snapshot, including unchanged tracked notes. Its whitespace check covers the public staged diff, excluding external references. This validates the content that will land together in Git.
