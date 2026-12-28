# How does the journal work?

**TL;DR** The journal keeps one page per day, with an entry for each chat turn except a routine activation. Your own edits, deletions and checkpoints get entries of their own, and closed items are listed inside the entry that closed them, with completed items and items you let go kept apart. Buddy writes the text and the scripts add everything else. To look something up, ask Buddy.

This guide explains what you’ll find there. The commands are in the [scripts guide](../scripts/README.md).

## What does an entry look like?

```markdown
## 2026-12-24T09:12:40+02:00 — Manual change

[Commit 1a2b3c4](https://github.com/…/commit/1a2b3c4…)

You moved the demo item to Do today and checked off the train tickets.

**Closed**

- [x] Book the return train. [TR4N7](../../../domains/travel/tickets.md)

## 2026-12-24T09:12:40+02:00 — User request

You asked which exam topics are left. The answer is in [University DB final](../../../domains/db-exam.md).

**Let go**

- Buy the optional textbook. Let go: the lecture notes are enough. [WX3R7](../../../domains/db-exam.md)

## 2026-12-24T09:12:40+02:00 — Deleted content

- [Last version of “Optional textbooks”](https://github.com/…/blob/5d6e7f8…/domains/db-exam.md?plain=1#L12-L30) in `content/domains/db-exam.md`

    The list of five optional textbooks. You decided to use only the lecture notes.

- [Last version of “content/domains/old-course”](https://github.com/…/tree/5d6e7f8…/domains/old-course)

    All notes from the course you dropped.
```

Each heading has the time and one of four types:

| Type | What it records |
| --- | --- |
| Manual change | Edits you made yourself, once Buddy has picked them up |
| User request | What you asked and what came of it |
| Deleted content | Information that was removed and isn’t kept anywhere else |
| Checkpoint | A merged checkpoint, written by the checkpoint script. Your request to merge is still a user request. |

- One turn can need entries of different types. Each gets its own entry, in the order of the table. They share a timestamp and are saved in one commit. Checkpoint entries are the exception, because the checkpoint script saves them in a commit of its own.
- Buddy supplies the description. For a deletion it also names the file and lines. The scripts add the heading, links and closed items, and refuse an entry that lacks a required part.
- Manual change and deletion entries wait outside Git until the turn finishes, so an interruption doesn’t lose them.

## How do you search it?

Ask Buddy, for example “What did I change, finish and remove yesterday?” It runs one command that finds entries by type, date and item ID and prints them in full. It can also show when an item was closed and which commit added an entry.

The search skips entries without a type, which older versions of Buddy wrote. Keep typed entries, because they hold closed items and their IDs.

## What happens when an item closes?

1. You or Buddy check the item. It stays in its priority list, checked, until the turn finishes.
2. The finish writes the line in the journal and removes the item from the list, in one commit. A completed item is under **Closed** with a checked box. An item you let go is under **Let go** without one, together with the reason. An item you checked by hand goes in the manual change entry. The rest go in the request entry.
3. Buddy normally removes the checked copy from the domain note in the same turn. If a copy is still there, its link leads to the journal day.

Reopening keeps the same ID. Buddy finds the latest closed line in the journal and puts the item back in a priority list. The journal line stays, but loses its checkbox and starts with “Reopened on” and a link to that day. A checked box in the journal therefore always means that the item was done and is still closed. New items never get an ID that already appears in the journal. The [item workflow](item-workflow.md) has the exact steps.

## What counts as a deletion?

Removing information that isn’t kept anywhere else, including an open item that was removed without being closed. Closing an item, moving text or rewording it doesn’t count. The [deletion ritual](../rituals/record-deleted-material.md) has the full table.

- Everything deleted in one commit shares one entry, with a bullet for each deleted passage, file or whole folder.
- Every bullet links to the last version that still had the text. If you deleted it by hand, the entry also links to your commit.
- If Buddy deleted it, there is no second link, because a commit can’t contain its own hash. The search can look up that commit, since the same commit added the entry.
- Deletions in backstage are never described.

## What happens when two chats work at once?

- If both finish together, both sets of entries are kept in time order.
- If you check an item by hand and one chat is still describing those edits, other chats leave the item for it.
- If a finish is interrupted, running it again neither loses nor repeats a closed item.
