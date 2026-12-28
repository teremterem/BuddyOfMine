# Install or repair Buddy’s environment

Use this guide for a fresh install or when a Buddy command fails. For a repair, use only the relevant section and retry the failed step. Skip routine checks.

## Choose your notebook settings

- **Clock.** Buddy uses the computer’s local time zone by default. To keep journal dates, priority lists and checkpoint tags consistent across machines, set the same IANA zone in every environment that runs Buddy, for example `export BUDDY_TIMEZONE=Europe/Paris`. Keep it stable while a checkpoint is open.
- **GitHub links.** Set `origin` to your notebook’s GitHub HTTPS or SSH URL. Buddy uses it for links in the journal and in review items.
- **Other checkouts.** Keep the registry under `repositories` in the YAML header of [content/domains/README.md](../../content/domains/README.md). Keep that key and comment out every entry under it to use Buddy alone. Each enabled checkout receives a pull and status check at startup. See [connected repositories](../scripts/README.md) for local path overrides.

## Git and Python

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) with your platform’s package manager. Run commands from the affected checkout root. If uv cannot find a compatible Python, update uv through its original installer. Run the following command to let uv select Python according to [pyproject.toml](../../pyproject.toml) and install the locked dependencies.

```sh
uv sync --locked
```

If Git reports “Repository not found” for a private remote, verify the remote URL and account. A checkout-local `core.sshCommand` can select the correct SSH key. Test read access with `git ls-remote origin HEAD`.

## GitHub CLI

Some of Buddy’s scripts call the [GitHub CLI](https://cli.github.com/) (`gh`) directly, so Buddy currently depends on it and on a notebook hosted on GitHub. These jobs need it:

- Inspecting, merging and completing a checkpoint, including opening the next standing PR.
- Collecting the feedback on the standing PR.
- Preparing the links for a review item after a change to Buddy itself.

Starting and finishing an ordinary turn uses Git without the GitHub CLI.

Install it with your platform’s package manager. Check the sign-in with `gh auth status`. If you aren’t signed in, run `gh auth login` yourself. The account needs access to your notebook’s private repository. The [scripts guide](../scripts/README.md) describes the commands that use it.

## Git hook

Startup sets `core.hooksPath` to `.githooks` when unset. To diagnose a conflict, run `git config --get core.hooksPath`. Preserve any conflicting custom setting and ask before replacing it. If the tracked `.githooks/pre-commit` lacks execute permission, run `chmod +x .githooks/pre-commit`.

## Prettier or Squinch

Use your package manager to install Node.js with npm. Choose a release that satisfies `engines.node` in [package.json](../../package.json). Buddy reuses compatible tools across worktrees in the same clone. It leaves existing `node_modules` directories and links alone.

If no compatible installation is available, Buddy installs the locked packages automatically. npm needs registry access only for packages missing from its cache.

If setup fails, check package access and write permission in the common Git directory, then retry. To verify both tools and print the [Squinch](squinch.md) version, run `uv run python system/scripts/buddy_tools.py --version`.

## Continue the turn

- If startup failed, reuse the printed `--chat ID`. Keep `--new` only if the new conversation never received an ID.
- If finish failed before saving state, retry finish with the same journal body and the latest reported turn HEAD.
- If finish saved state, run `uv run python system/scripts/turn.py resume --head TURN_HEAD` with the saved HEAD. This avoids a duplicate entry.
