---
name: bring-in-repo
description: Moves a project folder that sits outside work_repos into work_repos, whole (every file, committed or not). The ticket start then makes what is missing (CLAUDE.md, .gitignore, the folders script/, queries/ and data/, and the brain folder). Use when the user says "bring in" and a folder path, or asks to move an old repo or script folder into work_repos. Not for an old notes folder, which is the second-brain skill's job.
---

<!-- Plan 2026-12-09: move only. Dropped on purpose: writing ticket notes, editing old notes, naming the card,
     a summary step, asking what runs from the old path. -->
<!-- 2026-12-12, his answer: a numbered list of the work_repos folders; a number = the script joins the repo with
     that ticket folder (one folder, one card); "none of these" = the plain move.
     Redesign M5: after the move the starter runs the ticket start, so the brain folder is made at once.
     Redesign M6b: the description and the last part said the skill only moves; they now name what the ticket
     start makes. -->

# Bring in a repo

A project that lives outside work_repos is invisible to the ticket flow. This skill brings its
folder into work_repos. Right after the move, the same starter runs the ticket start for it (what
that makes: the last part below), so the dashboard shows it at once. From then on the normal flow
takes over, with no help from here.

The starter is one script, run three ways. Mac:

```bash
python3 "${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" --list
python3 "${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" "<whole path>"
python3 "${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" "<whole path>" --into <number>
```

Windows: `python "${CLAUDE_SKILL_DIR}\..\..\scripts\run_bring_in.py"` with the same words after it.
If `${CLAUDE_SKILL_DIR}` is not filled in with a real folder, use the "Base directory for this
skill" that Claude Code shows when the skill loads.

## Steps

1. **The folder.** Use the whole path the user gave. No whole path: ask for it, and stop. The
   folder they name is the one that comes in, as it is: never a folder inside it (an inner git
   repo, say) or around it. Done when you hold one whole path.
2. **The list.** Run the starter with `--list`. Show its list word for word and ask: "Which number
   is this project's folder? Or say none of these." Then wait for the answer. A project nearly
   always has its ticket folder there already, maybe under another name.
3. **The move.** A number: run the starter with the path in quotes and `--into <number>`. "None of
   these": run it with the path alone.
4. **Say what happened**, from the starter's own words.
   - It worked: give the new place, its brain folder, and the backup and the names left in it if it
     says them. After a join it may end with a line on notes to move into the brain: give that line
     as it is. Then one line: "Open Claude in that folder to start work on it."
   - It stopped: give the user the message as it is, and stop: it says what is in the way and what
     to do. Never move the folder another way (`mv`, `Move-Item`, a copy): the starter works all or
     nothing, and another way can leave half a folder in each place.

## The starter does all the writing

Read, write or rename no file in the folder, before or after the move: the starter does all of it.
After the move its ticket start makes what is missing, never over a file that is there:
`CLAUDE.md` (with the brain line) and `.gitignore`; the folders `script/`, `queries/` and `data/`
(a folder with code in its top folder gets none); and the brain folder `projects/NAME/`
(`overview.md`, `handoff.md`). A folder that holds an old handoff gets no starter `handoff.md`:
the notes move makes it from the old one.
No notes of your own, no summary, no question about what uses the old path: the user asked for
the folder to come in. The backup is the user's to delete, and the notes move the starter names
after a join is the user's to run.
