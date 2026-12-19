# A new ticket folder: where each file goes

Start with the `ticket-flow:clear-ticket` skill. The repo holds code only. Lay it out like this:

| Folder | What goes in it | In git |
|---|---|---|
| `script/` | The code, `tests/`, `pytest.ini`, and SQL the script itself runs | yes |
| `script/src/` | A Python script: `main.py`, its modules, `job_kit.py`. Made at the plan step. | yes |
| `script/standalone/` | The one glued file that goes to the server (`glue.py` writes it; never edited by hand) | yes |
| `script/cold_fusion/` | A ColdFusion file, worked on there, no glue. Made at the plan step. | yes |
| `queries/` | Look-up `.sql` the engineer runs by hand in the database. The script never reads it. | yes |
| `docs/diagrams/` | Charts (`.html`) | yes |
| `data/` | Exports and samples the engineer puts there | no |

`CLAUDE.md` and `.gitignore` stay in the repo's top folder. The notes (`requirements.md`,
`plan.md`, `handoff.md`, `review-notes.md`, `decisions/`) are pages in the project's brain folder,
`projects/<TICKET-KEY>/`, the one the repo's `CLAUDE.md` names. Meeting notes go to its
`meetings/`, messages for people to its `drafts/`. Why: the dashboard reads the brain, and each
fact has one home.
