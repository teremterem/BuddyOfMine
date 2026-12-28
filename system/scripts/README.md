# Repository scripts

**TL;DR** For an ordinary turn, `turn.py start` selects the chat checkout and prepares the hook and locked Node tools. Then `turn.py finish` records and publishes the work. The individual helpers below check links and staged changes, synchronize items and handle specialized operations such as checkpoints.

Run these commands from the repository root with `uv` installed. The prefix `uv run python` selects a Python interpreter compatible with [pyproject.toml](../../pyproject.toml). The Git checks and turn commands also require Git. Paths containing spaces should be quoted.

## Which repository receives checkpoint operations?

Checkpoint, feedback and implementation review helpers derive the repository from `origin`. They verify its exact name and private visibility with GitHub CLI and target it explicitly. A redirect, public repository or mismatched PR stops the operation. Check the [notebook destination](../docs/setup-for-agent.md) and GitHub access before retrying. Run `uv run python system/scripts/checkpoint.py` without mutation flags to inspect a standing draft.

## check-links.py

```sh
uv run python system/scripts/check-links.py
```

Takes no arguments or options. Checks local Markdown links against the current files on disk, including new notes outside backstage. Use file-relative paths, include the extension for a note and end folder links with a slash. The same command runs the item checker to verify that each priority link reaches a domain note containing its ID and each domain backlink reaches the list holding that ID. The checker reports the source path and problem for each finding, then prints counts. A nonzero exit indicates failure.

Active notes linking into the root archive fail validation. Journal entries, manual-change summaries and archive sources may link there. Checks include missing targets, paths outside the repository, hidden destinations, wikilinks and section fragments. Code examples and external URLs are skipped. The checker skips links originating in external reference notes and skips backstage targets without opening them. Hidden directories and symlinked directories are excluded from traversal.

## check-staged.py

```sh
uv run python system/scripts/check-staged.py
```

Takes no arguments or options. Run after staging to check the snapshot Git will commit. This includes unchanged tracked files so links have their targets. An unstaged correction becomes visible to this check once staged.

The script copies regular files outside backstage from the Git staging area into a temporary directory and runs the staged link checker, which includes the staged item check. A staged `.gitkeep` preserves its directory without copying the marker. The script excludes hidden and backstage paths, symlinks and submodules. An unmerged entry, missing checker or failed check produces a nonzero exit. The temporary snapshot is cleaned up. The repository pre-commit hook runs this script and then checks staged whitespace separately.

## items.py

Use the five-character label of the final link on an item checkbox, such as `TR4N7`. The script uses this checkout’s item lists and domain notes. Use `-h` or `--help` after the script name or any subcommand. Only `new-id` takes an argument.

| Command | When to use it |
| --- | --- |
| `uv run python system/scripts/items.py check` | Validate IDs, reciprocal link destinations, item links in the text of domain notes and priority lists, ID uniqueness across priority lists, domain coverage, checkbox agreement, items that are open but still look closed in the journal, and the title and explanation of Unplanned when present. Prints the number of IDs on success and lists checked items waiting for the turn to finish. Leaves notes unchanged. |
| `uv run python system/scripts/items.py sync` | After editing domain checkboxes, assign missing IDs, add them to the priority lists and refresh links in both directions. ID links in the text of domain notes and priority lists follow their item too. New open items go to `content/priorities/current-view/UNPLANNED.md`. New sub-items stay indented below their parent there if the parent is new too. Checking an item in a priority list or a domain note checks its other copies. It waits in its list until `turn.py finish` closes it. |
| `uv run python system/scripts/items.py new-id [COUNT]` | Print one or more unused IDs for items whose place in a priority list is already known. It skips every ID in the notes and the journal, and leaves notes unchanged. Write the ID in the list and in the domain note, then run sync. |

The checker skips fenced code blocks and reports all checkbox rows missing a valid final ID link with their file and line number. If a priority row has lost its ID, find its existing domain checkbox and restore the matching link. If it never had one, give it an ID from `new-id` and add a matching checkbox to a domain note. Sync only assigns IDs to checkboxes in domain notes.

No command moves or reopens an item. Edit the lists by hand as described in the [item workflow](../docs/item-workflow.md), then run sync to repair the links and catch a lost or duplicated item.

Sync also reconciles pending checkbox changes, creates Unplanned as needed with its introduction, groups additions under today’s date, and removes the list when its last item leaves. Run `uv run python system/scripts/items.py set-aside` for the [Set aside ritual](../rituals/set-aside.md). It joins the Markdown files in `content/priorities/current-view/`, including Unplanned, into one dated file in `content/priorities/set-aside/`, then creates the four empty lists again. It does not create an empty Unplanned list. That file comes back by itself when a new item has no list yet. Everything else in `content/priorities/` stays in place. The command needs committed notes under `content/priorities/` and `content/domains/`. It stops without changes on subfolders and on files that cannot be joined, until you add `--subfolders leave`, `--subfolders join` or `--leave-other-files`. Hidden files are ignored. If the run fails later, or an item ID went missing, it reports the error and leaves the repair to AI. Review the resulting notes before committing. See the [item workflow](../docs/item-workflow.md) for the priority list conventions.

## turn.py

Start from the regular or attached Buddy root and use the printed detached worktree for the rest of the turn, with access to the Git remote `origin`. Use `-h` or `--help` after the script name or any subcommand. The arguments shown for each subcommand are required. Replace `TURN_HEAD` and `MODEL` below with actual values.

Follow the [ordinary turn workflow and transient exchange criteria](../rituals/capture.md). Both paths use the same start and finish commands. A clean start prints a fingerprint of the committed instructions in `AGENTS.md`, `system/rituals/`, `system/docs/structure.md` and `system/docs/item-workflow.md` so a chat can reuse previously read procedures across unrelated commits.

Start and finish print timestamps in the notebook time zone and elapsed seconds. Compare the timestamps for the interval between helper invocations, including work in between. Use chat timestamps when available for the full request-to-reply interval. Compare similar clean turns separately from checkpoints and retries. Start and finish pull the regular checkout only on `main`. The detached checkout fetches remote main independently. Journal formatting, item sync, commit and push are part of finish. Commit includes the hook, which reports staged validation separately. The checker streams eligible index blobs through one Git batch process before checking the entire snapshot outside backstage.

Sync reports each newly assigned ID with its domain and priority paths after saving. A successful finish confirms staged validation and push. If sync ran earlier, use that earlier report.

### Start

```sh
# Once for a new conversation
uv run python system/scripts/turn.py start --new --worktrees "<harness worktree folder>" --model "<actual model>"
# Every retry and later turn
uv run python system/scripts/turn.py start --chat ID --worktrees "<harness worktree folder>" --model "<actual model>"
```

When Git needs escalation, request it for the whole uv invocation on the first attempt. A temporary file failure under `~/.cache/uv` can occur before Python starts. A writable `UV_CACHE_DIR` can help local commands such as help, though a fresh cache may need downloads.

The first synchronization on an ordinary start is a fast-forward-only pull of regular main from origin, without rebase or autostash. Startup records the pre-pull HEAD for instruction comparisons. A shared [lock](../docs/script-locks.md) serializes Buddy’s regular pulls across chats, including their safety checks. A chat waits up to 10 minutes for it. External Git commands can still race. Local edits and pending preservation take the manual handling path first. Off `main`, including detached HEAD, startup and refresh skip regular processing with one warning in chat and no recovery prompt. The detached fetch and connected repository pulls still run. An unsafe Git operation on `main` stops startup. A failed regular pull is reported with options and the detached checkout still requires its own successful fetch.

The helper checks regular main without optional index writes before syncing. It fetches remote main, creates or advances a detached worktree at `<worktrees>/<chat>/<repo>` and prints its path, instruction changes and HEAD. Use that path as the working directory for subsequent commands. Attach it to the chat if the harness supports that. Each conversation keeps its own index and ignored recovery files.

`--worktrees` is the folder where the harness you are running in normally keeps its Git worktrees. Buddy has no built-in location, because each harness has its own. Take the folder from the harness's tool descriptions, settings or documentation, never from the location of older worktrees, which may belong to another harness. For example, Claude Code uses `.claude/worktrees` in the repository and Codex uses `worktrees` in its home folder, normally `~/.codex`. If the harness has no such folder, use `.cache/worktrees`.

- A relative folder starts from the regular checkout.
- If the chat already has a worktree, Buddy keeps using it wherever it is, even if the folder differs.
- For a worktree inside the regular checkout, Buddy adds a `.gitignore` next to it so that it never shows up as a local change.

`--new` generates a random UUID. Every start prints the exact `--chat ID` needed to locate the conversation’s worktree and asks the agent to keep it in context summaries, even before a local edit decision. Reuse that argument unchanged, including with `--edits` and `--delivery`. Startup requires exactly one identity option and ignores harness IDs. If the ID is lost, check the previous output or the verified worktree path. The temporary `.remote` suffix belongs only to the separate delivery checkout.

After successful startup, the [Capture](../rituals/capture.md) reminder shows the ordinary finish command with the detached HEAD and supplied model. Even a read-only question needs a journal entry on standard input.

Startup calls [buddy_tools.py](buddy_tools.py) in the detached checkout before validation, including pickup of a preserved commit. It sets an unset Git hook path to `.githooks` and stops if a custom setting conflicts. Finish checks again after advancing. The hook and journal use the same Prettier with the current checkout’s formatting configuration.

Each clone stores tools under its common Git directory in `buddy/tools`. The cache key covers both npm manifests, Node version, operating system and architecture. A [lock](../docs/script-locks.md) serializes setup across chats. On a miss or missing executable, Buddy runs `npm ci` in a temporary folder with development dependencies included and lifecycle scripts disabled, verifies both pinned versions and publishes the complete directory by rename. A changed key leaves other chats’ versions available. If a command fails because of the environment, follow [Install or repair Buddy’s environment](../docs/installation-guide.md) in the affected checkout and resume the failed step.

If a previous finish or unpublished edit remains, recover it in the printed checkout before reuse. See [startup and publication recovery](../rituals/recover-from-a-failed-pull.md). Keep worktrees until all work has been verified on remote main.

### Connected repositories

Keep the registry under `repositories` in the front matter of [content/domains/README.md](../../content/domains/README.md), the YAML header between two `---` lines at the very top. The helper ignores other keys there and YAML blocks in the body. If every entry under `repositories` is commented out or removed, there are no connections. If the note, header or `repositories` key is missing or invalid, connected pulls are blocked and startup says where to look.

Every turn, `start` runs plain `git pull` in all registered checkouts at the same time, after Buddy’s own pull. Reports still come in registry order. Checkouts that share one Git directory, such as linked worktrees, take turns. Git uses the checkout’s own configuration. Each report starts with the repository name and pull outcome. A nonzero exit prints `pull FAILED` and the exit code. A checkout where Git could not run shows `pull blocked`. After each pull attempt, including a failure, the helper runs `git status --porcelain=v2 --branch --ahead-behind --untracked-files=normal --ignore-submodules=none -z`. It prints Git’s branch headers and lists the change categories present, without paths, or `changes: clean`. A clean status describes local files only. A failed status check is reported separately and does not change the pull result. Missing checkouts cannot provide status.

The same status report covers Buddy’s own checkouts at both ends of a turn:

- **Start** reports the regular checkout and the chat worktree after Buddy’s startup attempt, then pulls and reports each connected checkout. If startup pauses for a decision, the reports still run.
- **Finish, resume, followup and refresh** report the regular checkout, the chat worktree and every connected checkout after the regular refresh. They never pull connected checkouts.

Each report is labeled, so a missing one means the check did not run. Buddy’s label is the repository name from the `origin` URL, such as `MyBuddy`, or the folder name if there is no `origin`.

In the first chat update after startup, put the regular Buddy checkout first in the repository list, under the name startup prints. Use the verified main pull result or report the actual failure, skip or uncertainty. If local edits prevent the pull, say so. The later clean HEAD message describes the chat worktree. Connected repository setup runs after Buddy’s startup attempt, including when Buddy needs a decision. Keep Buddy out of the registry to avoid a duplicate pull.

Follow Buddy with one short bullet for each registry entry in registry order on every turn. Bold every repository name in chat status reports, including Buddy’s own first bullet. Include the branch when known, the pull outcome and a compact local status. When the helper reports “missing checkout”, say “no local checkout, pull skipped” in that bullet only. This is expected across computers. Omit the helper’s blocker label and path advice, and give no attention cue or prompt. Keep reporting invalid checkout roots and failed pulls as blockers. If an entry has no result, say “status unknown”. If the registry itself cannot be read, report that once. Keep the full report out of chat.

Give shared recovery options once after the list without combining repository lines. Treat pull hints as possible explanations and verify them when needed. For each blocker, report the checkout, the safe cause, the practical effect and options such as inspecting the problem in this chat or leaving it for later. A failure does not stop other pulls or impose a prerequisite on the harness. To retry specific pulls, use `uv run python system/scripts/turn.py prepare NAME [NAME ...]` with the names from the report.

Under `repositories`, list one entry per checkout with a `path` relative to the regular Buddy checkout. The `remote` URL and `description` are optional. The description is for reference. Pulls use the checkout’s own Git remote. The helper names each entry:

- With a remote, use the repository name from the URL, such as `last-out`.
- Without a remote, use the last component of the path.
- If several entries would share a name, report the full `path` of each one exactly as the registry has it, such as `../last-out` and `../copies/last-out`. Use these paths in chat too.

Override a path on one machine with `NAME: /local/checkout` in the ignored `.cache/repository-paths.yaml`, using the name from the report. Names always come from the registry, so an override does not change them. An override for an unknown name is reported and ignored. The helper checks the directory is a checkout root to avoid pulling a parent repository.

### Preserve manual changes

The decision message identifies uncommitted edits in the user’s regular Buddy checkout by name on local main and flags a changed batch. Run ordinary start first to record the batch. An explicit request to pick up local changes supplies the decision to publish in this chat. Repeat start with `--edits process` immediately unless the batch changed. When the choice is open, include the checkout and batch context when asking whether to publish the edits in this chat or to work from remote main without them under [Handle uncommitted changes](../rituals/handle-uncommitted-changes.md). Repeat start with the selected option. Approval applies to one observed batch. A status and file metadata fingerprint detects scope changes. This is coordination by the user, without a lock.

- `--edits process` rechecks the batch, stages everything including backstage, commits without the pre-commit hook and pushes the saved SHA immediately. After the push attempt it enters the detached chat checkout, fetches main to verify publication and advances the checkout. After verification it calls [pre_commit.py](pre_commit.py) directly with `--preserved SHA`. The script reads changed paths and blob IDs from the commit and its parent. A temporary index holds the saved snapshot for validation and collecting fixes. Only the formatting patch is applied to the detached chat checkout for the follow-up commit. If the patch fails, reconcile the reported files with current main before finishing. Record hook failures in the journal entry and repair them before publication of the follow-up. A failed fetch gets one retry. If the commit is absent and a fast-forward is possible, the initial attempt gets one detached push retry followed by verification. On a fresh divergent delivery the helper prepares an uncommitted merge in the detached checkout. Inspect the parents and changes, resolve determined outcomes and follow [recovery](../rituals/recover-from-a-failed-pull.md) before publication. Keep validation findings.
- `--edits continue` leaves the regular files alone and starts at remote main.

For a saved commit, repeat `uv run python system/scripts/turn.py start --chat ID --worktrees FOLDER --model MODEL` under the same chat ID to verify without pushing. For the same approved batch, resume a pending merge or use `--delivery recover` if absent from verified main. Use `--delivery continue` only on explicit suspension. See [manual changes](../rituals/handle-uncommitted-changes.md).

- `--delivery recover` rechecks remote main, then retries the exact saved SHA from the detached checkout or prepares a divergent merge there for [review](../rituals/recover-from-a-failed-pull.md).
- `--delivery continue` requires verified remote main. When it lacks the commit, start selects a separate detached checkout for this chat, leaving the saved delivery and any pending merge intact. Use that checkout for finish and resume. Return to this chat for recovery. If main already contains the commit, normal validation and follow-up apply.

Repeat start under the same chat ID after interruption. Each chat’s own record lives under the common Git directory in `buddy/`. If the edits disappear before approval, start clears the pending decision and opens remote main. Only the processing chat describes the batch and handles its triggers. Use the preservation SHA for discovery and the printed detached HEAD for finish. Discovery reports exact line matches outside backstage for edits and deletions. Check for related wording and settle scope separately before changing other notes.

### Finish a turn

```sh
uv run python system/scripts/turn.py finish --head TURN_HEAD --model "MODEL" --subject "Describe the completed change" <<'EOF_JOURNAL'
Write the journal entry here, including a link to the relevant note.
EOF_JOURNAL
```

- `--head` takes the current detached turn HEAD. If HEAD has changed, reconcile the checkout before finishing.
- `--model` supplies the model identity appended to the commit message. Every helper that writes a commit subject adds it unchanged after a dash, as in `Describe the completed change — Claude Opus 5.6 (claude-opus-5-6)`.
- `--subject` supplies the commit subject. Standard input supplies the nonempty Markdown journal body. Write links relative to the dated journal file.
- `--type` is for the checkpoint script. Ordinary turns leave it out and get a User request entry.

Finish takes every checked item out of the priority lists and writes its line in the journal. A completed item goes under **Closed**. An item with `Let go:` in its line goes under **Let go** without a checkbox. An item the user checked in a preserved manual commit goes in that Manual change entry and the rest go in the User request entry. Items checked in a manual commit that another chat is still describing stay in their list for that chat. `Closed in the journal` lists the IDs.

[journal_tools.py](journal_tools.py) writes the entry heading as `## 2026-12-24T09:12:40+02:00 — User request`. The types are User request, Manual change, Deleted content and Checkpoint. Entries saved together share one timestamp. The body may use headings from level 3 down, because levels 1 and 2 mark days and entries.

### What does the formatting hook do?

The repository’s pre-commit hook formats staged Markdown with Prettier, applies Ruff’s safe lint fixes to staged Python, formats it, and checks it for remaining lint findings. It then validates links, items and whitespace. The hook launches `uv run --locked python system/scripts/pre_commit.py`. With no arguments the script gets paths and staged contents from the Git index. It updates only the formatted blobs in the index and applies the formatting patch to working files when it fits. If unstaged edits overlap, the formatted version stays staged and the working files are left alone. For manual commits outside the detached worktree, follow [checkout setup](../docs/installation-guide.md).

Both entry points use the same Python function and the shared tools with the active checkout’s formatting configuration. Git supplies NUL-delimited paths, modes and content IDs, so names with spaces or newlines need no quoting or manual transcription. Renames count as a deletion and an addition. Deleted paths have no contents to format, but the snapshot check still catches broken links. Reading the saved blobs keeps later edits out of the formatter. The temporary index lets the checker see fixes alongside unchanged files without creating another repository or moving HEAD. A conflicting patch leaves the chat files untouched and reports a failure.

Formatting covers tracked, maintained Markdown and Python, including journal entries. It skips private drafts, external references, archives and the installed agent skill tree. Prettier indents nested lists by four spaces and joins soft line breaks within paragraphs so Obsidian can wrap prose to the pane width. Embedded code formatting stays with its source language tools. [Prettier options](https://prettier.io/docs/options)

The hook invokes [format-staged-python.py](format-staged-python.py) for each eligible staged Python file. It passes the staged contents through Ruff's safe lint fixes and then the formatter. `ruff check --fix` applies fixes and reports remaining violations. `--fix-only` applies fixes and suppresses remaining violations so the formatter can run. A separate `ruff check` on the resulting staged contents enforces the lint rules.

For a manual commit, the script prints `Reformatted <path>` for each file it changes. This message covers both lint fixes and formatting. The commit can succeed immediately and the message does not show a patch. To inspect what landed, run `git show HEAD -- path/to/file.py`.

Remaining lint findings block the commit. For a manual pass that applies Ruff’s safe lint fixes, run `uv run --locked ruff check --fix .` followed by `uv run --locked ruff format .`. Findings without an applicable safe fix still need attention.

Finish fetches and fast-forwards before appending. On a refused update reconcile local work before retrying. It syncs and closes items in memory, then saves the updated HEAD, journal hashes and planned note changes before touching any file. An interrupted finish therefore neither loses nor repeats a closed item. A note with Windows line endings (CRLF) is saved with ordinary ones (LF) when the finish or sync changes it. It appends once, saves the notes, syncs items again, stages all, commits through the hook and pushes `HEAD:refs/heads/main`. Verify the reported revision. For a linked review use `uv run python system/scripts/turn.py followup --head SHA --model MODEL --subject "Record review"` without another journal entry.

Use `uv run python system/scripts/turn.py resume --head TURN_HEAD` with the retry SHA after interruption. A competing push starts a merge without committing. Python combines append-only journal entries in timestamp order, reading only the time from each heading, and repeats validation. Review overlapping changes even on a clean merge. If prompted, resolve and stage all, then resume with `--reviewed`. An altered journal prefix requires reconciliation. Publication requires verified remote ancestry.

Finish, followup and resume each attempt one guarded regular checkout refresh. For a turn without those commands run `uv run python system/scripts/turn.py refresh`. A clean main must include the fetched and published revisions. For a skipped, failed or unverified refresh on `main`, use the decision cue for an open choice or the warning cue for a choice already made this turn. Give the safe cause and [actionable options](../rituals/recover-from-a-failed-pull.md) first in the closing group. The helper supplies options such as comparing histories after a refused fast-forward or checking remote access after a network failure.

### Reading helper results

Set `BUDDY_REPORT` to an absolute ignored file outside tracked material for optional JSON Lines events. Read the latest outcome per step for this invocation. Events carry `step`, `outcome` and applicable safe reasons, revisions or links. A pushed commit still needs verification. A feedback inventory remains pending until empty or ready for inspection. A synchronization decision survives draft creation. Check a moved destination before retrying an interrupted placement.

Keep item IDs in ordinary output. Keep private marker locations out of replies. Repair authorized hook, item and link failures before reporting what remains. Check whether a commit or preserved copy already exists.

## journal_tools.py

`uv run python system/scripts/journal_tools.py search` prints journal entries in full, oldest first, each with its file and line. An entry must match every option you give. Without options it prints every typed entry.

| Option | Which entries match |
| --- | --- |
| `--type "Manual change"` | Entries of this type. Repeat the option to include several types. |
| `--date 2026-12-24` | Entries from one day. For a range use `--since` and `--until`, together or alone. Both ends are included. |
| `--id TR4N7` | Entries mentioning this item. |
| `--closed` | Entries that closed at least one item, whether it was completed or let go, and even if it was reopened later. With `--id`, only entries that closed that item. |

Add `--commit` to print the commit that added each entry. If Buddy deleted something, the same commit contains the deletion. The search skips older entries without a type in the heading. For any other text, use an ordinary search.

A journal line counts as a closed item if it is an unindented bullet that ends with an item ID link, and either has a checked box or stands in the list below **Closed** or **Let go**. Any other bullet that ends with such a link is only a mention, and lines in code blocks are ignored. If the text starts with `**Reopened on`, `--closed` still finds the line, but item checks no longer treat the item as closed. Keep this form when you edit a journal page by hand.

Entries prepared during a turn wait in `.cache/journal/` of the chat worktree, outside Git, so an interruption doesn’t lose them. Start lists the waiting ones. Finish saves them with the User request entry under one timestamp and clears them once the commit exists. A checkpoint’s own records leave them for the next request.

| Command after `uv run python system/scripts/journal_tools.py` | Result |
| --- | --- |
| `manual COMMIT` | Add the description of a preservation commit from standard input. The helper supplies the commit link and says whether backstage changed. Repeat it to replace the text. |
| `deletion PATH --lines FIRST LAST` | Describe one deleted passage, file or folder from standard input. Finish joins everything deleted in the same commit into one entry, with a bullet for each. The helper links the lines in the last version, which is HEAD. Add `--commit SHA` if the user deleted the text in that commit, to link the version before it and the commit itself. Leave out `--lines` for a whole file or for a folder with no files left. The text must already be gone and its last version pushed. Backstage paths are refused. |
| `pending` | List waiting entries and whether each has its description. |
| `discard NAME` | Drop a waiting entry made by mistake, using the name from `pending`. |

## locks.py

[locks.py](locks.py) is the one lock helper the other scripts share. It isn’t a command. [How do Buddy’s scripts avoid getting in each other’s way?](../docs/script-locks.md) lists each lock, its file and its time limit, and says what to do when waiting runs out.

## Notebook settings

[notebook.py](notebook.py) supplies the clock and GitHub URLs for journal entries and reviews. Set `BUDDY_TIMEZONE` to use a consistent clock across devices. See the [installation guide](../docs/installation-guide.md) for examples.

## Ritual helpers

Checkpoint inspection and completion verify the creation timestamp in the notebook time zone at the start of the PR title. A space and description may follow it. Only the timestamp becomes the tag. New drafts start with just the timestamp.

Run the following from the repository root with `uv run python`. The checkpoint, PR feedback and review item commands (`checkpoint.py`, `ritual-reports.py feedback` and `review-item.py`) require an authenticated GitHub CLI. See [Install or repair Buddy’s environment](../docs/installation-guide.md) for setup.

| Command after the Python prefix | Result |
| --- | --- |
| `system/scripts/review-item.py SHA` | Verify that the implementation commit belongs to the open main → curated PR and print the links for its review item: the PR overview and the commit’s diff. Run it once per commit, because each commit gets its own review. It changes no notes. Write the item by hand as described in [Capture](../rituals/capture.md), step 7. |
| `system/scripts/discovery.py summary SHA` | List the files changed outside backstage in a preservation commit, identify follow-up triggers and open its Manual change journal entry. Private marker locations appear only in command output. |
| `system/scripts/discovery.py comments` | List eligible inline and blockquote comment locations during comment pickup. Includes comments in nested list items and skips code. |
| `system/scripts/checkpoint.py [NUMBER] --merge --head TURN_HEAD --model "MODEL"` | Only for an explicit [checkpoint merge](../rituals/merge-checkpoint.md). Read the journal body from stdin in a clean chat checkout. Verify refs and tag, mark ready, capture once, poll readiness, stop on feedback, merge at the pushed revision and run completion. Retry with the printed original number, original turn HEAD and model. See the ritual for recovery after a pause. |
| `system/scripts/checkpoint.py NUMBER --complete --model "MODEL"` | After a requested regular merge, verify and tag the result, check trees, synchronize matching history, record completion and open or reuse the timestamped draft. Repeating the command checks the journal and resumes pending writes. When main already contains curated, later changes on main require no reverse review. Timings cover each post-merge phase. Recovery looks for checkpoint records only in committed Checkpoint entries, because any other entry could quote one. |
| `system/scripts/checkpoint.py [NUMBER]` | Report standing or selected checkpoint status, title, checks and post-merge evidence. Check ancestry before comparing trees. Use `NUMBER --manual` after a user merge. Fetch both branches before checking historical commits. |
| `system/scripts/material.py archive SOURCE` | Place the selected material under its dated archive and repair affected links. |
| `system/scripts/material.py consume SOURCE` | Return the authorized read-in-place path or move the named file to dated backstage. |
| `system/scripts/material.py reference SOURCE REFERENCES_FOLDER` | Place the named file in the selected references folder and repair maintained links. |
| `system/scripts/ritual-reports.py feedback [--pr NUMBER --head SHA]` | Verify the standing revision and concurrently gather PR reviews, conversation comments, thread resolution state and replies. |
| `system/scripts/ritual-reports.py recovery` | Compare local main with the last fetched origin/main and report conflict presence. |
