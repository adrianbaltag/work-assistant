# Tidy an old ticket

<!-- Decided 2026-12-05 (folder layout v2, with the user). -->

An old ticket keeps its code in the top folder. The Tidy milestone moves it into the folder
layout (`ticket-flow:clear-ticket`, "Folder layout"). It is a milestone like any other:
planned here, built in its own session, reviewed, ticked.

## Offer it once

Offer it when code (`.py`, `.sql`, `.ipynb`, a `tests/` folder) sits in the top folder, the
ticket is not closed, its `CLAUDE.md` has no `Layout:` line, and `requirements.md` has no Tidy
milestone yet. A no leaves the `Layout:` line, a yes leaves the Tidy milestone: either way it
is offered once.

One message: what would move where, the price (one session, one review), and "Tidy it now?
Yes or no."

- **No:** add `Layout: old (the engineer said no to tidying, YYYY-MM-DD): code stays in the
  top folder.` to the ticket's `CLAUDE.md`. Never offer again. New code in this ticket follows
  the old layout; the other folders still count. If the folder has `.git` and is on `main` or
  `master`, commit only that file: `git add CLAUDE.md`, then
  `git commit -m "Layout: old" -- CLAUDE.md`. Never push. On another branch: do not commit,
  and tell the engineer it waits for the main line.
- **Yes:** plan it, below.

## Plan it

1. Ask once: "Does anything outside this folder run or import these files: a scheduled task,
   another script, a path in a settings file?" Each yes is a step in `plan.md` that changes
   that path.
2. List every file in the top folder except `CLAUDE.md` and `.gitignore`, each with keep, move
   to `<folder>`, or delete. A `.sql` file the code reads goes to `script/`; any other `.sql`
   goes to `queries/`. The engineer approves this list with the plan.
3. Delete means two different things:
   - a file git tracks: `git rm` (it can come back from history)
   - a file git does not track (`git status` shows `??`, or the folder has no `.git`): move it
     to `old/`, which `.gitignore` keeps out. Never commit it. The engineer deletes `old/`
     themselves.
4. Old code with no tests: the first step adds one quick test on fake data that runs the main
   function. It runs before the move and after it; the same result means nothing broke.
5. Where the milestone goes:
   - A first plan (no milestone lines yet, or only a draft): Tidy is M1 of the new plan.
   - Open milestones: in front of the first open one, and it takes its number. Each open
     milestone after it moves up one (M5 becomes M6) in every file that names it: its line in
     `requirements.md`, its `### M5` section in `plan.md`, the IDs under `## Now working on`
     and `## Next up` in `handoff.md`, and its block in `review-notes.md`. Ticked
     milestones keep their numbers. A block to move has `Repair checks so far` above 0: stop and
     ask the engineer before moving anything. Why: that count belongs to the milestone it was
     made for, and the stop rule reads it.
   - Every milestone ticked: Tidy takes the next free number.
   Example: `- [ ] M5 — tidy the folder into the new layout · Done when: test_report_runs
   passes before and after the move · user check — the engineer looks at the folder against
   the approved list`
6. Steps in `plan.md`: the approved list, the moves (`git mv` for tracked files, so history
   follows them), the path changes from point 1, the missing folders, `script/pytest.ini` if
   there are tests, and the starter `.gitignore` (`ticket-flow:clear-ticket`, "Starter files")
   if the folder has none, so `old/` stays out of git.
7. Get the yes. A first plan: with the rest of the plan, as in Step 7 of `SKILL.md`. Else as
   in "Changing the plan later" (`PLAN-CHANGES.md`): changed lines and price, the engineer's yes,
   today's date on `Plan approved by`, a line in `handoff.md`, and `## Now working on`
   set to the Tidy milestone.
