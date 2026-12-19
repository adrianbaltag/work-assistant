# Work Assistant

**New here? Start with [INSTALL.md](INSTALL.md).**

A small web page that runs on your own laptop and shows your work projects in one place:

- **Dashboard** of every project, critical ones first, with tabs for Critical, Pending, Gone quiet and Completed.
- **Project cards** where you edit the notes, fields and files of a project (nothing is ever deleted: it goes to an archive folder).
- **Ask Claude** about one project, or about all of them ("What should I work on this morning?").
  Claude can *suggest* changes; nothing is saved until you click Approve.
- **Slack button** (optional) that glows when you have unread mentions or direct messages.

Everything stays on your laptop. The page is only reachable from your own computer (http://127.0.0.1:5050).

The commands below are for **Windows PowerShell** (the work laptop). A short Mac section is at the end.

---

## How it works

### One folder per project

The app doesn't have a database. Your projects are ordinary folders and text files on your laptop,
all inside **one projects folder** (you choose where, in `settings.ini`). For example:

```
Desktop\projects\                  <- the projects folder (projects_folder= in settings.ini)
├── NET5G-42\                      <- one project. The folder name is the project's ID.
│   ├── note.md                    <- the project's note: fields + your notes + history
│   ├── sessions\                  <- dated work summaries, e.g. 2026-10-21.md
│   └── raw\                       <- source material: emails, transcripts, screenshots, logs
├── NET5G-57\
├── my_idea\                       <- IDs don't have to be Jira tickets
├── _archive\                      <- archived projects (made by the app)
└── todos.md                       <- the To do page's list (made by the app on your first todo)
```

A folder counts as a project when it has a `note.md` inside. You can open and edit all of these
files with any editor (Notepad, VS Code, Claude Code) as well as in the app. The app re-reads them
every time you open the page or a card, so it always shows what's on disk.

### What's in note.md

The top of the file is a block of **fields** between two `---` lines. Below it are your own notes,
and at the bottom a **History** list, newest first:

```
---
title: Fix the RAN alarms
status: active
priority: critical
working_on: test the new alarm filter
next: ask the vendor for the new firmware
blocked_by: waiting on lab access
jira: NET5G-42
folder: C:\work_repos\NET5G-42
tags: alarms, ran
---

## Goal
Stop the false alarms on the north sites.

## History
- 2026-10-21 · you · vendor says firmware ships Friday
- 2026-10-18 · you · started
```

| Field | What it means |
|---|---|
| `title` | The project's name on the dashboard. |
| `status` | `active` (working on it), `pending` (waiting on something) or `idea` (not started). Finished = **✓ Complete** on its dashboard row. |
| `priority` | `critical`, `high` or `normal`. **Only you set it**: Claude never changes it. |
| `working_on` | What you're doing right now. |
| `next` | Your next step, after that. |
| `blocked_by` | What you're waiting for, if anything. |
| `jira` | The Jira ticket ID, like `NET5G-42`. Used by the **Open in Jira** button. |
| `folder` | Where the project's code or scripts live, for example your `work_repos` folder. Information only: the app never opens or changes it. |
| `tags` | Any words that help you find it. |

### How it fits with Jira

The app doesn't connect to Jira or copy anything from it. The link is only the ticket ID:

- When you make a project with **+ New project** and give it an ID that looks like a Jira ticket
  (`NET5G-42`), the app names the folder `NET5G-42` and fills the `jira:` field for you.
  An ID like `my_idea` or `phase-2` is fine too; its `jira:` field just starts empty.
- On each card, **Open in Jira** opens that ticket in your browser, using `jira_url=` from
  `settings.ini` (see Part 1, Step 3).
- Your code stays where it is (for example in `work_repos`). Write its path in the `folder:` field
  so you can find it from the card.
- If you set `work_repos_folder=`, cards can follow your work folders by themselves.
  See [Sync with work_repos](#sync-with-work_repos-optional).

### The dashboard

- **Tabs:** All open · Critical · Pending · Gone quiet · Completed. "Gone quiet" = nothing in the project's
  folder changed for 7 days or more (ideas never go quiet).
- **The end of each row:** a grey **In progress** while the project's ticket is still open, a green
  **✓ Complete** once Claude has closed it (`## Closed` in `requirements.md`; a later `## Reopened`
  makes it grey again). A card with no ticket
  folder, a ticket folder with no `requirements.md` yet, or a ticket started before ticket-flow
  always shows **✓ Complete**: you decide.
  Every click asks "Move to Completed?" first. The card leaves the dashboard, and a ticket's work
  folder moves from `work_repos` to your folder for completed projects (both move, or neither does).
  Its page in your second brain (`projects\<ticket>.md`) moves to `completed_projects\` with its
  `index.md` line and gets a dated line with the new folder; **Restore** moves it back. No page: nothing moves.
  A page open in another program: the card still moves, and a note says to move the page by hand.
  The line under the title counts the closed tickets waiting: "N ready to complete".
- **Folder for completed projects:** the first time, the pop-up asks where it is (it starts with
  `Documents\PROD_SCRIPTS\` and makes it if it is missing). It must be inside your user folder (or on work_repos's drive, if
  work_repos is on another drive). The app
  puts a small hidden file in it (`.work-assistant-completed`) and finds it by that file from then on,
  so you can move the folder later. Delete that file to be asked again. A name already taken there
  gets the date added. If a program has a file open in the folder (VS Code, Claude Code, Excel), nothing
  moves: close it and click again.
  A ticket you dropped: tell Claude "this ticket is done" so it closes it, at any stage.
- **Completed tab:** name, finished date and how it ended (Ticket closed, Completed, Moved to prod).
  The search box works there. **Restore** puts a card back on the dashboard and its folder back in
  `work_repos` under its own name. It never overwrites a folder already there. If the folder is gone,
  only the card comes back (and a note says so). If the ticket is still closed, a note above the
  list says how to reopen it; it stays until you close it with its X.
- **Order:** critical projects first, then the ones untouched the longest.
- **Click a project** to open its card. There you can edit the fields, the full note.md,
  the files in `sessions\` and `raw\` (new, edit, rename, upload, paste),
  open the notes folder, open the Jira ticket, and **Ask Claude** about this project.
- **One box at the top of every card,** with three buttons. **Note** adds a History line.
  **Blocker** marks the project as blocked by you, with your reason. **Unblock** clears it
  (it shows only while your blocker is on). A sent message can't be edited.
- **Two blockers.** A project shows as pending while either blocker is on: yours (tag `you`)
  or the tracking log's PENDING (tag `log`). It is active again only when both are gone.
  Your blocker is its own line in note.md (`my_blocker:`); the sync never touches it.
- **A project that follows a Claude project folder:** Claude also gets your message
  (see "Messages from the dashboard to Claude"). Status, Working on, Next step and Blocked by
  are shown as text under *Filled in by Claude's files*: change them in `handoffs/HANDOFF.md` or
  `requirements.md`. **Save changes** only writes the boxes you changed.
- **Nothing is ever deleted.** A deleted file moves to the card's own `archive\` folder (put it
  back by hand there). A completed project moves to `projects\_archive\`; **Restore** on the
  Completed tab puts it back.
- If a file changed on disk while you were editing it in the app (for example Claude Code saved it),
  the app warns you instead of overwriting it.

### To do

A short list for things that aren't a project: add, tick off, flag as high, edit, delete,
**Clear done**. High ones sit on top; the sidebar shows how many are open (red when one is high).
The list lives in `todos.md` in your projects folder, one line per todo (`- [ ] words`, `- [x]` = done,
`(high)` after the box = high). You can edit it by hand, but the page rewrites the whole file on each
change: lines that aren't todos are dropped (near misses like `* [ ] words` still count). If the list changed in another browser tab, a change from
the old tab saves nothing: the page says so and shows the fresh list.

### Ask Claude

Claude reads the project's files (note.md, sessions, raw) and answers your question. For a work project
it also reads `requirements.md` and `handoffs/HANDOFF.md` from its work_repos folder (an older folder: `ticket.md`
and `tracking_log.md`). In a project card
it can also **suggest** changes (fields, a History line, a session note). You see them first;
nothing is saved until you click **Approve**. The **Ask Claude** page asks about all your open
projects at once (answers only, no changes).

---

## Part 1: Install (once)

### What you need

- **Python 3.10 or newer.** Check by typing `python --version` in PowerShell.
- **Git.** Check with `git --version`.
- The **VPN** on, if you are not in the office.

### Step 1: Download the app

Open **PowerShell** (Start menu, type "PowerShell") and run these two lines:

```powershell
cd $HOME\Desktop
git clone https://github.com/adrianbaltag/work-assistant.git
```

You now have a folder `work-assistant` on your Desktop.

### Step 2: Make the app's own Python box and install its packages

```powershell
cd $HOME\Desktop\work-assistant
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

- The first line moves into the app folder.
- The second line makes `.venv`, a private copy of Python just for this app, so the packages
  below don't mix with anything else on your laptop.
- The third line installs the packages the app needs (Flask, the Claude library and the Slack library).

If `python` is not found, try `py` instead of `python` in the second line.

> Why `.venv\Scripts\python` and not "activate the venv"? Activating needs a PowerShell
> permission that is often switched off on work laptops. Calling the venv's Python directly
> always works.

### Step 3: Make your settings file

```powershell
copy settings.ini.example settings.ini
notepad settings.ini
```

Notepad opens. Each line explains itself. The two you must change:

- `projects_folder=`: the folder that holds your projects, one sub-folder per project.
  For example `C:\Users\YOUR-NAME\Desktop\projects`. Make the folder if it doesn't exist yet;
  the app's **+ New project** button fills it.
- `jira_url=`: the start of your Jira address, the part before `/browse/`.
  To find it, open any ticket in Jira and look at the browser's address bar, for example
  `https://jira.yourcompany.com/browse/ABC-123`. Copy only the part before `/browse/`:

  ```
  jira_url=https://jira.yourcompany.com
  ```

  The app uses it for the **Open in Jira** button on each project card: it adds `/browse/` and the
  ticket ID from the card's **Jira** field. So a card whose Jira field says `ABC-123` opens
  `https://jira.yourcompany.com/browse/ABC-123`. Leave `jira_url=` empty and the button stays off.

Optional: `work_repos_folder=` is the folder that holds your work project folders, for example
`C:\Users\YOUR-NAME\Desktop\work_repos`. Leave it empty if you don't use one. See
[Sync with work_repos](#sync-with-work_repos-optional).

For the ticket-flow plugin: `brain_folder=` is the folder of your second brain, for example
`C:\Users\YOUR-NAME\Desktop\_2nd_brain`. Its own place, never inside a git repo. The folder is made at
your next Claude session if the folder above it exists.

Save and close Notepad. `settings.ini` is yours alone: it is never uploaded anywhere.
The app reads it only when it starts, so after any later change, restart the app.

### Step 4: Claude login

The app talks to Claude with the same login your Claude Code uses at work: two environment variables,
`ANTHROPIC_AUTH_TOKEN` (your token) and `ANTHROPIC_BASE_URL` (the company gateway address).

They may already be set on your laptop. Check in a **new** PowerShell window:

```powershell
echo $env:ANTHROPIC_BASE_URL
```

- It prints an address: they are set. Nothing to do.
- It prints nothing: you'll type them in each time you start the app (Part 2).
  Ask your team lead for the gateway address and your token.

> If the company switches to a new gateway and you save the new values: windows that were already
> open (PowerShell, Terminal tabs, VS Code) keep the **old** values until you close them completely
> and open them again. Check with `echo $env:ANTHROPIC_BASE_URL` in the new window.

Ask Claude costs money per question (about $0.10 with the default settings). The `text_limit=`
line in `settings.ini` controls how much Claude reads per question.

### Step 5 (optional): Slack

Skip this whole step if you don't want the Slack button. The rest of the app works without it.

> ### ⚠️ Make your OWN Slack app. Never share one.
>
> Each person needs their own Slack app, made from their own Slack account.
> Do **not** reuse a colleague's app or tokens, and do not make one app "for the team".
>
> **Why:** the instant connection belongs to the *app*, not to the person. If several people
> run the same app, Slack hands each new message to *any one* of the connected laptops
> ([Slack's own words](https://docs.slack.dev/apis/events-api/using-socket-mode/): "each payload
> may be sent to any of the connections"). So your DMs could light up a colleague's button
> instead of yours, and theirs yours.
>
> **At work**, a Slack admin must approve each new app. Expect to send one approval request
> (for your own app) and wait for it.

**5a. Create the app (2 minutes)**

1. Go to https://api.slack.com/apps and sign in with your work Slack.
2. Click **Create New App**, then **From a manifest**.
3. Pick your work Slack workspace. Click **Next**.
4. Choose the **JSON** tab. Delete what's in the box. Open the file `slack-app-manifest.json`
   from the app folder in Notepad, copy everything, and paste it into the box.
5. In the pasted text, change `"name": "Work Assistant"` to include your name,
   like `"name": "Work Assistant - Alex"`, so the admin can tell whose app it is.
6. Click **Next**, then **Create**.

The manifest is a ready-made list of what the app may do, so you don't have to tick 11 permissions
by hand. It only *reads* your messages; it can't post, delete or change anything.

**5b. Install it and copy your user token (`xoxp-…`)**

1. In the left menu, click **Install App**, then **Install to Workspace** (or **Request to Install**
   at work, and wait for the admin's approval, then come back here).
2. Click **Allow**.
3. Copy the **User OAuth Token**. It starts with `xoxp-`. This is your `SLACK_USER_TOKEN`.

**5c. Make the instant-connection token (`xapp-…`)**

1. In the left menu, click **Basic Information**. Scroll to **App-Level Tokens**.
2. Click **Generate Token and Scopes**. Name it anything (for example `instant`).
3. Click **Add Scope** and pick `connections:write`. Click **Generate**.
4. Copy the token. It starts with `xapp-`. This is your `SLACK_APP_TOKEN`.

**Which token is which?**

| Token | Starts with | Where | What it does |
|---|---|---|---|
| `SLACK_USER_TOKEN` | `xoxp-` | OAuth & Permissions, "User OAuth Token" | Your login: reads *your* DMs and mentions |
| `SLACK_APP_TOKEN` | `xapp-` | Basic Information, "App-Level Tokens" | The doorbell: lets Slack tell the app about new messages at once |

**Keep both tokens in your password manager.** Never put them in a file in the app folder,
in `settings.ini`, in an email or in a Slack message. Anyone with your `xoxp-` token can read your Slack.

---

## Part 2: Start the app (every time)

Tokens typed into a PowerShell window live **only in that window**. When you close the window
(or restart the laptop) they are gone, so you set them again each time you start the app.
That's on purpose: nothing secret is saved on disk.

**1. Open PowerShell and go to the app folder:**

```powershell
cd $HOME\Desktop\work-assistant
```

**2. Set your tokens.** Run each line on its own. It asks a question; paste the token, press Enter.

Claude (skip these two if Step 4 showed they're already set):

```powershell
$env:ANTHROPIC_BASE_URL = Read-Host "Paste the Claude gateway address"
$env:ANTHROPIC_AUTH_TOKEN = Read-Host "Paste your Claude token"
```

Slack (skip if you don't use Slack):

```powershell
$env:SLACK_USER_TOKEN = Read-Host "Paste SLACK_USER_TOKEN (xoxp-...)"
$env:SLACK_APP_TOKEN = Read-Host "Paste SLACK_APP_TOKEN (xapp-...)"
```

> Why `Read-Host` and not `$env:SLACK_USER_TOKEN = "xoxp-..."`? PowerShell saves every command you
> type in a history file on disk. With `Read-Host`, the command has no token in it; the token is only
> your answer to the question, which isn't saved. (The token does show on screen while you paste,
> so don't do this while sharing your screen.)

**3. Check everything (recommended, takes about 10 seconds):**

```powershell
.venv\Scripts\python check_setup.py
```

Every line should say `[ OK ]` (or `[SKIP]` for Slack or `work_repos_folder=` if you don't use them). A `[FAIL]` line says what
to fix. Fix it and run the check again. It never prints your tokens, so it's safe to show a colleague.

**4. Start the app:**

```powershell
.venv\Scripts\python app.py
```

Open http://127.0.0.1:5050 in your browser. **Leave the PowerShell window open** while you use the
app. To stop the app, click the PowerShell window and press **Ctrl+C**.

---

## Sync with work_repos (optional)

For people who keep one folder per ticket in a `work_repos` folder and work on it with Claude Code.
With this set up, the dashboard follows that work by itself:

| When | What happens | Tokens? |
|---|---|---|
| You click **+ New project** with the box **Work project** ticked | The app makes the card and `work_repos\<ID>\`, with your Jira description and "Created by" as the last part of `requirements.md` (under `## The ticket, as pasted (never change)`). If that folder already exists, the app leaves it as it was and tells you for 5 seconds that the description was not saved. | none |
| You open a new project folder in VS Code and start Claude | A hook tells Claude to start with the **clear-ticket** skill. It reads `requirements.md`, runs a script that makes the missing starter files (`CLAUDE.md`, `handoffs/HANDOFF.md`, `.gitignore`), folders and the project's page in your second brain, and gets the ticket clear with you. | Claude's normal work |
| You start Claude in a set-up project that is not PENDING | A hook reads `requirements.md` and names the next step: **clear-ticket** (no creator's yes yet), **plan-milestones** (yes, but no approved plan), **build-milestone** (an open milestone; or all ticked: close the ticket). A ticket from before the plugin (no `Status` line): Claude asks you everything once, in one message: did the creator confirm it, was there a "but", who is the creator, and do you approve the milestones? | a few |
| Claude is about to write a file inside a project folder | A hook (the gate) checks where the ticket stands, and stops code that comes too early. See [The gate](#the-gate-no-code-before-the-yes) below. | none, unless a write is stopped |
| You start Claude in a set-up project (it has `handoffs/HANDOFF.md`) that is not PENDING and has no `.git` folder | Before anything else, a hook tells Claude to offer you local git (see "Local git in each ticket folder" below). Yes = Claude writes the `.gitignore` if there is none and makes the first commit. No = it asks again next session. | a few |
| You start Claude in an open ticket whose `.gitignore` is from before the folder layout | A hook adds the missing lines (`meetings/`, `drafts/`, `data/`, `old/`, and from ticket-flow 0.2.28 the three handoff lines: `handoffs/HANDOFF.md`, `handoffs/HANDOFF-new.md`, `COMPLETED_HANDOFFS/`), once. On `main` or `master` Claude commits `.gitignore` by name; on another branch it only tells you. | a few |
| A folder in `work_repos` has no card (an older folder, or one you made by hand) | The next time Claude Code starts, a hook makes a card, named after the folder. If the folder has a `handoffs/HANDOFF.md`, the card is filled from it at once; if not, it fills in once Claude works in that folder. Type a better name on the card any time: the sync never changes it. | none |
| The folder has a `handoffs/HANDOFF.md` but still no card (rare: the start-up hook could not make it) | After Claude's reply, a hook asks Claude to run one `project_note.py create` command. | a few |
| Claude updates `handoffs/HANDOFF.md` | After Claude's reply, a hook copies it to the card. The same copy also runs when Claude Code starts and every 30 seconds while the dashboard is open, so a session you ended with Esc, or a line you typed in the log by hand, still reaches the card. What is copied: *Next up* → `next:`, *Last update* → a History line, *Now working on* starting with `PENDING (who, date): reason` → status pending + `blocked_by:`. If `requirements.md` has milestones, they win: first unticked → `working_on:` (e.g. `M8 of 12 · hourly job runs`), the one after it → `next:` (e.g. `M9 · email the report`; short name = text before "· Done when"; a line with a `<placeholder>` is template text and not counted, unless the `<...>` sits inside a `code` quote). Last milestone or all done: `next:` from *Next up*. No milestones: `working_on:` = *Now working on* (when PENDING, only the text after the reason). The dashboard re-reads the cards every 30 seconds, fits the window width, and cuts long text with "…" (hover for all). | none |
| You send any message to Claude, in any folder | A hook reminds Claude: when you must do something, give you ONE step, then wait for your result. | ~25 per message |
| You start Claude in a repo with `handoffs/HANDOFF.md`, or tick its last box, or type `done` | Session start shows the handoff's `This session:` line and its open boxes. From ticket-flow 0.2.29 (in every repo from 0.3.0, unless its `.claude\gates.json` says `"new_guards": "off"`): no handoff = Claude offers 3-5 boxes; the last tick = Claude shows new facts for your `yes`, writes the next handoff and, after your `yes`, swaps the two (nothing left: it asks "Is <name> finished?"); `done` = Claude writes where things stand and a dated Last update line, the handoff stays. From 0.2.30 the swap first copies the old handoff's news to the dashboard card (if that card can't be saved, nothing moves; from 0.2.32 your `yes` still counts once note.md is closed). Then: "Session ended, start a new one", and the status line's NOT SAVED goes away. | a few |
| You start Claude outside a repo (Desktop, home folder), or type `done` there | From ticket-flow 0.2.31, on wherever the second brain folder exists: session start lists the brain's OPEN ITEMS topics (`OPEN_ITEMS.md`) and asks which one to resume, or a new talk. `done` on a new talk = Claude asks "Should I add this to the OPEN ITEMS?"; your `yes` = `brain_save.py open-item add` + the topic's handoff in `O.I._HANDOFFS/`, `no` = nothing saved. A resumed topic ticks like a repo handoff; every box ticked = "Is <topic> finished?", your `yes` = `open-item close` (the handoff moves to the brain's `COMPLETED_HANDOFFS/`). The status line shows NOT SAVED there too until the close ends. An `OPEN_ITEMS.md` inside a repo is refused (test repos only). | a few |
| Claude ticks a milestone (`- [x] M2 …`) in the project's `requirements.md` | Right after that edit, a hook gives Claude the end-of-milestone checklist: update `handoffs/HANDOFF.md`, one local git commit of the reviewed files (if the folder has git; never pushed), tell you what's next, then stop. A code milestone is ticked only after the plugin's strict reviewer looked at it. Every later message in that session reminds Claude: one milestone per session, start a new session (or `/clear`). Until then Claude can only write notes in that folder. | ~80 once, then ~40 per message |
| Claude ticked a milestone but did not update `handoffs/HANDOFF.md` | After Claude's reply, a hook asks Claude once to add today's *Last update* line and move the next milestone up. | a few |
| You send a **Note**, a **Blocker** or an **Unblock** from a project's card | A hook hands it to Claude when a session starts in that project, or with your next message in a running session. Claude writes it into `handoffs/HANDOFF.md`. See [Messages from the dashboard to Claude](#messages-from-the-dashboard-to-claude) below. | ~200 once per message |
| You close the session | Nothing runs (no hook since 0.2.9). The session's small notepad file in the project's `.claude` folder (it remembers which milestones were ticked when the session started) stays, so `claude --resume` of the same session still knows them. Notepads older than 2 days are deleted at a later start. | none |
| You move a finished folder out of `work_repos` (for example to your prod folder) | The next time Claude Code starts, a hook moves the card to the Completed tab (how it ended: Moved to prod). **Restore** brings it back. | none |

Only cards made this way (they have `source: work_repos`, or `source: work_jira` on older cards) are ever moved to Completed by the hook. Your other
cards and ideas are never touched. Nothing ever changes `priority`.

- A card the hook moved comes back by itself when its folder comes back to `work_repos`.
- A card you completed yourself (**✓ Complete**) stays on the Completed tab, even if its folder is still there.
- A card you bring back with **Restore** stays, even if its folder is gone. Once Claude works in that
  folder again, the normal rules apply again.
- Every folder in `work_repos` has a card, on the Dashboard or on the Completed tab. A card you delete by
  hand comes back at the next start while its folder is still there: complete it instead, or move the folder out.

> **Open the project folder, not the whole `work_repos`.** In VS Code: File → Open Folder →
> `work_repos\ABC-123`. The hooks know the project from the folder you opened. If you open all of
> `work_repos`, the hooks only keep existing cards up to date and never ask Claude for anything.

### The gate: no code before the yes

Inside a project folder, what Claude can write depends on where the ticket stands. The gate reads
that from `requirements.md`:

| Where the ticket stands | Claude can write |
|---|---|
| The creator has not said yes (no `**Status:** CONFIRMED BY CREATOR` line; also a folder with no `requirements.md`) | notes only |
| The creator said yes, but you did not approve a plan yet (no `Plan approved by` line) | notes and `PLAN.md` |
| Approved plan with an open milestone | everything |
| A milestone was ticked in this session | notes only, until you start a new session (or `/clear`) |
| Every milestone is ticked | notes and `PLAN.md` (new code needs a new milestone first) |
| The ticket is closed | notes only, reading is always fine (a fault: say `reopen: <what broke>`; a new wish is a new ticket, with its own folder) |

A note is any `.md` file except `PLAN.md`, `.gitignore`, a chart (an `.html` file directly in `docs/diagrams/`, where the flowchart skill saves it), and a look-up query (a `.sql` file directly in `queries/`, that you run by hand in the database).

Folders in a ticket (the clear-ticket skill makes them in a new ticket):

| Folder | What goes in it | In git |
|---|---|---|
| `script/` | the code, its tests, and SQL the script itself runs | yes |
| `queries/` | look-up `.sql` you run by hand (the script never reads it) | yes |
| `docs/diagrams/` | charts | yes |
| `meetings/` | your meeting notes | no |
| `drafts/` | messages Claude writes for you to send (questions for the creator or a colleague, the result for the creator) | no |
| `data/` | exports and samples you put there | no |

An older ticket with code in its top folder: Claude offers once to tidy it, as a milestone of its
own (a quick test before and after the move shows nothing broke). Say no and it keeps the old
layout and never asks again.
When the gate stops a write, Claude gets a plain message
that names the next step (which skill), and tells you.

Good to know:

- **Ticked a box by mistake?** Untick it. The gate opens again.
- **Closing a ticket.** It closes when the creator confirms the result. Tell Claude "this ticket
  is done" and it closes at any stage (a dropped ticket, or one done another way).
- **Reopening a ticket.** Something broke, or needs a small change, after it closed: tell Claude
  `reopen: <what broke>`. Claude asks first if it is a fault (reopen) or a new wish. A reopen
  adds `## Reopened (date): what broke` under `## Closed`, the gate opens, and the fix is a new
  milestone you approve. It closes again as usual. Is the folder in your completed folder
  (`PROD_SCRIPTS`)? **Restore** it on the Completed tab first.
  From ticket-flow 0.2.48 a hook hands Claude only 3 things at a `reopen:`: the Status line, the newest
  `## Reopened` part and the project's brain page. Small changes of one reopen go in ONE fix milestone.
  From 0.2.51 only in a ticket folder right under your work folder: anywhere else `reopen:` hands nothing.
- **Plan checks (ticket-flow 0.2.48).** Three hooks check a plan before it is written: a milestone line in
  the shape `- [ ] M<n> — <what> · Done when: <proof>`, no `TBD` left in `PLAN.md`, and, on a `RISKY:`
  ticket, a dry run, undo steps and the approver's name before `Plan approved by`. The undo steps are an
  `Undo:` line in `PLAN.md`, under the milestone that makes the real change, not the dry run. From 0.3.0 they refuse
  everywhere, unless the folder's `.claude\gates.json` says `"new_guards": "off"`; there they only write
  a WOULD-BLOCK line in `.claude\state\gates.log`.
  A new wish from the creator is a new ticket: make it with **+ New project**, so it gets its
  own folder. Claude can read the old folder's code from there.
- **Git rules (ticket-flow 0.2.34).** A ticket folder's `CLAUDE.md` holds one `Git:` line:
  `Git: main, no push` (commits on main, you push) or `Git: branch, push`. A hook holds Claude to it,
  and refuses a force-push and `git add .` everywhere (only logged in a project whose gates.json says
  `"new_guards": "off"`). No line yet: Claude asks you which at the start. Type `main, no push` or `branch, push`
  yourself; Claude adds only that line. From 0.3.3 Claude also asks in a git repo with no `.claude\gates.json`,
  and a push refused for a missing line says to ask you. The pasted `work_repos\CLAUDE.md` block says the same.
- **Test rules (ticket-flow 0.2.34).** Claude can't delete a test file. From 0.3.7 a commit no longer runs
  the tests in `tests\e2e`: run them yourself, only before shipping. From 0.3.8 Claude runs only the
  milestone's test files after each test and each repair (from 0.3.9 also after a bug fix): the whole
  suite runs once before the review and once before the tick. No test command set
  yet: Claude finds it and gives you one line to type yourself, for example
  `python <plugin folder>\scripts\set_test_command.py "python -m pytest -q"`. It saves the command in
  the project's `.claude\gates.json`, which only you change.
- **Page rules (ticket-flow 0.2.39).** When `ui-standards` loads, Claude gets the names of your pictures in
  the second brain's `ui_references\` (none = it tells you: add some, or say go on without). Unless the project's
  gates.json says `"new_guards": "off"` (then they only log), three checks refuse: a page edit before `ui-standards` ran; a
  new colour that is not a hex token inside `:root`; a new `.html` page with no mock-up you approved
  (`design-system\mockup-<page>.html`, your typed `yes` after Claude asks), unless you typed
  `no mock-up for this one` in that session. A change to an existing page, a mock-up, a flowchart and any page
  under `docs\` pass.
- **Chart check (ticket-flow 0.2.54).** Unless `"new_guards": "off"` (from 0.3.0), a chart in `docs\diagrams\`
  that fails one of the flowchart skill's 7 checks is refused before it is written, naming the box or arrow
  (elsewhere it is only logged). A chart no longer needs `ui-standards` to have run.
- **One word list for the team.** When an answer settles what a word means, Claude adds it to
  `work_repos\GLOSSARY.md` (the domain-modeling skill writes it, for clear-ticket and second-brain). Every
  ticket reads it first: a new ticket's `CLAUDE.md` points to it.
- **Your second brain.** A fact you give Claude that a later ticket could need (where a server or
  folder is, who owns what, how to call a service) is saved right away in your second brain, the
  folder `brain_folder=` in `settings.ini` names (for example `Desktop\_2nd_brain`): one page per
  thing, every fact dated, listed in `index.md`. Claude says `Saved: ...` in one line.
  Name a page in a message (for example "what do we know about RRH?") and Claude gets that page
  (ticket-flow 0.2.17). Every save goes through one script, `ticket-flow\scripts\brain_save.py`
  (`add`, `new-page`, `new-category`, `add-name`): it stamps each fact, refuses a secret and keeps
  `index.md` in step. Claude runs it for you. From ticket-flow 0.2.18 a hook keeps it that way: Claude's
  own file edits and shell commands on the brain are stopped (from ticket-flow 0.3.0 everywhere; only logged
  in a project whose `.claude\gates.json` has `"new_guards": "off"`). A fact Claude read from a code file says which file; when that file changes,
  Claude is told to check the fact the next time you name its page.
  The hook makes the folder at your first session and gives Claude its index at every session start,
  in any folder, so Claude looks there before asking you. It is yours alone. A brain inside a git repo
  gets a warning at every start. Ask for a new category ("add a category for queues") or a tidy any time.
- **Newer guards (ticket-flow 0.2.52).** In every project unless its `.claude\gates.json` says `"new_guards": "off"`
  (from 0.3.0; there they only write to `gates.log`):
  - No tick while `review-notes.md` holds a finding under "No answer yet" or "Open", and the
    "Repair checks so far" number never goes down.
  - After two repair checks, no new reviewer until you type `another round` (one round per time you type it).
  - `machine=work` or `machine=personal` in `settings.ini` (missing = work). Personal: only the standard
    `logging` library. Work: the team's logging wins, and Claude never edits the ticket-flow plugin.
    Claude gets the logging rules for that laptop at its first `.py` write of the session.
  - You type `?` or "I don't understand": Claude gets the wait-what steps and explains again, simpler.
  - No web address or login in a `GLOSSARY.md`: those go in the brain.
  - A new file in `docs\decisions\`: Claude is told to add its brain line, after your yes.
- **Start-up note and quick fix (ticket-flow 0.3.4).** Every session, in every folder, starts with the
  plugin's start-up note (`ticket-flow\startup-note.md`): a few rules for every session, such as "a hook
  stopped you: that is final" and "a milestone with an approved plan is built after your ok, no second plan".
  Your personal `CLAUDE.md` then only needs to hold you (who you are, your laptops, how to talk to you).
  When the gate stops code in a ticket folder and you want a small fix anyway, type only `quick fix`: the
  gate and the milestone checks stay open for the rest of that session, and `gates.log` says so in one line
  (a ticket folder with no `.claude\gates.json`: the `gates.log` in `$HOME\.claude\state`, naming the folder).
  Only a `quick fix` you type counts; Claude typing it opens nothing.
  From ticket-flow 0.2.19 you can also say "save what we learned" (Claude lists the session's new facts
  and saves them after your yes) or "learn my tools from `<folder>`" (one page per script in `utils`,
  listed first, saved after your yes; the folder is only read). A tidy never moves or deletes a line:
  the fact is saved again where it belongs and the old line is marked replaced.
  From ticket-flow 0.2.20 the notes about you live on one page, `people/me.md`. Claude gets it first at
  every session start, before anything else. A new note goes on it only after your yes, and after each
  change Claude shows you the whole page as a numbered list: to remove a note, say its number. A removed
  note stays in the file, marked removed, and Claude no longer gets it.
  From ticket-flow 0.2.21 project summaries, library notes and screenshots are written straight into
  their brain folders; every other brain page still goes through the save script.
  From ticket-flow 0.2.22 a ticket folder uses `handoffs/HANDOFF.md` instead of `tracking_log.md`, and the
  pasted ticket sits at the end of `requirements.md` (see "The handoff headings the hooks read").
  Passwords and tokens never go in: a hook stops them, and Claude saves the steps instead.
- **Bring in an old notes folder.** Say "bring in my old notes folder `<path>`". Claude reads every
  file, shows one list (note -> page, or "not understood") and waits for your yes. Notes move into
  pages; code files stay where they are and get a page saying what they do and where they are. The
  old folder is never changed or deleted: delete it yourself later, if you want. Claude then lists
  what still names the old folder (rules files, skills, permission lines) and asks before changing any.
- **Bring in a project from outside work_repos.** Say "bring in `<folder path>`", with the whole path
  of the folder. The folder moves into `work_repos` as it is, in one move: every file, committed or
  not, and Claude says the new place. Nothing in it is read or changed. It stops, with nothing
  moved, when a folder of that name is already in `work_repos`, when its card is on the Completed tab
  (click **Restore** there first), when the folder is on another drive, when a file in it is open in
  another program, or when Claude itself was opened in that folder. Then open Claude in the moved folder:
  from there it is a project like any other (a dashboard card, the missing starter files).
  First Claude shows the folders in `work_repos` as a numbered list and asks which one is this
  project's (a ticket folder with only its notes, say). Pick its number and the script joins the two:
  one folder, one card. Say "none of these" and the folder comes in under its own name. The steps are
  in `ticket-flow/README.md` under "The project already has a folder in work_repos".
  Where the new flow is on (everywhere, unless gates.json says `"new_guards": "off"`), Claude cannot move a folder into `work_repos` with
  its own shell command, and cannot edit the folder it just brought in: open Claude in that folder.
- **A summary of every finished project.** When a ticket closes, Claude writes the whole story of
  what the code does, A to Z: one short story in simple words, every branch and special case in the
  order the code meets them ("If not, ... If yes, ... Also: ..."), nothing else on the page. It goes in `completed_projects\` in your second brain,
  one page per project, listed in `index.md`. Two fresh helpers check it before it is saved: one
  compares each sentence with the code, one reads only the summary and answers questions from it.
  Then Claude shows you the story word for word: type `yes` to save it, or say what is not accurate and
  Claude redoes it (ticket-flow 0.2.54). Only your typed yes saves it; the two drafts are then deleted.
  From 0.2.55 only the two helpers run in the same Claude window count, and Claude cannot write a
  summary or a library note into the second brain by hand: only `brain_save.py` saves them.
  A ticket closed before this came in gets a reminder at each visit until its page is there (none
  while the summary is being written). For an
  old project with no ticket, open Claude in work_repos and say "summarise the old repo at `<path>`".
  A reopened ticket that closes again gets its page rewritten. If a summary of the same name is already
  there in any other case, Claude asks you: same project (rewrite it) or a new name?
- **Notes on a new library.** When a plan uses a library new to the ticket, Claude asks before a
  background agent reads its official docs (extra tokens). The short note lands in
  your second brain, `libraries\<name>.md`, written through `brain_save.py` (each line dated). Library notes in the older
  shared folder (from plugin 0.2.3)? Claude offers to move them there.
- **Flow feedback.** Something in the flow slowed you? Type `/retro`: it lists what to change. At the
  close Claude reminds you in one line.
- **An older ticket** (no `Status` line) is closed too. Claude asks you everything in one message:
  did the creator confirm it, was there a "but", who is the creator, and do you approve the
  milestones. Your one answer opens it.
- **The gate only sees Claude's file tools.** A file Claude writes with a shell command is not
  stopped. Claude is told never to do that to get round a stop, and never to offer you a
  "write it anyway". The code review reads the git changes, so it still shows up there.
- **Code kept outside the project folder is not checked.** The gate looks at files inside
  `work_repos\<project>\` only.
- **The gate is a guard rail, not a lock.** It reads the creator's yes and your plan approval from
  `requirements.md`, and Claude can write that file. The skills forbid writing a yes nobody gave,
  and the file shows who said it and when, but no code checks that it is true. If a `Status` or
  `Plan approved by` line appears that you did not agree to, say so and take it out.
- **A problem never blocks you.** If the hook cannot read something (a locked file, `settings.ini`
  moved), the write goes ahead and you see one line about it.

### Messages from the dashboard to Claude

On a card that follows a project folder you can send Claude three kinds of message:
a **Note**, a **Blocker** and an **Unblock**.

| Step | What happens |
|---|---|
| You send it | The app saves it as a small file in the project folder, in `.claude\dashboard-inbox`. The card shows **waiting for Claude**. |
| Claude gets it | A hook hands it to Claude when a session starts in that folder, or with your next message in a running session. The card then shows **seen by Claude** and the date. |
| Claude writes it down | Claude adds one line to `handoffs/HANDOFF.md`, for example `2026-11-18 — Dashboard note: <your text>`. That line stays in the log: the card's History already has your own line for the message, so you see it once. |

What Claude does with each kind:

- **Note.** Claude writes it down and answers with one line:
  `Got your dashboard note: <your text>. Written to the log.`
  If the note needs a new milestone, Claude proposes the milestone line and where it goes, and
  waits for your OK. The milestone in work goes on. If the note goes against the current
  milestone, Claude stops and asks. On a closed ticket Claude still writes the note down, and
  tells you that a fault can be reopened (`reopen: <what broke>`) and a new wish is a new ticket.
- **Blocker.** Claude writes it down, tells you, and asks once: stop, or work on what the blocker
  does not touch? Claude writes your answer in `handoffs/HANDOFF.md` (`Blocker answer: ...`), so a
  later session follows it and does not ask again. Nothing is locked. Only your **Unblock** lifts
  the blocker: Claude cannot. While it is on, Claude is told about it again at every session start.
- **Unblock.** The blocker is lifted. Claude writes it down and says so.

Three checks make sure a message is not lost:

1. You see the `Got your dashboard note` line in Claude's reply. No such line: ask Claude.
2. If your words are not in `handoffs/HANDOFF.md` after Claude got the message, a hook reminds Claude once,
   after its reply.
3. If they are still not there, the message is handed over again at the next session start.

Good to know:

- **The checks look at the words.** A message counts as written when its line is in the handoff:
  `Dashboard note:` (or `blocker:`) and then the start of your words. Another change to the file does
  not count. An Unblock with no words counts once a `Dashboard unblock` line dated that day or later is there.
- **The card decides if your blocker is on.** That is the `my_blocker:` line in note.md, the one
  the dashboard shows. If you empty that line by hand, Claude is no longer told about the blocker.
  A blocker you set before the project followed a Claude folder is told to Claude too.
- **Many messages at once come a few at a time.** Claude gets at most 8 in one go; the rest comes
  with your next messages.
- **"seen by Claude" means handed over.** A hook gave the message to Claude. It does not yet mean
  that Claude wrote it down.
- **Claude gets it in that project's folder only.** A session started in the whole `work_repos`
  folder, or in another project, does not get the message: it waits.
- **Git never sees these files.** The `dashboard-inbox` folder hides itself from git, also in an
  older project folder that does not ignore `.claude\`.
- **A problem never blocks you.** A message file that can't be read is skipped, and Claude carries on.

### Set it up (once)

**1. Add the folder to `settings.ini`** (Part 1, Step 3), then run `.venv\Scripts\python check_setup.py`.
The `work_repos_folder:` line should say `[ OK ]`.

**2. Check that `python` starts Python.** The plugin's hooks start with the plain command `python`:

```powershell
python --version
```

It should print `Python 3.10` or newer.

**3. Install the ticket-flow plugin.** One plugin holds the five skills (three for tickets, plus flowcharts and
page design), the code reviewer and the hooks. It is installed from the app folder you already have, so nothing is downloaded:

```powershell
cd $HOME\Desktop\work-assistant
claude plugin marketplace add ./
claude plugin install ticket-flow@work-assistant
```

**4. Run the check again.**

```powershell
.venv\Scripts\python check_setup.py
```

Look for `[ OK ] ticket-flow plugin: installed, version ...`. The check also saves a small file,
`ticket-flow-home.txt`, in Claude Code's own folder (`.claude` in your home folder). It holds the
path of the app folder, so the plugin's hooks can find it. If you ever move the app folder, run the
check again.

**5. Had the old hooks? Take them out.** Before the plugin, the hooks were pasted into
`$HOME\.claude\settings.json`. With both in place every hook runs twice. The check in step 4 tells
you if they are still there (a `[WARN] Old hooks:` line). To remove them:

```powershell
code $HOME\.claude\settings.json
```

Under `"hooks"`, delete every entry that names `work_repos_hooks.py` (or its old name, `work_jira_hooks.py`). Keep the `"permissions"` part.
Save. VS Code underlines a JSON mistake in red: fix it before you go on.

**6. Let Claude run `project_note.py` without asking.** Find your exact path first. In PowerShell:

```powershell
"$HOME\Desktop\work-assistant".Replace('\', '/')
```

It prints something like `C:/Users/YOUR-NAME/Desktop/work-assistant`. Open the settings file
(`code $HOME\.claude\settings.json`). The file is one `{ ... }` block. Add the `"permissions"` part
below inside it, next to what is already there (put a comma between parts), with your own path. If
you already have a `"permissions"` part with an `"allow"` list, add the two lines to that list instead.

```json
{
  "permissions": {
    "allow": [
      "PowerShell(C:/Users/YOUR-NAME/Desktop/work-assistant/.venv/Scripts/python.exe C:/Users/YOUR-NAME/Desktop/work-assistant/project_note.py *)",
      "Bash(C:/Users/YOUR-NAME/Desktop/work-assistant/.venv/Scripts/python.exe C:/Users/YOUR-NAME/Desktop/work-assistant/project_note.py *)"
    ]
  }
}
```

> Why forward slashes? Windows accepts them, and in JSON a backslash must be written twice (`\\`).
> Forward slashes avoid that mistake.

There is one line for PowerShell and one for Git Bash, because Claude Code on Windows can use
either. If Claude still asks, it typed the command a little differently: answer Yes.

**On a Mac** only the `Bash(...)` line is needed, with Mac paths: find yours with
`echo ~/Desktop/work-assistant`, Python is `.venv/bin/python`, and the file opens with
`open -e ~/.claude/settings.json`.

```json
{
  "permissions": {
    "allow": [
      "Bash(/Users/YOUR-NAME/Desktop/work-assistant/.venv/bin/python /Users/YOUR-NAME/Desktop/work-assistant/project_note.py *)"
    ]
  }
}
```

**7. Move your old allow rules (if you have any).** If `work_repos\.claude\settings.local.json` has a
`"permissions"` → `"allow"` list, copy those lines into the `"allow"` list from step 6. When you open
one project folder, Claude Code no longer reads the settings inside `work_repos\.claude`.

**8. Add these lines to `work_repos\CLAUDE.md`:**

```markdown
## Dashboard sync
- Started inside a project folder (work_repos\<name>) = that is the project. Don't ask which one.
- Project paused: start "## Now working on" with PENDING (who, date): reason
- Never edit the dashboard note.md by hand. The hooks keep it in sync.
  If a hook asks, run the project_note.py command it gives you.
```

Then add the rules for milestones: copy the block from `work_repos_rules.md`
(in the work-assistant folder) into `work_repos\CLAUDE.md`, in place of the older "Milestones" block
if there is one. Your copy still has a "Dashboard messages" part? Paste the new block over it: since
ticket-flow 0.2.52 the hook hands the Note / Blocker / Unblock how-to with each message.

**9. Trust the folder once.** Open `work_repos` in VS Code and start Claude. When Claude Code asks
whether you trust this folder, say yes. Hooks only run in trusted folders, and trusting `work_repos`
covers the project folders inside it.

**10. Check it.** Close Claude and start it again (hooks are read when a session starts). In the
Claude panel type `/hooks`. You should see eight hooks from ticket-flow: `SessionStart`,
`UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`, `SessionEnd`, `SubagentStart` and `SubagentStop`.

What the hooks do, and when:

- `SessionStart` runs when a Claude session starts. `UserPromptSubmit` runs when you send a message.
  `PreToolUse` (the gate) runs before Claude edits or writes a file, and `PostToolUse` right after.
  `Stop` runs after every Claude reply. `SessionEnd`, `SubagentStart` and `SubagentStop` are for the
  project checks only (the last two only for the reviewer, `code-reviewer` or `ticket-flow:code-reviewer`). They send nothing over the network.
- Each hook starts one script in the plugin (`door.py`), in one Python. It runs the ticket hooks
  (`work_repos_hooks.py` in the app folder) and the project checks (`ticket-flow/scripts/gates/`, only
  in a folder with `.claude/gates.json`). The hooks need only Python's standard library, not `.venv`.
- **To turn every ticket-flow hook off** for a while: create an empty file named `ticket-flow-OFF`
  in your `.claude` folder (`New-Item $HOME\.claude\ticket-flow-OFF`). Delete it to turn them back on.
- **After `git pull`** the plugin may have a new version. Run
  `claude plugin update ticket-flow@work-assistant`, then start Claude again. `check_setup.py` warns
  when the installed version is older than the one in the app folder.
- **To take the plugin out:** `claude plugin uninstall ticket-flow@work-assistant`, then
  `claude plugin marketplace remove work-assistant`. Do this before you switch the app folder to a
  git branch that has no `ticket-flow` folder.

### The glue script (one file for the server)

From ticket-flow 0.2.50 a ticket whose code sits in `script\src` (`main.py`, its modules, `job_kit.py`) can be
glued into ONE file, `script\standalone\<folder name>.py`. That one file is what goes to the server. Never edit
it by hand: change `script\src`, then glue again. `--check` also runs the project's tests twice, on `script\src`
and on the glued file, and shows both counts (they must match). Start it with the Python that runs the
ticket's tests (the one with pytest):

```powershell
python $HOME\Desktop\work-assistant\ticket-flow\scripts\glue.py "<ticket folder>" --check
```

Claude makes those folders when it plans the ticket, and only what the ticket needs: a Python script gets
`script\src` (with `job_kit.py`), `script\standalone`, `script\tests` and `script\pytest.ini`; a ColdFusion
file gets `script\cold_fusion` (no glue). A ticket that already has its code straight in `script` stays as it is.

### The status line (optional)

From ticket-flow 0.2.23 the plugin has a status line script: model, folder, Git branch and how full
the context is. Where the new flow is on (a project with a `.claude\gates.json`, unless it has
`"new_guards": "off"`), it also shows a blinking dot and **NOT SAVED: type done** until the session's close has finished.

Open `$HOME\.claude\settings.json` (`notepad $HOME\.claude\settings.json`) and put this block in it,
with your own path, written with `/`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "python C:/Users/YOUR-NAME/Desktop/work-assistant/ticket-flow/scripts/statusline.py",
    "refreshInterval": 1
  }
}
```

On a Mac the command is `python3 /Users/YOUR-NAME/Desktop/work-assistant/ticket-flow/scripts/statusline.py`.
Start Claude again afterwards.

### Rules handed at the moment

From ticket-flow 0.2.33 the hooks hand Claude a rule text at the moment it needs it, not at every start:
before the first test file, page file, `PLAN.md` or `requirements.md` edit (that first edit is refused once,
with the rules as the reason; the same edit then goes through), after a code review comes back, when a session
starts in a new ticket folder, and when you type "ticket done" or `reopen: ...`. Each text once per session.
In every project, unless its `.claude\gates.json` says `"new_guards": "off"`. From 0.3.1 also in a folder with no
`gates.json`, and so are the other new guards (git, handoff, bring-in, page, brain, skill-runs): there the switch
and the log are the ones of the project Claude started in, else Claude Code's folder (`~\.claude\state\gates.log`).
The list: the plugin's README.md, "Rules handed at the moment".

### The handoff headings the hooks read

The card is filled from `handoffs/HANDOFF.md`. No handoff: the newest file in `COMPLETED_HANDOFFS/` (a finished
project keeps its card), else an older folder's `tracking_log.md`. The hooks copy from these headings
(the **clear-ticket** skill writes this layout):

```markdown
## Now working on
PENDING (you, 2026-10-22): waiting for the lab slot.  <!-- only when paused -->

## Next up
- [x] What is done (never shown on the card)
- [ ] What comes next
- [ ] And after that

## Last update
2026-10-22 — what was done
```

Under *Next up*, the open boxes become the card's next step, joined by `; `. No boxes: the lines as they are.
Under *Last update*, the entry with the newest date becomes the History line, whether it is at the
top or the bottom. An entry is a dated line plus the undated lines under it. Several entries with that
same date each become a History line (never twice). If an entry gets more lines later, its History
line is replaced by the longer text: one line, not two.

Save `handoffs/HANDOFF.md` as UTF-8. The card keeps a `sync_stamp:` line (the time and size of the handoff and
`requirements.md` at the last copy): it is written by the app, leave it alone.

If a heading is missing, the Stop hook asks Claude once to put it back. You can also update a card
by hand at any time: `.venv\Scripts\python project_note.py sync ABC-123`.

An older ticket folder (`tracking_log.md` and `ticket.md`) turns into the new shape with one command. The old files
move to `old/`, nothing is deleted, and the card stays the same:

```powershell
.venv\Scripts\python tools\convert_ticket_folder.py C:\path\to\work_repos\ABC-123
```

### What is in the ticket-flow plugin

| Part | What it does |
|---|---|
| `clear-ticket` (skill) | From a vague ticket to a real issue the creator said yes to. A script sets the folder up (starter files, folders, the project's page in your second brain). You answer the four pillars first; "I don't know" is fine. Then one grill message: team defaults and Claude's checks, a recommended answer on each. Every guess goes to the creator: a real question where a wrong guess does harm or changes what is built, the rest as one list "I will assume these unless you say no". The questions go first, the contract only after the answers. Hooks check `requirements.md` (Status line, headings) and that a "Confirmed" has the creator's yes under it (only logged where `.claude/gates.json` says `"new_guards": "off"`). |
| `plan-milestones` (skill) | Cuts the confirmed ticket into as few milestones as the work needs, each with a proof. Says the price (sessions and reviews) before you approve. Lines in `requirements.md`, short steps in `PLAN.md`. You approve the plan. |
| `build-milestone` (skill) | One milestone per session: test first, code, proof, independent review, tick, stop. After the last one it closes the ticket with the creator. |
| `flowchart` (skill) | Draws a flowchart as one HTML file that opens in any browser. Works in any project. A script checks each chart (7 checks: map = drawing, no overlap, no arrow through a box, legend, words, no outside link, no secret) before you see it. |
| `ui-standards` (skill) | One look for every page: the team look, 3 samples, or a look from its design catalog. A new page starts from one HTML mock-up you approve (pictures you like, in the second brain's `ui_references/`, are its reference for colours, fonts and spacing, never a copy). Then the page is built exactly like it and compared with it (`compare_mockup.py`, with Playwright, 3 fix rounds at most; without Playwright you compare by eye). Laptop width only, unless the project's CLAUDE.md asks for phone. Works in any project. |
| `second-brain` (skill) | Saves the lasting facts you give (servers, paths, people, libraries) in your second brain (`brain_folder=`) and finds them later. |
| `project-summary` (skill) | When a ticket closes, writes the whole story of the project in plain words (every branch and special case, in simple words) into `completed_projects\` in your second brain. Also by hand on an old repo. |
| `bring-in-repo` (skill) | Moves a project folder from outside `work_repos` into it, whole: every file, committed or not. Nothing else. |
| `writing-for-agents` (skill) | How to write files Claude reads: skills, `CLAUDE.md`, rules and agent files. A newer guard asks for it before such an edit. Works in any project. Its `check_labels.py` checks every skill's label (description, name, fields): `python ticket-flow\skills\writing-for-agents\scripts\check_labels.py`. |
| `grill-me` (skill) | Type `/ticket-flow:grill-me <your plan>`. Claude questions you hard about the plan (`grilling`) until nothing is assumed; each question has a recommended answer and "yes" takes it. |
| `grilling` (skill) | The questioning itself (from Matt Pocock's skills). Each word you clear up is saved in the word list. |
| `domain-modeling` (skill) | The word list: one `GLOSSARY.md` at the top of your work folder for every repo in it (a repo outside it gets its own, only if it needs one). A hard-to-undo choice can be saved as a decision record in `docs/decisions/`. |
| `systematic-debugging` (skill) | Finds a bug step by step: one command that fails on it, then causes with predictions, one test at a time, the fix test first. Stops after 3 failed fixes. Never touches live systems. |
| `tdd` (skill) | How to write a good test, one at a time, before the code: agreed test points, fakes only for the outside world (and only doing what the real thing does). |
| `research` (skill) | A helper reads a tool's official docs in the background and saves one short note, a source beside each fact. |
| `retro` (skill) | Type `/ticket-flow:retro`. Looks back at the session and lists what to change in the setup, worst first, and where each fix goes. Changes nothing until you pick. At work, a plugin finding is saved in your second brain's `retro_issues\` (one file per retro) to build on the Mac. Its `skill_runs.py` remembers each skill run and each correction: a fix you want every time becomes one line in that skill, after your OK. |
| `wait-what` (skill) | Say "wait what": Claude explains its last message again, in simple words, with one example. You type `?` or "I don't understand" and a hook hands Claude its steps. |
| `to-questionnaire` (skill) | A question only someone else can answer: Claude asks you who gets it and what you need back, then writes a question sheet for them. |
| `caveman` (skill) | Type `/ticket-flow:caveman`: very short answers, every technical fact kept, until you say "normal mode". |
| `handoff` (skill) | Keeps one handoff per project, `handoffs\HANDOFF.md`: tick boxes that carry the work from one session to the next. When every box is ticked, Claude writes the next one and, after your `yes`, the old one moves to `COMPLETED_HANDOFFS\`. The handoff stays on your laptop (a hook adds it to `.gitignore`). From ticket-flow 0.2.28; in every repo from 0.3.0, unless its `.claude\gates.json` says `"new_guards": "off"`. |
| `doctor_due.py` (script) | Reminds you, once a day at most, when a setup checkup is due: run `/doctor`, say no to every fix, save the reports in `doctor-reports\` in Claude Code's folder. Due 30 days after the last one, or sooner when skills, hooks, plugins or settings changed. |
| `summary-checker` (agent) | Read-only. Checks each sentence of a project summary against the code, and finds branches the story left out. |
| `summary-reader` (agent) | Reads only the summary, never the code, and answers questions from it, to show what is unclear. |
| `code-reviewer` (agent) | Strict and read-only. Reviews each code milestone before it is ticked. It cannot be skipped. Sorts what it finds into "must fix" (holds the tick) and "good to know" (you pick). Also checks the code against `requirements.md` (asked but missing, built but not asked, built wrong, the line quoted) and notes three code smells as "good to know". What is not fixed goes in `review-notes.md`. |
| the hooks | Dashboard sync, the next step at session start, the gate, the end-of-milestone checklist, your dashboard messages (Note, Blocker, Unblock), the second brain, the project summary reminder, and in every folder: the `/doctor` reminder, the skill label check after a `SKILL.md` edit, and each skill run logged (with the new guards on, Claude records each run as clean or a correction before it stops). |
| `plain-short` (output style) | Optional. Plain, simple English and short replies. In Claude Code type `/output-style` and pick `ticket-flow:plain-short`. It is never switched on for you. |

You don't have to remember the names: the hooks name the right skill at the right moment, and you
can also just say "clear this ticket", "plan the milestones" or "build the next milestone".

The three ticket skills are adapted from [obra/superpowers](https://github.com/obra/superpowers), MIT license
(`ticket-flow\LICENSE-superpowers.txt`). The `ui-standards` catalog and search tool come from
[ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), MIT license
(`ticket-flow\skills\ui-standards\LICENSE-ui-ux-pro-max.txt`); the mock-up flow borrows a few lines from three MIT skills, each with its licence file there: `ui-designer` of [daymade/claude-code-skills](https://github.com/daymade/claude-code-skills) (`LICENSE-daymade-claude-code-skills.txt`), `mockup-parity` of [grasmash/drupal-claude-skills](https://github.com/grasmash/drupal-claude-skills) (`LICENSE-grasmash-drupal-claude-skills.txt`) and `pixel` of [simota/agent-skills](https://github.com/simota/agent-skills) (`LICENSE-simota-agent-skills.txt`). The `second-brain` skill adapts the "Remember" part of
[mattpocock/skills](https://github.com/mattpocock/skills) (`chief-of-staff`), MIT license
(`ticket-flow\LICENSE-mattpocock-skills.txt`); the `handoff` skill uses its line "True then: check the code before acting". The `writing-for-agents` skill is Matt Pocock's
`writing-for-agents` from the same repo, with a few lines of ours, MIT license
(`ticket-flow\skills\writing-for-agents\LICENSE`).
The `grilling`, `grill-me` and `domain-modeling` skills are Matt Pocock's, from the same repo (commit
dc4eb4d), MIT license (`ticket-flow\LICENSE-mattpocock-skills.txt`). Ours: one line in `grilling` (save the word),
and in `domain-modeling` the plain name "decision record" (`docs\decisions\`), where the glossary is, and
no people's names or IDs in it.
The `systematic-debugging`, `tdd` and `research` skills are ours, based on Matt Pocock's `diagnosing-bugs`, `tdd`
and `research` (same repo, commit dc4eb4d, MIT license, `ticket-flow\LICENSE-mattpocock-skills.txt`);
`systematic-debugging` also keeps three steps from obra/superpowers (`ticket-flow\LICENSE-superpowers.txt`).
The `retro`, `wait-what` and `to-questionnaire` skills are ours, based on Matt Pocock's skills of the same names (same
repo, commit dc4eb4d, MIT license, `ticket-flow\LICENSE-mattpocock-skills.txt`). The `caveman` skill is Julius
Brussee's [caveman](https://github.com/JuliusBrussee/caveman) text (commit c5fea1e), less one paragraph, Apache-2.0
license (`ticket-flow\skills\caveman\LICENSE`, `NOTICE`; what we changed: `CHANGES.md`).
The `code-reviewer` agent is ours, plus two parts of Matt Pocock's `code-review` (same repo, commit dc4eb4d, MIT
license, `ticket-flow\LICENSE-mattpocock-skills.txt`): the spec check and three of its code smells.

**Used the four older skills?** Before the plugin, this repo came with four skills (`writing-plans`,
`test-driven-development`, `verification-before-completion`, `receiving-code-review`). They are no
longer in the repo: the hooks don't name them, and the plugin's three ticket skills cover the same ground.
If you copied them into `$HOME\.claude\skills`, you can take them out again.

**Turn off the plugins you don't need.** The superpowers plugin pushes Claude to "check skills and
brainstorm first" at every start and saves plans outside the ticket's md files. In Claude Code type
`/plugin` (VS Code panel: `/plugins`), go to the **Installed** tab, select each plugin you don't
need and turn it off, for example `superpowers`. Turning one back on works the same way.

### Local git in each ticket folder (optional)

Each ticket folder gets its own local git history, so the code reviewer has changes to look at.
Nothing is ever pushed anywhere. Claude offers to set it up the first time you work in a set-up
ticket that is not PENDING, and makes one commit at the end of each milestone. The `.gitignore`
that keeps data (csv, Excel), logs and Claude's own files out of git is written by the
**clear-ticket** skill.

**git name.** Check that git knows your name (commits need it):

```powershell
git config --global user.name
```

It prints your name: done. It prints nothing: set it once (your own name and work email):

```powershell
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

Claude never changes these settings for you.

---

## When something is wrong

Run `.venv\Scripts\python check_setup.py` first. The most common answers:

| You see | Do this |
|---|---|
| `... has spaces in it` | You pasted something other than the token (often the command itself). Set it again and paste only the token. |
| `Claude login failed` | The Claude token is wrong or expired. Get a fresh one and set it again. |
| `No Claude login found` | You're in a new window: set the Claude variables again (Part 2, step 2). |
| Ask Claude says "Claude is busy (rate limit)" | Either your gateway budget is used up (ask your team lead), or the app runs in a window with an old gateway address. Stop the app, close every PowerShell window, open a new one, check `echo $env:ANTHROPIC_BASE_URL` shows the right address, then start the app again. |
| `Work Assistant did not start.` in the terminal | A line in `settings.ini` is wrong. The lines under the message say which one and how to fix it. Fix it and start the app again. |
| The page says `Can't open the projects folder` | The folder in `projects_folder=` is not there right now. Network drive: connect the VPN, then reload the page (no restart needed). Wrong path: fix `settings.ini` and restart the app. |
| A dashboard row says a note `isn't saved as UTF-8` | Open that `note.md` in Notepad, choose File > Save As, set Encoding to UTF-8, save, then reload the page. The other projects keep working. |
| `Could not change note.md. Is it open in another program` | Close the note in the other program (Excel, Word) and save again. Nothing was lost: a save that fails leaves the note as it was. |
| `Packages: ...` | Run `.venv\Scripts\python -m pip install -r requirements.txt` |
| `missing permissions` | Your Slack app was made by hand and missed some. Easiest fix: make a new app from the manifest (Step 5). |
| `the instant connection did not open` | The work network may block it. Put `slack_mode=backup` in `settings.ini`: the app then checks Slack every 30 seconds instead. |
| Slack button says "reconnecting…" for minutes | Same as above: `slack_mode=backup`. |
| A card doesn't follow its work_repos folder | Check you opened the project folder itself in VS Code (not all of `work_repos`), the folder is trusted, and `/hooks` shows the ticket-flow hooks. Then run `.venv\Scripts\python project_note.py sync <ID>` to see the error in plain English. |
| A message starting `Not written:` in the Claude panel | The gate stopped a write: it is too early for that file. The message names the next step. See [The gate](#the-gate-no-code-before-the-yes). Ticked a box by mistake: untick it. |
| `ticket-flow cannot find the Work Assistant folder` when Claude starts | Run `.venv\Scripts\python check_setup.py` in the app folder. It saves where the folder is. |
| `[WARN] Old hooks:` in the check | The hooks you once pasted into `settings.json` are still there, next to the plugin. Take them out: "Set it up (once)", step 5. |
| A message starting `work_repos hook` in the Claude panel | The hook hit a problem; Claude carries on. The message says what. Often `settings.ini` was moved or a note.md is open in another program. |
| `Address already in use` or `WinError 10048` | The app is already running in another PowerShell window. Use that one, or close it first. |

## Get the newest version

```powershell
cd $HOME\Desktop\work-assistant
git pull
.venv\Scripts\python -m pip install -r requirements.txt
```

Then start the app as usual. Your `settings.ini` and your projects are never touched by an update.

If you use the ticket-flow plugin, bring it up to date too, then start Claude again:

```powershell
claude plugin update ticket-flow@work-assistant
```

To check that a fresh install of the plugin has every part (skills, agents, hooks, output style, licence
files), run this. It clones the app into a temp folder and installs it into an empty scratch Claude folder,
so your own setup is not touched. It ends with `OK`, or says what is missing:

```powershell
.venv\Scripts\python tools\check_pack.py
```

### Moving your second brain out of work_repos (ticket-flow 0.2.16)

The second brain now has its own place, named by `brain_folder=` in `settings.ini`. It is no longer
found inside work_repos: until you add the line, every Claude session start says so. Two steps:

1. Close all Claude Code sessions first. Then move the folder (one rename, every page comes along),
   in PowerShell:

   ```powershell
   Move-Item $HOME\Desktop\work_repos\_2nd_brain $HOME\Desktop\_2nd_brain
   ```

   No `_2nd_brain` in work_repos yet? Skip this step: the next session makes a new one.
2. In `settings.ini`, add the line (your own path):

   ```
   brain_folder=C:\Users\YOUR-NAME\Desktop\_2nd_brain
   ```

The next session start adds three new folders to it: `projects`, `retro_issues`, `ui_references`.

### Upgrading from work_jira (ticket-flow 0.2.14)

The work folder is now called `work_repos`. Old names still work:

- Your old `work_jira_folder=` line in `settings.ini` still works.
- Old dashboard cards (`source: work_jira`) still work.

To use the new name:

1. Close all Claude Code sessions and the app first.
2. Rename the folder (optional), in PowerShell:

   ```powershell
   Rename-Item $HOME\Desktop\work_jira work_repos
   ```

3. In `settings.ini`, change the line to `work_repos_folder=`, with the new path if you renamed.
4. Start the app again.
5. Paste the new block from `work_repos_rules.md` into your work folder's `CLAUDE.md`
   ([Set it up](#set-it-up-once), step 8).
6. Renamed the folder? Trust it once again (step 9): hooks only run in trusted folders.

---

## On a work Mac

Same steps as Windows, with these differences:

- Use **Terminal** instead of PowerShell.
- On a Mac the command is `python3`, not `python`. So:
  - make the `.venv` with `python3 -m venv .venv`
  - use `.venv/bin/python3` everywhere the Windows steps say `.venv\Scripts\python`
    (for example `.venv/bin/python3 check_setup.py` and `.venv/bin/python3 app.py`)
- Use `cp` instead of `copy`, and `open -e settings.ini` instead of `notepad settings.ini`.
- In `settings.ini`, paths are Mac paths: they start with `/Users/` and use forward slashes, no `C:`.
  For example `projects_folder=/Users/YOUR-NAME/Desktop/projects`. Run `whoami` to see YOUR-NAME.
- Sync with work_repos: in [Set it up](#set-it-up-once), use the Mac allow line. The plugin's hooks
  start with the plain command `python`. Check with `python --version`. If the Mac answers
  "command not found", the hooks cannot start there yet (not tried on a work Mac so far).
  Without the hooks the dashboard makes the card and folder, but the card never fills in.

**Claude login (Part 1, Step 4).** Check whether it's already set:

```bash
echo $ANTHROPIC_BASE_URL
```

It prints an address: nothing to do. It prints nothing: set both variables each time you start the
app (below), the same way as on Windows.

**Setting tokens (Part 2, step 2).** Run each line on its own. The `read -s` lines wait
**silently**: paste the token (you'll see nothing), press Enter.

```bash
read ANTHROPIC_BASE_URL && export ANTHROPIC_BASE_URL
read -s ANTHROPIC_AUTH_TOKEN && export ANTHROPIC_AUTH_TOKEN
read -s SLACK_USER_TOKEN && export SLACK_USER_TOKEN
read -s SLACK_APP_TOKEN && export SLACK_APP_TOKEN
```

(Skip the first two if the address was already set; skip the Slack lines if you don't use Slack.
The gateway address isn't secret, so its line shows what you paste.)

Careful: copy the **token** before you run a `read -s` line, not the line itself. Pasting the command
by mistake is easy because nothing shows; `check_setup.py` will tell you if it happened
("has spaces in it").

Like on Windows, these last only for that Terminal window.

## For developers

- Tests: `.venv\Scripts\python -m pytest` (Mac: `.venv/bin/python3 -m pytest`). They use fake Claude and
  fake Slack clients, so they never need the network or a token.
- Browser tests (`tests/e2e/test_page_e2e.py`) are skipped unless Playwright is installed. Only needed if you
  change the page: `.venv\Scripts\python -m pip install -r requirements-dev.txt`, then once
  `.venv\Scripts\python -m playwright install chromium`.
- This repo is **public**: never commit tokens, real Slack IDs, or company URLs.
