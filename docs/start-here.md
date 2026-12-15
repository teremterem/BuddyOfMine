# Getting to know BuddyOfMine

BuddyOfMine is a personal notebook you maintain by talking to an AI assistant. Tell Buddy what happened, what matters and what you’re still unsure about. It keeps the details in linked Markdown files, so you can pick up the thread in a new chat or read the notes yourself in Obsidian or on GitHub.

**[🧹 Ready to start your own notebook?](clean-start.md)**

## 🧳 “Didn’t we already fix this?”

Jo volunteers at the Lantern theatre. They’re building Last Out, a checklist for whoever locks up after a show. Some jobs repeat every night. Returning a borrowed suitcase to the shop should happen exactly once.

Jo tests the checklist. It works. Then Kit, the stage manager, spots the red suitcase on Saturday’s list. There are twenty minutes until doors open.

Jo opens a fresh chat. What exactly did the test prove? Buddy can look it up, even without the earlier conversation. You can check its answer, too.

- The [project note](../30-DOMAINS/last-out/project.md) explains the distinction that settled it. **Pack red suitcase** repeats every show. **Return red suitcase to shop** appeared only on Friday.
- The [journal](../journal/2026/12/15.md) shows why Jo reopened the question and what Kit confirmed. Search for `P729G` to find the moment the question came back.
- The [Closed list](../20-PRIORITIES/90-CLOSED.md) shows where the item ended up. Click its five-character ID to get back to the explanation.

Jo and the Lantern are fictional. You can read the [original conversation in PR #1](https://github.com/teremterem/BuddyOfMine/pull/1) alongside the changes it produced. In [PR #2](https://github.com/teremterem/BuddyOfMine/pull/2), the theatre keeps the app for another production. The same notes help Jo write a [one-page guide for volunteers](../30-DOMAINS/last-out/volunteers.md) and a [technical handover](../30-DOMAINS/last-out/maintenance.md).

## 💬 What would I say to Buddy?

Start with whatever you know. You can leave the filing to Buddy.

> I’m worried we’ll lose the list if the tablet breaks. I don’t know what to do about it yet.

That’s enough to keep an **item** in view. You can see this one in [Unplanned](../20-PRIORITIES/10-UNPLANNED.md). Its link leads to the project details. Later you could say “Make the tablet backup my top priority” or ask “What’s still open at the Lantern?”

You can mix subjects in the same conversation. Jo also borrowed an adapter to get [a minute of Mum’s pirate radio forecast](../30-DOMAINS/weather-mostly.md) onto a phone for her birthday. Ask “What do I owe the library?” and Buddy can find the borrowed adapter without you remembering which project it belonged to.

If you prefer to browse, open [Browse domains by question](../30-DOMAINS/README.md). A domain is simply a subject you return to. Its notes tell you where things stand today. The journal preserves how you got there.

## 🔎 How can I see what Buddy changed?

Open [the standing pull request on GitHub](https://github.com/teremterem/BuddyOfMine/pulls?q=is%3Apr%20is%3Aopen%20head%3Amain%20base%3Acurated). The link finds the current review in this example repository, even when its number changes. In your own repository, open **Pull requests** and look for `main` → `curated`. A draft is normal.

Buddy publishes everyday changes to `main`. The standing pull request (PR) collects those changes for review against `curated`, your last checkpoint. Keep it open across conversations.

- **Commits** lets you trace a single update. Open one to see which notes Buddy edited together.
- **Files changed** shows the combined effect since the checkpoint. This is a good place to check whether Buddy captured what you meant.
- Leave a comment on a line that needs correcting, then tell Buddy “Resolve comments on the standing PR.”

When you’re happy with the result, say “Merge a checkpoint.” Buddy checks the feedback, merges into `curated`, tags that version and opens the next standing PR. You can read the [checkpoint procedure](../rituals/merge-checkpoint.md) for details.

## 🚀 How do I use it for my own notes?

You can explore this example right here on GitHub. To start your own notebook, follow [Start a notebook without the demo](clean-start.md). The repository supplies the instructions and scripts. You bring an AI assistant that can follow [AGENTS.md](../AGENTS.md), edit files and run commands in your checkout.

🔒 **Check who can read your repository before you share personal details.** With your approval, Buddy records each conversation turn in the journal and pushes all non-ignored changes to the repository’s `main` branch. That includes drafts in `40-BACKSTAGE/`. Buddy normally leaves those drafts unread, but anyone with repository access can read committed copies.

For a first conversation, try telling Buddy about one loose end. Then open a new chat and ask, “Where did I leave off? Show me the note.”
