# 🧹 Start a notebook without the demo

**Ask your agent to do the setup.** Choose a name for an empty private GitHub repository under your account. You can create it yourself without a README, license or .gitignore, or ask the agent to create it for you. You’ll confirm the destination and removal list before anything is deleted.

## 💬 Start in an empty workspace

Use a setup chat **outside any Buddy checkout** with Git and GitHub CLI signed in to your account. Replace `YOUR-ACCOUNT/YOUR-NOTEBOOK` in this message.

> Set up BuddyOfMine for me at YOUR-ACCOUNT/YOUR-NOTEBOOK. Read the copy instructions in `docs/clean-start.md` on the `main` branch of `teremterem/BuddyOfMine` on GitHub. Create the private repository if missing. Stop if it’s public, a fork, belongs to someone else or has any branches, tags or work in it. Check the prerequisites, copy the complete main branch and verify the push. Tell me which folder to open for cleansing.

## 🛡️ Open the new copy

Open the folder your agent verified. Use an agent that follows [AGENTS.md](../AGENTS.md). **Make this your first message in that checkout.**

> Run the cleansing ritual for YOUR-ACCOUNT/YOUR-NOTEBOOK. Show me the plan before making changes.

Read the [agent’s cleansing ritual](../system/rituals/cleanse.md) if you want to check the safeguards. Confirm only after checking the destination and removal list. Buddy removes the example notes, priorities, journal, archives, manual change records, tracked backstage material and demo connection. It keeps the tools and guides, resets the domain index and removes the cleansing instructions themselves. The original project and any separate app checkout stay untouched.

The cleanup affects current files. **Git history still contains the imported example and tracked drafts.** Keep the repository private.

## 🌱 Start talking

Wait for Buddy to verify that `main` and `curated` share the clean starting point. Open a fresh chat and ask Buddy to [connect your first project](start-here.md). Once that change is on `main`, ask Buddy to open a standing draft pull request into `curated`.

If the copy has changed, keep your work and retry with a fresh clone and empty destination. If a push was interrupted, ask Buddy to verify both branches before retrying. Never reset an existing notebook to make it pass the checks.

## ⚙️ Copy instructions for the setup agent

Check the [installation prerequisites](installation-guide.md) and authenticated GitHub account. Verify the requested destination is owned by that account, private, empty, independent of the source and writable. Use a new directory. Run only the copy steps here, leaving Buddy startup and cleansing for the new chat.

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

Verify the local commit matches the current source main and the destination’s only branch, `main`. Leave `curated` for the cleansing ritual. Give the user the checkout location and first message with the verified repository name filled in.
