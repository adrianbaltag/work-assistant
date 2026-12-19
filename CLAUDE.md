# Work Assistant — project rules

Local Flask page over the user's project notes: dashboard + CRUD, Ask Claude, Slack button.
Runs on each colleague's own WORK laptop (Windows, Python 3.10). Built and tested on the Mac first.
Setup steps for people: README.md. Parked ideas and known gaps: TODO.md.
Notes for this project (requirements, plan, handoff): second brain, projects/work-assistant/.

## Run and test

- Tests: `.venv/bin/python -m pytest <the milestone's test files>` (Mac) while building and before its commit.
  The whole suite (`.venv/bin/python -m pytest`, browser tests left out) and the browser tests (`pytest tests/e2e`)
  run once, at the end, before shipping: a full run takes minutes.
  The second brain is off in tests unless a test is marked `real_brain` (`tests/conftest.py`).
- App: `.venv/bin/python app.py` → http://127.0.0.1:5050. Restart it after every code change.
- Ruff: `ruff check --select T201,LOG,G <files>` (ruff is global, not in `.venv`).
- Setup check with real logins: `.venv/bin/python check_setup.py` (sends one tiny real Claude message).
- Plugin live try: `.venv/bin/python tools/demo_ticket.py <state>` makes a made-up ticket + its brain folder; `--remove DEMO-<n>` after.
- Skill live try with a yes step (run in the work folder): `claude -p "<ask>" --add-dir <extra folder>
  --permission-mode acceptEdits`, check nothing was written, then `claude -p --continue "yes"` with the same flags.
  A skill that runs a script: add `--allowedTools "Bash(python3:*)"`, or `claude -p` refuses the command.
- A Mac live try uses the real work folder (`settings.ini`). A made-up folder left in it gets a dashboard card at
  the next session start: move out the folder and its card after.
<!-- Retro 2026-12-09: the bring-in-repo try left a test card on the real dashboard; the first try was refused. -->
- Read a live try's log: add `--output-format stream-json --verbose > try.jsonl`, then
  `.venv/bin/python tools/live_try_log.py try.jsonl` (tool calls by agent, errors, replies).
- Hook try without Claude (Claude may refuse before a hook fires): pipe the event JSON to
  `python3 ticket-flow/scripts/door.py` (the event's `hook_event_name` picks the hook), for example a PreToolUse Write.

## Files

- `app.py`: Flask routes, `load_settings`, `create_app` (fakes injected in tests).
- `notes.py`: the `---` fields block (`parse_note`, `set_fields`), settings and file ops, pure Python, no Flask.
  Its old card parts stay until M5: `project_note.py` still uses them.
- `brain_projects.py`: a project's pages in the second brain, `projects/NAME/` (`overview.md`, `handoff.md`,
  `requirements.md`): reads them into a dashboard row (status, working on, next, the git line and `notes_behind`
  are worked out on every read, never stored), writes them, and `python brain_projects.py check` prints what
  does not fit between work_repos and the brain. Pure Python, no Flask. The dashboard reads it (git of all repos
  at once, 5 s per repo in all) and every button writes through it (`refuse_secret`: no secret-shaped text goes
  in; `card_stamp` = the version of overview.md + handoff.md for the 409 check).
- `handoff.py`: the handoff file (`handoffs/HANDOFF.md`): its agreed shape, tick boxes, time stamp, `.gitignore` lines.
  Pure Python, no Flask. The plugin's `scripts/swap_handoff.py` moves it, after a yes `scripts/his_yes.py` checked.
- `prod_folder.py`: the PROD_SCRIPTS folder (found by its hidden tag file); ✓ Complete moves a repo there (the
  overview's `repo:` line then names it) and the brain folder to `completed_projects/`; Restore (`app.py`) moves both
  back, the repo only from a tagged folder.
- `bring_in.py`: moves a folder from outside work_repos into it, whole (one rename, never a copy), or joins it with
  the ticket folder he picks from `--list` (`--into N`: notes folder -> backup next to work_repos, repo in under the
  ticket's name, notes copied in; all or nothing); the plugin's `scripts/run_bring_in.py` starts it for the
  bring-in-repo skill. Pure Python, no Flask.
- `ticket_start.py`: a ticket folder's missing starter files (shapes in clear-ticket's `STARTER-FILES.md`), folders and
  brain page `projects/<key>.md` (through `brain_save.py`); the plugin's `scripts/run_ticket_start.py` starts it.
  `--layout python|cold_fusion` (plan-milestones Step 5): `script/src` + `standalone` + `tests` + `pytest.ini`, or
  `script/cold_fusion`; `job_kit.py` copied from `tools/`.
- `tools/check_pack.py`: `PACK` = the one list of what the plugin must hold; clones the repo, installs it into an empty
  scratch Claude folder (`CLAUDE_CONFIG_DIR`) and checks it. `tests/test_pack.py` checks the same list against git.
- `tools/move_to_brain.py`: the one-time move (redesign M2): a project's notes leave its repo and its card for the
  brain folder `projects/NAME/` (`--finished`: the archived cards -> `completed_projects/`; `--shared`: To do, Ideas,
  GLOSSARY.md, open items); `--dry-run` prints the list. Tracked files leave in one repo commit.
- `tools/convert_ticket_folder.py`: an old ticket folder (tracking_log.md, ticket.md) -> handoffs/HANDOFF.md + the pasted
  ticket at the end of requirements.md; the old files go to `old/`. A second run changes nothing.
- `todos.py`: To do page list (todos.md at the top of the second brain; ideas.md too, `ideas.py`), pure Python, no Flask; `static/todo.js` draws it.
- `claude_chat.py`: Ask Claude; `plain_error` = the one place for Claude error wording.
- `slack_inbox.py`: Slack rules (what glows, rows, catch-up, read check), no threads; `plain_error` for Slack.
- `slack_live.py`: Slack background part (Socket Mode / backup polling, rate gate).
- `project_note.py`: the old copy step (cards). The app no longer uses it; the old hooks and the skills' scripts
  still import it until M5 deletes it.
- `second_brain.py`: the second brain (`brain_folder=` in settings.ini, its own place): starter folder, index check,
  secret shapes, `usage.log` + New York stamp; a project folder (it holds `overview.md`) has one index line and
  no heading (`project_folder_map`); `move_project_folder` (✓ Complete / Restore move
  `projects/NAME/` and its index line, all or nothing). Pure Python.
- `dashboard_inbox.py`: the old Note / Blocker message files for Claude. The app no longer writes them (a Note is a
  Last update line in the brain's handoff.md); only the old hooks read it, until M4 deletes it.
- `work_repos_hooks.py`: the Claude Code hooks (dashboard sync, next step, the gate, milestone guard,
  dashboard messages handed to Claude, the plan guards, the `reopen:` hand-off, the start-up note first at session
  start from `ticket-flow/startup-note.md`, his `quick fix` opening the gate). No Flask.
- `ticket-flow/scripts/glue.py`: a ticket's `script/src` -> one file in `script/standalone/`; `--check` runs
  `script/tests` on src and on the glued file (`glue_shim.py` loads it under every src module name).
- `ticket-flow/`: the Claude Code plugin (skills in `skills/`, agents in `agents/`, `hooks/hooks.json`, the `plain-short`
  output style in `output-styles/`; `PACK` in `tools/check_pack.py` lists every file it must hold). Every
  hook runs `scripts/door.py`: one Python, the ticket half (`work_repos_hooks.py`) + the gates half (`scripts/gates/`;
  `gate_ui.py` = ui-standards' pictures hand + page guards, its mock-up yes via `skills/ui-standards/scripts/mockup_yes.py`;
  `skills/flowchart/scripts/check_chart.py` = the 7 chart checks, run before a chart write by `gate_chart.py`;
  `scripts/helper_checks.py` = the summary helpers' stops (door, SubagentStop), read by `brain_save.py story`)
  + the helpers half (`scripts/small_helpers.py`, every folder). Bump `version` in
  `.claude-plugin/plugin.json` with every change to the plugin (the Mac's copy is keyed by version).
  Small helpers: `skills/writing-for-agents/scripts/check_labels.py` (skill labels), `skills/retro/scripts/skill_runs.py`
  (skill fixes), `scripts/doctor_due.py` (the /doctor reminder).
- `mac-only/`: personal Mac things, outside the plugin: `skills/decide/` (/decide) and `PYTHON_UTILS/fan_out.py`. He
  installs them by hand (`~/.claude/skills/`, `~/PYTHON_UTILS/`). Tests: `tests/mac_only/`.
- `work_repos_rules.md`: the block people paste into `work_repos\CLAUDE.md`. A change to the gate, or to what
  Claude needs in every work_repos session, also goes here. Rules only a skill uses stay in that skill: the block
  is read in every session. Both READMEs get every ticket-flow change.
- `check_setup.py`: setup checks; `SLACK_SCOPES` must match `slack-app-manifest.json` (a test enforces it).
- `static/*.js`, `templates/index.html`: the page. The user doesn't write JS: keep it plain and commented.

## Rules

Git: branch, push

- PUBLIC repo: never commit tokens, real Slack workspace/user/channel IDs, or company URLs. Tests use made-up IDs.
- Text or code copied from another project ships with its licence file: check this in the plan.
<!-- Retro 2026-12-05: a draw.io side file (Apache-2.0) reached review before anyone asked. -->
- Target = Windows PowerShell + Python 3.10: no 3.11+ syntax; paths via pathlib; README commands in PowerShell.
  Tests compare paths as `Path` objects or with `.as_posix()`, never as text with `/`.
<!-- Retro 2026-12-09: a test helper compared `dev/scratch.py` as text; it would fail on Windows only. -->
- Tests never touch the network: Claude and Slack clients are always fakes passed in.
- Every error a person can see is plain English and says what to do.
- `settings.ini` = key=value lines, no [section]; it is gitignored. New settings go in `settings.ini.example` with a comment.
- Logins only from environment variables, never from a file.
- Claude calls: basic Messages API only (the work gateway may not support betas or strict tools).
- Slack: one app per person (Socket Mode spreads events across every connected copy of an app).
- Ticket-flow behaviour that is mechanical (edit a file, check a branch or a path) goes in a hook with unit
  tests; skill text is only for judgment.
<!-- Retro 2026-12-05: .gitignore lines as skill text took 4 review rounds of edge cases; a hook ended it. -->

<!-- handoffs/ (gitignored) holds session handoffs and probe logs with real IDs: never commit it. -->
<!-- The Stop hook in .claude/settings.local.json is Mac-only, so it lives in a gitignored file. -->
