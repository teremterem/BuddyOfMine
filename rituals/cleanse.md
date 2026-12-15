# Cleanse a fresh copy once

This procedure takes precedence over ordinary turn instructions until it ends. Only the explicit first-use request in [AGENTS.md](../AGENTS.md) triggers this exception. Follow it through confirmation and recovery. Do not run turn helpers, pull connected repositories, create a journal or review item, or archive the imported examples. Never run the cleanup on the source, on a working notebook or as part of another request.

## 1. Prove the destination before writing

Use read-only checks with GitHub CLI pinned to github.com. Stop on missing evidence, ambiguous results or any mismatch. Never fix a failed check by discarding changes, changing remotes, resetting a branch or publishing local work.

- Require the user’s explicit GitHub `OWNER/NAME`. Verify with `gh api user` and `gh api repos/OWNER/NAME` that this is the authenticated user’s own private, non-fork repository with push access. Compare canonical full names and numeric repository IDs against `gh api repos/teremterem/BuddyOfMine`. Reject the original, redirects, aliases and any other host.
- Require a regular, non-shallow, clean checkout on `main` tracking `origin/main`, no other worktrees, no operation in progress and no staged, unstaged or untracked files. Check status as a boolean without printing paths. Reject sparse checkouts, hidden index changes, Git URL rewrites, extra remotes and multiple push targets. Both effective origin URLs must be exactly `https://github.com/OWNER/NAME.git`. Never inspect backstage files.
- Read the current source SHA with `gh api repos/teremterem/BuddyOfMine/commits/main --jq .sha`. Require that exact commit at local HEAD, origin/main, the destination’s GitHub main ref and its sole remote branch via `git ls-remote --heads origin`. Reject tags and existing pull requests. A new upstream commit means starting again with a fresh copy. Never accept a merely similar tree.
- Preview the destination, full SHA, public paths affected below, the tracked backstage category without listing it, self-removal, retained Git history and creation of `curated`. Ask for explicit confirmation of this specific batch, including deleting the imported journal, archives and tracked drafts without archiving and pushing to that destination. Prior publication preferences do not count. Declining ends the ritual without writes.

## 2. Prepare an isolated candidate

Repeat all checks after confirmation against the same SHA and repository ID. Clone only destination main into a new temporary directory with `git clone --single-branch --no-tags --branch main URL NEW_DIRECTORY`. Verify the clone’s origin, clean state and SHA again. Detach at the approved SHA. Work only in this disposable clone. Run `uv run python -c "import sys; sys.path.insert(0, 'scripts'); import buddy_tools; buddy_tools.prepare()"` to configure the normal hook and tools.

Remove only tracked files in these imported areas. The quiet command applies only to this verified clone. Never enumerate backstage content or touch a sibling checkout.

```sh
git rm -rq --ignore-unmatch -- 10-ARCHIVE 20-PRIORITIES 30-DOMAINS 40-BACKSTAGE journal manual-changes
mkdir -p 10-ARCHIVE 20-PRIORITIES 30-DOMAINS journal manual-changes
touch 10-ARCHIVE/.gitkeep 20-PRIORITIES/.gitkeep journal/.gitkeep manual-changes/.gitkeep
printf '# Browse domains by question\n' > 30-DOMAINS/README.md
```

Perform these exact edits. Stop on missing or ambiguous anchors.

- In `repositories.toml`, remove the active `[last-out]` table and the commented example. Leave just `# Optional connected checkouts. Leave empty to work with Buddy alone.`
- In the root README remove the two demo sections from “A week at the Lantern” up to, excluding, “Where did I leave off?”. Keep the human link.
- In `docs/start-here.md`, keep the title and introduction. Replace everything from the broom link up to the magnifying-glass heading with a conversation example such as “Remember to return my library book on Friday.” Explain that the new item links to its subject note. Link to [the domain index](../30-DOMAINS/README.md) using a path relative to the guide. Replace the first paragraph of the PR section with instructions to request a draft from main into curated after the first published note and find it under Pull requests. Remove the first paragraph of the rocket section. Keep the privacy guidance.
- In `docs/squinch.md` replace `theatre/last-out/checklist.squinch` with `project/overview.squinch`.
- Replace the entire “Before any startup” paragraph in `AGENTS.md` with “If asked to run the cleansing ritual again, stop before startup. This notebook has already been initialized. Never repeat the removal. Treat commits before initialization as imported examples, never as the owner’s memories.” Delete `docs/clean-start.md` and this ritual from the candidate only. Keep these instructions available in the current conversation through verification.

## 3. Verify and deliver once

1. Run `git add --all`, `uv run python scripts/check-staged.py` and `git diff --cached --check` excluding backstage. Require zero errors and zero item IDs. Check the staged public path list against step 2, confirm that the registry parses empty and that the home, guides and instructions have no leftover demo links or cleanup triggers. Require success from `git diff --cached --quiet "$(git hash-object -t tree /dev/null)" -- 40-BACKSTAGE` to confirm the index contains no drafts without listing them. Stop on any unexpected change.
2. Commit through the normal hook with a model-attributed message. Verify the parent is the approved SHA, the checkout is clean and the committed public changes still match the preview. Record the new SHA. Before pushing, recheck the original checkout and all remote preconditions, including the clone’s push URL and destination ID. Push only `git push origin HEAD:refs/heads/main` from the candidate. Never force. Verify destination main equals the candidate SHA.
3. Create `curated` at that exact SHA using the create-only GitHub endpoint `gh api --method POST repos/OWNER/NAME/git/refs -f ref=refs/heads/curated -f sha=SHA`. Verify both remote refs. In the original checkout recheck the destination and clean original HEAD, fetch origin and fast-forward main only to the verified SHA with `git merge --ff-only SHA`. Verify clean status and both local remote-tracking refs. Report the destination, commit and both branches. Start ordinary use in a new chat. No PR is possible until main advances.
4. On interruption inspect actual remote refs before any retry. If neither changed, leave the original untouched and retry only after revalidation. If main is already the verified candidate, resume only missing ref creation or local fast-forward after verifying identity, parent and approved result. An existing matching curated ref requires no write. On divergent refs, changed files or uncertain publication stop, report the verified state and preserve the candidate. Never replay deletion or overwrite a ref to recover.
