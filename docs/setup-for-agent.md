# Set up a personal BuddyOfMine notebook

Use this guide when a reader of [Start here](start-here.md) asks for their own copy. Keep the original project’s history so Git can compare future updates with the user’s version.

| Local branch | Tracks | Purpose |
| --- | --- | --- |
| `main` | `origin/main` | The user’s notebook, including personal notes and customizations |
| `upstream-main` | `upstream/main` | A clean copy of the original project for reviewing updates |

## Choose the destination

Confirm the local folder and the user’s GitHub account and repository name. Explain that the notebook can contain private conversations. Use an empty private repository owned by the user. With their authorization, create it without a README, license or other initial commit. Verify its owner and visibility before publishing anything.

Use a fresh folder for a new notebook. If the user already has a notebook, inspect `git status`, `git remote -v` and `git branch -vv` there first. Preserve existing work and history. If the mappings above already match, skip to verification. Resolve any conflicting destination or unexpected history with the user before changing it.

## Create the checkout

Install Git if needed. Set `NOTEBOOK_DIR` to the new folder path and `PERSONAL_URL` to the verified personal repository’s SSH or HTTPS URL. Check that `git ls-remote "$PERSONAL_URL"` succeeds and lists no refs. Stop on errors or unexpected refs.

Run each step only after the previous one succeeds. Clone the original project as `upstream`. Give it an unusable push URL to guard against accidental publication, then point ordinary pushes at the personal repository.

```sh
git clone --origin upstream --branch main https://github.com/teremterem/BuddyOfMine.git "$NOTEBOOK_DIR"
cd "$NOTEBOOK_DIR"
git remote set-url --push upstream file:///dev/null
git branch --track upstream-main upstream/main
git branch --unset-upstream main
git remote add origin "$PERSONAL_URL"
git config --local remote.pushDefault origin
```

Check `git remote -v` against the agreed destinations. Once authorized to publish the initial copy, run the following command to establish personal tracking.

```sh
git push --set-upstream origin main
```

## Verify the notebook

Run `git branch -vv` and compare both tracking relationships with the table above. Confirm that `git status --short --branch` shows a clean `main` tracking `origin/main`. Verify that `git ls-remote origin HEAD` reports the same commit as `git rev-parse main` on a fresh setup.

Follow the [installation guide](installation-guide.md) for dependencies, hooks and notebook settings. Tell the user where to open their notebook, where their changes will be saved and how to [start their first conversation](start-here.md).

## Review updates with the user

Start on a clean, synchronized personal `main`. Check the remotes and tracking branches first. If work is pending, preserve it and finish synchronizing before proceeding. Fetch the original project and advance only its clean local branch.

```sh
git fetch upstream
git switch upstream-main
git merge --ff-only upstream/main
git switch main
git log --oneline main..upstream-main
git diff --stat main...upstream-main
```

If the fast-forward fails or `upstream-main` differs from `upstream/main` afterward, return to `main` and investigate the divergence. Never reset away local commits.

Inspect the actual changes and compare them with personal edits, especially in shared indexes, notes, scripts and agent instructions. Check for fixes already applied separately. Summarize benefits, dependencies and likely conflicts. Wait for the user to choose all updates, selected changes or none.

For approved updates, create a fresh review branch from personal `main`. Merge `upstream-main` there for a full update, or cherry-pick the selected commits in dependency order. Preserve personal content and ask about ambiguous conflicts. Review the resulting diff against `main` and stage the reviewed changes. Run `uv run python system/scripts/pre_commit.py` plus relevant tests. Resolve failures before integrating.

Once approved and verified, switch back to `main`, fast-forward it to the review branch with `git merge --ff-only <review-branch>` and push only `main` to `origin` when authorized. If `main` has moved, review and test again against the new tip. Keep personal changes off `upstream-main`.
