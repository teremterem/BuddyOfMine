Source: 30-DOMAINS/buddy.md at 5431400b3b1d69c01a893b704cd9e55d775b1dd5, lines 15–19
## How should new users get an empty notebook?

## How should new users get an empty notebook?

The [manual setup](../../../../../docs/clean-start.md) works today. For repeat use, I recommend a small exporter that builds a new folder from an explicit list of Buddy files, writes blank indexes and an empty connection registry, then checks links and verifies zero items. It should refuse a nonempty destination and leave the source untouched. A downloadable starter archive could come from the same exporter so readers would need no cleanup commands.

A deletion script would have to distinguish examples from personal notes, including entries mixed into the same journal or priority list. Deleting files also leaves earlier commits in the history. A separately maintained template avoids cleanup but can drift from the working repository. The exporter is a proposal.
