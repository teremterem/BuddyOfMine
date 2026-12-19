# Install or repair Buddy’s environment

**TL;DR** For a fresh install, check who can read your remote and choose your publication settings before adding personal material. For a repair, use only the relevant section and retry the failed step. Skip routine checks.

## Choose your notebook settings

Use a separate repository for your own notes. Check who can read its remote before enabling automatic publication. Buddy’s finish command records the conversation, stages all non-ignored changes and pushes to `main`. **Backstage limits what the agent reads. Anyone with repository access can read committed drafts.** Keep material you never want published outside the checkout.

You can approve routine publication once or grant standing approval. Buddy records standing approval in [AGENTS.md](../AGENTS.md) for the specified repository and branch. You can revoke it at any time. A new destination needs its own approval. Asking Buddy to pick up local changes separately approves publishing that entire batch. Submitting a pending GitHub review requires its own permission. You can also ask for a detailed startup report for every connected checkout.

- **Clock.** Buddy uses the computer’s local time zone by default. To keep journal dates, priority lists and checkpoint tags consistent across machines, set the same IANA zone in every environment that runs Buddy, for example `export BUDDY_TIMEZONE=Europe/Paris`. Keep it stable while a checkpoint is open.
- **GitHub links.** Set `origin` to your notebook’s GitHub HTTPS or SSH URL. Buddy uses it for preservation links and to verify that completed reviews belong to this notebook.
- **Review notes.** Keep Buddy implementation reviews under `domains/buddy-of-mine/` for automatic archival. To choose another folder under `domains/`, set a relative path such as `export BUDDY_REVIEW_FOLDER=tools/reviews`. Reviews elsewhere follow the ordinary manual procedure.
- **Other checkouts.** The [registry](../system/repositories.toml) is optional. Each enabled checkout receives a pull and status check at startup. See [connected repositories](../system/scripts/README.md) for local path overrides.

## Git and Python

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) with your platform’s package manager. Run commands from the affected checkout root. If uv cannot find a compatible Python, update uv through its original installer. Run the following command to let uv select Python according to [pyproject.toml](../pyproject.toml) and install the locked dependencies.

```sh
uv sync --locked
```

If Git reports “Repository not found” for a private remote, verify the remote URL and account. A checkout-local `core.sshCommand` can select the correct SSH key. Test read access with `git ls-remote origin HEAD`.

## Git hook

Startup sets `core.hooksPath` to `.githooks` when unset. To diagnose a conflict, run `git config --get core.hooksPath`. Preserve any conflicting custom setting and ask before replacing it. If the tracked `.githooks/pre-commit` lacks execute permission, run `chmod +x .githooks/pre-commit`.

## Prettier or Squinch

Use your package manager to install Node.js with npm. Choose a release that satisfies `engines.node` in [package.json](../package.json). Buddy reuses compatible tools across worktrees in the same clone. It leaves existing `node_modules` directories and links alone.

If no compatible installation is available, Buddy installs the locked packages automatically. npm needs registry access only for packages missing from its cache.

If setup fails, check package access and write permission in the common Git directory, then retry. To verify both tools and print the [Squinch](squinch.md) version, run `uv run python system/scripts/buddy_tools.py --version`.

## Continue the turn

- If startup failed, reuse the printed `--chat ID`. Keep `--new` only if the new conversation never received an ID.
- If finish failed before saving state, retry finish with the same journal body and the latest reported turn HEAD.
- If finish saved state, run `uv run python system/scripts/turn.py resume --head TURN_HEAD` with the saved HEAD. This avoids a duplicate entry.
