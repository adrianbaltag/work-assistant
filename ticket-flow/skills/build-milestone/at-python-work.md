Logging rules for Python on this laptop (work), handed at the first .py write of the session:

- The team's logging wins. `MY_DEFAULTS.md` and the ticket's CLAUDE.md say how the team logs and lays out code:
  follow those. If they say nothing about logging, ask the user before adding any logging setup.
- Every failure path logs what failed and why. Log no secrets: no tokens, passwords or keys.
- Before finishing, run `ruff check --select T201,LOG,G` on the Python files you changed.
