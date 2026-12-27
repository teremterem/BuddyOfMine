# How do Buddy's scripts avoid getting in each other's way?

**TL;DR** Several chats can run Buddy's scripts at the same time. Three locks make them take turns where that matters. Each lock is an empty SQLite file, and SQLite comes with Python, so nothing has to be installed. A crash releases the lock, and you never need to delete the file.

## What does each lock protect?

| Job | Lock file | Longest wait |
| --- | --- | --- |
| Changing items in the notes of one checkout | `.cache/items.sqlite` in that checkout | 1 minute |
| Checking, pulling and publishing your regular checkout, which all chats share | `.git/buddy-refresh.lock` in the regular checkout | 10 minutes |
| Installing Buddy's Node.js tools, which all chats share | `buddy/tools/setup.lock` inside the common `.git` folder | 10 minutes |

The two longer waits leave time for a slow pull or installation. Locks only coordinate Buddy's own scripts. They don't stop you, your editor or another Git program from changing the same files.

## Why is the file empty?

Buddy stores nothing in it. A script opens the file as a SQLite database and starts an exclusive transaction, which only one process can have at a time. The transaction never writes anything, so the file stays empty. Your items live in the Markdown notes.

SQLite works the same way on macOS, Linux and Windows. The file locks that Python offers directly differ between them.

## What happens after a crash?

The operating system releases the lock as soon as the process ends, however it ends. The next script continues right away. The empty file stays behind for the next time.

## What if waiting runs out?

The script stops with a message that says which job is busy. The step it was waiting for hasn't started, so it hasn't changed anything.

- See whether another chat is still starting, finishing or installing something, let it finish, and retry the same step.
- If no chat is busy, a script may be stuck, for example in a pull that waits for a network connection. Ask Buddy to find it before you stop anything.
- Don't delete the lock file. A script that still has it open wouldn't see the new one, and both would run at once.

At the end of a turn, a busy regular checkout only skips its final refresh. That doesn't affect what the turn has published.

## What are the limits?

- SQLite checks for a free lock every fraction of a second, so a waiting script can start slightly later than possible.
- [SQLite warns](https://www.sqlite.org/lockingv3.html) that locks can fail on network file systems. Keep Buddy on a local disk.

[locks.py](../scripts/locks.py) has the code. See also the [scripts guide](../scripts/README.md).
