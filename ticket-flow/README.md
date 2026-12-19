# ticket-flow (Claude Code plugin)

From a vague ticket to a clear, confirmed problem, then milestones built one per session.
One plugin holds the skills, the code reviewer and the hooks, so there is one thing to install.

It belongs to the Work Assistant app and needs its folder: the hook code (`work_repos_hooks.py`)
and `settings.ini` live there, not in the plugin.

| Part | What it does |
|---|---|
| `clear-ticket` (skill) | From a vague ticket to a real issue the creator said yes to. |
| `plan-milestones` (skill) | Cuts the confirmed ticket into milestones, each with a proof. |
| `build-milestone` (skill) | Builds one milestone per session: test, code, proof, review, tick. |
| `flowchart` (skill) | Draws a flowchart as one HTML file that opens in any browser. Works in any project. `scripts/check_chart.py` runs the 7 checks after each chart write. |
| `ui-standards` (skill) | One look for every page: the team look, 3 samples, or a look from its design catalog. A new page starts from one HTML mock-up you approve (pictures you like, in the second brain's `ui_references/`, are its reference for colours, fonts and spacing, never a copy). Then the page is built exactly like it and compared with it (`compare_mockup.py`, with Playwright, 3 fix rounds at most; without Playwright you compare by eye). Laptop width only, unless the project's CLAUDE.md asks for phone. Works in any project. |
| `second-brain` (skill) | Your own folder of lasting facts (`brain_folder=` in settings.ini): saves what you give right away, finds it later. |
| `project-summary` (skill) | At ticket close (or by hand on an old repo): the project's whole story, A to Z, into `completed_projects\` in the second brain. |
| `bring-in-repo` (skill) | Moves a project folder from outside `work_repos` into it, whole. Nothing else. |
| `writing-for-agents` (skill) | How to write files Claude reads: skills, `CLAUDE.md`, rules and agent files. Works in any project. Its `check_labels.py` checks every skill's label (description, name, fields), one line per skill. |
| `grill-me` (skill) | You type `/ticket-flow:grill-me <your plan>`: Claude starts `grilling` on it. |
| `grilling` (skill) | Questions you hard about a plan until nothing is assumed. Each question has a recommended answer; "yes" takes it. Saves each cleared-up word with `domain-modeling`. |
| `domain-modeling` (skill) | Keeps the word list: one `GLOSSARY.md` at the top of the work folder (a repo outside it: its own, only if needed). A hard-to-undo choice can become a decision record in `docs/decisions/`. |
| `systematic-debugging` (skill) | Finds a bug step by step: a failing command first, ranked causes, the fix test first, stop after 3 failed fixes. |
| `tdd` (skill) | How to write a good test, one at a time, before the code. |
| `research` (skill) | A background helper reads a tool's official docs and saves one short note with sources. |
| `retro` (skill) | Looks back at a session: what to change in the setup, worst first, and where each fix goes. At work, plugin findings go to the second brain's `retro_issues\`. Its `skill_runs.py` remembers each skill run and each correction, so a fix needed every time becomes one line in that skill. |
| `wait-what` (skill) | Explains the last message again, in simple words, with one example. A hook hands its steps when you type `?` or "I don't understand". |
| `to-questionnaire` (skill) | Writes a question sheet for the one person who can answer what you cannot. |
| `caveman` (skill) | Very short answers, every technical fact kept, until "normal mode". |
| `handoff` (skill) | The project's handoff, `handoffs/HANDOFF.md`: tick boxes that carry the work from one session to the next (from 0.2.28; every repo from 0.3.0). |
| `doctor_due.py` (script) | Reminds you, once a day at most, when a setup checkup (`/doctor`) is due: 30 days after the last one, or sooner when skills, hooks, plugins or settings changed. `done` records a checkup, `diff` shows what is new in the newest report. |
| `summary-checker` (agent) | Read-only. Checks a project summary against the code: wrong sentences, missing branches. |
| `summary-reader` (agent) | Reads only the summary and answers questions from it, to show what is unclear. |
| `code-reviewer` (agent) | Strict and read-only. Reviews each code milestone before it is ticked. Sorts what it finds into "must fix" (holds the tick) and "good to know" (you pick). Checks the code against `requirements.md`, the line quoted; three code smells are "good to know" only. |
| the hooks | Dashboard sync, the next step at session start, the gate, the end-of-milestone checklist, your dashboard messages (Note, Blocker, Unblock), the second brain (makes it, hands Claude its index, keeps secrets out, checks the index), the project summary reminder, and in every folder: the `/doctor` reminder, the skill label check after a `SKILL.md` edit, and each skill run logged (with the new guards on, Claude records each run as clean or a correction before it stops). |
| `plain-short` (output style) | Optional. Plain, simple English and short replies. Pick it with `/output-style` -> `ticket-flow:plain-short`; it is never switched on for you. |

## The flow

1. **clear-ticket.** A script sets the folder up first (`scripts/run_ticket_start.py`: the starter
   files, the folders, the project's page in your second brain, `projects\`; only what is missing).
   You answer four questions (the pillars: the pain, the fog words, the stakes, the smallest
   first version). Then Claude grills you: team defaults and its own checks in one numbered
   message, a recommended answer on each, "yes" takes all. "I don't know" is fine: every guess
   and unknown goes to the ticket's creator, as a real question where a wrong guess does harm or
   changes what is built, and the rest as one list "I will assume these unless you say no". Two
   messages to the creator: the questions first, the contract only after the answers. No plan
   until the creator says a clear yes. A word the answers settle goes in the team's word list,
   `work_repos\GLOSSARY.md` (the domain-modeling skill writes it). Two hooks check
   `requirements.md`: its Status line and headings, and a "Confirmed" needs the creator's yes
   written under it (only logged in a folder whose `.claude/gates.json` says `"new_guards": "off"`).
2. **plan-milestones.** The confirmed ticket is cut into milestones. You approve the plan. The
   dashboard card counts the milestone lines; a line with a `<placeholder>` outside a `code` quote is
   template text and not counted. A
   library new to the ticket: Claude asks before an agent reads its official docs (extra
   tokens), and saves a short note in your second brain, `libraries\`.
3. **build-milestone.** One milestone per session: test first, code, proof, an independent strict
   review, the tick. Then a new session (or `/clear`) for the next one. After the last one, the creator's yes
   closes the ticket. Something in the flow slowed you? `/retro` lists what to change.
   Notes from the review (GOOD TO KNOW) come to you before the tick: you pick which to fix.
   After the last milestone Claude writes the message for the creator in the same session.

## The gate

Inside a ticket folder (a folder under `work_repos_folder=` from `settings.ini`), a hook checks every
file Claude is about to write:

| Where the ticket stands | Claude can write |
|---|---|
| The creator has not said yes | notes only |
| The creator said yes, no approved plan yet | notes and `PLAN.md` |
| Approved plan with an open milestone | everything |
| A milestone was ticked in this session | notes only, until a new session (or `/clear`) |
| Every milestone is ticked | notes and `PLAN.md` (new code needs a new milestone first) |
| The ticket is closed | notes only, reading is always fine (a fault: say `reopen: <what broke>`; a new wish is a new ticket, with its own folder) |

A note is any `.md` file except `PLAN.md`, `.gitignore`, a chart (an `.html` file directly in
`docs/diagrams/`) and a look-up query (a `.sql` file directly in `queries/`). Code and its tests
go in `script/`; `meetings/`, `drafts/` and `data/` stay out of git (clear-ticket, "Folder
layout"), and so does the handoff (from 0.2.28); a hook adds those lines to an older `.gitignore`. An old ticket with code in its top folder
gets one offer of a Tidy milestone. Say "this ticket is done" and Claude
closes it at any stage. Something broke after the close: say `reopen: <what broke>`; Claude adds
`## Reopened` under `## Closed`, and the fix is a new milestone. A new wish is a new ticket with
its own folder.
From 0.2.48 a `reopen:` prompt gets 3 parts from the prompt hook (the Status line, the newest
`## Reopened` part, the project's brain page; from 0.2.51 only in a ticket folder right under the work
folder), and the gate checks a plan: the milestone line's shape,
no `TBD` in `PLAN.md`, and on a `RISKY:` ticket a dry run, `Undo:` steps (a line under the milestone that
makes the real change, not the dry run) and a `Change approved by:`
line before `Plan approved by`. These refuse unless the ticket's `.claude/gates.json` says
`"new_guards": "off"`; there they log WOULD-BLOCK. Limits, and what to do when a write is stopped:
the app's README.md, "The gate: no code before the yes".

## The second brain

One folder per person, in its own place: `brain_folder=` in `settings.ini` (for example
`Desktop\_2nd_brain`, never inside a git repo). `index.md` plus one folder per category (`apis`,
`servers`, `paths`, `people`, `libraries`, `utils`, `projects`, `completed_projects`, `retro_issues`,
`ui_references`; ask for more). One page per thing, every fact dated, an old fact marked as replaced,
never deleted. A hook makes the folder at the first session and gives Claude the index at every
session start, in any folder. An old brain gets the new folders added. A page you name in a message
(its index line's names, like `- [RRH | 5517](projects/rrh.md): ...`) is handed to Claude once per
session (again after a compact), up to 4,000 characters. Saves go through one script,
`scripts/brain_save.py` (`add`, `new-page`, `new-category`, `add-name`), from 0.2.17. Each page
handed and each save is logged in `usage.log` (one New York time line each). From 0.2.18 Claude
writes the brain only through the script: a Write or Edit on a brain file, or a shell command that
names the brain folder, is refused (from 0.3.0 everywhere, also outside any project; only logged as
`WOULD-BLOCK` where `.claude/gates.json` has `"new_guards": "off"`). A fact saved with `--from-code <file>` keeps the file's full path: when
its page is handed and that file is gone or changed since, Claude is told to read it and fix the fact. A long paste
gets a reminder to save a lasting fact right away (`Saved: ...`). The gate stops a password or
token written into it; Claude saves the steps instead. After each edit in it, a hook checks that
`index.md` and the folders match. A word the whole team uses goes in `GLOSSARY.md`, not here.

From 0.2.19 the skill (and `IMPORT.md`) saves only with `brain_save.py`, and has two more asks:
"save what we learned" (the session's new facts as one list, saved after your yes) and "learn my
tools from `<folder>`" (one `utils/` page per script, each fact saved with `--from-code`, listed
first, saved after your yes). A tidy never moves a line: the fact is added where it belongs and the
old line is marked replaced.

From 0.2.20 the notes about you live on one page, `people/me.md`. Session start hands it first of
all (ahead of a ticket's own text too), inside the hook's 10,000-character limit; a page too big for
its share becomes one "read this page first" line. A new note goes on it only after your yes, and
after each change Claude shows the whole page as a numbered list: to remove a note, say its number.
`brain_save.py remove` marks that line `(removed <stamp>)`: it stays as history, and lines marked
removed or replaced are never handed.

From 0.2.21 skills write summaries, library notes and screenshots themselves: the brain guard
lets `completed_projects/`, `libraries/`, `ui_references/` and `.drafts/` through (their index lines still
go through `brain_save.py new-page`). From 0.2.54 the summary page goes through `brain_save.py story save` and
a library note through `brain_save.py add ... --under "<section>"` (each line dated, kept in its `##` section);
the skills write only the drafts and screenshots themselves. Marks inside quotes no longer split a command for the guard.
From 0.2.55 the brain guard refuses a Write, Edit or shell write into `completed_projects/` and `libraries/` too:
only `ui_references/` and `.drafts/` stay open to the skills.

From 0.2.22 a ticket folder keeps where the work stands in `handoffs/HANDOFF.md` (tick boxes under
`## Next up`), and the pasted ticket at the end of `requirements.md`. The hooks and skills name these files;
an older folder with `tracking_log.md` and `ticket.md` still works, and `tools/convert_ticket_folder.py`
turns it into the new shape.

Have an old notes folder? Say "bring in my old notes folder `<path>`". Claude reads every file,
shows one list (each note and the page it goes to, or "not understood") and writes nothing before
your yes. Notes move into pages; a code file stays where it is and gets a page that says what it
does and where it is. The old folder is never changed or deleted. At the end Claude lists the rules
files, skills and permission lines that still name the old folder, and asks before changing any.

## Bring in a project from outside work_repos

Say "bring in `<folder path>`", with the whole path of the folder. It moves into `work_repos` as it
is, in one move (`bring_in.py` in the app folder, started by `scripts/run_bring_in.py`): every file,
committed or not. Claude says the new place and reads or changes nothing in the folder. It stops,
with nothing moved, when a folder of that name is already in `work_repos` (capitals don't count),
when its card is on the dashboard's Completed tab (click Restore there first), when the folder is on
another drive, when a file in it is open in another program, or when Claude was opened in that
folder. Open Claude
in the moved folder next: the hooks treat it like any other project folder.

### The project already has a folder in work_repos

Example: the ticket folder `ABC-123` in `work_repos` holds only notes, and the code lives outside, in
`old_repo`. A plain move would put the repo next to it: one project, two folders, two dashboard cards.
So Claude first shows the `work_repos` folders as a numbered list (`run_bring_in.py --list`). Pick
`ABC-123`'s number, and the script joins the two (`--into <number>`), all or nothing:

1. The notes folder steps aside as a backup, outside `work_repos`: `ABC-123_notes_backup`, next to it.
2. The repo moves in under the ticket's name: its git is on top, and the card stays the same card.
3. The notes are copied in. A name both folders have, like `CLAUDE.md` or `.claude`: the repo's one
   stays, the other is only in the backup. The script names each one.

If any step fails, everything is put back and the script says why. Say "none of these" for the plain
move. Before you start, close every editor and terminal that is in either folder.

After the join:

- If the card shows on the Completed tab, click **Restore**.
- Open Claude in the joined folder. Ask it to compare the backup's `CLAUDE.md` with the one there
  and suggest lines to add.
- The card reads `handoffs/HANDOFF.md` and the milestone lines in `requirements.md`. If the repo kept
  its own notes, those two files are behind. Ask Claude to read the script that runs today and tell
  you in ten plain lines what it does. After your yes, it brings the two files up to date.

Delete the backup yourself, once you are sure nothing is missing.

From 0.2.44 two guards keep the move in one piece, unless the session's project says `"new_guards": "off"` in
`.claude/gates.json` (logged as `WOULD-BLOCK` there): a shell move or copy of a folder from outside
`work_repos` into it (`mv`, `cp`, `robocopy`, or the PowerShell move and copy) is refused, and after a bring-in,
an edit inside the folder brought in is refused for the rest of that session ("Open Claude in that folder
to start work on it"). The bring-in script's own run passes. `scripts/gates/gate_bring_in.py`.

## The project summary

When a ticket closes, Claude writes its project summary: what the code does, A to Z, as one short
story in simple words, every branch and special case where the code meets it. The page holds only
that story. One page per project in `completed_projects\` of the second brain, plus its `index.md`
line. From 0.2.54 there are two drafts in `_2nd_brain\.drafts\`: `<name>.md` (the story) and
`<name>.notes.md` (the `file:line` list the checker needs). Two fresh agents check them first:
`summary-checker` compares both with the code, `summary-reader` gets only the story file and answers 5
questions from it. At most 2 fix rounds; what is left is shown to you. Then `brain_save.py story ask`
runs two checks (both agents stopped in this session after the drafts last changed, as the hooks recorded it in
`~/.claude/state/helper-checks.json`; from 0.2.55 a stop in another window does not count; the story is one plain paragraph: no heading, list, file name or
date) and asks your yes. You see the story word for word: `yes` = `brain_save.py story save` writes the
page and its index line and deletes both drafts (check 3: they are gone); "not accurate" = Claude redoes
it, checks again and asks again. A refusal names the check that failed. A closed
ticket without its page gets a reminder from the Stop hook, once per session, also for tickets
closed before 0.2.6. No reminder while the summary is being written (its draft in
`_2nd_brain\.drafts\` changed in the last hour; an older draft was left behind, so it reminds again). For an old project with no ticket, open Claude in work_repos and say
"summarise the old repo at `<path>`". A reopened ticket that closes again gets its page rewritten.
A summary of the same name already there in any other case: Claude asks "same project?" (yes =
rewrite it, no = a new name).

## Messages from the dashboard

From a project's card on the dashboard you can send Claude a **Note**, a **Blocker** or an **Unblock**.
The hooks hand it over; no skill is needed.

| When | What the hooks do |
|---|---|
| A session starts in the ticket folder, or you send your next message | The message is handed to Claude. The card shows "seen by Claude" and the date. |
| Claude's reply ends and the message's words are not in `handoffs/HANDOFF.md` | Claude is reminded once to write the message into the handoff. |
| The next session starts and the words are still not there | The message is handed over again. |
| Every session start while your blocker is on | Claude is told the blocker is still on. |

The how-to for each kind travels with the message (0.2.27): `work_repos_rules.md` no longer holds it.
Claude writes each message into `handoffs/HANDOFF.md` as one dated line. A note is answered with one line:
`Got your dashboard note: <your text>. Written to the log.` A blocker makes Claude ask once: stop,
or work on what the blocker does not touch? Only your Unblock lifts it. The gate stays as it is:
Claude can write `handoffs/HANDOFF.md` wherever the ticket stands.

More, and the limits: the app's README.md, "Messages from the dashboard to Claude".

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

## The status line

From 0.2.23: `scripts/statusline.py`, Python only, so Windows runs it too (no bash, no jq).
It shows model, folder, Git branch and context %. In a project with `.claude/gates.json` (unless it has
`"new_guards": "off"`), it adds a blinking dot and `NOT SAVED: type done` until the session's close has finished
(the close writes `state/saved/<session id>` in Claude Code's own folder).
Turn it on in `~/.claude/settings.json` (path written with `/`; on a Mac `python3`):

```json
"statusLine": {
  "type": "command",
  "command": "python C:/Users/YOUR-NAME/Desktop/work-assistant/ticket-flow/scripts/statusline.py",
  "refreshInterval": 1
}
```

## Rules handed at the moment (lazy loading)

From 0.2.33: the hooks hand a rule text when it is needed, not at every session start
(`scripts/gates/gate_hand.py`). Each text lives in its skill, as `at-<moment>.md`:

| Moment | How | Text |
|---|---|---|
| A test file is written | the first try is refused with the text, the second goes through | `build-milestone/at-test-file.md` |
| A page file (`.html`, `.css`, `.js`, ...) is written | refused once | `ui-standards/at-page-file.md` |
| `PLAN.md` is written | refused once | `plan-milestones/at-plan.md` |
| `requirements.md` is written | refused once | `clear-ticket/at-requirements.md` |
| A code review came back | handed with the next event | `build-milestone/at-reviewer-back.md` |
| A session starts in a new ticket folder | handed at the start | `clear-ticket/at-new-folder.md` |
| You type "ticket done" or `reopen: ...` | handed with your message | `build-milestone/at-ticket-done.md`, `plan-milestones/at-reopen.md` |

Each text once per session (again after `/compact`), 2,000 characters at most. Not where `.claude/gates.json`
says `"new_guards": "off"`: there `.claude/state/gates.log` gets a `WOULD-HAND` line.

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
- Old dashboard cards (`source: work_jira`) still work.

To use the new name:

1. Close all Claude Code sessions and the app first.
2. Rename the folder (optional). In PowerShell, from the folder that holds it:
   `Rename-Item work_jira work_repos`
3. In `settings.ini`, change the line to `work_repos_folder=`, then restart the app.
4. Paste the new block from `work_repos_rules.md` into your work folder's `CLAUDE.md`.

Full steps: the app's README.md, "Upgrading from work_jira".

## How the hooks run: one door

Every hook runs one script, `scripts/door.py` (since 0.2.12). One Python start per event: the door
reads what Claude Code sends once, then runs two halves in that same Python:

1. **The ticket half:** `work_repos_hooks.py` in the app folder (the gate, the dashboard sync, the
   milestone guard, the dashboard messages).
2. **The project checks:** `scripts/gates/`. The old checks (test first, proof, one milestone) run only in a
   folder with `.claude/gates.json`. `"mode": "watch"` only logs, to `.claude/state/gates.log`.
   The newer guards refuse everywhere from 0.3.0, in watch mode too. To make them only log in one project,
   put `"new_guards": "off"` in its `.claude/gates.json`. A `gates.json` that can't be read keeps them
   logging only. In a folder with no `gates.json` every newer guard runs too (0.3.1): git, handoff, bring-in,
   page and brain guards, the rule texts, the skill-runs check at Stop. Paths count from the folder's git top.
   The on/off switch and the log are the ones of the project the session started in; a session started outside
   any project uses Claude Code's own folder (log: `~/.claude/state/gates.log`). So an edit to `~/.claude` texts
   (`CLAUDE.md`, rules, skills, agents) meets them too. A page outside any git repo (an explain page) passes.
   The first newer guard (0.2.13): an edit to a `SKILL.md`, a `CLAUDE.md`, or an `.md` in a
   `skills`, `rules` or `agents` folder waits until the `writing-for-agents` skill has run in that
   session. Once per session is enough.
   From 0.2.28 the handoff guard: `handoffs/HANDOFF.md` and `handoffs/HANDOFF-new.md` only in the agreed
   shape (every heading in order, tick boxes under `## Next up`, dated `## Last update` lines, no login);
   no other file in `handoffs/`, no `HANDOFF*.md` anywhere else, and only `scripts/swap_handoff.py`
   moves a handoff into `COMPLETED_HANDOFFS/`, after your yes (`scripts/his_yes.py`: a `yes` you typed
   after the question, counted once). Like every newer guard, it refuses unless the repo's gates.json says
   `"new_guards": "off"`. In every folder: after a Write of the handoff, a hook stamps the real time and
   adds the handoff files to the folder's `.gitignore` (it never makes one); no skill adds the handoff to git.
   From 0.2.29 start and close in a repo: session start shows the handoff's `This session:` line and its open
   boxes (in any repo that has one), and the whole start text is at most 10,000 characters (the start-up note
   slot first; a part that does not fit becomes "read <file> yourself"). Unless gates.json says `"new_guards": "off"`: no handoff =
   Claude offers 3-5 boxes; the last tick hands Claude the close (new facts for your yes, `HANDOFF-new.md`, the swap
   after your yes, or "Is <name> finished?"); typing `done` closes early (Now working on + a dated Last update
   line; the handoff stays while a box is open); Stop sends Claude back once while the close is unfinished; a
   finished close writes `~/.claude/state/saved/<session id>`, which clears the status line's NOT SAVED.
   From 0.3.4 that first slot holds the start-up note, `startup-note.md` (the plugin's one copy): the 9 agreed
   rules for every session, plus "a milestone with an approved plan is built after your ok, no second plan". It
   comes first at every session start, in every folder; a missing note is logged and the session still starts.
   Also from 0.3.4: your `quick fix` (the whole message, marked as typed by a person) opens the ticket gate for
   that session, as it opens the milestone checks, with one `NOTED quick-fix` line in `gates.log`. Another
   session, or a `quick fix` Claude typed, opens nothing; the requirements.md and PLAN.md guards still judge.
   It needs no `.claude/gates.json` (0.3.4 fix round): with none, the line goes to `~/.claude/state/gates.log`
   and names the ticket folder; a state file that is locked keeps the gate shut.
   From 0.2.30 the swap (and `finish`) first syncs the project's dashboard card from the old handoff, so its
   Last update lines reach the card's History; a card that can't be written (note.md open elsewhere) = nothing moved.
   From 0.2.32 that refusal keeps your `yes`: close note.md and Claude runs the swap again, no new ask.
   From 0.2.31 outside a repo (with the brain folder there): session start lists the brain's OPEN ITEMS topics;
   `done` on a new talk asks "Should I add this to the OPEN ITEMS?" (yes = `brain_save.py open-item add` + the
   topic's handoff in `O.I._HANDOFFS/`, no = nothing); a resumed topic's last tick asks "Is <topic> finished?"
   (yes = `open-item close`). The yes is his, typed in that session (`his_yes.py`, kept in
   `~/.claude/state/yes-outside.json`). Only brain_save.py writes `OPEN_ITEMS.md`; a topic's handoff must have the
   handoff shape; an `OPEN_ITEMS.md` in a repo is refused (`open-items-place`, switched). Stop sends Claude back
   once while the close is unfinished, and a finished close writes the saved mark (the status line's NOT SAVED).
   Since 0.2.15 the checks also see `MultiEdit`, and the reviewer by either name (`code-reviewer`
   or `ticket-flow:code-reviewer`). Their texts say "the user", never a name.
   The git guards (0.2.34, `gates/gate_git.py`), on Claude's shell commands: no force-push in any
   repo; no `git add .` / `-A` / `--all` / `*` and no `git commit -a` (name the files). The `Git:` line
   at the top of the project's `CLAUDE.md` says the rest: `Git: main, no push` or `Git: branch, push`.
   `no push`, or no line, refuses `git push`; `main` lets Claude edit code on main with a milestone open.
   No line: at session start Claude asks you which (from 0.3.3 also in a git repo with no gates.json; the
   push refusal then says to ask you). Claude writes or changes that line only after you
   typed the pick yourself (`main, no push` or `branch, push`), and only as you typed it.
   The test guards (0.2.34): from 0.3.7 Claude's `git commit` no longer runs `tests/e2e`: those run by hand,
   only before shipping. From 0.3.8 the `build-milestone` and `tdd` skills run only the milestone's test files
   after each test and each repair (from 0.3.9 also after a bug fix): the whole suite runs once before the
   review and once before the tick.
   The hook fires before the command runs, so what an earlier `git add` or `git rm` in the
   same command names counts as staged (0.2.36). A shell delete of a test file (`rm`, `git rm`, `del`, `erase`, `Remove-Item`, `ri`), or a
   commit that deletes one, is refused; your own hand-typed commit only logs it. Claude never edits
   `.claude/gates.json` and never runs `scripts/set_test_command.py`: with no test command set, Claude
   reads the repo and gives you one line to type, `python <plugin>/scripts/set_test_command.py "<command>"`.
   Since 0.2.52 (setup rethink M18), also behind the switch (on unless `"new_guards": "off"`, from 0.3.0):
   - `gate_review.py`: no tick while `review-notes.md` holds a finding under "No answer yet" or
     "Open"; after 2 repair checks no reviewer starts (`Agent` or `Task`) until the user types
     `another round` (one per time typed); "Repair checks so far" never goes down, and a block with a
     count keeps its number (a Tidy stops and asks first).
   - `gate_laptop.py`: `machine=work|personal` in the app's `settings.ini` (missing = work).
     Personal: a `.py` file importing `loguru`, `structlog`, `logbook`, `logzero` or `eliot` is
     refused. Work: a file in a ticket-flow plugin folder is never edited (findings go to the
     brain's `retro_issues/`). The logging rules for that laptop are handed at the first `.py` write
     (`skills/build-milestone/at-python-*.md`).
   - `gate_words.py`: a typed `?`, `??` or "don't understand" (loosely spelled) hands the steps of
     `skills/wait-what/SKILL.md`, every time; a `GLOSSARY.md` with a web address or a login is
     refused (the work folder's top `GLOSSARY.md` too, by the ticket the session started in); a new file
     in `docs/decisions/` hands `skills/domain-modeling/at-new-decision.md`.
   These texts are rows in `gate_hand.py`'s table, as the 0.2.33 ones: handed only where the switch
   is on; elsewhere `gates.log` gets a `WOULD-HAND` line.

   The chart guard (0.2.54, `gates/gate_chart.py`): before a Write or Edit of an `.html` file under
   `docs/diagrams/`, the flowchart skill's 7 checks (`skills/flowchart/scripts/check_chart.py`) run on the text
   the edit would leave; each failure names its box or arrow. Switched like every newer guard. A chart is
   skipped by the "ui-standards ran" check: the flowchart skill gives it its own look. On SubagentStop the door
   records a `summary-checker` or `summary-reader` that stopped (`scripts/helper_checks.py`), for
   `brain_save.py story`'s check 1.

   The page guards (0.2.39, `gates/gate_ui.py`): when `ui-standards` loads (the Skill tool, or typed), Claude
   gets the picture names in the brain's `ui_references/` (png, jpg, jpeg, webp) and whether they changed since
   the last time; none = the line for you, "No pictures in ui_references/: add some, or say go on without".
   Switched like every newer guard: a page edit before `ui-standards` ran (in block mode as before, too); a new
   colour that is not hex inside `:root` (judged before the edit, on the lines it adds; chart code in
   `<script>` and `docs/diagrams/` skipped); a Write of a new `.html` page with no approved mock-up
   `design-system/mockup-<page>.html` (`skills/ui-standards/scripts/mockup_yes.py ask` asks, your typed `yes`
   approves it as it is then) unless you typed `no mock-up for this one` this session. Skipped by the mock-up
   guard: `design-system/`, everything under `docs/`, pages outside the project, non-`.html` files, a page
   already in git or on disk.

A crash in one half is logged in `~/.claude/state/ticket-flow-errors.log`, refuses nothing, and the
other half still runs. Two answers become one: a refusal from either half is one "deny" with both reasons.

**Off switch:** while a file named `ticket-flow-OFF` sits in your Claude Code folder (`~/.claude`,
or the folder `CLAUDE_CONFIG_DIR` names), the door does nothing at all. The checks keep their skill
marks and error log in that same folder (since 0.2.15). Delete the file to turn the hooks back on.

The door finds the app folder in two places (`scripts/run_hook.py`):

1. Around the plugin folder. This is the case when Claude Code reads the plugin in place.
2. In `ticket-flow-home.txt`, written by `check_setup.py`. This is the case when Claude Code copied
   the plugin to its own cache.

If it finds nothing, you see one line when Claude starts, and the ticket half does nothing: it never
stops Claude by mistake. The hooks need only Python's standard library, not the app's `.venv`.

`SessionEnd` is back (0.2.12) for the project checks only. Before 0.2.9 it started two Pythons and
Claude Code cut it off after 1.5 seconds on a slow laptop ("Hook cancelled"). Now it starts one.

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
and in `domain-modeling` the plain name "decision record" (`docs/decisions/`), where the glossary is, and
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
