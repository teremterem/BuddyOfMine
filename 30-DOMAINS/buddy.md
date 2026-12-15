# Buddy setup

## Review

- [ ] Review the README callout, standing PR walkthrough and clean-start guide. [PR #3](https://github.com/teremterem/BuddyOfMine/pull/3), [commit 0931283](https://github.com/teremterem/BuddyOfMine/pull/3/commits/093128375c4a3980f4d0c8f0d900dcd78a87e4b7). [KPKD7](../20-PRIORITIES/10-UNPLANNED.md)

- [ ] Review Getting to know BuddyOfMine and its introductory link in the root README. [PR #3](https://github.com/teremterem/BuddyOfMine/pull/3), [commit 587a2eb](https://github.com/teremterem/BuddyOfMine/pull/3/commits/587a2eb51e24c0dcfa9ff170bab24e03a5c0f09a). [WB07D](../20-PRIORITIES/10-UNPLANNED.md)

- [ ] Review the root README’s continuation walkthrough and updated Last Out links. [PR #2](https://github.com/teremterem/BuddyOfMine/pull/2), [commit e8fc590](https://github.com/teremterem/BuddyOfMine/pull/2/commits/e8fc5907810da2a3b644e811900da739ba66688e). [YB9F9](../20-PRIORITIES/10-UNPLANNED.md)

- [ ] Review the Last Out visitor walkthrough in the root README. [PR #1](https://github.com/teremterem/BuddyOfMine/pull/1), [commit fd724af](https://github.com/teremterem/BuddyOfMine/pull/1/commits/fd724afe88a1918f74d377cff98e79d830a628e3). [C6V43](../20-PRIORITIES/10-UNPLANNED.md)

- [ ] Review activation of Buddy’s instructions in AGENTS.md. [PR #1](https://github.com/teremterem/BuddyOfMine/pull/1), [commit ed135f2](https://github.com/teremterem/BuddyOfMine/pull/1/commits/ed135f27fa4e1d026f2bd9866fc8a81b7ee3f5f0). [TM23J](../20-PRIORITIES/10-UNPLANNED.md)

## How should new users get an empty notebook?

The [manual setup](../docs/clean-start.md) works today. For repeat use, I recommend a small exporter that builds a new folder from an explicit list of Buddy files, writes blank indexes and an empty connection registry, then checks links and verifies zero items. It should refuse a nonempty destination and leave the source untouched. A downloadable starter archive could come from the same exporter so readers would need no cleanup commands.

A deletion script would have to distinguish examples from personal notes, including entries mixed into the same journal or priority list. Deleting files also leaves earlier commits in the history. A separately maintained template avoids cleanup but can drift from the working repository. The exporter is a proposal.
