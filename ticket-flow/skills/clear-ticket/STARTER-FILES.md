# Starter files

Step 0 writes these when they are missing. Put the real ticket key and today's date in place
of the `<...>` parts. Keep the three `##` headings of `tracking_log.md` exactly as they are:
the dashboard reads them.

`CLAUDE.md`:

```markdown
# <TICKET-KEY>

- What was agreed with the creator: `requirements.md`
- Where the work stands: `tracking_log.md` (the dashboard card is filled from it)
```

`tracking_log.md`:

```markdown
# <TICKET-KEY> — tracking log

## Now working on
Understand the ticket

## Next up
Get the creator's yes on the real issue

## Last update
YYYY-MM-DD — folder set up, ticket read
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

# Noise
*.log
*.zip
*.bak
```


## Folder layout

| Folder | What goes in it | In git |
|---|---|---|
| `script/` | The code, `job_kit.py`, `tests/`, `pytest.ini`, and SQL the script itself runs | yes |
| `queries/` | Look-up `.sql` the engineer runs by hand in the database. The script never reads it. | yes |
| `docs/diagrams/` | Charts (`.html`) | yes |
| `meetings/` | Meeting notes | no |
| `drafts/` | Messages Claude writes for people: questions for the creator or a colleague | no |
| `data/` | Exports and samples the engineer puts there | no |

The notes (`ticket.md`, `CLAUDE.md`, `requirements.md`, `PLAN.md`, `tracking_log.md`,
`review-notes.md`) and `.gitignore` stay in the top folder: the dashboard and the hooks read them there.
