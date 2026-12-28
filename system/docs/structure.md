# Repository structure

**TL;DR** Start at [Home](../../README.md) to find a subject. Domain notes hold the current account, priority lists show what needs attention, and the journal records how the account changed. Archived material stays available by date.

BuddyOfMine is a Markdown repository for Obsidian and GitHub. Work directly on `main`; the standing PR proposes its changes into `curated`. [AGENTS](../../AGENTS.md) contains the operating rules.

## Layout

```text
README.md                       home and domain navigation
AGENTS.md                       assistant instructions
archive/YYYY/MM/DD/             archived material by date, except backstage drafts
content/                        the main folders for the user to work with
  priorities/                   priority lists, organized as the user chooses
    current-view/               the lists in use now
      UNPLANNED.md              exists while items await prioritization
      do-today.md
      important.md
      urgent.md
      will-not-do.md
    set-aside/                  dated files, each with the saved Eisenhower lists and Unplanned
  domains/                      current subject notes and item references
    README.md                   domain guide and connected checkout registry
  backstage/                    private drafting space
    YYYY/MM/DD/                 consumed or archived private material by date
journal/YYYY/MM/DD.md           typed entries with timestamps, including manual changes and closed items
system/docs/                    setup and repository guides
  glossary.md                   shared vocabulary
  item-workflow.md              tracking and prioritizing items
  journal.md                    what the journal records and how to search it
  script-locks.md               how scripts take turns when several chats run
  structure.md                  this guide
system/tests/                   automated tests
system/rituals/                 procedures loaded for the relevant operation
system/scripts/                 portable mechanical helpers
.githooks/                      versioned Git hooks
```

Empty folders are unnecessary. Python scaffolding at the root is incidental; reading notes requires no Python installation. Run the helper scripts with `uv run python`. uv installs the few packages they need. Ordinary paths use lowercase kebab-case; conventional infrastructure names are retained.

## Working notes

Each independently resumable subject has one authoritative note. Before extending a note, ask whether someone following its link for the new material would open a file devoted to that subject. If they would have to hunt through unrelated sections, create a focused sibling note and link to it. Keep supporting detail for the same subject together. Domain indexes link to it without duplicating its tasks. When a subject spans domains, keep its authoritative note where a reader would resume it and link there from the other domains.

Before adding a domain note or supporting file, look at the destination folder and its immediate subfolders. Do several files share a subject, ticket number or filename prefix? Would someone looking for that subject find it easier to browse the files together? If so, use an existing subject folder or create one and group the related notes and supporting files there. Keep siblings at the current level when they are already easy to find. A shared prefix alone does not require a move. Respect source protections and repair links in both directions after moves.

Describe the current state plainly, with relevant source/as-of dates and explicit uncertainty. Put the known next step or reading position near the top when useful. Use only the sections the subject needs. Replace obsolete accounts instead of appending a sequence of updates; conversation history belongs in the journal and Git. Each open item has one entry across the priority lists and one or more domain references. See the [item workflow](item-workflow.md). Completion needs evidence.

You can also put a file directly in `content/` if you don't want to choose a folder yet. When Buddy picks up your local edits, it [offers to sort the file](../rituals/handle-uncommitted-changes.md) into the right folder. Until then, its checkboxes aren't tracked as items.

Capture incomplete information immediately. Choose the closest domain using what is known. When no existing note fits, create a short note named for the known subject and state any uncertainty there. Keep full substantive assistant explanations in the appropriate note and chat concise.

## Folder indexes

When capturing the first maintained subject in a new domains tree, give [Home](../../README.md) a single domains link to `content/domains/README.md`. Link from that guide directly to the subject note. As the tree grows, add a guide to a folder when readers need help choosing among its notes. Small domains can continue to share the top-level guide.

Use a short `README.md` where several notes are plausible answers to the same question. Group links by the questions readers bring. Give each destination a one-line description of what it answers, and link directly to the authoritative note. A small folder with clear filenames can use its parent’s guide. Keep the index current when a note is added, moved, renamed or removed. Test a familiar question from Home and check that the link label lets the reader choose the right note.

## Links

Use standard Markdown links, paths relative to the containing file, and explicit `.md` extensions. Percent-encode spaces and other special characters. Use descriptive labels and `&#124;` for a literal pipe in tables. When the destination is a folder, link to that folder with a trailing slash and a matching label. Do not use wikilinks or pipe aliases.

Links open the whole note. When referring to a section, name its exact heading in the label; do not imply the link jumps there. Section fragments require verification in both GitHub and Obsidian. Links into backstage never authorize access on their own.

## Journal and archives

Except for a routine, clean [activation](../rituals/activate.md), record every user turn in `journal/YYYY/MM/DD.md`, with an actual ISO timestamp in the notebook time zone and an entry type in each heading. [How does the journal work?](journal.md) explains the types, and the [scripts guide](../scripts/README.md) has the search options. [Material deleted outside backstage](../rituals/record-deleted-material.md) gets an entry linking to its last version. Timestamps use [the glossary’s recording-time convention](glossary.md), without per-entry labels. Keep known timestamps ascending. Only dates containing both timed and untimed entries need separate grouping headings; missing times remain unknown.

Reference archives retain their original research date and are not freshly verified just because they move. Archiving does not imply completion. Git retains earlier versions of changed or deleted notes.

On an explicit request to [archive specified material](../rituals/archive.md), use `archive/YYYY/MM/DD/` with the notebook date of archival. Keep the subject path beneath the day folder. When archiving an external reference, keep it under a `references/` folder beneath the repository-root `archive/` so its source protections continue to apply.

## Backstage

The drafting space is private by default. For a combined consume and reference request, move the named file directly to its visible reference folder before reading. For standalone consumption, read existing references outside backstage (including files in subfolders of `references/`) and already dated backstage material in place. Move other specified files to `content/backstage/YYYY/MM/DD/` before reading. A request to look does not itself authorize a move.

Invoked PR-comment resolution permits reading only the backstage file directly commented on, only as needed on that occasion. Human-only comments grant no access. Siblings and other drafts stay private. See [consume](../rituals/consume.md) and [resolve comments](../rituals/resolve-comments.md).

## Procedures and checks

See [AGENTS.md — Rituals](../../AGENTS.md) for the procedure that matches each operation.

The link checker rejects relative links from active maintained documents into the root archive. It permits archive links in the journal and the archive itself.

Run `uv run python system/scripts/check-links.py` and whitespace checks as required by the rituals. The versioned pre-commit hook additionally validates staged notes and staged whitespace on every ordinary commit in a configured clone. It excludes backstage without reading its contents. See [Install or repair Buddy’s environment](installation-guide.md) for hook setup. The hook uses Git and uv with a Python interpreter compatible with [pyproject.toml](../../pyproject.toml). Manual validation instructions remain in force.

A push or checkpoint does not establish user review. When a comparison of manual edits is requested, use scoped Git history and record relevant findings beside the subject or in the journal; a separate manual-change baseline is unnecessary. Unknown authorship remains unknown.
