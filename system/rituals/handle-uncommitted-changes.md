# Handle uncommitted changes

Before any regular pull or recovery, check only for the presence of staged, unstaged or untracked non-ignored edits without optional Git writes. On a decision result, check whether the current request already supplies the choice.

- An explicit request to “pick up local changes”, “process my local edits”, “handle uncommitted changes” or otherwise invoke this ritual to publish edits selects this chat to commit the entire observed batch and push it to remote `main`. Immediately repeat start with `--edits process` in the same chat. When requesting escalation for preservation, cite the user’s wording, the scope of the batch and the authorization in [AGENTS.md](../../AGENTS.md). Respect host review.
- If the helper reports a changed batch, ask for a fresh choice. Never carry approval into a later batch. For an existing saved commit follow the delivery procedure below.
- Merely discussing this ritual, inspecting edits or requesting file-comment pickup gives no publication permission. Use `--edits continue` only when the user chooses to leave edits untouched this turn. If even the same batch remains next turn, ask again who should handle it. A previous handoff to another chat or any other reason for skipping expires at the turn boundary.

When the choice is still open, use the [shared chat format](../../AGENTS.md). Name the regular checkout as the copy the user works in, using the repository name startup prints. Explain that only one chat should publish the edits. If the batch changed since the last question, say so and explain why the earlier choice no longer applies. Follow the shared choice rule. Keep this order in the interactive prompt or numbered chat fallback.

> I found uncommitted edits in your regular MyBuddy checkout on local main. I’ve paused before saving them so two chats don’t publish the same edits.
>
> How should I handle the edits for this request?
>
> 1. Commit and push the observed edits in this chat.
> 2. Leave the edits untouched and work from remote main without them.

In chat, use the question mark attention cue and bold the entire question, including the emoji. If using a separate prompt, include the finding and the choices there and use the shared chat fallback if the prompt fails or the user reports it missing.

Repeat start with `--edits process` to publish the edits in this chat or `--edits continue` to work from remote main without them. Confirm a changed batch again. Only the processing chat describes the batch. If the edits are gone before approval, clear the pending decision and work from remote main.

On approval, start stages all changes as found, commits with model attribution and `--no-verify`, then pushes immediately. After the push attempt it switches to the detached chat worktree before fetching, verifying publication and checking the original snapshot and whitespace. Do all remaining work there, including [recovery](recover-from-a-failed-pull.md), the journal entry, triggers and repairs. If interrupted, repeat start with the same chat ID. Use the preservation SHA for discovery and the printed detached HEAD for finish.

## What if the manual edits cannot be delivered?

The initial approval covers saving, retries, reconciliation with concurrent changes, validation, publication, item sync, closing the items the user checked and checkout refresh for this batch. If main advanced, review the prepared merge under [recovery](recover-from-a-failed-pull.md). On interruption, verify the saved revision and resume the pending merge or use `--delivery recover` in the same chat if the verified remote lacks it. Respect an explicit suspension. A helper stopping for inspection calls for agent review. Ask under [chat guidance](../../AGENTS.md) only if safe recovery leaves a decision unresolved. Include the observed facts and consequences in the same prompt. Name the original request, say whether the regular checkout is free for editing when known, and distinguish local storage from verified delivery. Use the same chat ID and model with [start](../scripts/README.md). Keep the saved commit and owner record until verified.

- **No commit.** Confirm that edits remain in the regular BuddyOfMine checkout. Explain that staging may have changed and nothing was pushed by this attempt. Ask whether to retry saving the current edits in this chat (`--edits process`) or leave them for the user and work from remote main (`--edits continue`). Reconfirm any changed batch. If the commit status is uncertain, establish it before retrying.
- **Delivery unknown.** Explain that the manual commit exists locally but remote main could not be checked. Ask whether to retry verification in this chat (repeat start without a delivery flag) or pause the request until access returns. For confirmed authentication trouble, identify the service and ask the user to restore access there, never to share credentials. Do not offer work from unverified main.
- **Saved but absent from verified main.** Explain any confirmed cause, including independent changes on main. If recovery remains blocked, ask whether to try a specific further remedy in this chat (`--delivery recover`), or do independent work from verified main while leaving the saved edits pending (`--delivery continue`). For example, “Your BuddyOfMine edits are committed locally. Remote main advanced separately and lacks that commit. Should I reconcile those edits in this chat before merging the PR, or leave them pending and merge the PR without them?” Offer proceeding without the edits only if the request can safely exclude them.
- **Detached checkout or merge needs attention.** Preserve unfinished work. Explain where recovery stopped. For conflicts whose outcome is still ambiguous after checking the request and both histories, show only the relevant differences outside backstage and ask which wording to keep or whether the user prefers to resolve them. Offer suspension for independent work when possible. Follow [recovery](recover-from-a-failed-pull.md) for the reviewed merge.

If the user chooses to pause, stop checking. On resumption, verify again before writing. If delivery is still unresolved on the next user turn, ask the applicable delivery question again unless that message supplies the choice. Never carry forward `--delivery continue`. Mention suspended delivery in the handoff and how to resume it in this chat. Never treat suspension as publication or transfer ownership to another chat.

## Manual fallback and follow-up

For authorized manual recovery when the helper is unavailable, recheck the approved batch, run `git add --all` and `git commit --no-verify` with model attribution, and push the saved commit to remote main. Immediately switch to the chat’s detached worktree even if the push failed. Verify remote ancestry there. With a clean detached index matching the preservation SHA, run `uv run python system/scripts/check-staged.py`. If main advanced, use a temporary Git index populated with `git read-tree SHA` for this check. Run `git diff --check SHA^ SHA -- . ':(exclude)backstage/**' ':(exclude)**/references/**'`. Record findings in the journal entry from step 1 below and make repairs in a subsequent normally validated commit.

1. Run `uv run python system/scripts/discovery.py summary COMMIT` for the changed files outside backstage and trigger locations. It also prepares a Manual change journal entry, which waits outside Git until the turn finishes. Finish refuses to run while the entry has no description.
2. Describe what changed outside backstage in that commit alone, using `git diff <hash>^ <hash> -- . ':(exclude)backstage/**'`. Pass the text on stdin to `uv run python system/scripts/journal_tools.py manual COMMIT`, with links relative to the dated journal file. The helper adds the commit link and, when it applies, the sentence “The commit included changes in backstage.” Never mention backstage changes yourself. To correct the description before the finish, run the same command with the new text.
3. Check the diff from step 2 for the triggers below before starting the original request. Compare the before-and-after content to identify edits and removals. A move alone leaves the content intact. Handle checkbox changes and file comments under their specific triggers below.

    - **Edited or removed material.** If existing material was edited or removed, tell the user what changed. Check the exact copies reported by discovery. Use [Find a subject](find-a-subject.md) to check for matching material elsewhere. For an edit with unsettled scope, ask whether matching material elsewhere should be updated in the same way. For a substantive deletion, first follow [Record deleted material](record-deleted-material.md) with `--commit` set to this commit. For a removal with unsettled scope, offer to delete the matching material elsewhere first, then offer to keep it or restore the removed copy as applicable. Apply only the changes elsewhere that the user confirms, respecting the repository’s rules for protected material. If the user wants the change to stay local, that settles its scope.
    - **Newly checked tasks.** If a Markdown task was marked complete or added already checked, run [Sync completed to-dos](sync-completed-to-dos.md). Finish puts the items checked in this commit in its Manual change entry.
    - **File comments.** If the changes introduce or edit an eligible `@buddy` comment, run [Pick up file comments](pick-up-file-comments.md). Apply its recognition rules for same-line and blockquote comments. If `git diff --quiet <hash>^ <hash> -- backstage/` exits with status 1, also check the commit for added or edited markers in backstage Markdown. Use a rename-aware diff with zero context, filter its output to marker changes and their locations before displaying it, and use only the context needed to establish eligibility. Once confirmed, follow the pickup ritual for reading the file and addressing the comment. A file move with an unchanged comment does not trigger pickup.
    - **Added or reworded text.** Look for improvements under “Improve the user’s text” below.
    - **Items that were checked, moved, reordered or removed.** Check that the items around their old and new places are still clear, under “Keep each item clear on its own” in the [item workflow](../docs/item-workflow.md). Do this before the finish closes anything.

    Run each applicable ritual once, including when the original request already invokes it. Use the diff from step 2 for triggers outside backstage and the scoped marker check above for backstage comments. For example, if syncing a checked task changes a second note, that follow-up edit does not trigger another round of checks.

4. For edits, removals and comments with uncertain scope, identify matching passages outside backstage by note link and explain any requested change. Apply an already supplied scope directly. Otherwise ask once which specific matches to change or whether to keep the change local. Pause the original request through the answer and its implementation. Keep ambiguous comments intact and finish independent comments. Recheck current files before applying the confirmed scope, leave other copies untouched, verify the result and resume the request.

5. Describe the batch even if the original request is paused. The turn’s normal finish saves the Manual change entry just before the User request entry in the same commit. During activation, this commit triggers regular [capture](capture.md).
6. Alongside the requested result or a question about an edit or removal in the final reply, mention that pre-existing uncommitted changes were committed and link to the journal day. List the improvements made to the user’s text and ask about suggested wording as described below.

## Improve the user’s text

Apply this to items and other prose that the user added or reworded in the batch, never to the rest of the note. There are two exceptions: an older item that depended on a neighbor that was checked, moved, reordered or removed, and an older item for which the user typed a new detail. Otherwise skip moved text, quotes, external sources, earlier journal entries, the wording of `@buddy` comments and everything in backstage. Most batches need little or nothing. Use what you already know and the notes you read anyway, and search further only when a passage clearly refers to something you can’t place.

| Improvement | What to do |
| --- | --- |
| A link to something the user clearly means, a typo or broken formatting | Make it without asking, in the follow-up commit. |
| Background from the notes or this chat that helps to understand an item | Add it below the item in the domain note without asking. Keep the priority list line short. |
| A detail that the user typed for an item in a priority list | Make sure the domain note has all of it, without asking. For a plain bullet that is only something to know, suggest putting its gist into the item and removing the bullet, as “Details for an item” in the [item workflow](../docs/item-workflow.md) describes. |
| A detail below an item that is a bullet but should be a checkbox, or the reverse, under step 3 of “Full capture” in [Capture](capture.md) | Correct the form without asking, in the list and in the domain note. Give a new checkbox its own ID. |
| Any other change of wording, or a guess about what the user meant | Leave the text as it is and suggest the new wording in chat. |

- Read every item as if it stood alone in another list. If its meaning depends on its neighbors, parent or section, follow “Keep each item clear on its own” in the [item workflow](../docs/item-workflow.md).
- Suggest new wording only if the user or a fresh chat might not understand the text in a few weeks, or if an item depends on its place. Taste is no reason. In longer text, be more reserved. The gist of a detail for an item is an exception: always suggest it.
- If it isn’t certain which row applies, suggest instead of changing.
- Before editing a line, check that it still reads as in the user’s commit, also in the regular checkout. If the user is changing it again, leave it alone.
- Report every improvement in the final reply, with a link to the note. Never improve anything silently.
- Finish and publish the original request first. Then ask once for the whole batch, in the text at the end of the final reply and not in a prompt that stops the turn. Show the current and the suggested text of each passage.
- Without an answer, the user’s wording stays. Don’t suggest it again unless the user changes that text.
- For an accepted suggestion about an item, carry the wording to its copies as the [item workflow](../docs/item-workflow.md) describes.
