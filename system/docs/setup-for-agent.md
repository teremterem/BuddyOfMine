# Set up a personal BuddyOfMine notebook

**TL;DR** Use this guide when a reader of [Start here](start-here.md) asks for their own copy. Keep the original project’s history so Git can compare future updates with the user’s version. Verify that Git and GitHub CLI both target the private notebook.

| Local branch | Tracks | Purpose |
| --- | --- | --- |
| `main` | `origin/main` | The user’s notebook, including personal notes and customizations |
| `upstream-main` | `buddy-source/main` | A clean copy of the original project for reviewing updates |

## Choose the destination

Explain that even ordinary questions can be saved in the private journal. Confirm the folder, GitHub account and repository name together. Offer a standing draft for reviewing changes before a checkpoint. Record the choice for the handoff.

Install Git and GitHub CLI if needed. Check `gh auth status`. Set `REPO` to the confirmed `OWNER/NAME`. Check `gh repo view "$REPO" --json nameWithOwner,isPrivate`. If the name resolves elsewhere, explain the redirect before reusing it. Distinguish missing access from an available name. With authorization, create a missing repository using `gh repo create "$REPO" --private` without initial files. Repeat the lookup and require the exact owner, name and private visibility.

For an existing folder or a retry, inspect `git status`, `git remote -v` and `git branch -vv`. Keep local work and resume at the first incomplete step. Never clone over an existing notebook. Resolve unexpected destinations or history with the user. An existing `upstream` remote can stay in place. Substitute its name for `buddy-source` throughout, including in update commands.

## Create the checkout

For a fresh install, set `NOTEBOOK_DIR` to the new folder path and `PERSONAL_URL` to the verified personal repository’s SSH or HTTPS URL. Check that `git ls-remote "$PERSONAL_URL"` succeeds and lists no refs. Stop on errors or unexpected refs.

Run each step only after the previous one succeeds. Clone the original project as `buddy-source`. Give it an unusable push URL to guard against accidental publication, then point ordinary pushes at the personal repository.

```sh
git clone --origin buddy-source --branch main https://github.com/teremterem/BuddyOfMine.git "$NOTEBOOK_DIR"
cd "$NOTEBOOK_DIR"
git remote set-url --push buddy-source file:///dev/null
git branch --track upstream-main buddy-source/main
git branch --unset-upstream main
git remote add origin "$PERSONAL_URL"
git config --local remote.pushDefault origin
```

Check fetch and push addresses with `git remote -v`. Confirm that `origin` matches the verified private repository and the original remote has a disabled push address. Once authorized to publish the initial copy, run the following command to establish personal tracking.

```sh
git push --set-upstream origin main
```

## Verify the notebook

Run `git branch -vv` and compare both tracking relationships with the table above. Confirm that `git status --short --branch` shows a clean `main` tracking `origin/main`. Verify that `git ls-remote origin HEAD` reports the same commit as `git rev-parse main` on a fresh setup.

Run `gh repo view --json nameWithOwner` inside the notebook. If the result differs from the verified private destination, run `gh repo set-default "$REPO"` and repeat the lookup. Stop on a persistent mismatch. A successful Git push alone does not verify the target of PR commands.

Follow the [installation guide](installation-guide.md) once in this final folder. Reuse working dependencies and hooks on retries. Tell the user where to open the notebook and where changes will be saved.

## First conversation and optional standing review

1. With approval for standing review, identify the initial imported commit before any personal changes. Check `git ls-remote origin refs/heads/curated`. If absent on a fresh setup, publish that exact revision with `git push origin "$IMPORT_SHA:refs/heads/curated"`, setting `IMPORT_SHA` to the verified import hash. On retries reuse the matching branch. Never guess the baseline of an existing notebook or reset an advanced branch.
2. Invite the [first real conversation](start-here.md). If it happens later, leave the remaining checks for that handoff. Confirm the journal entry appears in the regular checkout and the published revision is on private `main`. Skip the remaining PR steps unless requested.
3. Check `gh pr list -R "$REPO" --base curated --head main --state open`. Reuse a matching same-repository draft. Stop on ambiguous matches, unexpected history or direction. When `main` is ahead of the import and no PR exists, use `gh pr create -R "$REPO" --base curated --head main --draft --title "Initial checkpoint" --body "Standing notebook review."`
4. Set `NUMBER` to the returned PR number. Inspect `gh pr view "$NUMBER" -R "$REPO" --json url,createdAt,title,isDraft,headRefOid,baseRefOid,isCrossRepository,headRefName,baseRefName`. Verify the private repository, branches, draft state and both remote tips. Set `TITLE` by formatting GitHub’s creation instant in the [notebook time zone](installation-guide.md) as `YYYY-MM-DDTHHMMSS±HHMM`. Replace only the initial placeholder using `gh pr edit "$NUMBER" -R "$REPO" --title "$TITLE"` with that formatted value. Resume this step if interrupted.
5. Run `uv run python system/scripts/checkpoint.py` in report mode. Verify the timestamp and that the PR includes the first conversation commit. Give the user the numbered link and explain that future pushes to `main` update the draft. Leave it open.

## Review updates with the user

Start on a clean, synchronized personal `main`. Check the remotes and tracking branches first. If work is pending, preserve it and finish synchronizing before proceeding. Fetch the original project and advance only its clean local branch.

```sh
git fetch buddy-source
git switch upstream-main
git merge --ff-only buddy-source/main
git switch main
git log --oneline main..upstream-main
git diff --stat main...upstream-main
```

If the fast-forward fails or `upstream-main` differs from `buddy-source/main` afterward, return to `main` and investigate the divergence. Never reset away local commits.

Inspect the actual changes and compare them with personal edits, especially in shared indexes, notes, scripts and agent instructions. Check for fixes already applied separately. Summarize benefits, dependencies and likely conflicts. Wait for the user to choose all updates, selected changes or none.

For approved updates, create a fresh review branch from personal `main`. Merge `upstream-main` there for a full update, or cherry-pick the selected commits in dependency order. Preserve personal content and ask about ambiguous conflicts. Review the resulting diff against `main` and stage the reviewed changes. Run `uv run python system/scripts/pre_commit.py` plus relevant tests. Resolve failures before integrating.

Once approved and verified, switch back to `main`, fast-forward it to the review branch with `git merge --ff-only <review-branch>` and push only `main` to `origin` when authorized. If `main` has moved, review and test again against the new tip. Keep personal changes off `upstream-main`.
