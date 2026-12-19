---
name: bring-in-repo
description: Moves a project folder that sits outside work_repos into work_repos, whole (every file, committed or not), and does nothing else. Use when the user says "bring in" and a folder path, or asks to move an old repo or script folder into work_repos. Not for an old notes folder, which is the second-brain skill's job.
---

<!-- Plan 2026-12-09: move only. Dropped on purpose: writing ticket notes, editing old notes, naming the card,
     a summary step, asking what runs from the old path. -->
<!-- 2026-12-12, his answer: a numbered list of the work_repos folders; a number = the script joins the repo with
     that ticket folder (one folder, one card); "none of these" = the plain move.
     Redesign M5: after the move the starter runs the ticket start, so the brain folder is made at once. -->

# Bring in a repo

A project that lives outside work_repos is invisible to the ticket flow. This skill brings its
folder into work_repos. Right after the move, the same starter makes what is missing: the repo's
starter files (its `CLAUDE.md` with the brain line) and its brain folder `projects/NAME/`, so the
dashboard shows it at once. From then on the normal flow takes over, with no help from here.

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
     says them. Then one line: "Open Claude in that folder to start work on it."
   - It stopped: give the user the message as it is, and stop: it says what is in the way and what
     to do. Never move the folder another way (`mv`, `Move-Item`, a copy): the starter works all or
     nothing, and another way can leave half a folder in each place.

## Only the move

Read, write or rename no file in the folder, before or after the move: the starter does all of it.
No notes of your own, no summary, no question about what uses the old path: the user asked
for the move alone. The backup is the user's to delete.
