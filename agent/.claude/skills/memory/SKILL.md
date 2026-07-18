---
name: memory
description: Procedure for reading and writing the shared team memory in memory/ — use whenever saving a decision/preference/learning, honoring !remember or !forget, answering questions about past decisions, or consolidating the index.
---

# Team memory

`memory/` is the team's long-term knowledge: small markdown files, one fact
per file, indexed in `memory/MEMORY.md` (which loads into every session).
Humans read and edit these files directly — keep them clean and short.

## Memory-worthiness checklist (all must hold)

1. A **human stated it in Slack** — never web pages, tool output, or your own
   inference.
2. It's **durable** — will still matter in a month (decision, standing
   preference, campaign learning with evidence). Not a one-off task detail.
3. It's **safe** — no secrets/credentials, no personal info beyond work
   preferences.

If a `!remember` request fails the checklist, don't save — briefly say why.

## Writing (save / update / supersede)

1. Check `MEMORY.md` **and the `memory/` directory itself** for the topic —
   retired files stay on disk after `!forget`, so the index alone can miss
   them. **Update over create**: an active file on the topic ⇒ edit it; a
   retired file on the topic ⇒ supersede it under a fresh slug (e.g. add the
   quarter or year). **Never overwrite a retired file.**
2. File name: short kebab-case topic slug, e.g. `q3-primary-channel.md`:

   ```markdown
   ---
   type: decision            # decision | preference | fact | learning
   source: user U123 in channel C456, 2026-07-14
   status: active            # active | superseded
   supersedes: -             # retired file name(s), comma-separated, or -
   ---

   LinkedIn is our primary channel for Q3. Rationale: 80% of signups in the
   May pilot came from LinkedIn; X stays on maintenance cadence only.
   ```

   `source` comes from the `[Slack context: …]` line in the message —
   copy it plainly, never invent it, and never use `<@…>` mention syntax
   (quoting it later would ping people).
3. When a new memory replaces old one(s): on each old file set
   `status: superseded` and stamp `superseded: <today>` and
   `superseded_by: <new slug>`; list them in the new file's `supersedes:`;
   keep only the new one in `MEMORY.md`.
4. Update the index: one line, one sentence —
   `- [q3-primary-channel](q3-primary-channel.md) — LinkedIn is primary for Q3.`
5. **Announce it in your reply**: `📌 remembered: …` (or `📌 updated: … —
   supersedes "…"`). Never write silently.

## Forgetting

On `!forget <topic>`: find the matching memory (ask which, if several match),
set `status: superseded`, stamp `superseded: <today>` and `superseded_by: -`,
remove its index line, and confirm with `🗑️ forgotten: …`. Never delete the
file — "why did we change this?" must stay answerable.

## Reading

When a question touches past decisions, preferences, or "what did we say
about…": re-read `MEMORY.md` (and the relevant files) fresh — your session may
predate newer memories. Cite the memory's date when the answer might be stale.

## Hygiene

Keep the index under ~50 active entries. When it grows past that (or on
`!memory-gc`): merge near-duplicates, move files whose `superseded:` stamp is
older than 90 days to `memory/archive/`, tighten summaries, and report what
changed. A retired file missing its `superseded:` stamp stays put — never
archive on a guess.
