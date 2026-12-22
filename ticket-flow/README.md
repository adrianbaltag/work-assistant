# ticket-flow (Claude Code plugin)

From a vague ticket to a clear, confirmed problem, then milestones built one per session.
One plugin holds the skills, the code reviewer and the hooks, so there is one thing to install.
Version 1.0.0: a project's notes live in your second brain, the repo holds code only.
Version 1.0.1: the two agents that judge (`code-reviewer`, `summary-checker`) run on Opus.
Version 1.0.2: session start names the team's word list (`GLOSSARY.md` at the top of the brain), bring-in
refuses a folder name the brain can't take and says how to move a joined folder's notes into the brain, the
ticket start writes no starter `handoff.md` over an old ticket's own handoff, and `skill_runs.py` lost the
parts only the old hooks used.
Version 1.0.3: brain saves read a page or a draft saved on Windows with plain line ends, so the saved page
gets no extra blank lines.
Version 1.0.4: session start makes a missing brain (when the folder above it is there) and gives an old brain
the new folders (`projects`, `retro_issues`, `ui_references`), every old page kept.
Version 1.0.5: the guards also watch Claude's PowerShell tool on Windows, and the `bring-in-repo` label is read by
older Claude Code versions on Windows too. The closing step of `build-milestone` has its own file, `at-tick.md`,
and the two longest skills say to read them again after a long chat was summarised.
Version 1.0.6: closing a ticket ends with the steps in the right order: `/exit`, ✓ Complete, then the story in a new session.

It belongs to the Work Assistant app and needs its folder: `brain_projects.py`, `second_brain.py`
and `settings.ini` live there, not in the plugin.

| Part | What it does |
|---|---|
| `clear-ticket` (skill) | From a vague ticket to a real issue the creator said yes to. |
| `plan-milestones` (skill) | Cuts the confirmed ticket into milestones, each with a proof. |
| `build-milestone` (skill) | Builds one milestone per session: test, code, proof, review, tick. |
| `flowchart` (skill) | Draws a flowchart as one HTML file that opens in any browser. Works in any project. The skill runs `scripts/check_chart.py` (7 checks) before it says a chart is done. |
| `ui-standards` (skill) | One look for every page: the team look, 3 samples, or a look from its design catalog. A new page starts from one HTML mock-up you approve in the chat (pictures you like, in the second brain's `ui_references/`, are its reference for colours, fonts and spacing, never a copy). Then the page is built exactly like it and compared with it (`compare_mockup.py`, with Playwright, 3 fix rounds at most; without Playwright you compare by eye). Laptop width only, unless the project's CLAUDE.md asks for phone. Works in any project. |
| `second-brain` (skill) | Your own folder of lasting facts (`brain_folder=` in settings.ini): saves what you give right away, finds it later. |
| `project-summary` (skill) | After ✓ Complete, in a new session (or by hand on an old repo): the project's whole story, A to Z, into `completed_projects\<name>\story.md` in the second brain. |
| `bring-in-repo` (skill) | Moves a project folder from outside `work_repos` into it, whole, then makes its missing starter files and brain folder. |
| `writing-for-agents` (skill) | How to write files Claude reads: skills, `CLAUDE.md`, rules and agent files. Works in any project. Its `check_labels.py` checks every skill's label (description, name, fields), one line per skill. |
| `grill-me` (skill) | You type `/ticket-flow:grill-me <your plan>`: Claude starts `grilling` on it. |
| `grilling` (skill) | Questions you hard about a plan until nothing is assumed. Each question has a recommended answer; "yes" takes it. Saves each cleared-up word with `domain-modeling`. |
| `domain-modeling` (skill) | Keeps the word list: one `GLOSSARY.md` at the top of the second brain. A hard-to-undo choice can become a decision record in the project's brain folder, `decisions/`. |
| `systematic-debugging` (skill) | Finds a bug step by step: a failing command first, ranked causes, the fix test first, stop after 3 failed fixes. |
| `tdd` (skill) | How to write a good test, one at a time, before the code. |
| `research` (skill) | A background helper reads a tool's official docs and saves one short note with sources, a page in the brain's `libraries/`. |
| `retro` (skill) | Looks back at a session: what to change in the setup, worst first, and where each fix goes. At work, plugin findings go to the second brain's `retro_issues\`. Its `skill_runs.py` remembers each skill run and each correction, so a fix needed every time becomes one line in that skill. |
| `wait-what` (skill) | Explains the last message again, in simple words, with one example. |
| `to-questionnaire` (skill) | Writes a question sheet for the one person who can answer what you cannot, into the project's brain folder, `drafts/`. |
| `caveman` (skill) | Very short answers, every technical fact kept, until "normal mode". |
| `handoff` (skill) | One skill for both places. In a repo: the project's `handoff.md` in the brain, edited in place. Outside a repo: a session page in the brain's `session_handoffs/`. Open lines go to your To do list (`brain_save.py todo add`). |
| `summary-checker` (agent) | Read-only. Checks a project summary against the code: wrong sentences, missing branches. Runs on Opus. |
| `summary-reader` (agent) | Reads only the summary and answers questions from it, to show what is unclear. |
| `code-reviewer` (agent) | Strict and read-only. Reviews each code milestone before it is ticked. Sorts what it finds into "must fix" (holds the tick) and "good to know" (you pick). Checks the code against `requirements.md`, the line quoted; three code smells are "good to know" only. Runs on Opus. |
| the hooks | Four, no more. Session start hands Claude the time, where the team's word list is (`GLOSSARY.md` at the top of the brain, when there is one), the brain index, your To do list and, in a repo, its brain folder in short. Two guards refuse a force push, `git add .` / `commit -a`, and a secret written into the brain. |
| `plain-short` (output style) | Optional. Plain, simple English and short replies. Pick it with `/output-style` -> `ticket-flow:plain-short`; it is never switched on for you. |

## Where the notes are

A project's notes are pages in its brain folder, `projects\<NAME>\` in the second brain:
`overview.md`, `requirements.md`, `plan.md`, `handoff.md`, `review-notes.md`. The repo holds code
only. Its `CLAUDE.md` names the brain folder in one line:
`Notes: second brain, projects/<NAME>/ (requirements.md, plan.md, handoff.md, review-notes.md).`
A milestone's commit holds code only; the dated line goes into `handoff.md` after the commit.
When `handoff.md` is older than the repo's newest commit, session start says "Notes behind", and
Claude offers to write the missing lines from the commits. Nothing is blocked.

## The flow

1. **clear-ticket.** A script sets the folder up first (`scripts/run_ticket_start.py`: the repo's
   starter files, `CLAUDE.md` with its brain line, and the project's brain folder; only what is missing).
   You answer four questions (the pillars: the pain, the fog words, the stakes, the smallest
   first version). Then Claude grills you: team defaults and its own checks in one numbered
   message, a recommended answer on each, "yes" takes all. "I don't know" is fine: every guess
   and unknown goes to the ticket's creator, as a real question where a wrong guess does harm or
   changes what is built, and the rest as one list "I will assume these unless you say no". Two
   messages to the creator: the questions first, the contract only after the answers. No plan
   until the creator says a clear yes. A word the answers settle goes in the team's word list,
   `GLOSSARY.md` at the top of the brain (the domain-modeling skill writes it).
2. **plan-milestones.** The confirmed ticket is cut into milestones, in `plan.md` in the brain
   folder. You approve the plan. The dashboard counts the milestone lines; a line with a
   `<placeholder>` outside a `code` quote is template text and not counted. A
   library new to the ticket: Claude asks before an agent reads its official docs (extra
   tokens), and saves a short note in your second brain, `libraries\`.
3. **build-milestone.** One milestone per session: test first, code, proof, an independent strict
   review, the tick. Then a new session (or `/clear`) for the next one. After the last one, the creator's yes
   closes the ticket. Something in the flow slowed you? `/retro` lists what to change.
   Notes from the review (GOOD TO KNOW) come to you before the tick: you pick which to fix.
   After the last milestone Claude writes the message for the creator in the same session.

The skills keep these rules themselves (no hook checks them): code only with an approved plan and
an open milestone, one milestone per session. A note is any `.md` file, a chart (an `.html` file
directly in `docs/diagrams/`) and a look-up query (a `.sql` file directly in `queries/`). Code and
its tests go in `script/`; `meetings/`, `drafts/` and `data/` stay out of git (clear-ticket, "Folder
layout"). Say "this ticket is done" and Claude closes it at any stage. Something broke after the
close: say `reopen: <what broke>`; Claude adds `## Reopened` under `## Closed`, and the fix is a new
milestone. A new wish is a new ticket with its own folder.

## The second brain

One folder per person, in its own place: `brain_folder=` in `settings.ini` (for example
`Desktop\_2nd_brain`, never inside a git repo). `index.md` plus one folder per category (`apis`,
`servers`, `paths`, `people`, `libraries`, `utils`, `projects`, `completed_projects`, `retro_issues`,
`ui_references`; ask for more). One page per thing, every fact dated, an old fact marked as replaced,
never deleted. Session start gives Claude the index in any folder. Fact pages are saved through one
script, `scripts/brain_save.py` (`add`, `new-page`, `new-category`, `add-name`, `remove`, `move`,
`holds`, `map`, `todo add`, `story save`). A project's own pages (`projects\<NAME>\`) are edited in
place. Each save is logged in `usage.log` (one New York time line each). The write guard refuses a
password or token written into the brain; Claude saves the steps instead. A word the whole team
uses goes in `GLOSSARY.md`, at the top of the brain.

The skill has two more asks: "save what we learned" (the session's new facts as one list, saved
after your yes) and "learn my tools from `<folder>`" (one `utils/` page per script, each fact saved
with `--from-code`, listed first, saved after your yes). A tidy never moves a line: the fact is
added where it belongs and the old line is marked replaced.

The notes about you live on one page, `people/me.md`. A new note goes on it only after your yes,
and after each change Claude shows the whole page as a numbered list: to remove a note, say its
number. `brain_save.py remove` marks that line `(removed <stamp>)`: it stays as history.

`brain_save.py todo add "<text>"` adds one open line to your To do list (`todos.md` at the top of
the brain). Session start shows it.

Have an old notes folder? Say "bring in my old notes folder `<path>`". Claude reads every file,
shows one list (each note and the page it goes to, or "not understood") and writes nothing before
your yes. Notes move into pages; a code file stays where it is and gets a page that says what it
does and where it is. The old folder is never changed or deleted. At the end Claude lists the rules
files, skills and permission lines that still name the old folder, and asks before changing any.

## Bring in a project from outside work_repos

Say "bring in `<folder path>`", with the whole path of the folder. It moves into `work_repos` as it
is, in one move (`bring_in.py` in the app folder, started by `scripts/run_bring_in.py`): every file,
committed or not. Then the ticket start runs for it: the missing starter files and its brain folder,
each only when missing. Claude says the new place and changes nothing else in the folder. It stops,
with nothing moved, when a folder of that name is already in `work_repos` (capitals don't count),
when the name has a space or another sign the brain can't take in a folder name (rename the folder first),
when the project is on the dashboard's Completed tab (click Restore there first), when the folder is on
another drive, when a file in it is open in another program, or when Claude was opened in that
folder. Open Claude in the moved folder next.

### The project already has a folder in work_repos

Example: the ticket folder `ABC-123` in `work_repos` holds only notes, and the code lives outside, in
`old_repo`. A plain move would put the repo next to it: one project, two folders.
So Claude first shows the `work_repos` folders as a numbered list (`run_bring_in.py --list`). Pick
`ABC-123`'s number, and the script joins the two (`--into <number>`), all or nothing:

1. The notes folder steps aside as a backup, outside `work_repos`: `ABC-123_notes_backup`, next to it.
2. The repo moves in under the ticket's name: its git is on top, and the brain folder stays the same.
3. The notes are copied in. A name both folders have, like `CLAUDE.md` or `.claude`: the repo's one
   stays, the other is only in the backup. The script names each one.

If any step fails, everything is put back and the script says why. Say "none of these" for the plain
move. Before you start, close every editor and terminal that is in either folder.

After the join:

- The script's last lines name the notes that now sit in the repo (`requirements.md`, `handoffs/`) and the
  command that moves them into the brain. The ticket's own handoff becomes the brain's `handoff.md`: the
  ticket start writes no starter one when the folder holds an old handoff. Run it in the Work Assistant folder, with `--dry-run` first: it
  prints where each file goes and changes nothing. `python tools/move_to_brain.py "<the folder>" --dry-run`
- If the project shows on the Completed tab, click **Restore**.
- Open Claude in the joined folder. Ask it to compare the backup's `CLAUDE.md` with the one there
  and suggest lines to add.
- The dashboard reads `handoff.md` and the milestone lines in `requirements.md`, in the brain folder.
  If the repo kept its own notes, those two pages are behind. Ask Claude to read the script that runs
  today and tell you in ten plain lines what it does. After your yes, it brings the two pages up to date.

Delete the backup yourself, once you are sure nothing is missing.

## The project summary

After a ticket closes, `/exit`, click ✓ Complete, open Claude in the folder's new place and say
`summarise this project: <name>` (Windows may refuse to move a folder a session is open in). Claude writes its
project summary: what the code does, A to Z, as one short
story in simple words, every branch and special case where the code meets it. The page holds only
that story: `completed_projects\<name>\story.md` in the second brain, in the finished project's
folder. There are two drafts in `_2nd_brain\.drafts\`: `<name>.md` (the story) and
`<name>.notes.md` (the `file:line` list the checker needs). Two fresh agents check them first:
`summary-checker` compares both with the code, `summary-reader` gets only the story file and answers 5
questions from it. At most 2 fix rounds; what is left is shown to you. Then you see the story word for
word and Claude asks your yes in the chat: `yes` = `brain_save.py story save <name>` writes `story.md`
and deletes both drafts. It refuses a story that is not one plain paragraph (no heading, list, file
name or date). "not accurate" = Claude redoes it, checks again and asks again. For an old project with
no ticket, open Claude in work_repos and say "summarise the old repo at `<path>`". A reopened ticket
that closes again gets its story rewritten.

## Messages from the dashboard

From a project on the dashboard you can send Claude a **Note**, a **Blocker** or an **Unblock**. Each
one is a dated line under `## Last update` in the project's `handoff.md` (a Blocker also keeps its
reason in `overview.md`). Session start hands the repo's brain folder in short, so Claude sees it in the
next session started in that repo. More: the app's README.md, "Messages from the dashboard to Claude".

## The glue script

From 0.2.50: `scripts/glue.py` turns a ticket's `script/src` (`main.py`, its modules, `job_kit.py`) into ONE
file, `script/standalone/<folder name>.py` (DEMO-7 -> `demo_7.py`), the file that goes to the server. Nobody
edits it by hand: change src, then glue again. `--check` runs `script/tests` twice, on src and on the glued
file (through `scripts/glue_shim.py`), and shows both counts. A thing it cannot glue (`import <module>`, a
relative import, one name in two modules, a cycle, no `main.py`) is refused in one line, nothing written.
Start it with the Python that runs the ticket's tests (the one with pytest).

```powershell
python $HOME\Desktop\work-assistant\ticket-flow\scripts\glue.py "<ticket folder>" --check
```

The folders come at the plan step, only when the ticket needs them: plan-milestones runs
`scripts/run_ticket_start.py "<ticket folder>" --layout python` (`script/src/` with `job_kit.py`,
`script/standalone/`, `script/tests/` with `test_job_kit.py`, `script/pytest.ini`) or `--layout cold_fusion`
(`script/cold_fusion/`, no glue). A ticket with code straight in `script/` stays as it is.

## Install (Windows PowerShell)

The full steps are in the app's README.md, "Sync with work_repos", "Set it up (once)". In short:

```powershell
cd $HOME\Desktop\work-assistant
claude plugin marketplace add ./
claude plugin install ticket-flow@work-assistant
.venv\Scripts\python check_setup.py
```

The last line checks the install and saves where the app folder is (`ticket-flow-home.txt` in Claude
Code's own folder), so the hooks can find it. Start Claude again afterwards.

The hooks start with the plain command `python`, so `python --version` must work in a new window.

To check that a fresh install has every part (it installs a clone into an empty scratch folder, so your own
setup is not touched):

```powershell
.venv\Scripts\python tools\check_pack.py
```

## Update and remove

After a `git pull` in the app folder:

```powershell
claude plugin update ticket-flow@work-assistant
```

To take it out:

```powershell
claude plugin uninstall ticket-flow@work-assistant
claude plugin marketplace remove work-assistant
```

### Upgrading from work_jira (0.2.14)

The work folder is now called `work_repos`. Old names still work:

- Your old `work_jira_folder=` line in `settings.ini` still works.

To use the new name:

1. Close all Claude Code sessions and the app first.
2. Rename the folder (optional). In PowerShell, from the folder that holds it:
   `Rename-Item work_jira work_repos`
3. In `settings.ini`, change the line to `work_repos_folder=`, then restart the app.
4. Paste the new block from `work_repos_rules.md` into your work folder's `CLAUDE.md`.

Full steps: the app's README.md, "Upgrading from work_jira".

## The four hooks: one door

Every hook runs one script, `scripts/door.py`. The event's name picks the part:

| Event | What runs |
|---|---|
| `SessionStart` | `scripts/session_start.py`: the time, the brain index (the folder map when the index is too long), your To do list, and in a repo its brain folder in short (where the work stands, "Notes behind" when `handoff.md` is older than the newest commit). |
| `PreToolUse` on `Bash`, `PowerShell` | `scripts/guards.py`: no force push, no `git add .` / `-A` / `--all`, no `git commit -a` (name the files). |
| `PreToolUse` on `Write`, `Edit`, `MultiEdit`, `NotebookEdit` | `scripts/guards.py`: no secret-shaped text written into the brain. |

Every other rule is in the skill that needs it. A crash is logged in
`~/.claude/state/ticket-flow-errors.log` and refuses nothing.

The door finds the app folder in two places (`scripts/run_hook.py`):

1. Around the plugin folder. This is the case when Claude Code reads the plugin in place.
2. In `ticket-flow-home.txt`, written by `check_setup.py`. This is the case when Claude Code copied
   the plugin to its own cache.

If it finds nothing, you see one line when Claude starts, and nothing is refused by mistake. The hooks
need only Python's standard library, not the app's `.venv`.

## Credit

The three ticket skills are adapted from [obra/superpowers](https://github.com/obra/superpowers), MIT license
(`LICENSE-superpowers.txt`). The `ui-standards` catalog and search tool come from
[ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), MIT license
(`skills/ui-standards/LICENSE-ui-ux-pro-max.txt`); the mock-up flow borrows a few lines from three MIT skills, each with its licence file there: `ui-designer` of [daymade/claude-code-skills](https://github.com/daymade/claude-code-skills) (`LICENSE-daymade-claude-code-skills.txt`), `mockup-parity` of [grasmash/drupal-claude-skills](https://github.com/grasmash/drupal-claude-skills) (`LICENSE-grasmash-drupal-claude-skills.txt`) and `pixel` of [simota/agent-skills](https://github.com/simota/agent-skills) (`LICENSE-simota-agent-skills.txt`). The `second-brain` skill adapts the "Remember" part of
[mattpocock/skills](https://github.com/mattpocock/skills) (`chief-of-staff`), MIT license
(`LICENSE-mattpocock-skills.txt`); the `handoff` skill uses its line "True then: check the code before acting". The `writing-for-agents` skill is Matt Pocock's `writing-for-agents`
from the same repo, with a few lines of ours, MIT license (`skills/writing-for-agents/LICENSE`).
The `grilling`, `grill-me` and `domain-modeling` skills are Matt Pocock's, from the same repo (commit
dc4eb4d), MIT license (`LICENSE-mattpocock-skills.txt`). Ours: one line in `grilling` (save the word),
and in `domain-modeling` the plain name "decision record" (in the project's brain folder, `decisions/`), where the glossary is, and
no people's names or IDs in it.
The `systematic-debugging`, `tdd` and `research` skills are ours, based on Matt Pocock's `diagnosing-bugs`, `tdd`
and `research` (same repo, commit dc4eb4d, MIT license, `LICENSE-mattpocock-skills.txt`); `systematic-debugging`
also keeps three steps from obra/superpowers (`LICENSE-superpowers.txt`).
The `retro`, `wait-what` and `to-questionnaire` skills are ours, based on Matt Pocock's skills of the same names (same
repo, commit dc4eb4d, MIT license, `LICENSE-mattpocock-skills.txt`). The `caveman` skill is Julius Brussee's
[caveman](https://github.com/JuliusBrussee/caveman) text (commit c5fea1e), less one paragraph, Apache-2.0 license
(`skills/caveman/LICENSE`, `NOTICE`; what we changed: `CHANGES.md`).
The `code-reviewer` agent is ours, plus two parts of Matt Pocock's `code-review` (same repo, commit dc4eb4d, MIT
license, `LICENSE-mattpocock-skills.txt`): the spec check and three of its code smells.
