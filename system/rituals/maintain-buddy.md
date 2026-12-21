# Maintain Buddy

[Chat guidance](../../AGENTS.md) applies. Ask only for missing authorization. Continue independent work and leave routine review links unmarked.

Use this ritual when proposing instruction changes or changing Buddy’s instructions, scripts, tests or documentation. Editing personal notes and running existing helpers are ordinary work. For a completed review alone, use only the cleanup section. Use the current turn’s [Capture](capture.md) start and finish once.

## Scope and authorization

1. Identify the problem and the intended change. For edits to [AGENTS.md](../../AGENTS.md), [rituals](./), the [structure guide](../../docs/structure.md) or the [item workflow](../../docs/item-workflow.md), read the current instructions and check whether the request already authorizes the specific edit. This includes a requested change in a PR comment handled through [Resolve comments](resolve-comments.md). The agent may suggest an instruction change. The next two steps apply only to instructions.
2. Explain what would change and why in plain language, normally in the invoking chat. Do not reproduce verbatim instruction chunks or imitate a diff. Use a separate proposal note in the relevant project folder under `domains/` when the user requests one, when a deferred decision needs a dedicated place to resume, or when related changes or alternatives benefit from a coherent document the user can review or comment on. A small proposal explainable in the current chat does not need a separate file.
3. Obtain permission before editing any of these instructions unless the existing request already supplies it. Do not ask again for an already-authorized change. If permission is pending, capture the proposal and continue independent work; do not treat silence as permission or extend approval to unrelated instruction changes.

## Implementation and verification

- Apply the change and update dependent procedures and links. Keep AGENTS focused on standing rules and short pointers. Put procedural detail in the relevant ritual.
- Cover every repository script with automated tests. When adding a script or changing behavior, add or update tests for the affected behavior. Run the affected tests before committing, including for test-only edits. Run the full suite with `uv run python -m unittest discover -s system/tests` when changes span helpers.
- Document implemented script behavior in the [scripts guide](../scripts/README.md). Keep setup and usage in the relevant user guide. Even for documentation-only changes, check the described behavior against the implementation.
- Verify the result against the request in the repository. For instruction changes, trace the affected paths from their triggers through completion.

## Cleanup after implementation or completed review

1. Reopen each affected domain section. Use [Find a subject](find-a-subject.md) to locate related proposals and items across domains. Compare every paragraph and checkbox with the verified result. Move ongoing setup and usage guidance into the appropriate documentation. Keep independent evidence, unresolved parts and pending reviews. A review is complete only when the user has reviewed the change.
2. Preserve removed material under [Preserve deleted material](preserve-deleted-material.md). Remove implemented proposals. For each fully satisfied Buddy implementation item or completed review, remove the domain and priority copies together under the [item deletion procedure](../../docs/item-workflow.md). This standing rule authorizes that cleanup. Approval to publish a manual batch covers this cleanup for matching Buddy implementation reviews newly marked complete in that batch, after delivery is verified. Follow [Handle uncommitted changes](handle-uncommitted-changes.md) for review-only and mixed batches. Skip pairs already archived there.
3. Remove empty headings and emptied proposal notes. Repair incoming links and affected indexes. Sync items and verify retired IDs are absent from both the priority lists and maintained domain notes.

## Finish and review

Run `uv run python system/scripts/check-links.py` and public whitespace checks before committing. Return to [Capture](capture.md) for the journal, commit and push. Apply the path rules in step 7 before creating a [review item](../scripts/README.md). When a review is required, verify it and give the user the numbered PR link and its commit diff link. Permission to edit instructions does not establish approval of their final wording. Leave the review open until the user completes it. Do not merge the PR as part of maintenance. When handling PR comments, resume the reply and resolution steps in [Resolve comments](resolve-comments.md).
