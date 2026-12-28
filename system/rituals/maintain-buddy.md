# Maintain Buddy

[Chat guidance](../../AGENTS.md) applies. Ask only for missing authorization. Continue independent work and leave routine review links unmarked.

Use this ritual when proposing instruction changes or changing Buddy itself. Editing personal notes and running existing helpers are ordinary work. Use the current turn’s [Capture](capture.md) start and finish once.

## Propose a change

The user must authorize each specific change, as [AGENTS.md — Changes to Buddy itself](../../AGENTS.md) describes. This includes a change requested in a PR comment handled through [Resolve comments](resolve-comments.md).

Explain what would change and why in plain language, normally in the invoking chat. Do not reproduce verbatim instruction chunks or imitate a diff. Use a separate proposal note in the relevant project folder under `content/domains/` when the user requests one, when a deferred decision needs a dedicated place to resume, or when related changes or alternatives benefit from a coherent document the user can review or comment on. A small proposal explainable in the current chat does not need a separate file. If permission is pending, capture the proposal and continue independent work.

## Portability

Keep every change to Buddy as independent as practical of any particular agent harness, AI model, operating system or local environment. This covers instructions, skills, scripts, tests and configuration.

- Describe the needed outcome or capability and let the agent use whatever its harness provides. Name a specific tool, setting or product only as an example.
- Never hard-code or guess a location, setting or command that belongs to one harness or computer. Have the agent or user supply it, or detect it reliably.
- Prefer open conventions and Python’s cross-platform features to shell commands and paths that work on only one system.
- When something specific is unavoidable, keep it small and separate, leave other environments working and document why it is needed.
- Before finishing, check the change for such assumptions. Report which environments you tested and any known limits.

## Backward compatibility

Buddy has no users besides its author. Change formats, paths and behavior freely. Update the repository to the new form and remove support for the old one in the same change. Leave the old form and the lack of support for it out of instructions, guides, code comments and release notes. The journal may record what changed.

This rule ends when Buddy gets other users. If anything suggests that someone else has started using it or is about to, ask the user whether to remove this section.

## Implementation and verification

- Apply the change and update dependent procedures and links. Keep AGENTS focused on standing rules and short pointers. Put procedural detail in the relevant ritual.
- Cover every repository script with automated tests. When adding a script or changing behavior, add or update tests for the affected behavior. Run the affected tests before committing, including for test-only edits. Run the full suite with `uv run pytest` when changes span helpers.
- Document implemented script behavior in the [scripts guide](../scripts/README.md). Keep setup and usage in the relevant user guide. Even for documentation-only changes, check the described behavior against the implementation.
- Verify the result against the request in the repository. For instruction changes, trace the affected paths from their triggers through completion.

## Cleanup

1. Reopen each affected domain section. Use [Find a subject](find-a-subject.md) to locate related proposals and items across domains. Compare every paragraph and checkbox with the verified result. Move ongoing setup and usage guidance into the appropriate documentation. Keep independent evidence, unresolved parts and pending reviews.
2. Remove implemented proposals or rewrite them as current notes. Record any other removed information under [Record deleted material](record-deleted-material.md).
3. Remove empty headings and emptied proposal notes. Repair incoming links and affected indexes.

## Finish and review

Return to [Capture](capture.md) for the journal, publication and the review item. The commit hook checks links, items and whitespace. Permission to implement a change does not establish that the user has reviewed the result.
