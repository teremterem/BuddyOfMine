# Items

**TL;DR** Each tracked item has a five-character ID linking its priority entry to its domain context. Organize the priority list around what needs attention and keep the details in the domain note. Sync checks the links and reconciles completion across copies.

An item is something you want to keep in view, even if it has no next action. Organize the Markdown files under `priorities/` as you choose. These priority lists collectively form the priority index. The helper finds entries recursively. Sync creates active Unplanned and Closed independently when needed and removes each when its last item leaves. Other open Markdown lists can be named and organized freely. The [Set aside ritual](../system/rituals/set-aside.md) saves the files directly under `priorities/` and the four standard lists under `priorities/eisenhower/` together and creates fresh lists. Each dated set keeps its own Closed list. Its checked items remain closed until explicitly reopened.

Completed BuddyOfMine implementation and review items follow the Buddy-specific cleanup in [Capture](../system/rituals/capture.md). Otherwise Closed keeps completed items and things you explicitly chose to let go of. A deliberately deferred item stays open.

## Capture and sort

Add new entries at the top of the destination list, including Closed. In a named section, insert before its first item. For a batch, insert the entire block in its original order and preserve the order of existing items. In active Unplanned and Closed, place additions under a single `## YYYY-MM-DD` heading for today in the notebook time zone, newest day first. A reopened item receives its new Unplanned placement date. In other lists the helper places unsectioned additions above the first section heading. When a batch spans several domain notes or separate move commands, check the result against the supplied order before staging.

When capturing an item the user already placed in a priority list, keep its position. Record its list, section, indentation and neighboring items before sync. Once it has an ID, return the linked checkbox to that spot and verify its backlink and order. Apply this to batches in their original order.

Write a checkbox in the relevant domain note, then run `uv run python system/scripts/items.py sync` from the repository root. Sync gives each new item a permanent ID and puts it in Unplanned with a link to its domain note. An already checked domain item goes into Closed. Sync checks candidate IDs against all indexed IDs and maintained references. It serializes local writers while assigning them.

Each permanent ID has five uppercase letters or digits from `0123456789ABCDEFGHJKMNPQRSTVWXYZ`. Use the ID alone as the label of the final Markdown link on each checkbox. Start the line with `- [ ] ` for open items or `- [x] ` for completed items. The helper accepts leading and trailing whitespace. For example, a reminder to book the return train has the same ID in both places.

- In `priorities/eisenhower/do-today.md`, `[TR4N7](../../domains/travel/rail/tickets.md)` opens the chosen domain note containing that ID.
- In the domain note, `[TR4N7](../../../priorities/eisenhower/do-today.md)` opens the list currently holding that ID.

Use relative paths from each note. To add context elsewhere, copy the domain-side link with the same ID and run sync to adjust its path. Keep the priority link pointing to one of the matching notes. Sync refreshes every backlink after a move, closure or reopening and repairs the forward link when only one domain note matches. If several notes match and the original destination is gone, choose the destination manually. Never add an HTML comment for the ID.

Use a checkbox to register a matching item in another domain. When an item’s wording changes, search for its exact ID in the priority index and maintained domain notes, excluding external references. Read each occurrence and carry the change wherever the old wording would now misstate the item. Preserve useful local detail, concise planning labels and the original ID.

To sort an item, ask Buddy to move it by name or ID, or move its entire checkbox line to another open list, adjusting relative links when moving between folders. Pass a repository-relative Markdown path to `uv run python system/scripts/items.py move 7K3MX <destination>`. Create a new destination note before moving an entry into it.

## Close and reopen

Check the item in a priority list or in its domain note, then run sync. Sync moves the checked line into Closed, adjusts relative links, and checks other domain checkboxes carrying that ID. When explicitly letting something go, include the reason in the priority list entry. To reopen an item, use `uv run python system/scripts/items.py reopen 7K3MX`. It returns to Unplanned under its original ID.

## Delete a tracked item

When deletion of a tracked item is authorized, identify it by ID across the priority lists (including Closed) and maintained domain notes. Preserve the removed public text under the [deletion ritual](../system/rituals/preserve-deleted-material.md). Remove its matching priority list entry and checkbox copies, while retaining independent information. Respect protections for historical material and sources. For a manual removal, first settle its scope under [Handle uncommitted changes](../system/rituals/handle-uncommitted-changes.md). Run sync and verify the ID is absent from the priority lists and domain notes.

## Verify

Run `uv run python system/scripts/items.py check` for a read-only check. The pre-commit hook runs the same check on the staged version of the notes. Every ID appears exactly once under `priorities/` and at least once in maintained Markdown under `domains/`. Historical records (archive, journal and manual-change summaries), private drafts and external sources do not supply maintained references. Sync assigns IDs to new domain checkboxes. Repeated domain references are valid. Sync reports missing entries and duplicates for repair before it writes changes. Retain closed entries to keep old IDs reserved.

In `uv run python system/scripts/items.py sync`, uv starts a Python interpreter compatible with [pyproject.toml](../pyproject.toml), and the script updates the Markdown checkboxes in the domain notes and priority lists. The script uses SQLite from Python’s standard library to keep two helper runs from updating the same checkout at once. The items themselves live in Markdown. Using uv makes the command consistent across machines. Replacing the old Unix-only lock was a separate portability decision. Git and uv must be available to the hook. See [Install or repair Buddy’s environment](installation-guide.md) for hook setup.

The check verifies both link labels and destinations against the actual locations of matching IDs. It reports each ID-linked domain checkbox that differs from its priority list checkbox, with both file locations. It also reports checked rows in open lists and unchecked rows in Closed. Resolve missing IDs first. Only links in the final position on a checkbox line register an item ID. Unlinked paraphrases still require judgment.

A move transfers one checkbox line and rewrites its relative Markdown links. Keep the ID and the checkbox on that line. Introductory prose and section headings can be edited. The helper inserts moved items above the first checkbox or section heading. Indented children, continuation paragraphs and section membership stay at the source. A table or a custom marker can put an item outside the recognized list format. Inspect the diff after moving a multiline or nested item.

The hook checks links and items across the full eligible staged snapshot, including unchanged tracked notes. Its whitespace check covers the public staged diff, excluding external references. This validates the content that will land together in Git.
