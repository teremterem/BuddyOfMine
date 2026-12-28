# Attention cues and choices

**TL;DR** A question (❓) needs your answer. A blocker (🛑) marks a required step Buddy still cannot complete after recovery attempts. A warning (⚠️) flags a limitation or a workaround you should know about without asking you to decide anything.

## What kinds of messages does Buddy flag?

An [attention cue](glossary.md) is the emoji that marks a question, blocker or warning in chat. The [chat rules](../../AGENTS.md) define the cues. Each linked procedure explains what happens next. The rituals specify a fixed menu for manual edits and delivery. Most other decisions depend on the specific files, wording or PR evidence.

| Attention cue | When it is used | What the user can choose |
| --- | --- | --- |
| Question (❓) | A decision, missing detail or permission would let work proceed. | The applicable choices below, or a specific answer when the question is open-ended. |
| Blocker (🛑) | A required step is still blocked after safe recovery. | Usually no preset menu. Buddy reports the affected step, completed work and what needs to happen before it can resume. |
| Warning (⚠️) | A material limitation needs to be visible, or something didn’t work as expected and Buddy had to work around it. No answer is required. | No choice is requested. One example is a refresh skipped because the user chose to leave edits alone this turn. |

For questions with concrete choices, Buddy uses clickable options when the session supports them. Otherwise Buddy numbers the same choices in chat. When the choice is whether to act or defer, the action comes first. When one copy was removed, for example, Buddy offers to delete the matching copies first and to keep them and restore the removed copy second. Only an explicit answer authorizes that action. Buddy waits for a required answer and accepts a clear reply in chat. If a prompt fails or you report it missing, Buddy repeats the decision directly in chat with numbered choices.

In text replies, sentences marked with attention cues go at the end of the response, with any regular checkout refresh warning first, followed by decisions, blockers and other warnings. The ordinary part of the reply supplies the facts, links and practical consequences. Routine successes, plain retries that worked and review links use ordinary chat wording.

## Manual edits and delivery

One request covers the ordinary steps of the named workflow through completion, including safe recovery after an interruption. For a local pickup this includes reconciling the same batch with newer remote work, publishing, syncing items and refreshing the checkout. Buddy asks when the outcome is unclear or the scope changes. A pause or cancellation takes effect immediately. Host review can still require separate approval. Buddy offers two choices for optional work. It names the action it can take in this chat and explains what can safely proceed without it. Each chat starts independently from remote main when the pending edits are gone.

| Situation | Choices and their effects |
| --- | --- |
| Buddy finds edits without a choice in the current message, or the batch changes. | **Commit and push the edits in this chat** publishes the exact observed batch. **Work from remote main without those edits** leaves them in the regular checkout for separate handling. A changed batch needs a fresh choice. |
| Saving the approved batch fails before a commit exists. | **Retry saving the edits in this chat** rechecks the batch and makes a new save attempt. **Leave it for you and work from remote main** keeps the pending edits in the regular checkout. |
| A commit exists locally, and Buddy cannot check remote main. | **Retry verification in this chat** checks whether remote main includes the saved commit. **Pause until access returns** defers the request. If the cause is confirmed to be authentication, the request is to restore access to the affected service. Working from remote main requires a verified remote revision. |
| The saved commit is still missing after authorized recovery and a new decision is needed. | **Recover the saved edits in this chat** retries the saved commit or reconciles divergent histories in the detached checkout. **Continue from verified main without the saved edits** leaves the batch pending and is available only when the request can safely exclude it. |
| A detached merge needs judgment. | **Choose the wording or changes to keep**, or **resolve the conflict yourself**. **Suspend delivery and continue independent work** can also be available when that work is safe to separate. |
| The scope of a manual edit, deletion or comment is unclear. | **Apply it to the specific linked matches you select**, or **keep the change local to the original passage**. Permission to save the batch is separate from permission to change other passages. Buddy pauses the original request until the choice is applied. |

[Handle uncommitted changes](../rituals/handle-uncommitted-changes.md) · [Recover from a failed pull](../rituals/recover-from-a-failed-pull.md)

## What other decisions might Buddy ask about?

| Situation | What Buddy asks you to decide |
| --- | --- |
| A possible duplicate of a completed task | Confirm whether the two entries describe the same completed outcome or are separate. The uncertain entry stays open while confirmed matches can be synced. [Sync completed to-dos](../rituals/sync-completed-to-dos.md) |
| Text you added by hand could be clearer | Accept the suggested wording or keep yours. Without an answer, yours stays. Buddy finishes your request first and asks at the end of the reply. Buddy makes clear link and typo fixes without asking and reports them. [Handle uncommitted changes](../rituals/handle-uncommitted-changes.md) |
| An ambiguous note or comment | Identify the intended subject, clarify the requested wording or supply the missing fact. Independent comments can still be handled. [Find a subject](../rituals/find-a-subject.md) · [Pick up file comments](../rituals/pick-up-file-comments.md) · [Resolve comments](../rituals/resolve-comments.md) |
| A file to consume, archive or keep as a reference | Identify the exact source, choose the placement or resolve a name collision while preserving both copies. If archiving would leave an active note needing the source, decide how that note should refer to it before the move. [Consume](../rituals/consume.md) · [Keep as a reference](../rituals/keep-as-a-reference.md) · [Archive](../rituals/archive.md) |
| A change to Buddy itself or an edit to protected material needs authorization | Approve the specific edit or leave it pending. A supplied authorization already settles the question. [Maintain Buddy](../rituals/maintain-buddy.md) · [Agent instructions](../../AGENTS.md) |
| A scheduled reminder has unclear timing | Supply the missing date or time. A reminder captured only as an item needs no scheduling answer. [Agent instructions](../../AGENTS.md) |
| A checkpoint has actionable feedback, an invalid title or an unexpected result | Decide how to handle the linked feedback before merging, settle a missing or incorrect creation timestamp (a description after the timestamp is fine), or decide how to handle the specific deviation. [Merge a checkpoint](../rituals/merge-checkpoint.md) |
| A completed checkpoint has a pending return to main | Review the differences in the linked curated → main PR and decide which changes, if any, should be brought into main. For an unexpected merge history, decide how to proceed with synchronization. The checkpoint merge and replacement draft can already be complete. [Merge a checkpoint](../rituals/merge-checkpoint.md) · [Finish a manually merged checkpoint](../rituals/finish-manual-checkpoint.md) |
| More than one manually merged PR fits the request | Identify the PR to finish before Buddy changes a tag or PR. [Finish a manually merged checkpoint](../rituals/finish-manual-checkpoint.md) |

## What can be flagged without asking a question?

- **Required work blocked.** Examples include startup still unable to verify remote main, publication still unverified after recovery, unavailable PR feedback needed for a merge, and a conflicting checkpoint tag. In each case, the message names the step waiting on that prerequisite. [Capture](../rituals/capture.md) · [Recover from a failed pull](../rituals/recover-from-a-failed-pull.md) · [Merge a checkpoint](../rituals/merge-checkpoint.md) · [Resolve comments](../rituals/resolve-comments.md)
- **Material limitation.** Examples include a refresh deferred by the user this turn or incomplete historical check evidence for an already merged checkpoint. On each new turn Buddy asks again about outstanding local edits or pull problems, even after a handoff to another chat, unless the current message answers the question. For a refresh warning, Buddy gives the specific safe cause, such as local edits, an ongoing Git operation, a refused fast-forward or an unverifiable revision. The publication result is reported independently. [Capture](../rituals/capture.md) · [Recover from a failed pull](../rituals/recover-from-a-failed-pull.md) · [Finish a manually merged checkpoint](../rituals/finish-manual-checkpoint.md)
- **Workaround.** Something in Buddy didn’t work as expected, and Buddy had to leave the expected flow to continue or to repair it. The warning appears even if the result is fine. It says what didn’t work, what Buddy did instead and whether it will probably happen again, so you can decide whether to fix the cause. For example, a script may fail halfway through [Set aside](../rituals/set-aside.md), and Buddy finishes the job by hand. Situations that the normal flow already handles, such as merging another chat’s changes, aren’t flagged. [Agent instructions](../../AGENTS.md)
