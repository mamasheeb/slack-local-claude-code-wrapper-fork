---
description: consolidate team memory (merge duplicates, archive superseded, tighten the index)
---

Run memory garbage collection per the memory skill's Hygiene section:

1. Merge near-duplicate or overlapping memories into single files (the merged
   file supersedes the ones it absorbs).
2. Move files superseded more than 90 days ago to `memory/archive/`.
3. Rewrite `memory/MEMORY.md` so it lists exactly the active entries, one
   tight sentence each.
4. Reply with a short report: entries before → after, what was merged,
   archived, or rewritten. Never invent a fact, and never drop an active one.
