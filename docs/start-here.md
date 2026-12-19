# Getting to know BuddyOfMine

BuddyOfMine is a Git notebook for software engineers working with AI agents. Your agent develops and tests code in connected repositories. As you work, Buddy records decisions, test results and open questions in linked Markdown notes. A new chat can pick up where you left off.

## 🚀 How do I use Buddy for my own projects?

**🧹 [Ask your agent to set up a private notebook without the demo](clean-start.md).** Choose an empty private GitHub repository. Your agent can copy Buddy, show you what it will remove and clean your copy after you confirm.

### 🛠️ Open the same folder in Obsidian and your coding agent

1. **In Obsidian**, open your notebook’s root folder as a vault. Start at [Home](../README.md) and follow the links to your project notes. You can search, read and edit the Markdown files directly.
2. **In a coding agent such as Codex or Claude Code**, open that same folder as your workspace. Ask the agent to read and follow [AGENTS.md](../AGENTS.md) before it starts. Give it permission to run commands and access the separate checkout where your code lives.
3. **Work across both tools.** Ask the agent to develop and test a change in the project. Open the resulting note in Obsidian to check the reasoning. If you edit it yourself, save it and tell the agent “Pick up my local changes.” This approves committing and pushing all current edits, including backstage drafts. You can ask for a summary of public edits before deciding.

### 🧪 Try it on a bug

Suppose your billing service lives beside the notebook. Ask your agent to connect it and investigate a customer report.

> Connect my checkout at `../billing`. When a payment times out, a retry sometimes creates a second invoice. Reproduce it with a failing test, fix it and run the suite. Record why the fix works and what we still need to check.

Buddy lists the checkout in [system/repositories.toml](../system/repositories.toml). At the start of each subsequent turn it pulls the project and checks its Git status. Code changes follow the project’s own instructions and permissions. The notebook has its own Git history.

In a new chat, ask “Which retries does the test cover? Show me the note before we change the timeout.” You can also read the [project notes](../domains/README.md) yourself in Obsidian or on GitHub. Ask Buddy to track a loose end as an **item** and its priority entry will link back to the note.

🔒 **Check who can read your repository before you share personal details.** With your approval, Buddy records each conversation turn in the journal and pushes all non-ignored changes to the repository’s `main` branch. That includes drafts in `backstage/`. Buddy normally leaves those drafts unread, but anyone with repository access can read committed copies.

## 🧳 “Didn’t we already fix this?”

Follow [Jo’s two productions](../domains/last-out/walkthrough.md) to see how the notes grow alongside the code. Jo volunteers at the Lantern theatre. They’re building Last Out, a checklist for whoever locks up after a show. Some jobs repeat every night. Returning a borrowed suitcase to the shop should happen exactly once.

Jo tests the checklist. It works. Then Kit, the stage manager, spots the red suitcase on Saturday’s list. There are twenty minutes until doors open.

Jo opens a fresh chat. What exactly did the test prove? Buddy can look it up, even without the earlier conversation. You can check its answer, too.

- The [project note](../domains/last-out/project.md) explains the distinction that settled it. **Pack red suitcase** repeats every show. **Return red suitcase to shop** appeared only on Friday.
- The [journal](../journal/2026/12/15.md) shows why Jo reopened the question and what Kit confirmed. Search for `P729G` to find the moment the question came back.
- The [Closed list](../priorities/closed.md) shows where the item ended up. Click its five-character ID to get back to the explanation.

Jo and the Lantern are fictional. You can read the [original conversation in PR #1](https://github.com/teremterem/BuddyOfMine/pull/1) alongside the changes it produced. In [PR #2](https://github.com/teremterem/BuddyOfMine/pull/2), the theatre keeps the app for another production. The same notes help Jo write a [one-page guide for volunteers](../domains/last-out/volunteers.md) and a [technical handover](../domains/last-out/maintenance.md).

## 💬 What would I say to Buddy?

Start with whatever you know. You can leave the filing to Buddy.

> I’m worried we’ll lose the list if the tablet breaks. I don’t know what to do about it yet.

That’s enough to keep an **item** in view. You can see this one in [Unplanned](../priorities/unplanned.md). Its link leads to the project details. Later you could say “Make the tablet backup my top priority” or ask “What’s still open at the Lantern?”

You can mix subjects in the same conversation. Jo also borrowed an adapter to get [a minute of Mum’s pirate radio forecast](../domains/weather-mostly.md) onto a phone for her birthday. Ask “What do I owe the library?” and Buddy can find the borrowed adapter without you remembering which project it belonged to.

If you prefer to browse, open [Browse domains by question](../domains/README.md). A domain is simply a subject you return to. Its notes tell you where things stand today. The journal preserves how you got there.

## 🔎 How can I see what Buddy changed?

Open [the standing pull request on GitHub](https://github.com/teremterem/BuddyOfMine/pulls?q=is%3Apr%20is%3Aopen%20head%3Amain%20base%3Acurated). The link finds the current review in this example repository, even when its number changes. In your own repository, open **Pull requests** and look for `main` → `curated`. A draft is normal.

Buddy publishes everyday changes to `main`. The standing pull request (PR) collects those changes for review against `curated`, your last checkpoint. Keep it open across conversations.

- **Commits** lets you trace a single update. Open one to see which notes Buddy edited together.
- **Files changed** shows the combined effect since the checkpoint. This is a good place to check whether Buddy captured what you meant.
- Leave a comment on a line that needs correcting, then tell Buddy “Resolve comments on the standing PR.”

When you’re happy with the result, say “Merge a checkpoint.” Buddy checks the feedback, merges into `curated`, tags that version and opens the next standing PR. You can read the [checkpoint procedure](../system/rituals/merge-checkpoint.md) for details.
