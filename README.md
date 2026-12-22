# Work Assistant

**New here? Start with [INSTALL.md](INSTALL.md).**

A small web page that runs on your own laptop and shows your work projects in one place:

- **Dashboard** of every project, critical ones first, with tabs for Critical, Pending, Gone quiet and Completed.
- **Project cards** where you edit the fields and files of a project, kept in your second brain (nothing is ever deleted: it goes to an archive folder).
- **Ask Claude** about one project, or about all of them ("What should I work on this morning?").
  Claude can *suggest* changes; nothing is saved until you click Approve.
- **Slack button** (optional) that glows when you have unread mentions or direct messages.

Everything stays on your laptop. The page is only reachable from your own computer (http://127.0.0.1:5050).

The commands below are for **Windows PowerShell** (the work laptop). A short Mac section is at the end.

---

## How it works

### One folder per project, in your second brain

The app doesn't have a database. Your projects are ordinary folders and text files in your **second brain**
(the folder `brain_folder=` in `settings.ini` names). Each fact has one home: notes in the brain, code in
the repo. For example:

```
Desktop\_2nd_brain\                <- your second brain (brain_folder= in settings.ini)
├── index.md                       <- one line per project, under ## projects or ## completed_projects
├── todos.md                       <- the To do page's list
├── ideas.md                       <- the Ideas page's list
├── projects\
│   ├── NET5G-42\                  <- one open project. The folder name is the project's ID, same as its repo.
│   │   ├── overview.md            <- the fields + the goal
│   │   ├── handoff.md             <- Now working on, Next up, Last update (dated lines, newest first)
│   │   ├── requirements.md        <- a work ticket: what was agreed, the milestones, the ticket as pasted
│   │   ├── meetings\              <- meeting and session notes, e.g. 2026-10-21.md
│   │   ├── drafts\                <- drafts: emails, answers
│   │   └── raw\                   <- source material: emails, transcripts, screenshots, logs
│   └── my_idea\                   <- IDs don't have to be Jira tickets
└── completed_projects\            <- finished projects (✓ Complete moves them here)

Desktop\work_repos\NET5G-42\       <- its code (work_repos_folder= in settings.ini)
```

A folder counts as a project when it has an `overview.md` inside. You can open and edit all of these
files with any editor (Notepad, VS Code, Claude Code). The app re-reads them every time you open the
page or a card, so it always shows what's on disk: nothing is copied, nothing is stored twice.

### What's in overview.md

The top of the file is a block of **fields** between two `---` lines. Below it is the goal:

```
---
title: Fix the RAN alarms
priority: critical
tags: alarms, ran
jira: NET5G-42
my_blocker:
repo:
---

## Goal
Stop the false alarms on the north sites.
```

| Field | What it means |
|---|---|
| `title` | The project's name on the dashboard. |
| `priority` | `critical`, `high` or `normal`. **Only you set it**: Claude never changes it. |
| `tags` | Any words that help you find it. |
| `jira` | The Jira ticket ID, like `NET5G-42`. Used by the **Open in Jira** button. |
| `my_blocker` | Why **you** blocked the project (the card's Blocker button). Empty = not blocked by you. |
| `repo` | Empty = the code is in `work_repos\<ID>`. Else the full path of the repo. A completed project: where its repo went. |

Status, Working on and Next are worked out on every read: from the milestones in `requirements.md`,
else from `handoff.md` (`PENDING` at the start of Now working on = pending). An idea = no repo and no
`requirements.md`.

### How it fits with Jira

The app doesn't connect to Jira or copy anything from it. The link is only the ticket ID:

- When you make a project with **+ New project** and give it an ID that looks like a Jira ticket
  (`NET5G-42`), the app names the folder `NET5G-42` and fills the `jira:` field for you.
  An ID like `my_idea` or `phase-2` is fine too; its `jira:` field just starts empty.
- On each card, **Open in Jira** opens that ticket in your browser, using `jira_url=` from
  `settings.ini` (see Part 1, Step 3).
- **Work project** ticked: the app also makes `work_repos\<ID>\` with a `CLAUDE.md` that names the
  brain folder, and puts the pasted ticket in the brain's `requirements.md`.

### The dashboard

- **Tabs:** All open · Critical · Pending · Gone quiet · Completed. "Gone quiet" = nothing in the project's
  brain folder or repo changed for 7 days or more (ideas never go quiet).
- **Each row** shows the repo's last commit and how many files are not committed, and a flag when the
  handoff is older than the newest commit (the notes are behind).
- **The end of each row:** a grey **In progress** while the project's ticket is still open, a green
  **✓ Complete** once Claude has closed it (`## Closed` in `requirements.md`; a later `## Reopened`
  makes it grey again). A project with no ticket, a repo with no `requirements.md` yet, or a ticket started
  before ticket-flow always shows **✓ Complete**: you decide.
  Every click asks "Move to Completed?" first. The repo moves from `work_repos` to your folder for completed
  projects, and the brain folder moves to `completed_projects\` with its `index.md` line. All of it moves, or
  nothing does. The line under the title counts the closed tickets waiting: "N ready to complete".
- **Folder for completed projects:** the first time, the pop-up asks where it is (it starts with
  `Documents\PROD_SCRIPTS\` and makes it if it is missing). It must be inside your user folder (or on work_repos's drive, if
  work_repos is on another drive). The app
  puts a small hidden file in it (`.work-assistant-completed`) and finds it by that file from then on,
  so you can move the folder later. Delete that file to be asked again. A name already taken there
  gets the date added. If a program has a file open in the folder (VS Code, Claude Code, Excel), nothing
  moves: close it and click again.
  A ticket you dropped: tell Claude "this ticket is done" so it closes it, at any stage.
- **Completed tab:** name, finished date and how it ended. The search box works there. **Restore** puts the
  brain folder back in `projects\` and the repo back in `work_repos` under its own name. It never overwrites
  a folder already there. If the repo is gone, only the brain folder comes back (and a note says so). If the
  ticket is still closed, a note above the list says how to reopen it; it stays until you close it with its X.
- **Order:** critical projects first, then the ones untouched the longest.
- **Click a project** to open its card. There you can edit the fields, read its pages (read only),
  edit the files in `meetings\`, `drafts\` and `raw\` (new, edit, rename, upload, paste),
  open its brain folder, open the Jira ticket, and **Ask Claude** about this project.
- **One box at the top of every card,** with three buttons. **Note** adds a dated line under Last update
  in `handoff.md` (`Dashboard note: ...`; the file is made if there is none). **Blocker** does that too and
  marks the project as blocked by you, with your reason (`my_blocker:`). **Unblock** clears it (it shows only
  while your blocker is on). Claude reads these lines in its next session in the repo.
- **Two blockers.** A project shows as pending while either blocker is on: yours (tag `you`)
  or the handoff's PENDING (tag `log`). It is active again only when both are gone.
- **A project with a repo:** Status, Working on and Next step are shown as text under *From the handoff
  and the milestones*: Claude writes them in its sessions there. A project with no repo has boxes for
  Working on and Next; **Save changes** writes them into its `handoff.md`. Save only writes the boxes you changed.
- **No secrets in the brain.** A text that looks like a token, a password or a private key is refused,
  and nothing is saved. Keep it in your password manager.
- **Nothing is ever deleted.** A deleted file moves to the project's own `archive\` folder (put it
  back by hand there). A completed project moves to `completed_projects\`; **Restore** puts it back.
- If a page changed on disk while you were editing in the app (for example Claude Code saved it),
  the app warns you instead of overwriting it.

### To do

A short list for things that aren't a project: add, tick off, flag as high, edit, delete,
**Clear done**. High ones sit on top; the sidebar shows how many are open (red when one is high).
The list lives in `todos.md` at the top of your second brain, one line per todo (`- [ ] words`, `- [x]` = done,
`(high)` after the box = high). You can edit it by hand, but the page rewrites the whole file on each
change: lines that aren't todos are dropped (near misses like `* [ ] words` still count). If the list changed in another browser tab, a change from
the old tab saves nothing: the page says so and shows the fresh list.

### Ask Claude

Claude reads the project's pages in the second brain (overview.md, requirements.md, handoff.md, then the
others) and its files in meetings, drafts and raw, and answers your question. In a project card
it can also **suggest** changes (title, tags, Working on and Next for a project with no repo, a Last update
line, a meeting note). You see them first; nothing is saved until you click **Approve**. The **Ask Claude**
page asks about all your open projects at once (answers only, no changes).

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

- `brain_folder=`: your second brain, the folder that holds your projects (`projects\<ID>\`), the To do
  and Ideas lists. For example `C:\Users\YOUR-NAME\Desktop\_2nd_brain`. Make the folder if it doesn't
  exist yet; the app does not start without it.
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
Each fact has one home: the repo holds code only, and the project's notes are pages in its brain
folder, `projects\<ID>\` (`overview.md`, `requirements.md`, `plan.md`, `handoff.md`,
`review-notes.md`). The dashboard reads the brain and git, so it never needs a copy.

| When | What happens | Tokens? |
|---|---|---|
| You click **+ New project** with the box **Work project** ticked | The app makes the brain folder and `work_repos\<ID>\`, with your Jira description and "Created by" as the last part of `requirements.md` (under `## The ticket, as pasted (never change)`). If that folder already exists, the app leaves it as it was and tells you for 5 seconds that the description was not saved. | none |
| You open a new project folder in VS Code and start Claude | Say "clear this ticket": the **clear-ticket** skill runs a script that makes the missing starter files (`CLAUDE.md` with its brain line, `.gitignore`), folders and the project's brain folder, each only when missing, and gets the ticket clear with you. | Claude's normal work |
| Any Claude session starts | Session start hands Claude the time, your brain's index and your To do list. In a repo also its brain folder in short: where the work stands, and "Notes behind" when `handoff.md` is older than the repo's newest commit (Claude then offers to write the missing lines from the commits; nothing is blocked). | a few |
| Claude runs a shell command | A guard refuses a force push, `git add .` (and `-A`, `--all`) and `git commit -a`: Claude names the files. | none, unless refused |
| Claude writes a file in your second brain | A guard refuses text shaped like a token, a password or a private key. | none, unless refused |
| Claude ticks a milestone | The skill commits the code (only the reviewed files, by name; never pushed), then adds the dated line to `handoff.md`, so the notes are never behind the code. | Claude's normal work |
| You send a **Note**, a **Blocker** or an **Unblock** from a project | A dated line goes into `handoff.md` in the brain. Claude reads it in its next session in that repo. See [Messages from the dashboard to Claude](#messages-from-the-dashboard-to-claude) below. | none |

> **Open the project folder, not the whole `work_repos`.** In VS Code: File → Open Folder →
> `work_repos\ABC-123`. Session start knows the project from the folder you opened.

### The ticket flow

The skills keep the order themselves (no hook checks it): **clear-ticket** until the creator's
yes, **plan-milestones** until you approve the plan, **build-milestone** for ONE milestone per
session. Code only with an approved plan and an open milestone.

A note is any `.md` file, a chart (an `.html` file directly in `docs/diagrams/`, where the flowchart skill saves it), and a look-up query (a `.sql` file directly in `queries/`, that you run by hand in the database).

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

Good to know:

- **Closing a ticket.** It closes when the creator confirms the result. Tell Claude "this ticket
  is done" and it closes at any stage (a dropped ticket, or one done another way).
- **Reopening a ticket.** Something broke, or needs a small change, after it closed: tell Claude
  `reopen: <what broke>`. Claude asks first if it is a fault (reopen) or a new wish. A reopen
  adds `## Reopened (date): what broke` under `## Closed`, and the fix is a new
  milestone you approve. It closes again as usual. Is the folder in your completed folder
  (`PROD_SCRIPTS`)? **Restore** it on the Completed tab first.
  A new wish from the creator is a new ticket: make it with **+ New project**, so it gets its
  own folder. Claude can read the old folder's code from there.
- **Tests.** Claude runs only the milestone's test files while it builds. The whole suite and the
  browser tests in `tests\e2e` run once, before shipping.
- **One word list.** When an answer settles what a word means, Claude adds it to `GLOSSARY.md` at
  the top of your second brain (the domain-modeling skill writes it).
- **Your second brain.** A fact you give Claude that a later ticket could need (where a server or
  folder is, who owns what, how to call a service) is saved right away in your second brain, the
  folder `brain_folder=` in `settings.ini` names (for example `Desktop\_2nd_brain`): one page per
  thing, every fact dated, listed in `index.md`. Claude says `Saved: ...` in one line.
  Fact pages are saved through one script, `ticket-flow\scripts\brain_save.py` (`add`, `new-page`,
  `new-category`, `add-name`, `remove`, `todo add`, `story save`): it stamps each fact, refuses a
  secret and keeps `index.md` in step. Claude runs it for you. A project's own pages are edited in place.
  Session start gives Claude the index in any folder, so Claude looks there before asking you. It is
  yours alone. Ask for a new category ("add a category for queues") or a tidy any time.
  You can also say "save what we learned" (Claude lists the session's new facts and saves them after
  your yes) or "learn my tools from `<folder>`" (one page per script in `utils`, listed first, saved
  after your yes; the folder is only read). The notes about you live on one page, `people/me.md`: a
  new note goes on it only after your yes. Passwords and tokens never go in: a guard stops them, and
  Claude saves the steps instead.
- **Your To do list.** An open line from a session (something left to do) goes to `todos.md` at the
  top of the brain (`brain_save.py todo add`), after your yes. The dashboard's To do page shows it.
- **Bring in an old notes folder.** Say "bring in my old notes folder `<path>`". Claude reads every
  file, shows one list (note -> page, or "not understood") and waits for your yes. Notes move into
  pages; code files stay where they are and get a page saying what they do and where they are. The
  old folder is never changed or deleted: delete it yourself later, if you want. Claude then lists
  what still names the old folder (rules files, skills, permission lines) and asks before changing any.
- **Bring in a project from outside work_repos.** Say "bring in `<folder path>`", with the whole path
  of the folder. The folder moves into `work_repos` as it is, in one move: every file, committed or
  not, and Claude says the new place. Then its missing starter files and brain folder are made. It
  stops, with nothing moved, when a folder of that name is already in `work_repos`, when the name has a
  space or another sign the brain can't take in a folder name (rename the folder first), when the project is
  on the Completed tab (click **Restore** there first), when the folder is on another drive, when a file
  in it is open in another program, or when Claude itself was opened in that folder. Then open Claude
  in the moved folder.
  First Claude shows the folders in `work_repos` as a numbered list and asks which one is this
  project's (a ticket folder with only its notes, say). Pick its number and the script joins the two:
  one folder, one brain folder. Its last lines name the notes that now sit in the repo and the command
  that moves them into the brain (the ticket's own handoff becomes the brain's `handoff.md`). Say "none of these" and the folder comes in under its own name. The steps are
  in `ticket-flow/README.md` under "The project already has a folder in work_repos".
- **A summary of every finished project.** After Claude closes a ticket: `/exit`, click **✓ Complete**, open
  Claude in the folder's new place and say `summarise this project: <ID>`. Claude then writes the whole story of
  what the code does, A to Z: one short story in simple words, every branch and special case in the
  order the code meets them ("If not, ... If yes, ... Also: ..."), nothing else on the page. It goes in
  `completed_projects\<ID>\story.md` in your second brain. Two fresh helpers check it before it is
  saved: one compares each sentence with the code, one reads only the summary and answers questions
  from it. Then Claude shows you the story word for word: type `yes` to save it, or say what is not
  accurate and Claude redoes it. The two drafts are then deleted. For an
  old project with no ticket, open Claude in work_repos and say "summarise the old repo at `<path>`".
  A reopened ticket that closes again gets its story rewritten.
- **Notes on a new library.** When a plan uses a library new to the ticket, Claude asks before a
  background agent reads its official docs (extra tokens). The short note lands in
  your second brain, `libraries\<name>.md`, written through `brain_save.py` (each line dated).
- **Flow feedback.** Something in the flow slowed you? Type `/retro`: it lists what to change. At the
  close Claude reminds you in one line.
- **An older ticket** (no `Status` line) is closed too. Claude asks you everything in one message:
  did the creator confirm it, was there a "but", who is the creator, and do you approve the
  milestones. Your one answer opens it.
- **A problem never blocks you.** If a hook cannot read something (a locked file, `settings.ini`
  moved), nothing is refused and you see one line about it.

### Messages from the dashboard to Claude

The **Note**, **Blocker** and **Unblock** buttons write a dated line under `## Last update` in the
project's `handoff.md` in the second brain (`Dashboard note: <your text>`). Nothing is sent anywhere
else: Claude reads the handoff in its next session in the repo. A Blocker also sets `my_blocker:` in
`overview.md`, and only your Unblock empties it. A running session does not get the line by itself:
tell Claude there.

### Set it up (once)

**1. Add the folder to `settings.ini`** (Part 1, Step 3), then run `.venv\Scripts\python check_setup.py`.
The `work_repos_folder:` line should say `[ OK ]`.

**2. Check that `python` starts Python.** The plugin's hooks start with the plain command `python`:

```powershell
python --version
```

It should print `Python 3.10` or newer.

**3. Install the ticket-flow plugin (1.0.6).** One plugin holds the skills, the code reviewer and the
four hooks. It is installed from the app folder you already have, so nothing is downloaded:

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

**6. Add the rules block to `work_repos\CLAUDE.md`.** Copy the block from `work_repos_rules.md`
(in the work-assistant folder) into `work_repos\CLAUDE.md`, in place of the older "Milestones" block
if there is one. An older "Dashboard sync" part there can go: nothing is copied to a card any more.

**7. Trust the folder once.** Open `work_repos` in VS Code and start Claude. When Claude Code asks
whether you trust this folder, say yes. Hooks only run in trusted folders, and trusting `work_repos`
covers the project folders inside it.

**8. Check it.** Close Claude and start it again (hooks are read when a session starts). In the
Claude panel type `/hooks`. You should see the ticket-flow hooks: `SessionStart`, and `PreToolUse`
twice (one for `Bash|PowerShell`, one for `Write|Edit|MultiEdit|NotebookEdit`). They send nothing over the network.

- Each hook starts one script in the plugin (`door.py`), in one Python. It needs only Python's
  standard library, not `.venv`. A crash is logged in `$HOME\.claude\state\ticket-flow-errors.log`
  and refuses nothing.
- **After `git pull`** the plugin may have a new version. Run
  `claude plugin update ticket-flow@work-assistant`, then start Claude again. `check_setup.py` warns
  when the installed version is older than the one in the app folder.
- **To take the plugin out:** `claude plugin uninstall ticket-flow@work-assistant`, then
  `claude plugin marketplace remove work-assistant`. Do this before you switch the app folder to a
  git branch that has no `ticket-flow` folder.

### The glue script (one file for the server)

A ticket whose code sits in `script\src` (`main.py`, its modules, `job_kit.py`) can be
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

### The handoff headings

Each project's `handoff.md` in the brain has these headings (the clear-ticket skill writes them;
the dashboard reads them on every visit):

```markdown
## Now working on
PENDING (you, 2026-10-22): waiting for the lab slot.  <!-- only when paused -->

## Next up
- [x] What is done (never shown on the dashboard)
- [ ] What comes next
- [ ] And after that

## Last update
- 2026-10-22 — what was done
```

Under *Next up*, the open boxes become the project's next step, joined by `; `. No boxes: the lines as
they are. If `requirements.md` has milestones, they win: the first unticked one is Working on, the one
after it is Next. Save `handoff.md` as UTF-8.

An older ticket folder (`ticket.md` and an old log) turns into the new shape with one command. The old files
move to `old/`, nothing is deleted:

```powershell
.venv\Scripts\python tools\convert_ticket_folder.py C:\path\to\work_repos\ABC-123
```

### What is in the ticket-flow plugin

| Part | What it does |
|---|---|
| `clear-ticket` (skill) | From a vague ticket to a real issue the creator said yes to. A script sets the folder up (starter files, `CLAUDE.md` with its brain line, folders, the project's brain folder). You answer the four pillars first; "I don't know" is fine. Then one grill message: team defaults and Claude's checks, a recommended answer on each. Every guess goes to the creator: a real question where a wrong guess does harm or changes what is built, the rest as one list "I will assume these unless you say no". The questions go first, the contract only after the answers. |
| `plan-milestones` (skill) | Cuts the confirmed ticket into as few milestones as the work needs, each with a proof. Says the price (sessions and reviews) before you approve. Lines in `requirements.md`, short steps in `plan.md`, both in the brain folder. You approve the plan. |
| `build-milestone` (skill) | One milestone per session: test first, code, proof, independent review, tick, stop. After the last one it closes the ticket with the creator. |
| `flowchart` (skill) | Draws a flowchart as one HTML file that opens in any browser. Works in any project. The skill runs a script on each chart (7 checks: map = drawing, no overlap, no arrow through a box, legend, words, no outside link, no secret) before it says the chart is done. |
| `ui-standards` (skill) | One look for every page: the team look, 3 samples, or a look from its design catalog. A new page starts from one HTML mock-up you approve in the chat (pictures you like, in the second brain's `ui_references/`, are its reference for colours, fonts and spacing, never a copy). Then the page is built exactly like it and compared with it (`compare_mockup.py`, with Playwright, 3 fix rounds at most; without Playwright you compare by eye). Laptop width only, unless the project's CLAUDE.md asks for phone. Works in any project. |
| `second-brain` (skill) | Saves the lasting facts you give (servers, paths, people, libraries) in your second brain (`brain_folder=`) and finds them later. |
| `project-summary` (skill) | After a ticket is closed and moved with ✓ Complete, writes the whole story of the project in plain words (every branch and special case, in simple words) into `completed_projects\<ID>\story.md` in your second brain. Also by hand on an old repo. |
| `bring-in-repo` (skill) | Moves a project folder from outside `work_repos` into it, whole: every file, committed or not. Then makes its missing starter files and brain folder. |
| `writing-for-agents` (skill) | How to write files Claude reads: skills, `CLAUDE.md`, rules and agent files. Works in any project. Its `check_labels.py` checks every skill's label (description, name, fields): `python ticket-flow\skills\writing-for-agents\scripts\check_labels.py`. |
| `grill-me` (skill) | Type `/ticket-flow:grill-me <your plan>`. Claude questions you hard about the plan (`grilling`) until nothing is assumed; each question has a recommended answer and "yes" takes it. |
| `grilling` (skill) | The questioning itself (from Matt Pocock's skills). Each word you clear up is saved in the word list. |
| `domain-modeling` (skill) | The word list: one `GLOSSARY.md` at the top of your second brain. A hard-to-undo choice can be saved as a decision record in the project's brain folder, `decisions/`. |
| `systematic-debugging` (skill) | Finds a bug step by step: one command that fails on it, then causes with predictions, one test at a time, the fix test first. Stops after 3 failed fixes. Never touches live systems. |
| `tdd` (skill) | How to write a good test, one at a time, before the code: agreed test points, fakes only for the outside world (and only doing what the real thing does). |
| `research` (skill) | A helper reads a tool's official docs in the background and saves one short note, a source beside each fact, as a page in the brain's `libraries\`. |
| `retro` (skill) | Type `/ticket-flow:retro`. Looks back at the session and lists what to change in the setup, worst first, and where each fix goes. Changes nothing until you pick. At work, a plugin finding is saved in your second brain's `retro_issues\` (one file per retro) to build on the Mac. Its `skill_runs.py` remembers each skill run and each correction: a fix you want every time becomes one line in that skill, after your OK. |
| `wait-what` (skill) | Say "wait what": Claude explains its last message again, in simple words, with one example. |
| `to-questionnaire` (skill) | A question only someone else can answer: Claude asks you who gets it and what you need back, then writes a question sheet for them, into the project's brain folder, `drafts\`. |
| `caveman` (skill) | Type `/ticket-flow:caveman`: very short answers, every technical fact kept, until you say "normal mode". |
| `handoff` (skill) | One skill for both places. In a repo: the project's `handoff.md` in the brain, edited in place. Outside a repo: a session page in the brain's `session_handoffs\`. Open lines go to your To do list (`brain_save.py todo add`). It ends with a commit of the brain's changed files by name, when the brain is a git repo. |
| `summary-checker` (agent) | Read-only. Checks each sentence of a project summary against the code, and finds branches the story left out. Runs on Opus. |
| `summary-reader` (agent) | Reads only the summary, never the code, and answers questions from it, to show what is unclear. |
| `code-reviewer` (agent) | Strict and read-only. Reviews each code milestone before it is ticked. It cannot be skipped. Sorts what it finds into "must fix" (holds the tick) and "good to know" (you pick). Also checks the code against `requirements.md` (asked but missing, built but not asked, built wrong, the line quoted) and notes three code smells as "good to know". What is not fixed goes in `review-notes.md`. Runs on Opus. |
| the hooks | Four. Session start hands Claude the time, where the team's word list is (`GLOSSARY.md` at the top of the brain, when there is one), the brain index, your To do list and, in a repo, its brain folder in short. Two guards refuse a force push, `git add .` / `commit -a`, and a secret written into the brain. |
| `plain-short` (output style) | Optional. Plain, simple English and short replies. In Claude Code type `/output-style` and pick `ticket-flow:plain-short`. It is never switched on for you. |

You don't have to remember the names: you can just say "clear this ticket", "plan the milestones" or "build the next milestone".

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
and in `domain-modeling` the plain name "decision record" (in the project's brain folder, `decisions\`), where the glossary is, and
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
longer in the repo: the plugin's three ticket skills cover the same ground.
If you copied them into `$HOME\.claude\skills`, you can take them out again.

**Turn off the plugins you don't need.** The superpowers plugin pushes Claude to "check skills and
brainstorm first" at every start and saves plans outside the ticket's md files. In Claude Code type
`/plugin` (VS Code panel: `/plugins`), go to the **Installed** tab, select each plugin you don't
need and turn it off, for example `superpowers`. Turning one back on works the same way.

### Local git in each ticket folder (optional)

Each ticket folder gets its own local git history, so the code reviewer has changes to look at.
Nothing is ever pushed anywhere. Claude makes one commit (code only) at the end of each milestone. The `.gitignore`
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
| The page says `Can't open your second brain folder` | The folder in `brain_folder=` is not there right now. Network drive: connect the VPN, then reload the page. Wrong path: fix `settings.ini` and restart the app. |
| A dashboard row says a page `isn't saved as UTF-8` | Open that page (for example `overview.md`) in Notepad, choose File > Save As, set Encoding to UTF-8, save, then reload the page. The other projects keep working. |
| `Could not change overview.md. Is it open in another program` | Close the page in the other program and save again. Nothing was lost: a save that fails leaves the pages as they were. |
| `Not saved: ... looks like it holds a token` (or a password) | The text has the shape of a secret, and secrets never go into the second brain. Take it out and save again. |
| `Packages: ...` | Run `.venv\Scripts\python -m pip install -r requirements.txt` |
| `missing permissions` | Your Slack app was made by hand and missed some. Easiest fix: make a new app from the manifest (Step 5). |
| `the instant connection did not open` | The work network may block it. Put `slack_mode=backup` in `settings.ini`: the app then checks Slack every 30 seconds instead. |
| Slack button says "reconnecting…" for minutes | Same as above: `slack_mode=backup`. |
| A refusal from a ticket-flow guard in the Claude panel | A force push, `git add .`, `git commit -a` or a secret written into the brain was refused. The message says what to do instead. |
| `ticket-flow cannot find the Work Assistant folder` when Claude starts | Run `.venv\Scripts\python check_setup.py` in the app folder. It saves where the folder is. |
| `[WARN] Old hooks:` in the check | The hooks you once pasted into `settings.json` are still there, next to the plugin. Take them out: "Set it up (once)", step 5. |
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

To use the new name:

1. Close all Claude Code sessions and the app first.
2. Rename the folder (optional), in PowerShell:

   ```powershell
   Rename-Item $HOME\Desktop\work_jira work_repos
   ```

3. In `settings.ini`, change the line to `work_repos_folder=`, with the new path if you renamed.
4. Start the app again.
5. Paste the new block from `work_repos_rules.md` into your work folder's `CLAUDE.md`
   ([Set it up](#set-it-up-once), step 6).
6. Renamed the folder? Trust it once again (step 7): hooks only run in trusted folders.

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
  For example `brain_folder=/Users/YOUR-NAME/Desktop/_2nd_brain`. Run `whoami` to see YOUR-NAME.
- Sync with work_repos: the plugin's hooks
  start with the plain command `python`. Check with `python --version`. If the Mac answers
  "command not found", the hooks cannot start there yet (not tried on a work Mac so far).
  Without the hooks the skills and the dashboard still work; only the session start text and the guards are missing.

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
