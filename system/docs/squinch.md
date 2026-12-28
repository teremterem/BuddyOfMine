# How do I install or update Squinch?

Buddy uses [Squinch](https://github.com/jquatier/squinch) for architecture diagrams. Run these commands from the repository root with npm and a Node.js release that satisfies [package.json](../../package.json).

Use `uv run python system/scripts/buddy_tools.py` in place of `squinch` to run the locked version shared across worktrees. It prepares the tools automatically on first use. The matching agent skill at `.agents/skills/squinch/` is included in the checkout. Claude Code finds it through a link in `.claude/skills/`, so updating the original is enough.

To update to the latest published release, install it and refresh the skill from that same release.

```sh
npm install --save-dev --save-exact squinch@latest
npm exec -- squinch skill .
```

Verify the update with a diagram from your notebook. Replace the example path with your own.

```sh
uv run python system/scripts/buddy_tools.py check content/domains/theatre/last-out/checklist.squinch
```

Commit the updated `package.json`, `package-lock.json`, and `.agents/skills/squinch/` together so other checkouts get the same CLI and skill.
