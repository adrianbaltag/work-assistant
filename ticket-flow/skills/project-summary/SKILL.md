---
name: project-summary
description: Writes the A-to-Z plain-English story of a finished project (every branch and special case, in simple words) into the second brain, checked by two fresh agents. Use when a ticket is closed (the closing step and the Stop hook send you here), when the user says "summarise this project", or asks to summarise an old repo at a path.
---

<!-- Ideas borrowed, no text copied (so no licence file): a tour of every corner (every-corner-tour, MIT), a second
     agent rechecks (code-modernization), a fresh reader test (doc-coauthoring). Plan 2026-12-06.
     0.2.7: the page is only the story, like the engineer's own example; nothing else on it (decided 2026-12-06). -->

# Project summary

Months later, nobody remembers what a finished project does in each case. This page tells it:
one page per project, as a short story in plain words, from the code itself.

The second brain's path is in the session-start message (from `brain_folder=` in settings.ini).
No path there: say "add brain_folder= to settings.ini, then start a new session", and stop.

## What it makes

One page, `_2nd_brain/completed_projects/<name>.md`, and one line in `index.md`. No copy in the
ticket folder. `<name>` is the ticket folder's name; summarising an old repo by hand, the repo
folder's name. It takes only letters, digits, `_` and `-`, starting with a letter or digit: turn
any other character into `-` (`report.mover` -> `report-mover`). Every step uses this name.

A page of that name is already there:
- at a ticket close, and the ticket was reopened (its `requirements.md` has a `## Reopened`
  line): it is this project's page. Rewrite it, step 6.
- any other case (by hand, or a ticket that was never reopened): ask the user "A summary named
  `<name>` already exists. Is it the same project? Yes = rewrite it, no = give me a new name."
  Yes: rewrite it, step 6. No: use the name they give (for example `teamB-scripts`).

The index line goes under `## completed_projects`:

```markdown
- [DEMO-12 report mover](completed_projects/DEMO-12.md): moves new reports to the right team folder every 5 min.
```

The page is only the story, and nothing else: no title, no headings, no lists, no file names,
no dates. Exactly this shape:

```markdown
The script looks in the inbox folder every 5 minutes for new reports. Then it checks if the
report's name starts with a team code. If not, it doesn't touch it. If yes, it reads the team code
and moves the report to that team's folder. If that folder is missing, it moves the report to the
"unsorted" folder instead and writes one line in the log. Also: a report marked URGENT is copied to
the on-call folder too, even when its team folder is missing, because someone must see it today.
```

How to write it:
- Straight to the point, simple words, one step per sentence, in the order the code runs.
- "If not, ... If yes, ..." at each branch. A special case that cuts across the steps goes at the
  end, after "Also:".
- Name a thing the way the team says it (a service, a class, a queue), never by its code:
  no code words, no error names, variable names, file names, line numbers or exit codes.
- Only what the code does. No advice, no list of weak spots, nothing about how to run it.
- Never a secret: no password, token or key.

## Steps

1. **Find the code.** A ticket: the ticket folder, or the code path its notes give. Code that
   lives outside work_repos: ask the user for the path once. By hand: the path the user gave.
2. **Read the code** from the entry point, then everything it calls. Follow every early stop,
   error, branch and special case, in the order the code meets them. Never from the README
   alone: a README says what was meant, the code says what happens. Done when you can say what
   happens to each kind of input.
3. **Write the draft** in `_2nd_brain/.drafts/<name>.md` (the dot keeps it out of the index
   check; a half-done summary never counts as saved). The story first, in the shape above. Then,
   below a `---` line, one line per sentence of the story with its `file:line`, for the checker
   only. A dropped ticket: the story of what was built, and one sentence on why it stopped.
4. **Two checks**, each a fresh agent that never saw you write. Run both, every time, whatever
   the project's size.
   - **Truth check:** start `ticket-flow:summary-checker` with the draft's path and the code
     path. It reports WRONG and MISSING lines and a verdict.
   - **Fresh reader test:** write 5 questions from the code, on its branches and special cases
     ("what happens when the team folder is missing?"), with your own answer to each. Start
     `ticket-flow:summary-reader` with the draft's path and the 5 questions, and tell it to read
     only the text above the `---` line (the page a reader will get), never the code path.
     An answer that is wrong or "not said" marks a part of the story that is unclear.
   - Fix what both found, then one recheck with NEW agents (a reused agent remembers the old
     draft). At most 2 rounds. What is still open after that is shown to the user, never dropped.
     A fix keeps the story's shape: a missing branch becomes one more short sentence, not a list.
5. **Save.** A new page: first run `python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py"
   new-page completed_projects/<name> "<name>" "<index line text>"` (Windows: `python`), which makes
   the page and its index line. Then write only the story (everything above the `---` line) over
   that page, delete the draft, and tell the user in one line:
   `Saved: summary of <name>, in completed_projects/<name>.md`.
6. **Rewrite** (a reopened ticket closed again, or the user said "same project"): write the page
   again to match the code as it is now. This is the one page in the brain that is rewritten, not
   added to: it must match the code. Its index line is already there: skip `new-page`.
