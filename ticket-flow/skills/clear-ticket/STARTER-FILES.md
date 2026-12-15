# Starter files

The shapes `scripts/run_ticket_start.py` writes at Step 0, each only when it is missing. Claude
never copies them by hand: change a shape here and the script writes the new one. The script puts
the ticket key, the time and today's date in place of `<TICKET-KEY>`, `<MM/DD/YYYY HH:MM> EST`
and `YYYY-MM-DD`. Keep the `##` headings of `handoffs/HANDOFF.md` exactly as they are: the
dashboard reads the first three. Keep `Git: main, no push` at the start of its own line: the git
hook reads it there.

`CLAUDE.md`:

```markdown
# <TICKET-KEY>

- What was agreed with the creator: `requirements.md`
- Where the work stands: `handoffs/HANDOFF.md` (the dashboard card is filled from it)
- Team words: `../GLOSSARY.md`, one word list for all work: read it first

Git: main, no push
```

`handoffs/HANDOFF.md`:

```markdown
# HANDOFF: <TICKET-KEY>
Written <MM/DD/YYYY HH:MM> EST. True then: check the code before acting.
This session: folder set up, ticket read.

## Now working on
Understand the ticket

## Next up
- [ ] Get the creator's yes on the real issue

## Last update
YYYY-MM-DD — folder set up, ticket read

## Watch out
- Nothing yet.

## Files that matter
- requirements.md

## Open, Claude's ideas
- None yet.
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

# Meeting notes, drafts for people, exports: kept on this laptop only
meetings/
drafts/
data/
old/

# The handoff: kept on this laptop only
handoffs/HANDOFF.md
handoffs/HANDOFF-new.md
COMPLETED_HANDOFFS/

# Noise
*.log
*.zip
*.bak
```


## Folder layout

In `at-new-folder.md`, next to this file (the hook hands it when a session starts in a new ticket folder).
