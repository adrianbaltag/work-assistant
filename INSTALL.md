# Install guide

A short, step-by-step guide to install Work Assistant, start it, and keep it up to date.
Each step shows **Windows** first, then **Mac**. Do only the one for your laptop.

The app runs only on your own laptop, at http://127.0.0.1:5050. Nothing is uploaded.

For more detail (Slack, the work_repos hooks, fixing errors) see [README.md](README.md).

---

## Before you start

You need:

- **Python 3.10 or newer**
- **Git**
- The **VPN**, if you're not in the office

Check both. If a line prints a version number, you have it.

Windows (PowerShell: Start menu, type "PowerShell"):

```powershell
python --version
git --version
```

Mac (Terminal: Cmd+Space, type "Terminal"):

```bash
python3 --version
git --version
```

---

## Part 1: Install (once, about 10 minutes)

### Step 1: Download the app

Windows:

```powershell
cd $HOME\Desktop
git clone https://github.com/adrianbaltag/work-assistant.git
```

Mac:

```bash
cd ~/Desktop
git clone https://github.com/adrianbaltag/work-assistant.git
```

You now have a `work-assistant` folder on your Desktop.

### Step 2: Install the app's packages

This makes `.venv`, a private copy of Python only for this app, and installs what it needs into it.

Windows:

```powershell
cd $HOME\Desktop\work-assistant
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

If `python` is not found, use `py` instead in the second line.

Mac:

```bash
cd ~/Desktop/work-assistant
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
```

### Step 3: Make your settings file

The settings file tells the app where your folders are.

**Where:** in the same PowerShell (Mac: Terminal) window you used for Step 2. It is already inside
the `work-assistant` folder. If you closed it, open a new one and run `cd $HOME\Desktop\work-assistant`
first (Mac: `cd ~/Desktop/work-assistant`).

**How:** paste one line, press **Enter**, then the next line.

**1. Make your own copy of the example file and open it.**

Windows:

```powershell
copy settings.ini.example settings.ini
notepad settings.ini
```

Mac:

```bash
cp settings.ini.example settings.ini
open -e settings.ini
```

The first line makes `settings.ini` (prints nothing, that's normal). The second opens it in
Notepad (Mac: TextEdit).

**2. Fill in 3 lines in the file.** Lines that start with `#` are notes: leave them. On each line below,
type only after the `=`. No spaces around `=`, no quotes.

| Line | What to put | Needed? |
|---|---|---|
| `brain_folder=` | Your second brain: the folder for your project notes, To do and Ideas. Windows: `C:\Users\YOUR-NAME\Desktop\_2nd_brain`. Mac: `/Users/YOUR-NAME/Desktop/_2nd_brain`. | Yes |
| `jira_url=` | Open any Jira ticket and copy the address **before** `/browse/`. | For the **Open in Jira** button |
| `work_repos_folder=` | Your `work_repos` folder. Windows: `C:\Users\YOUR-NAME\Desktop\work_repos`. Mac: `/Users/YOUR-NAME/Desktop/work_repos`. Leave it as it is if you don't have one. | For **Work project** folders |

Have an old `work_jira_folder=` line? It still works. To switch to the new name, see
README.md, "Upgrading from work_jira".

`YOUR-NAME` = your user name on the laptop. Not sure? Run `echo $HOME` in the window: it prints
`C:\Users\<your name>` (Mac: `/Users/<your name>`).

**Use the form for your laptop.** Windows paths start with `C:\Users\`. Mac paths start with
`/Users/` and use forward slashes `/`, with no `C:`. The wrong form means the app can't find your
folders (it tells you so, with the right form for your laptop).

**3. Save and close.** Press **Ctrl+S** (Mac: **Cmd+S**), then close Notepad (TextEdit).
`settings.ini` stays on your laptop and is never uploaded.
Change it later? Restart the app afterwards (Ctrl+C in its window, then start it again): the app
reads `settings.ini` only when it starts.

**4. Make the projects folder** if it doesn't exist yet (back in the PowerShell or Terminal window):

Windows:

```powershell
mkdir $HOME\Desktop\projects
```

Mac:

```bash
mkdir ~/Desktop/projects
```

If you used a different folder in step 2, use that path instead. "Already exists" = fine, you have it.

### Step 4: Check your Claude login

Open a **new** PowerShell or Terminal window and run:

Windows:

```powershell
echo $env:ANTHROPIC_BASE_URL
```

Mac:

```bash
echo $ANTHROPIC_BASE_URL
```

- **It prints an address:** your login is already set. Nothing to do.
- **It prints nothing:** you'll type it in each time you start the app (Part 2, step 2).
  Ask your team lead for the gateway address and your token.

### Step 5 (optional): Slack and work_repos

You can skip both. The app works without them.

- **Slack button:** README.md, "Part 1, Step 5".
- **The ticket flow for your work_repos folders:** README.md, "Sync with work_repos",
  then "Set it up (once)". It installs one Claude Code plugin, `ticket-flow` 1.0.1, from this folder.
  Without it, **+ New project** still makes the project and the folder; the dashboard reads the
  brain and git either way.

---

## Part 2: Start the app (every time)

**1. Go to the app folder.**

Windows:

```powershell
cd $HOME\Desktop\work-assistant
```

Mac:

```bash
cd ~/Desktop/work-assistant
```

**2. Set your login. Skip this if Part 1, Step 4 printed an address.**
Run each line on its own, paste when asked, press Enter.

Windows:

```powershell
$env:ANTHROPIC_BASE_URL = Read-Host "Paste the Claude gateway address"
$env:ANTHROPIC_AUTH_TOKEN = Read-Host "Paste your Claude token"
```

Mac (the second line shows nothing while you paste. That's normal.):

```bash
read ANTHROPIC_BASE_URL && export ANTHROPIC_BASE_URL
read -s ANTHROPIC_AUTH_TOKEN && export ANTHROPIC_AUTH_TOKEN
```

Your login is kept only in this window. Close it and it's gone, so nothing secret is saved on disk.

**3. Check everything (about 10 seconds).**

Windows:

```powershell
.venv\Scripts\python check_setup.py
```

Mac:

```bash
.venv/bin/python3 check_setup.py
```

Every line should say `[ OK ]` or `[SKIP]`. A `[FAIL]` line says what to fix.

**4. Start the app.**

Windows:

```powershell
.venv\Scripts\python app.py
```

Mac:

```bash
.venv/bin/python3 app.py
```

Open http://127.0.0.1:5050 in your browser. **Keep the window open** while you use the app.
To stop the app: click the window and press **Ctrl+C**.

---

## Part 3: Get the newest version

**1. Stop the app** (Ctrl+C in its window), then close that window.

**2. Open a new window and update.**

Windows:

```powershell
cd $HOME\Desktop\work-assistant
git pull
.venv\Scripts\python -m pip install -r requirements.txt
```

Mac:

```bash
cd ~/Desktop/work-assistant
git pull
.venv/bin/python3 -m pip install -r requirements.txt
```

**3. Start the app** as in Part 2. If the page still looks old, press **Ctrl+F5** (Mac: **Cmd+Shift+R**).

**4. Only if you use the ticket-flow plugin:** bring it up to date, then start Claude again.

```powershell
claude plugin update ticket-flow@work-assistant
```

Your `settings.ini` and your project notes are never touched by an update.

If `git pull` says **"Your local changes would be overwritten"**, stop. A file in the app folder
was changed on your laptop. Don't delete anything. Ask for help.

---

## Part 4: A new work project, start to finish

You need `work_repos_folder=` in `settings.ini` and the ticket-flow plugin installed (Part 1, Step 5).

1. **Dashboard:** click **+ New project**. Tick **Work project**. Type the ID (for example `ABC-123`),
   a title, and paste the Jira description. The app makes the project's brain folder
   (`projects\ABC-123\` in your second brain, the description in its `requirements.md`) and the
   folder `work_repos\ABC-123\` for the code.
2. **Start Claude inside that folder.** Use the project folder itself, never all of `work_repos`:

   Windows:

   ```powershell
   cd $HOME\Desktop\work_repos\ABC-123
   claude
   ```

   Mac:

   ```bash
   cd ~/Desktop/work_repos/ABC-123
   claude
   ```

   (In VS Code: File → Open Folder → the project folder, then start Claude.)
3. **First sessions: make the ticket clear.** Type `clear this ticket`. Claude sets the folder up,
   reads `requirements.md` in the brain folder, and asks you four questions, one at a time. "I don't know" is a good answer.
   Then it writes the questions for the ticket's creator. Send them, and come back with the reply
   (paste it, or say it in your own words). This goes on until the creator says a clear yes.
   Until then: no plan, no code.
4. **Next session: the plan.** Type `/clear`, then `plan the milestones`. Claude writes the
   milestones (M1, M2, …) in `requirements.md` and short steps in `plan.md`, both in the brain
   folder. You approve the plan.
5. **Every session after that: one milestone.** Type `build the next milestone`. Claude writes the
   test first, then the code, proves it, has it reviewed by a strict reviewer, ticks it, commits
   the code, adds the dated line to `handoff.md` in the brain, then stops. The dashboard shows it
   at once: it reads the brain and git.
6. **After the last milestone:** Claude writes a short message for the creator. Their yes closes
   the ticket. A new wish later on is a new ticket: start again at step 1, with a new ID.
7. **Finished?** Once the ticket is closed, its dashboard row shows a green **✓ Complete**: click it
   to move the project to the Completed tab: the repo goes to your folder for completed projects and
   the brain folder to `completed_projects\`.

---

## Something wrong?

- Run the check: `.venv\Scripts\python check_setup.py` (Mac: `.venv/bin/python3 check_setup.py`).
  It says what to fix and never shows your tokens, so it's safe to show a colleague.
- Then see the "Something went wrong" table in README.md.
