# Items

**TL;DR** Each tracked item has a five-character ID linking its priority entry to its domain context. Organize the priority list around what needs attention and keep the details in the domain note. Each item must make sense without its neighbors, because they can close or move. Sync checks the links and reconciles completion across copies. When an item closes, the journal keeps its line and the priority list drops it. The journal lists completed items and items you let go separately.

An item is something you want to keep in view, even if it has no next action. Organize the Markdown files under `content/priorities/` as you choose. These priority lists collectively form the priority index. The helper finds entries recursively. Unplanned lives beside the Eisenhower lists in `content/priorities/current-view/UNPLANNED.md`. Sync creates it when needed and removes it when its last item leaves. Other open Markdown lists can be named and organized freely. The [Set aside ritual](../rituals/set-aside.md) saves the lists in `content/priorities/current-view/`, including Unplanned, in one dated file and creates the four Eisenhower lists afresh. Lists kept elsewhere under `content/priorities/` stay in place.

An item closes when you complete it or explicitly let it go. A deliberately deferred item stays open.

## Capture and sort

Add new entries at the top of the destination list. In a named section, insert before its first item. For a batch, insert the entire block in its original order and preserve the order of existing items. In Unplanned, place additions under a single `## YYYY-MM-DD` heading for today in the notebook time zone, newest day first. A reopened item without a chosen list goes to Unplanned under today’s date. In other lists, place unsectioned additions above the first section heading. When a batch spans several domain notes, check the result against the supplied order before staging.

How a new item gets its ID depends on whether its place is already known.

**The user hasn’t chosen a list.** Write a checkbox in the relevant domain note, then run `uv run python system/scripts/items.py sync` from the repository root. Sync gives each new item a permanent ID and puts it in Unplanned with a link to its domain note. An already checked domain item waits there too and closes when the turn finishes. Sync never gives a new item an ID that is in use or appears anywhere in the journal. It serializes local writers while assigning them.

**The place is known.** The user typed the item into a list, named the list or section, or asked for a sub-item of an item that is already in a list. Then nothing goes through Unplanned:

1. Run `uv run python system/scripts/items.py new-id`, with a number after it if you need several IDs. Never make up an ID yourself.
2. Write the checkbox in the domain note and in the chosen place, both ending with that ID. If the user typed the line, leave it where it is and add the ID link. Fix or link only what [Improve the user’s text](../rituals/handle-uncommitted-changes.md) allows, and ask before changing the wording.
3. Run sync. It aligns the links and stops if one side is missing or the two IDs differ.

**Details for an item.** A priority list is never the only place for a detail. If the user typed one for an item there, make sure that the domain note has it too, and add what is missing without asking. If the detail is a plain bullet that is only something to know, also suggest a version of the item that carries its gist in a few words. If the item is clear without the detail, suggest only removing the bullet. Once the user agrees, reword the item in every copy and remove the bullet from the list. Until then, leave both as they are.

When the user asks for a sub-item, write it as an indented checkbox below its parent in the domain note and in the priority list. Never describe the relation in the text, as in “(sub-item of TR4N7)”. Sync keeps the nesting in Unplanned when the parent is new too. If the parent is already in a list, write the sub-item below it with a new ID as described above.

Each permanent ID has five uppercase letters or digits from `0123456789ABCDEFGHJKMNPQRSTVWXYZ`. Use the ID alone as the label of the final Markdown link on each checkbox. Start the line with `- [ ] ` for open items or `- [x] ` for completed items. The helper accepts leading and trailing whitespace. For example, a reminder to book the return train has the same ID in both places.

- In `content/priorities/current-view/do-today.md`, `[TR4N7](../../domains/travel/rail/tickets.md)` opens the chosen domain note containing that ID.
- In the domain note, `[TR4N7](../../../priorities/current-view/do-today.md)` opens the list currently holding that ID.

Use relative paths from each note. To add context elsewhere, copy the domain-side link with the same ID and run sync to adjust its path. Keep the priority link pointing to one of the matching notes. Sync refreshes every backlink after a move or reopening and repairs the forward link when only one domain note matches. If several notes match and the original destination is gone, choose the destination manually. Never add an HTML comment for the ID.

Use a checkbox to register a matching item in another domain. When an item’s wording changes, search for its exact ID in the priority index and maintained domain notes, excluding external references. Read each occurrence and carry the change wherever the old wording would now misstate the item. Preserve useful local detail, concise planning labels and the original ID.

To sort an item, ask Buddy to move it by name or ID, or move it yourself. Buddy edits the lists by hand too, because choosing the right section and deciding what goes along take judgment:

1. Check that the item and its neighbors stay clear after the move, as described under “Keep each item clear on its own” below.
2. Move the entire checkbox line, with its ID and everything indented below it, to the section where it belongs. Keep the wording. If a nested item should stay behind, leave it and its own details in the old list.
3. Adjust relative links when the new list is in another folder.
4. Remove a section heading that the move left empty, unless the user keeps it as a placeholder.
5. Run sync. It points every ID link in the domain notes at the new list and stops if an item was lost or duplicated. It can’t notice lost details or changed wording, so read the diff as well.

## Keep each item clear on its own

An item can lose its neighbors at any time, because items close, move and get reordered. So its meaning must not depend on where it stands. For example, “Do the same for the hotel” makes sense only below “Book the return train”.

**Read the item as if it stood alone in another list.** If it then loses its meaning, it depends on its place, even if it is clear where it stands now. It may say “the item above”, continue the thought of the item before it, or lean on its parent or section heading.

- **An item Buddy writes:** word it so that it stands alone.
- **An item the user wrote:** write what it refers to below it in the domain note right away, with links. This needs no approval. Then suggest wording that stands alone, as [Improve the user’s text](../rituals/handle-uncommitted-changes.md) describes, and keep the user’s wording until they accept.

**Before an item closes, moves, is reordered or is deleted, check its neighbors.** Look at the items next to it, the items nested below it and the rest of its section. If one of them depends on the old place, treat it as above while the context is still visible. This includes older items. If the user made the change by hand, compare the list before and after their commit.

No script can do this check, because it can’t tell that one item continues another.

## Mention an item

An item ID is always a clickable link, also in the middle of a sentence or in chat. The label is the ID alone. The link depends on where you write it:

| Where you mention the item | Where the link goes |
| --- | --- |
| Domain note or chat | The priority list that holds the item now, even if its entry there links to a different domain note. For a closed item, the journal day that closed it. |
| Priority list | The domain note that the item’s own entry links to. For a closed item, a domain note that still has its checkbox, or else the journal day that closed it. |
| Journal | The domain note about the item, because the item will leave its priority list |

- Leave the ID as plain text in code, commands and commit messages, and when quoting someone.
- If an item was deleted and has no closed line in the journal, leave its ID as plain text.
- Never end a checkbox with a mention of another item, because the final link on that line is the item’s own ID. Put text or a period after the mention.
- After an item moves, closes or reopens, sync and the finish update all its ID links in the domain notes and priority lists. They leave plain IDs, code, links to other sites, external sources and the journal alone.

## Close and reopen

Check the item in its priority list or in its domain note. Sync checks the other copies. Letting an item go means closing it without doing it. Check it and add `Let go:` with the reason at the end of its line in the priority list, just before the ID link. The finish recognizes an item you let go by these words, written exactly like this. For example: `- [x] Book the return train. Let go: driving instead.`, followed by the usual ID link.

Before the finish, check that the items around it stay clear without it, as described under “Keep each item clear on its own” above.

Look at what is nested below it as well. If a sub-item is still open but closing the parent probably settled it or left no chance to do it, ask the user once, at the end of the reply, whether it was done or let go. For example, once the return train is booked, “window seat if possible” is either done or let go. Do the same for an older plain bullet that asks for something. Without an answer, leave it open.

The checked item stays in its list until the turn finishes. Finish then does the following in one commit:

- It writes the line in the journal, with everything indented below it, including later paragraphs and code blocks. Open items nested below it stay in the priority list with their own details and move up to its level. A completed item goes under **Closed** and keeps its checked box. An item you let go goes under **Let go** without a box. An item you checked by hand goes in that Manual change entry. Anything else goes in the User request entry.
- It removes the item from the priority list.
- If a checked copy is still in a domain note, it points that copy’s ID link at the journal day. Buddy normally removes the copy while updating the note in the same turn. A copy is optional.

Leave a checked item in its priority list until the turn finishes, even if its checkbox is already gone from the domain note. Finish copies that line into the journal, so its link must still open an existing domain note.

If you checked an item by hand, the chat that committed your edits records it. Until that chat’s finish describes those edits in the journal, other chats leave the item checked in its list. This way the journal shows it with your edits and not under an unrelated request. (For this to work, no chat needs to know what another is doing. Finish simply looks in Git for recent “Preserve manual changes” commits that the journal doesn’t mention yet, and skips the items checked in them.)

To reopen an item, ask Buddy. It restores the item by hand under its original ID:

1. Find its latest closed line with the journal search below. Take the wording from there, without a “Let go” reason, and adjust it if the task has changed.
2. Uncheck a copy that is still in a domain note. Without one, add an open checkbox in the section where the subject is discussed now. The closed line links to the note it came from, which may have moved since.
3. Add the matching open checkbox to the list and section the user named, or to Unplanned under today’s date. End both checkboxes with the original ID.
4. Mark the closed line in the journal, so nobody reading that day takes the item for closed. Remove its checkbox if it has one, and start the line with `**Reopened on [D Month YYYY](LINK).**`, linking the journal page of the day it was reopened. Change nothing else in the entry. This is a [standing exception](../../AGENTS.md) to the rule about earlier entries.
5. Run sync. It aligns the links and stops if one of the two sides or the mark is missing.

For example, on 26 December the line `- Book the return train. Let go: driving instead.` becomes `- **Reopened on [26 December 2026](26.md).** Book the return train. Let go: driving instead.`, followed by the ID link as before. It stays under its old heading as history. When the item closes again, that day gets a line of its own. If the user reopened the item by hand, add the mark for them. To undo a check before the finish, uncheck every copy.

To see when an item was closed, search the journal with `uv run python system/scripts/journal_tools.py search --id 7K3MX --closed`.

## Delete a tracked item

When deletion of a tracked item is authorized, identify it by ID across the priority lists and maintained domain notes. Record the removed item under the [deletion ritual](../rituals/record-deleted-material.md). Remove its matching priority list entry and checkbox copies, while retaining independent information. Respect protections for historical material and sources. For a manual removal, first settle its scope under [Handle uncommitted changes](../rituals/handle-uncommitted-changes.md). Run sync and verify the ID is absent from the priority lists and domain notes.

## Verify

Run `uv run python system/scripts/items.py check` for a read-only check. The pre-commit hook runs the same check on the staged version of the notes. Every open item’s ID appears exactly once under `content/priorities/` and at least once in maintained Markdown under `content/domains/`. A closed item’s ID is in the journal and no longer under `content/priorities/`. The check reports an item in a priority list whose journal line isn’t marked as reopened. The check lists checked items still waiting for a finish without treating them as errors. A mention in the journal, the archive, a private draft or an external source doesn’t count as the domain copy. Sync assigns IDs to new domain checkboxes. Repeated domain references are valid. Sync reports missing entries and duplicates for repair before it writes changes.

In `uv run python system/scripts/items.py sync`, uv starts a Python interpreter compatible with [pyproject.toml](../../pyproject.toml), and the script updates the Markdown checkboxes in the domain notes and priority lists. A [lock](script-locks.md) keeps two helper runs from updating the same checkout at once. Using uv makes the command consistent across machines. Git and uv must be available to the hook. See [Install or repair Buddy’s environment](installation-guide.md) for hook setup.

The check verifies both link labels and destinations against the actual locations of matching IDs. This includes item links in the middle of a text, in domain notes and priority lists. It skips code, links to other sites and labels that aren’t the ID of a known item. The check only reports wrong links. Sync repairs them, so if a link leads elsewhere on purpose, first add a word to its label. It reports each ID-linked domain checkbox that differs from its priority list checkbox, with both file locations. It also reports domain copies of a closed item that are unchecked or don’t link to the journal day that closed it. Resolve missing IDs first. Only links in the final position on a checkbox line register an item ID. Unlinked paraphrases still require judgment.

Keep the ID and the checkbox on one line. Introductory prose and section headings can be edited. A table or a custom marker can put an item outside the recognized list format.

The hook checks links and items across the full eligible staged snapshot, including unchanged tracked notes. Its whitespace check covers the staged diff outside backstage, excluding external references. This validates the content that will land together in Git.
