# A new ticket folder: where each file goes

Start with the `ticket-flow:clear-ticket` skill. Lay the folder out like this:

| Folder | What goes in it | In git |
|---|---|---|
| `script/` | The code, `job_kit.py`, `tests/`, `pytest.ini`, and SQL the script itself runs | yes |
| `queries/` | Look-up `.sql` the engineer runs by hand in the database. The script never reads it. | yes |
| `docs/diagrams/` | Charts (`.html`) | yes |
| `meetings/` | Meeting notes | no |
| `drafts/` | Messages Claude writes for people: questions for the creator or a colleague | no |
| `data/` | Exports and samples the engineer puts there | no |

The notes (`CLAUDE.md`, `requirements.md`, `PLAN.md`, `review-notes.md`) and `.gitignore` stay in the top
folder, and the handoff in `handoffs/HANDOFF.md`: the dashboard and the hooks read them there.
