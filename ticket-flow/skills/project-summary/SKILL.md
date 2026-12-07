---
name: project-summary
description: Writes the A-to-Z plain-English story of a finished project (every branch and special case, with file:line) into the second brain, checked by two fresh agents. Use when a ticket is closed (the closing step and the Stop hook send you here), when the user says "summarise this project", or asks to summarise an old repo at a path.
---

<!-- Ideas borrowed, no text copied (so no licence file): a tour of every corner with file:line (every-corner-tour,
     MIT), a second agent rechecks (code-modernization), a fresh reader test (doc-coauthoring). Plan 2026-12-06. -->

# Project summary

Months later, nobody remembers what a finished project does in each case. This page tells it:
one page per project, in plain words, from the code itself.

Run in a work_jira session: that is where the second brain is (the session-start message gives
its path). Started anywhere else and no `_2nd_brain` found: say "open Claude in your work_jira
folder and ask again", and stop.

## What it makes

One page, `_2nd_brain/completed_projects/<name>.md`, and one line in `index.md`. No copy in the
ticket folder. `<name>` is the ticket folder's name; summarising an old repo by hand, the repo
folder's name.

A page of that name is already there:
- its `Code:` line names the same path: the same project (a reopen), step 6;
- its `Code:` line names another path: a different project. Ask the user for a name
  (for example `teamB-scripts`) and use that.

The index line goes under `## completed_projects`:

```markdown
- [DEMO-12 report mover](completed_projects/DEMO-12.md): moves new reports to the right team folder every 5 min.
```

The page:

```markdown
# DEMO-12 report mover
Closed 2026-12-06 (ticket folder: DEMO-12). Code: <path>.

## Why it exists
The team folders filled up by hand, and reports landed in the wrong one.

## What it does, step by step
Every 5 minutes it looks in the inbox folder for new reports. A report whose name does not start
with a team code is left where it is. Otherwise it reads the team code and moves the report to
that team's folder. If that folder is missing, it moves the report to the "unsorted" folder
instead and writes one line in the log. Also: a report marked URGENT is copied to the on-call
folder too, even when its team folder is missing.

## How to run it
`python mover.py`, every 5 minutes from Task Scheduler. Needs `REPORT_INBOX` (environment variable).

## Where in the code
- looks in the inbox: `mover.py:18` `new_reports`
- no team code, left alone: `mover.py:31` `team_of`
- team folder missing, to "unsorted": `mover.py:44` `move_report`
- URGENT copied to on-call: `mover.py:52` `move_report`

## Not done (left for later)
Reports older than a year are not cleaned up.

## History
- 2026-12-06: closed.
```

## Steps

1. **Find the code.** A ticket: the ticket folder, or the code path its notes give. Code that
   lives outside work_jira: ask the user for the path once. By hand: the path the user gave.
2. **Read the code** from the entry point, then everything it calls. Follow every early stop,
   error, branch and special case, in the order the code meets them. Never from the README
   alone: a README says what was meant, the code says what happens. Done when you can say what
   happens to each kind of input.
3. **Write the draft** in the shape above, in `_2nd_brain/.drafts/<name>.md` (the dot keeps it out
   of the index check; a half-done summary never counts as saved). Plain words, one step per sentence,
   each special case where the code meets it. Each step gets its `file:line` under "Where in the
   code". "Why it exists" and "Not done" come from `requirements.md` (the real issue, the fence);
   by hand: from the README, or ask the user once. A dropped ticket: what was built, and why it
   stopped. Never a secret: names of environment variables, never their values.
4. **Two checks**, each a fresh agent that never saw you write. Run both, every time, whatever
   the project's size.
   - **Truth check:** start `ticket-flow:summary-checker` with the draft's path and the code
     path. It reports WRONG and MISSING lines and a verdict.
   - **Fresh reader test:** write 5 questions from the code, on its branches and special cases
     ("what happens when the team folder is missing?"), with your own answer to each. Start
     `ticket-flow:summary-reader` with the draft's path and the 5 questions: never the code path.
     An answer that is wrong or "not said" marks a part of the story that is unclear.
   - Fix what both found, then one recheck with NEW agents (a reused agent remembers the old
     draft). At most 2 rounds. What is still open after that is shown to the user, never dropped.
5. **Save.** Write the page, add the index line (a hook checks `index.md` after each edit in the
   brain), delete the draft, and tell the user in one line:
   `Saved: summary of <name>, in completed_projects/<name>.md`.
6. **Reopened and closed again:** rewrite the page to match the code as it is now, keep its
   History lines, and add one: `2026-12-20: reopened for <why>, closed again`. This is the one
   page in the brain that is rewritten, not added to: it must match the code.
