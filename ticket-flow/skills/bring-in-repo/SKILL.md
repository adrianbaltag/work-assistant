---
name: bring-in-repo
description: Moves a project folder that sits outside work_repos into work_repos, whole (every file, committed or not), and does nothing else. Use when the user says "bring in <folder path>", or asks to move an old repo or script folder into work_repos. Not for an old notes folder, which is the second-brain skill's job.
---

<!-- Plan 2026-12-09: move only. Dropped on purpose: writing ticket notes, editing old notes, joining an
     existing ticket folder, naming the card, a summary step, asking what runs from the old path. -->

# Bring in a repo

A project that lives outside work_repos is invisible to the ticket flow. This skill moves its
folder into work_repos in one move. From then on the normal flow takes over, with no help from here:
the dashboard card and the missing starter files come at the first session in the moved folder.

## Steps

1. **The folder.** Use the whole path the user gave. No whole path: ask for it, and stop. The
   folder they name is the one that moves, as it is: do not pick a folder inside it (an inner git
   repo, say) or around it.
   Then ask once: "Does this project already have a folder in work_repos under another name, for
   example a ticket folder with only its notes?" Yes: stop, nothing is moved. Say why: the move
   would make a second folder and a second dashboard card for one project, and the two are joined
   by hand, with the steps in the plugin's README under "The project already has a folder in
   work_repos". No: go on.
   <!-- Retro 2026-12-09: a repo whose ticket folder had another name was one step from being moved in beside it. -->
2. **The move.** Run the starter, with the path in quotes:

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" "<whole path>"
   ```

   Windows: `python "${CLAUDE_SKILL_DIR}\..\..\scripts\run_bring_in.py" "<whole path>"`. If
   `${CLAUDE_SKILL_DIR}` is not filled in with a real folder, use the "Base directory for this
   skill" that Claude Code shows when the skill loads.
3. **Say what happened**, from the starter's own words.
   - It moved: give the new place, then one line: "Open Claude in that folder to start work on it."
   - It stopped: nothing was moved. Give the user the message as it is, and stop: it says what is
     in the way and what to do. Never move the folder another way (`mv`, `Move-Item`, a copy): the starter
     moves all or nothing, and another way can leave half a folder in each place.

## Only the move

Read, write or rename no file in the folder, before or after the move. No notes, no dashboard
card, no summary, no question about what uses the old path: the user asked for the move alone.
