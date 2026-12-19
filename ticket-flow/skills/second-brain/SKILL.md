---
name: second-brain
description: Saves and finds the user's own lasting facts in their second brain (the folder brain_folder= in settings.ini names). Use when the user gives a fact that will outlive the ticket (where a server, folder or file is, who owns what, how to call a service, a laptop setup step), when they ask what is known about something, when they say "save what we learned", when they say "learn my tools from" a folder, when they ask for a new category, when they ask to bring in an old notes folder, or when they ask to tidy the brain.
---

<!-- "Remember" half adapted from mattpocock/skills (skills/in-progress/chief-of-staff), MIT, © 2026 Matt Pocock.
     The licence: `ticket-flow/LICENSE-mattpocock-skills.txt`. -->

# Second brain

A fact the user gives in one ticket is often needed in the next one. Kept only in the chat, it is
gone after this session. The second brain keeps it: one folder per person, in its own place
(`brain_folder=` in settings.ini). The session-start message gives its full path and its `index.md`.

```
_2nd_brain/
  index.md     every page, one line each, under its folder's heading and Holds: line
  usage.log    one line per page handed to Claude or saved (brain_save.py and the session start write it)
  apis/  servers/  paths/  people/  libraries/  utils/
  projects/  completed_projects/  retro_issues/  ui_references/
  utils/network/   a subfolder: its own `## utils/network` heading and Holds: line (at most 3 deep)
```

Each folder's `Holds:` line in `index.md` says what goes in it. `utils/` holds the user's own tools
(one page each) and the setup logs page. `projects/NAME/` holds one project's pages (`overview.md`,
`requirements.md`, `plan.md`, `handoff.md`, `review-notes.md`, `decisions/`), with one index line for the
folder. A finished project's folder moves to `completed_projects/NAME/`, and the
`ticket-flow:project-summary` skill adds its `story.md`. `todos.md`, `ideas.md` and `GLOSSARY.md` sit at the top.

## Rules for the whole skill

- **Never a secret.** No password, token, key or login value in a page. Save the steps: where the
  login comes from, which environment variable holds it. The script refuses a secret-shaped value;
  then save it again without the value.
- **Fact pages: only `${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py` writes them**: pages, index
  lines and new categories, because the script stamps each fact, keeps the old line and keeps
  `index.md` in step. Summaries (`story save`), library notes (`new-page`, `add`) and To do lines
  (`todo add`) go through it too. Read brain files with the Read tool.
- **Project pages are edited in place.** The pages in `projects/NAME/` are the project's working
  notes: the skills (handoff, plan-milestones, build-milestone) and the dashboard edit them with the
  Edit tool, no stamps. Other skills may also write `ui_references/`, `.drafts/` and a project's
  `drafts/`. A hook refuses any write into the brain that holds a secret-shaped value.
- **History, not the present.** The script stamps every fact. A fact that changed gets a new line,
  and the old line stays, marked `(replaced <stamp>)`; a taken-back one is marked `(removed <stamp>)`.
  A line or page is never deleted. A page moves only with `move`, which stamps where it came from.
- **One thing per page.** A server, a service, a person, a library, a tool: each its own page.
- Plain, short lines. Say each thing once, the reason in a few words.

## The script

Run it with each text in double quotes (a quote inside a fact: write it as `'`):

```bash
python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py" <action> ...
```

Windows: `python "${CLAUDE_SKILL_DIR}\..\..\scripts\brain_save.py" <action> ...`. If
`${CLAUDE_SKILL_DIR}` is not filled in with a real folder, use the "Base directory for this skill"
that Claude Code shows when the skill loads. The 10 actions:

- `add <category>/<page> "<fact>" [--from-code <path>] [--replaces "<old line>"] [--under "<section>"]`:
  one fact at the end of the page (`--under`: last in that `## <section>`, made if missing). `--from-code`: the fact was read from that file; give its full path, so the
  fact can be read again from the code and fixed when the file changes. `--replaces`: copy the old line
  whole, as the page has it, its `- 12/18/2026 22:03 EST: ` start too, with each `"` in it written as `'`;
  it gets `(replaced <stamp>)`. <!-- 2026-12-18 fix: the stamp was left off, so the save was refused -->
- `new-page <category>/<page> "<title>" "<index line>" [--names "a|b"]`: an empty page and its
  `index.md` line. The title and names are words the user will type: a page named in a message
  is handed to Claude.
- `new-category <name> "<holds>"`: the folder, its heading and its `Holds:` line. A subfolder:
  `<parent>/<name>`; its heading goes right after its parent's block.
- `move <folder>/<page> <new folder>`: the page and its index line go to that folder; it lists pages
  that still name the old path (add a fact to each that it moved).
- `holds <folder> "<holds>"`: the folder's Holds: line, said better (Claude picks a folder by that line alone)
  (in index.md: `Holds:` line, rewritten in place).
- `map`: read only. The folder tree, each folder's `Holds:` line and page count.
- `add-name <category>/<page> "<name>"`: one more name on a page's index line.
- `remove <category>/<page> "<line>"`: marks that line `(removed <stamp>)`; it stays, as history.
  Copy the line as for `--replaces`.
- `todo add "<text>"`: one open line in `todos.md`, the To do list the session start shows.
- `story save <name> [--rewrite]`: the project-summary skill's story, `.drafts/<name>.md`, becomes
  `completed_projects/<name>/story.md`, after the user's yes in chat; that skill says when.

It answers in one line. `Saved: ...` = done. `Nothing was saved: ...` = nothing written; do what
the sentence says and run it again. After a save it may list index problems: fix each one with
the script, now.

## Save

When the user gives a lasting fact, save it in the same turn. Saved for later, it gets lost.

1. **Worth keeping?** Only what a future ticket could need. A fact for this project only goes in
   its own pages, `projects/NAME/`, not in a fact page.
2. **A team word?** The fact settles what a word the whole team uses means (a system, a status, a
   report name): it goes into the team's word list, not a brain page: run the
   `ticket-flow:domain-modeling` skill to save it there.
3. **Find the pages.** Read `index.md`. Save to every page the fact touches, not only a new page
   (a server moved: the server's page and the path's page). No page yet: `new-page` first.
4. **Write the fact.** Copy the important words as they were said, with who said them, then `add`:

   ```bash
   ... add servers/report-server "from a colleague's chat message (ticket DEMO-12): 'the config files are in folder X'"
   ... add servers/report-server "moved to folder Y" --replaces "- 12/06/2026 10:15 EST: from a colleague's chat message (ticket DEMO-12): 'the config files are in folder X'"
   ```

5. **Tell the user** in one line: `Saved: <what>, in <page>`.

## Save what we learned

The user says "save what we learned":

1. Go through this session: every lasting fact that came up (a path, a server, how a tool runs, a
   setup step that worked, a gotcha). Leave out what is already in the brain and what is for this
   ticket only.
2. Show ONE list, one line per fact, with its page (`new page` or `adds a line`), then wait for the
   user's yes. A change: show the changed lines and wait again.
3. Save each fact by steps 3 and 4 of Save. A fact read from a file: `--from-code <full path>`.
4. Tell the user in one line: `Saved: <n> facts, in <pages>`.

## Notes about the user

`people/me.md` holds the notes about the user (how they work, what they want from Claude). The
session start hands it first. A new note goes on it only after the user's yes. After each change,
show the whole page as a numbered list, live lines only (none marked replaced or removed), one note
per number. To remove a note, the user says its number: run `remove` on that line.

## Learn my tools

The user says "learn my tools from" a folder: one page per tool in `utils/`.

1. Read every script in the folder, subfolders too (`.py`, `.ps1`, `.sh`, `.bat`, `.sql` and the
   like). Other files go on the list as "not a tool". More than 30 scripts: say how many and ask
   whether to go in parts. The folder is only read, never changed.
2. Show ONE list, one line per file: `sync_files.py -> utils/sync-files.md (new page)`, or `(adds
   a line)` when its page is there. Then wait for the user's yes.
3. For each tool: `new-page utils/<tool>` with the file name as a name, then one `add` per fact,
   each with `--from-code <full path of the file>`: what it does, how it is run (the command), what
   it needs (settings, environment variable names, never their values), what it writes and where.
4. Tell the user in one line: `Saved: <n> tool pages from <folder>`.

## Look up

Before you ask the user something, and when they ask what is known about a thing. Go top down, so
only a few small files are read however big the brain gets:

1. **A page name in the message?** The index line's `[a | b]` names are the words the user types:
   a match is the page. Open it.
2. **Else pick the folder.** The session start hands the index, or the folder map when the index is
   long (`map` gives it too). Pick the folder whose `Holds:` line fits the question, the deepest one
   that fits.
3. **Read only that folder's block** of `index.md` (Grep `^## <folder>$` with 30 lines after), and
   open only the pages whose line matches.
4. **Not found that way:** Grep the brain for the key word (`*.md`) before saying it is not there.
   Found in a page the index did not lead to: its index line or names are weak, so add the word
   with `add-name`.
5. Answer with the fact, its stamp and its page. Two facts that clash: give both, with stamps, and
   ask which one is right. Nothing there: say so. Never fill the gap from memory.

## Where a new page goes

The same path as Look up, so the next look-up finds it: the deepest folder whose `Holds:` line
fits. The page name is the thing's name as the user says it (`router-a`, not `notes-3`). Give it
the names the user will type (`--names`).

## New folders

Making a folder (the user asks, the map says a folder is over 20 pages, 3 or more pages share a
topic, or no `Holds:` line fits a new page): read `FOLDERS.md`, next to this file.

## Old notes folder

Bringing in an old notes folder: read `IMPORT.md`, next to this file.

## Tidy

Only when the user asks. Read `index.md` and every page. Show ONE list: facts that clash, facts
that look stale (a newer fact elsewhere says otherwise), facts or pages in the wrong category.
Also: folders over 20 pages and pages that share a topic (a subfolder, as `FOLDERS.md` says), and
pages in the wrong folder (`move` them). Wait for the user's yes. Tidy never moves a line: `add` the fact again where it belongs (its words,
plus `(first saved <stamp> in <old page>)`; a new page with `new-page` first), then mark the old
line with `add <old page> "now in <new page>" --replaces "<old line>"`. An old line that says
`read from the code (<path>)`: give the new one `--from-code <path>` too, so it stays checked. A
clash: `add` the right fact with `--replaces` on the wrong one.
