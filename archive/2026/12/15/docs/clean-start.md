# Start a notebook without the demo

Build your notebook in a new folder. This keeps Jo’s notes, Git history and connected project out of your copy. Keep the example repository around if you want to follow the walkthrough later.

## What do I copy?

Start with an empty folder outside the example checkout. Copy these files and folders from BuddyOfMine, including the hidden files.

- Tools and instructions — `AGENTS.md`, `.agents/`, `.githooks/`, `rituals/`, `scripts/`, `tests/` and `LICENSE`.
- Settings — `.gitignore`, `.prettierignore`, `.prettierrc.json`, `package.json`, `package-lock.json`, `pyproject.toml` and `uv.lock`.
- Guides — copy `docs/` except `start-here.md`, which links to Jo’s notes. For the walkthrough, bookmark the [original human guide](https://github.com/teremterem/BuddyOfMine/blob/main/docs/start-here.md).

Leave everything else in the example checkout, including `.git/` and all personal material.

## What starts empty?

1. Create an empty `repositories.toml` so Buddy won’t look for the theatre’s app.
2. Create `10-ARCHIVE/`, `20-PRIORITIES/`, `journal/` and `manual-changes/`. Put an empty file named `.gitkeep` in each so Git preserves the folders.
3. Create `30-DOMAINS/README.md` with just the heading `# Browse domains by question`.
4. Create a root `README.md` with your notebook’s title. Copy the example README from “Where did I leave off?” to the end. That keeps the navigation and skips the demo.

## How do I check it?

Follow the [installation guide](../../../../../docs/installation-guide.md) for prerequisites. In the new folder, initialize Git on `main` and run the notebook check.

```sh
git init -b main
uv run python scripts/check-links.py
```

Expect zero link errors and zero item IDs. Check the files you’re about to commit. Create an empty private GitHub repository, set it as `origin`, commit the starter files and push `main` with upstream tracking.

Create `curated` from that first commit on GitHub. After Buddy publishes your first note to `main`, ask it to open a standing draft pull request from `main` into `curated`. You now have a place to review each update.
