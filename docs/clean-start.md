# 🧹 Start a notebook without the demo

Copy the whole repository, then ask your agent to clean your copy **before your first ordinary chat**. Buddy removes the example from the current files. Earlier commits still contain it, including any tracked drafts. Use a private destination.

## 📦 Give the notebook its own home

Create an empty private GitHub repository under your account. Leave it completely empty, including the README. With Git and an authenticated GitHub CLI available, replace `YOUR-ACCOUNT/YOUR-NOTEBOOK` below with your repository name.

```sh
git clone --branch main --single-branch --no-tags https://github.com/teremterem/BuddyOfMine.git my-notebook
cd my-notebook
git remote set-url origin https://github.com/YOUR-ACCOUNT/YOUR-NOTEBOOK.git
git remote set-branches origin '*'
git remote -v
```

Check that **both** addresses point to your own repository. Then push only `main`.

```sh
git push -u origin main
```

Leave `curated` for Buddy to create. Check the [installation prerequisites](installation-guide.md) and open this checkout in an agent that follows [AGENTS.md](../AGENTS.md).

## 💬 Make this your first message

> Run the cleansing ritual for YOUR-ACCOUNT/YOUR-NOTEBOOK. Show me the plan before making changes.

Read the [agent’s cleansing ritual](../rituals/cleanse.md) if you want to check the safeguards. Confirm only after checking the destination and removal list. Buddy removes the example notes, priorities, journal, archives, manual change records, tracked backstage material and demo connection. It keeps the tools and guides, rewrites the navigation and removes the cleansing instructions themselves. The original project and any separate app checkout stay untouched.

## 🌱 Start talking

Wait for Buddy to verify that `main` and `curated` share the clean starting point. Open a fresh chat and tell Buddy about one thing you want to remember. Once that change is on `main`, ask Buddy to open a standing draft pull request into `curated`.

If the copy has changed, keep your work and retry with a fresh clone and empty destination. If a push was interrupted, ask Buddy to verify both branches before retrying. Never reset an existing notebook to make it pass the checks.
