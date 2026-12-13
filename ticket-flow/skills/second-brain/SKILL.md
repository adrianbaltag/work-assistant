---
name: second-brain
description: Saves and finds the user's own lasting facts in their second brain (the folder brain_folder= in settings.ini names). Use when the user gives a fact that will outlive the ticket (where a server, folder or file is, who owns what, how to call a service, a laptop setup step), when they ask what is known about something, when they ask for a new category, when they ask to bring in an old notes folder, or when they ask to tidy the brain.
---

<!-- "Remember" half adapted from mattpocock/skills (skills/in-progress/chief-of-staff), MIT, © 2026 Matt Pocock.
     The licence: `ticket-flow/LICENSE-mattpocock-skills.txt`. -->

# Second brain

A fact the user gives in one ticket is often needed in the next one. Kept only in the chat, it is
gone after this session. The second brain keeps it: one folder per person, in its own place
(`brain_folder=` in settings.ini). The session-start message gives its full path and its `index.md`.

```
_2nd_brain/
  index.md
  apis/  servers/  paths/  people/  libraries/  utils/
  projects/  completed_projects/  retro_issues/  ui_references/
```

Pages in `completed_projects/` come from the `ticket-flow:project-summary` skill.

## Rules for the whole skill

- **Never a secret.** No password, token, key or login value in a page. Save the steps: where the
  login comes from, which environment variable holds it. A hook stops a write that holds a
  secret-shaped value; then write it again without the value.
- **Files: only `${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py` writes them**, and a new category
  too (the top of `brain_save.py` lists its actions). Read brain files with the Read tool. A hook
  guards both.
- **History, not the present.** Every fact has a date. A fact that changed gets a new dated line,
  and the old line stays, marked `(replaced <date>)` at its end. Nothing is ever deleted.
- **One thing per page.** A server, a service, a person, a library: each its own page.
- Plain, short lines. Keep it short: say each thing once, the reason in a few words.

## Save

When the user gives a lasting fact, save it in the same turn. Saved for later, it gets lost.

1. **Worth keeping?** Only what a future ticket could need. A fact for this ticket only goes in
   the ticket's own notes, not here.
2. **A team word?** The fact settles what a word the whole team uses means (a system, a status, a
   report name): it goes into the team's word list, not a brain page. Read
   `${CLAUDE_SKILL_DIR}/../clear-ticket/WORD-LIST.md` and follow it. That path does not open: the
   file is `clear-ticket/WORD-LIST.md` one folder up from this skill's base directory.
3. **Find the pages.** Read `index.md`. Update every page the fact touches, not only a new page
   (a server moved: the server's page and the path's page).
4. **Write the lines.** Copy the important words as they were said, with who said them and when:

   ```markdown
   # Report server
   - 2026-12-06, from a colleague's chat message (ticket DEMO-12): "the config files are in folder X".
   - 2026-12-20: moved to folder Y. (replaces the line of 2026-12-06)
   ```

   On the old line, add `(replaced 2026-12-20)` at its end.
5. **The index.** A new page gets one line under its category heading, in exactly this shape:

   ```markdown
   - [Report server](servers/report-server.md): what is on it, folder by folder.
   ```

   A hook checks `index.md` after each edit in the folder. A problem it reports between the page
   and its index line goes away with the second write; any other problem: fix it now.
6. **Tell the user** in one line: `Saved: <what>, in <page>`.

## Look up

Before you ask the user something, and when they ask what is known about a thing:

1. The index from the session-start message (cut short: read `index.md`). Open only the pages
   whose line matches.
2. Answer with the fact, its date and its page. Two facts that clash: give both, with dates,
   and ask which one is right.
3. Nothing there: say so. Never fill the gap from memory.

## New category

The user asks for one ("add a category for queues"): make the folder (lowercase, `_` between
words) and, in `index.md`, its heading and a `Holds:` line, in the same turn:

```markdown
## queues
Holds: message queues: names, what reads them, who owns them.
```

## Old notes folder

Bringing in an old notes folder: read `IMPORT.md`, next to this file.

## Tidy

Only when the user asks. Read `index.md` and every page. Show ONE list: facts that clash, facts
that look stale (a newer fact elsewhere says otherwise), pages in the wrong category. Wait for the
user's yes, then mark the old lines `(replaced <date>)` and move lines between pages. Never delete.
