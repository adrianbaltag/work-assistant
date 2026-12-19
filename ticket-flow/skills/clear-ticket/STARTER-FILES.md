# Starter files

The shapes of a new ticket's files. Two places: the repo holds code only, and the notes are
pages in the project's brain folder, `projects/<TICKET-KEY>/`.

`scripts/run_ticket_start.py` writes the repo's `CLAUDE.md` and `.gitignore`, and the brain's
`overview.md` and `handoff.md`, each only when it is missing. Claude never copies them by hand:
change a shape here and the script writes the new one. The script puts the ticket key, the time
and today's date in place of `<TICKET-KEY>`, `<MM/DD/YYYY HH:MM> EST` and `YYYY-MM-DD`.
`requirements.md` is Claude's to write, at Step 1, in the shape below.

Keep the `##` headings of `handoff.md` as they are: the dashboard reads those three.

## In the repo

`CLAUDE.md`:

```markdown
# <TICKET-KEY>

Notes: second brain, projects/<TICKET-KEY>/ (requirements.md, plan.md, handoff.md, review-notes.md).
Team words: GLOSSARY.md at the top of the second brain: read it first.

Git: main, no push
```

`.gitignore`:

```text
# Keep data and noise out of every diff and review.

# Python caches
__pycache__/
.pytest_cache/
*.pyc

# Claude Code's own files (session notepads, local settings)
.claude/

# Logins
.env

# Data and exports: may hold real data
*.csv
*.xlsx
*.xls
data/
old/

# Noise
*.log
*.zip
*.bak
```

## In the brain, projects/<TICKET-KEY>/

`overview.md` (the dashboard card's fields, then the goal):

```markdown
---
title: <TICKET-KEY>
priority: normal
tags:
jira: <TICKET-KEY>
my_blocker:
repo:
---

## Goal
a ticket, its goal not written yet
```

`repo:` empty = `work_repos/<TICKET-KEY>`. Claude writes the goal at Step 1, in one or two lines.

`handoff.md`:

```markdown
# <TICKET-KEY>: handoff

## Now working on
Understand the ticket

## Next up
- [ ] Get the creator's yes on the real issue

## Last update
- YYYY-MM-DD — folder set up, ticket read
```

`requirements.md`:

```markdown
# <TICKET-KEY> — requirements

**Status:** WAITING FOR CREATOR (since YYYY-MM-DD)

## What the ticket says
<the ticket in one or two plain sentences>

## What exists today
<what is already there, or "Nothing yet">

## What we know
- [Known] <fact> (<source>, <date>)
- [Guess] <fact>
- [Unknown] <what nobody knows>

## Questions for the creator (<name>)
1. <question>

## Questions for a senior colleague
1. <question>

## Assumed unless someone says no
- <what we assume> (for <name>)

## Answers so far
<empty until a reply is pasted>

## The ticket, as pasted (never change)
Created by: <name, or empty>
<the ticket, word for word>
```

Meeting notes and drafts for people go into the brain folder too: `meetings/`, `drafts/`.

## Folder layout

In `at-new-folder.md`, next to this file: read it when a session starts in a new ticket folder.
