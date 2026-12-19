Logging rules for Python on this laptop (personal), handed at the first .py write of the session:

- Use the standard `logging` library only. Why: one way to log, so every script's log reads the same.
- Every failure path logs what failed and why. Log no secrets: no tokens, passwords or keys.
- Write no `print()`. Only a command-line tool's real output may print: exempt that file under
  `per-file-ignores` in the project's ruff settings.
- A script that runs as a job (one `main()`, run by hand or on a schedule) takes its logging from `job_kit.py`:
  copy `job_kit.py` and `test_job_kit.py` from `~/PYTHON_UTILS/` into the project, never import them from there.
  Shape: `kit = JobKit("<job name>", email_on_error=<True for PROD>)`, `log = kit.log`, `kit.run(main)` at the
  bottom. Email settings come from environment variables only.
- A web app, a hook or a library: ask the user before adding any logging setup.
- Before finishing, run `ruff check --select T201,LOG,G` on the Python files you changed.
