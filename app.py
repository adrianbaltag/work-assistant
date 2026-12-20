"""Work Assistant: a local web page over your project notes.

Run it:   python app.py      then open http://127.0.0.1:5050
"""
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

import brain_projects
import claude_chat
import ideas
import notes
import prod_folder
import second_brain
import slack_inbox
import slack_live
import todos

SETTINGS_FILE = notes.SETTINGS_FILE
load_settings = notes.load_settings     # lives in notes.py so helper scripts can read settings without Flask
PORT = 5050         # not 5000: macOS AirPlay Receiver uses that port
OVERVIEW_FIELDS = ["title", "priority", "tags", "jira"]        # Save changes writes these into overview.md
HANDOFF_FIELDS = {"working_on": "## Now working on", "next": "## Next up"}  # and these into handoff.md (no repo only)
UPLOAD_LIMIT_MB = 50
LOCKED = notes.LOCKED
UNREADABLE = "Could not read {}. Is it open in another program (e.g. Excel)? Close it and reload this page (F5)."
FILE_PROBLEM = ("Could not read or change {} ({}). Check that the disk or network drive is there and not full, "
                "then try again.")
TODO_ODD = "The page sent something odd. Reload the page (F5) and try again."
TODO_ROW = {"row": int, "text": str}     # which todo a change is for: its place in todos.md + its words
IDEA_ROW = {"row": int, "name": str}     # which idea: its place in ideas.md + its name
CRASHED = ("Something went wrong inside the app. Reload the page (F5) and try again. "
           "If it happens again, look at the terminal where the app runs.")

# The card's Note / Blocker / Unblock box (api_message): its line under ## Last update of handoff.md
MESSAGE_WORDS = {"note": "Dashboard note", "blocker": "Dashboard blocker", "unblock": "Dashboard unblock"}
NO_WORDS = "The message is empty. Type a few words first."
NO_BLOCKER = "Your blocker is already off. Reload the page (F5) to see the card as it is now."
CHANGED = "A page of this project changed since you opened it."

# ✓ Complete (api_complete): why a card can't move to Completed yet.
NOT_CLOSED = ("{} is still in progress: its ticket is not closed yet (or it was reopened). Finish it with Claude "
              "(or tell Claude \"this ticket is done\"), then Complete it.")
FOLDER_AWAY = ("Can't see the repo folder of {} right now (moved, or the VPN is off). Connect it, "
               "then try Complete again.")
# ✓ Complete moves the repo from work_repos to PROD_SCRIPTS and the brain folder to completed_projects/; Restore
# moves both back. Nothing half done.
COMPLETED_LINE = {"closed": "Completed: ticket closed"}     # its line under ## Last update; any other = "Completed"
NEED_FOLDER = "Choose the folder for completed projects first."
FOLDER_LOCKED = ("Could not move the folder {}: a program has a file open in it (VS Code, Claude Code, Excel ...). "
                 "Close that program, then try again. Nothing moved.")
OTHER_DRIVE = ("Could not move the folder {}: your folder for completed projects is on another drive. Delete the "
               "hidden .work-assistant-completed file in it, click ✓ Complete again and pick a folder on the same "
               "drive as {}. Nothing moved.")
CANT_MAKE = ("Could not make the folder {} or its small hidden file ({}). Type another folder in the box, or check "
             "that you may save files there. Nothing moved.")
NOT_IN_WORK_REPOS = ("The folder of {} is at {}, not in your work_repos folder ({}), so nothing moved. Move the folder "
                    "into work_repos (or fix work_repos_folder= in settings.ini and restart the app), then click "
                    "✓ Complete again.")
ODD_PROD_FOLDER = ("The project says its repo is at {}, which is not a place the app moves folders from (your user "
                   "folder, or work_repos's drive). Nothing moved. Fix or empty the repo: line of its overview.md "
                   "(in completed_projects), then click Restore again.")
STUCK = ("Could not finish the move of {}: its folder is now at {} and could not be put back. Close any program "
         "using it and move it back yourself, then try again.")
RESTORE_CLASH = ("{1} already has a folder named {0}. Restore never overwrites it: rename or move that folder, "
                 "then click Restore again. Nothing moved.")
NO_WORK_REPOS = ("Can't put the folder back from {}: the app can't find your work_repos folder (work_repos_folder= "
                "in settings.ini, or the drive is away). Fix that, restart the app, then click Restore again. "
                "Nothing moved.")
FOLDER_MISSING = ("The project is back, but its repo was not at {} (moved or deleted?), so only its brain folder "
                  "came back.")
BRAIN_PROBLEM = "Nothing moved: {} Fix that, then try again."


class PageSentOdd(Exception):
    """The JSON the page sent is missing something or is not JSON at all. Answered with TODO_ODD."""


class Finding(NamedTuple):
    """One line of the settings check. level = "ok", "bad", "warn" or "skip"."""
    level: str
    text: str
    stops_app: bool = True      # for a "bad" one: the app refuses to start. Not for a folder that is away
                                # (work_repos_folder: its box just greys)


def validate_settings(path=None):
    """The one settings check: the app start-up and check_setup.py both use it.

    Returns (settings dict, slack settings, findings). settings is None when settings.ini is missing or
    unreadable (then there is one "bad" finding and the slack settings are the defaults).
    path=None = the real settings.ini. Nothing is raised: every mistake is a Finding in plain English.
    """
    slack = slack_inbox.slack_settings({})
    try:
        settings = load_settings() if path is None else load_settings(path)
    except SystemExit as err:
        return None, slack, [Finding("bad", str(err))]
    found = [Finding("ok", f"settings.ini found ({path or SETTINGS_FILE})"), check_brain_folder(settings)]
    found.append(check_work_repos_folder(settings.get("work_repos_folder", "").strip()))
    try:
        read_text_limit(settings.get("text_limit", ""))
    except SystemExit as err:
        found.append(Finding("bad", str(err)))
    try:
        slack = slack_inbox.slack_settings(settings)
    except SystemExit as err:
        found.append(Finding("bad", str(err)))
    if settings.get("jira_url", "").strip() and not read_jira_url(settings["jira_url"]):
        found.append(Finding("warn", "jira_url= must start with https:// (or http://). Until then, Open in Jira is off."))
    return settings, slack, found


def check_brain_folder(settings):
    """One Finding for brain_folder=: the second brain is where the dashboard reads every project from, so the app
    can't start without it."""
    folder, why = second_brain.brain_folder(settings)
    if folder is None:
        return Finding("bad", why.replace("then start a new session", "then start the app again"))
    if not folder.is_dir():
        return Finding("bad", f"brain_folder= {folder} is not there yet. Make the folder (or fix the path in "
                              "settings.ini), then start the app again." + notes.path_hint(str(folder)))
    return Finding("ok", f"brain_folder: {folder}")


def check_work_repos_folder(folder):
    """One Finding for work_repos_folder=. Blank is fine: sync with work_repos is optional."""
    if not folder:
        return Finding("skip", "work_repos_folder= not set: sync with work_repos and the Work project box are off (optional).")
    if not Path(folder).is_dir():
        return Finding("bad", f"work_repos_folder= {folder} does not exist. Fix the path in settings.ini, "
                              "or leave it blank to turn sync with work_repos off." + notes.path_hint(folder),
                       stops_app=False)
    try:
        count = sum(1 for f in Path(folder).iterdir() if f.is_dir() and not f.name.startswith((".", "_")))
    except OSError as err:
        return Finding("bad", f"work_repos_folder= {folder} can't be read ({err.strerror or err}). "
                              "Check the path and that you may open it.", stops_app=False)
    return Finding("ok", f"work_repos_folder: {folder} ({count} project folders)")


def read_text_limit(value):
    """text_limit= as a number of characters (empty = the default). A bad value stops the app."""
    value = str(value).strip().replace("_", "")
    if not value:
        return claude_chat.TEXT_CAP
    if value.isdecimal() and int(value) > 0:
        return int(value)
    raise SystemExit(f'text_limit= in settings.ini must be a whole number of characters, like 200000 '
                     f'(no commas). It is "{value}".')


def read_jira_url(value):
    """jira_url= without a trailing /, or "" (Open in Jira off) when it isn't a web address."""
    value = value.strip().rstrip("/")
    if not value.startswith(("http://", "https://")):
        return ""       # "jira.example.com" alone would open as a page of this app, not Jira
    return value


CLAUDE_LINE = "Notes for this project (requirements, plan, handoff): second brain, projects/{}/."   # as the move script


def ticket_key(name):
    """The Jira key a project name stands for, in capitals ("abc-123" -> "ABC-123"), or "" when it isn't one."""
    return name.upper() if notes.TICKET_ID.fullmatch(name.upper()) else ""


def requirements_text(name, description, created_by):
    """A work project's requirements.md: only the pasted ticket under its heading (Claude writes the rest above it).
    "" = nothing was pasted and no Created by: no page then."""
    description = "\n".join(description.strip().splitlines())      # pasted text may have Windows line ends
    if not (description or created_by):
        return ""
    return f"# {name}\n\n{brain_projects.TICKET_HEADING}\nCreated by: {created_by}\n\n{description}\n"


def same_folder(a, b):
    return os.path.normcase(str(a)) == os.path.normcase(str(b))     # Windows: case does not matter


class PagesPutBack:
    """with PagesPutBack(folder, log): ...  When the block fails, overview.md and handoff.md of that brain folder are
    put back as they were before it (a page that was not there is taken away again), and the error goes on."""

    PAGES = (brain_projects.OVERVIEW, brain_projects.HANDOFF)

    def __init__(self, folder, log):
        self.folder, self.log = Path(folder), log
        self.before = {}

    def __enter__(self):
        for name in self.PAGES:
            path = self.folder / name
            self.before[name] = path.read_bytes() if path.is_file() else None
        return self

    def __exit__(self, kind, err, trace):
        if kind is None:
            return False
        for name, data in self.before.items():
            path = self.folder / name
            try:
                if data is None:
                    path.unlink(missing_ok=True)
                elif not path.is_file() or path.read_bytes() != data:
                    side = path.with_name(f".{name}.putback")
                    side.write_bytes(data)
                    os.replace(side, path)
            except OSError as problem:
                self.log.error("%s could not be put back after a failed save (%s)", path, problem)
        return False            # the error goes on to the route


def folder_problem(err, name, work_repos):
    """Plain words for a ticket folder that could not move between work_repos and PROD_SCRIPTS."""
    if isinstance(err, PermissionError):
        return FOLDER_LOCKED.format(name)
    if prod_folder.other_drive(err):
        return OTHER_DRIVE.format(name, work_repos)
    return FILE_PROBLEM.format(f"the folder {name}", err.strerror or err)


def open_in_file_manager(path):
    """Show a folder in Windows Explorer (Finder on a Mac). Tests swap this for a fake."""
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=True)


def create_app(brain_folder=None, jira_url="", claude=claude_chat.make_client, model="", text_limit="",
               slack=None, work_repos_folder="", home=None):
    """Build the Flask app. No brain folder given = a real run: read it (and jira_url, model, text_limit,
    work_repos_folder, the slack_ lines) from settings.ini, and start the Slack part.

    brain_folder = the second brain: every project is read from it and every button writes into it.
    claude = a function that returns the Claude client; tests pass one that returns a fake.
    slack = the running Slack part (slack_live.Live); tests pass a fake, or none = "not connected".
    work_repos_folder = where the repos are, and where + New project also makes one when "Work project" is ticked
    ("" = box greyed).
    home = the user folder, where PROD_SCRIPTS is searched for and must be (tests pass a fake one).
    """
    slack_settings = None
    if brain_folder is None:
        settings, slack_settings, findings = validate_settings()
        stops = [f.text for f in findings if f.level == "bad" and f.stops_app]
        if stops:       # one short message with every mistake: SystemExit prints it, no traceback
            raise SystemExit("Work Assistant did not start. Fix this in settings.ini, then start it again "
                             "(python check_setup.py checks everything):\n- " + "\n- ".join(stops))
        jira_url = settings.get("jira_url", "")
        model = settings.get("model", "")
        text_limit = settings.get("text_limit", "")
        work_repos_folder = settings.get("work_repos_folder", "")
        brain_folder = second_brain.brain_folder(settings)[0]
        if brain_folder is None:
            raise SystemExit("Work Assistant did not start: it needs brain_folder= in settings.ini, the folder of "
                             "your second brain. Add it, then start the app again.")
    brain_folder = Path(brain_folder)
    model = model.strip() or claude_chat.DEFAULT_MODEL
    work_repos_folder = work_repos_folder.strip()
    user_home = Path(home) if home else Path.home()     # (a route below is called home)
    # work_repos on another drive (D:): PROD_SCRIPTS may be on that drive too, as a move between drives fails
    work_root, work_near = prod_folder.work_drive(user_home, work_repos_folder)
    prod_roots = [work_root] if work_root else []
    text_limit = read_text_limit(text_limit)
    jira_url = read_jira_url(jira_url)
    if slack_settings is not None:      # last: a bad setting above stops the app with no Slack threads running
        slack = slack_live.start(slack_settings, slack_inbox.Inbox())
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = UPLOAD_LIMIT_MB * 1024 * 1024
    # Only this page's own address. Without it a website can point its own name at 127.0.0.1 (DNS rebinding)
    # and talk to the app: same_site_only below can't tell, because that name is then "the same site".
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]

    @app.before_request
    def same_site_only():
        """Refuse saves sent by other websites open in the same browser (they could upload or archive files)."""
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and urlparse(origin).netloc != request.host:
            return jsonify(error="Refused: this request came from another website."), 403

    @app.errorhandler(413)
    def too_big(_):
        return jsonify(error=f"Upload too big ({UPLOAD_LIMIT_MB} MB max at once)."), 413

    @app.errorhandler(PageSentOdd)
    def page_sent_odd(_):
        return jsonify(error=TODO_ODD), 400

    @app.errorhandler(Exception)
    def anything_else(err):
        """Last net: every error the page gets is JSON in plain English, never an HTML traceback page."""
        if isinstance(err, HTTPException):
            return err                      # 404, 413 ... answer as they always did
        if isinstance(err, (UnicodeDecodeError, OSError)):
            app.logger.error("A file could not be read or changed", exc_info=err)     # what failed, for the terminal
        if isinstance(err, UnicodeDecodeError):
            return jsonify(error=notes.NOT_UTF8.format("A page or file in this project")), 400
        if isinstance(err, (notes.Locked, brain_projects.PageProblem)):
            return jsonify(error=str(err)), 400         # it already names the file
        if isinstance(err, OSError):
            name = Path(err.filename).name if err.filename else "a file"
            if isinstance(err, PermissionError):
                return jsonify(error=LOCKED.format(name)), 400
            return jsonify(error=FILE_PROBLEM.format(name, err.strerror or err)), 400
        app.logger.exception("Unexpected error")      # the details stay in the terminal, not on the page
        return jsonify(error=CRASHED), 500

    def page_json(**fields):
        """The JSON body the page sent, as a dict. fields name=type: each must be there with that type.

        Anything else raises PageSentOdd (a plain message) instead of a KeyError traceback.
        """
        data = request.get_json(silent=True)
        if not (isinstance(data, dict) and all(isinstance(data.get(name), kind) for name, kind in fields.items())):
            raise PageSentOdd()
        return data

    def work_repos_problem():
        """Why the Work project box is off, or "" when work_repos_folder= is set and the folder is there."""
        if not work_repos_folder:
            return "Add work_repos_folder= to settings.ini, then restart the app."
        if not Path(work_repos_folder).is_dir():
            return (f"Can't find the folder {work_repos_folder}. Fix work_repos_folder= in settings.ini, "
                    "then restart the app." + notes.path_hint(work_repos_folder))
        return ""

    @app.get("/")
    def home():
        problem = work_repos_problem()
        return render_template("index.html", work_repos=not problem, work_repos_problem=problem,
                               todo_empty=todos.EMPTY, todo_max=todos.MAX_LENGTH,
                               idea_max=ideas.MAX_LENGTH)

    @app.get("/api/projects")
    def api_projects():
        """The dashboard list: every project in the second brain (projects/), and the Completed tab
        (completed_projects/). Worked out from the pages and git on every read: nothing is copied."""
        now = datetime.now()
        if not brain_folder.is_dir():
            return jsonify(error=f"Can't open your second brain folder {brain_folder}. Check brain_folder= in "
                                 "settings.ini (and the VPN, for a network drive). After changing settings.ini, "
                                 "restart the app." + notes.path_hint(str(brain_folder))), 500
        rows = brain_projects.list_projects(brain_folder, work_repos_folder, now)
        return jsonify(today=now.strftime("%Y-%m-%d"), projects=rows,
                       completed=brain_projects.list_completed(brain_folder))

    @app.post("/api/projects")
    def api_new_project():
        """+ New project. JSON {id, title, work, description, created_by, idea?}.

        The ID is cleaned ("my idea" -> "my_idea"; work "abc-123" -> "ABC-123") and becomes the brain folder
        projects/<ID>/ with its overview.md and its index line. work = true: the pasted ticket (description, Created
        by) becomes its requirements.md, and work_repos/<ID>/ is made with a CLAUDE.md that names the brain folder.
        idea = {row, name} ("Start as project" on the Ideas page): its details become the Goal, then it leaves the list.
        """
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        project_id = secure_filename(str(data.get("id") or ""))     # "or": a JSON null must not become "None"
        if not project_id:
            return jsonify(error="Type a ticket ID or a short name (letters, digits, - or _)."), 400
        work = data.get("work") is True
        key = ticket_key(project_id)
        if work and key:
            project_id = key                    # work "abc-123" = Jira key ABC-123 (folders and jira:)
        problem = work_repos_problem() if work else ""
        if problem:
            return jsonify(error=f"Work project is off. {problem} For a personal idea, untick Work project."), 400
        description = str(data.get("description") or "")
        created_by = str(data.get("created_by") or "").strip()
        idea = which = None
        if "idea" in data and data["idea"] is not None:     # "Start as project" on the Ideas page
            which = data["idea"]
            if not (isinstance(which, dict) and all(type(which.get(k)) is kind for k, kind in IDEA_ROW.items())):
                return jsonify(error=TODO_ODD), 400
            try:
                idea = ideas.get(brain_folder, which["row"], which["name"])
            except ideas.ListChanged:
                return jsonify(error=ideas.STALE_IDEA), 409
            except ideas.Unreadable as err:
                app.logger.warning("%s can't be read for Start as project (%s)", ideas.IDEA_FILE, err)
                return jsonify(error=str(err)), 400
        # Work project: the Ticket description as you left it in the form (you may have edited the idea's details
        # there). Personal project: that box is hidden, so the idea's details as saved.
        goal = (description if work else idea["details"]) if idea else ""
        ticket = requirements_text(project_id, description, created_by) if work else ""
        try:
            brain_projects.refuse_secret(ticket, "the ticket")
            folder = brain_projects.new_project(brain_folder, project_id, str(data.get("title") or ""), goal,
                                                jira=key if work or key == project_id else "")
        except FileExistsError:
            return jsonify(error=f'A project named "{project_id}" already exists. Pick another name.'), 400
        except (ValueError, second_brain.BrainError) as err:
            return jsonify(error=str(err)), 400
        said = []           # extra lines for the page to show after the card opens
        if work:
            try:
                if ticket:
                    notes.safe_write(folder / brain_projects.REQUIREMENTS, ticket)
                made = start_repo_folder(project_id)
            except OSError as err:
                return jsonify(error=f"The project {project_id} was made, but not its ticket page or its work_repos "
                                     f"folder ({err.strerror or err}). Is {work_repos_folder} reachable? "
                                     "Make the folder there by hand."), 400
            if not made:
                said.append(f"work_repos\\{project_id}\\ already existed: kept as it was.")
        if idea:
            said += idea_remove(which)      # only now: a failure above (e.g. the work folder) keeps the idea
        return jsonify(id=project_id, note=" ".join(said)) if said else jsonify(id=project_id)

    def start_repo_folder(name):
        """work_repos/<name>/ with a CLAUDE.md that names the project's brain folder. False = it was there already:
        it is never touched then."""
        repo = Path(work_repos_folder) / name
        if os.path.lexists(repo):
            return False
        repo.mkdir()
        notes.safe_write(repo / "CLAUDE.md", f"{CLAUDE_LINE.format(name)}\n")
        return True

    def idea_remove(which):
        """Take the idea off the list once its project is made. Returns lines for the page, [] when it worked."""
        try:
            ideas.delete(brain_folder, which["row"], which["name"])
        except (ideas.ListChanged, ideas.Unreadable, OSError) as err:
            app.logger.warning("The idea %r could not be removed from %s (%s)", which["name"], ideas.IDEA_FILE, err)
            return [f'The project was made, but the idea "{which["name"]}" is still in the list. '
                    "Delete it on the Ideas page."]
        return []

    def brain_or_404(project_id):
        """The project's folder in the second brain, or a 404 for an unknown or unsafe name."""
        folder = brain_projects.find_project(brain_folder, project_id)
        if folder is None:
            abort(404)
        return folder

    def has_repo(folder):
        """True when the project's repo folder is there: its handoff is then Claude's to write (Working on, Next)."""
        return brain_projects.repo_there(brain_projects.repo_of(folder, work_repos_folder))

    @app.get("/api/projects/<project_id>")
    def api_project(project_id):
        """Everything the project card needs, from its brain folder and its repo. stamp = the version of
        overview.md and handoff.md (brain_projects.card_stamp). pages = the names of its .md pages (they open read
        only); files = meetings, drafts, raw."""
        folder = brain_or_404(project_id)
        try:
            stamp = brain_projects.card_stamp(folder)
            project = brain_projects.read_project(folder, work_repos_folder, datetime.now())
            text = brain_projects.page_text(folder, brain_projects.OVERVIEW)
        except brain_projects.PageProblem as err:
            return jsonify(error=str(err)), 400
        return jsonify(project=project, text=text, stamp=stamp, jira_url=jira_url, history=project["history"],
                       pages=brain_projects.page_names(folder), files=brain_projects.list_files(folder),
                       git=project["git"], notes_behind=project["notes_behind"])

    @app.get("/api/projects/<project_id>/pages/<name>")
    def api_open_page(project_id, name):
        """One of the project's pages, read only: the dashboard does not edit the brain's pages."""
        folder = brain_or_404(project_id)
        path = brain_projects.page_path(folder, name)
        if path is None:
            abort(404)
        try:
            text = brain_projects.page_text(folder, name)
        except brain_projects.PageProblem as err:
            return jsonify(error=str(err)), 400
        return jsonify(name=name, text=text, read_only=True)

    def chat_input():
        """Read {question, history: [{role, text}, ...]} sent by the page. Returns (question, history, error).

        The page keeps the chat (forgotten when you close it) and sends it all back each time.
        """
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        question = str(data.get("question") or "").strip()
        history = data.get("history") or []
        if not question:
            return question, history, "Type a question first."
        if not (isinstance(history, list) and all(
                isinstance(t, dict) and t.get("role") == ("user", "assistant")[i % 2] and isinstance(t.get("text"), str)
                for i, t in enumerate(history))):     # you, Claude, you, Claude, ...
            return question, history, "The chat got mixed up. Reload the page and ask again."
        return question, history, None

    @app.post("/api/ask")
    def api_ask_all():
        """The global Ask Claude page: a question about every open project. Answers only, no proposals."""
        question, history, error = chat_input()
        if error:
            return jsonify(error=error), 400
        context, skipped = claude_chat.all_projects_context(brain_folder, work_repos_folder, datetime.now(), text_limit)
        try:
            reply, _ = claude_chat.ask(claude(), model, context, history, question, system=claude_chat.ALL_SYSTEM)
        except claude_chat.ClaudeError as err:
            return jsonify(error=str(err)), 502
        return jsonify(reply=reply, skipped=skipped)

    @app.post("/api/projects/<project_id>/ask")
    def api_ask(project_id):
        """Ask Claude about one project: it reads the project's brain pages. stamp = card_stamp when Claude read
        them: Approve saves nothing when a page changed since."""
        folder = brain_or_404(project_id)
        question, history, error = chat_input()
        if error:
            return jsonify(error=error), 400
        stamp = brain_projects.card_stamp(folder)
        context, skipped = claude_chat.project_context(folder, datetime.now(), text_limit)
        try:
            reply, proposal = claude_chat.ask(claude(), model, context, history, question, can_propose=True,
                                              linked=has_repo(folder))
        except claude_chat.ClaudeError as err:
            return jsonify(error=str(err)), 502
        return jsonify(reply=reply, proposal=proposal, skipped=skipped, stamp=stamp)

    @app.post("/api/projects/<project_id>/apply")
    def api_apply(project_id):
        """Approve: save what Claude proposed. JSON {proposal, stamp} (stamp = from the /ask answer).

        The fields go to overview.md (Working on and Next to handoff.md), the history line under ## Last update,
        the note to meetings/<today>.md. If a page changed since Claude read it, nothing is saved (409).
        All or nothing: a save that fails puts back what was already written.
        """
        folder = brain_or_404(project_id)
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        try:
            proposal = claude_chat.clean_proposal(data.get("proposal"), has_repo(folder))   # never trust the page blindly
        except ValueError as err:
            return jsonify(error=str(err)), 400
        if not proposal:
            return jsonify(error="Nothing to apply."), 400
        stale = jsonify(error="This project changed since Claude read it. Ask Claude again."), 409
        if brain_projects.card_stamp(folder) != data.get("stamp"):
            return stale
        now = datetime.now()
        changes = {f["field"]: f["value"] for f in proposal["fields"]}
        session = None
        try:
            with all_or_nothing(folder):
                write_fields(folder, changes)
                if proposal["history_line"]:
                    brain_projects.add_update(folder, f"Claude (you approved): {proposal['history_line']}", now)
                if proposal["session_note"]:
                    brain_projects.refuse_secret(proposal["session_note"], "the note")
                    (folder / "meetings").mkdir(exist_ok=True)
                    session = notes.free_name(folder / "meetings", f"{now:%Y-%m-%d}.md", now)
                    notes.safe_write(session, proposal["session_note"] + "\n")
        except ValueError as err:
            return jsonify(error=str(err)), 400
        except OSError as err:
            if session:
                session.unlink(missing_ok=True)
            return jsonify(error=str(err) if isinstance(err, notes.Locked) else LOCKED.format("a page")), 400
        return jsonify(stamp=brain_projects.card_stamp(folder), session=session.name if session else None)

    @app.post("/api/projects/<project_id>/open-folder")
    def api_open_folder(project_id):
        """The page can't open folders on your disk, so Python asks the computer to do it: the brain folder."""
        folder = brain_or_404(project_id)
        try:
            open_in_file_manager(folder)
        except (OSError, subprocess.SubprocessError):
            return jsonify(error=f"Could not open {folder}. Open it yourself in File Explorer."), 400
        return jsonify(ok=True)

    def all_or_nothing(folder):
        """A with-block that writes overview.md and handoff.md: if anything in it fails, both pages are put back as
        they were (a handoff.md that was not there is taken away again), and the error goes on."""
        return PagesPutBack(folder, app.logger)

    def write_fields(folder, changes):
        """Write {field: value}: OVERVIEW_FIELDS into overview.md, HANDOFF_FIELDS into handoff.md (set_section).
        A project with a repo keeps its handoff as Claude wrote it: Working on and Next are left out then."""
        overview = {k: v for k, v in changes.items() if k in OVERVIEW_FIELDS}
        handoff = {} if has_repo(folder) else {k: v for k, v in changes.items() if k in HANDOFF_FIELDS}
        for value in [*overview.values(), *handoff.values()]:     # every value checked before anything is written
            brain_projects.refuse_secret(value)
        if overview:
            brain_projects.set_overview(folder, overview)
        for key, value in handoff.items():
            brain_projects.set_section(folder, HANDOFF_FIELDS[key], value)

    @app.post("/api/projects/<project_id>/fields")
    def api_save_fields(project_id):
        """Save changes. JSON {fields: {name: value}, stamp, force?}: only the fields that are sent are written
        (the page sends the boxes you changed), every other line of the pages stays as it is.

        title, priority, tags, jira go to overview.md. Working on and Next go to handoff.md, only for a project with
        no repo (with one, its handoff is Claude's). 409 = a page changed since the card opened; the page then offers
        "Save mine anyway" (force=true) or "Load the new version".
        """
        folder = brain_or_404(project_id)
        data = page_json(fields=dict, stamp=str)
        sent = data["fields"]
        fields = {k: " ".join(str(sent[k]).split()) for k in [*OVERVIEW_FIELDS, *HANDOFF_FIELDS] if k in sent}
        if "title" in fields and not fields["title"]:
            return jsonify(error="Give the project a name first."), 400
        if brain_projects.card_stamp(folder) != data["stamp"] and data.get("force") is not True:
            return jsonify(error=CHANGED), 409
        try:
            with all_or_nothing(folder):
                write_fields(folder, fields)
        except ValueError as err:
            return jsonify(error=str(err)), 400
        return jsonify(stamp=brain_projects.card_stamp(folder))

    # ---------- the card's Note / Blocker / Unblock box ----------

    @app.post("/api/projects/<project_id>/message")
    def api_message(project_id):
        """The card's Note / Blocker / Unblock box. JSON {kind: "note" | "blocker" | "unblock", text}.

        Note = one dated line under ## Last update of handoff.md ("Dashboard note: text"; handoff.md is made when
        there is none). Blocker = that, and my_blocker in overview.md gets the reason. Unblock = that, and my_blocker
        is emptied (no words needed). Nothing is left anywhere else: Claude reads the handoff in its next session.
        All or nothing. Answers {stamp, before}: the card stamp after and before.
        """
        folder = brain_or_404(project_id)
        data = page_json(kind=str, text=str)
        kind, text = data["kind"], " ".join(data["text"].split())      # one line
        if kind not in MESSAGE_WORDS:
            raise PageSentOdd()
        if kind != "unblock" and not text:
            return jsonify(error=NO_WORDS), 400
        if kind == "unblock" and not brain_projects.read_overview(folder)["my_blocker"]:
            return jsonify(error=NO_BLOCKER), 400
        before = brain_projects.card_stamp(folder)
        line = f"{MESSAGE_WORDS[kind]}: {text}" if text else MESSAGE_WORDS[kind]
        try:
            brain_projects.refuse_secret(text)
            with all_or_nothing(folder):
                if kind != "note":
                    brain_projects.set_overview(folder, {"my_blocker": text if kind == "blocker" else ""})
                brain_projects.add_update(folder, line, datetime.now())
        except ValueError as err:
            app.logger.warning("Card message for %s not saved: %s", project_id, err)
            return jsonify(error=str(err)), 400
        return jsonify(stamp=brain_projects.card_stamp(folder), before=before)

    # ---------- the files in meetings/, drafts/ and raw/ ----------

    def file_or_404(project_id, dir, name):
        """(brain folder, file path) of a file in the project's meetings/, drafts/ or raw/, or a 404 (missing,
        another folder, an unsafe name)."""
        folder = brain_or_404(project_id)
        path = brain_projects.file_path(folder, dir, name)
        if path is None or not path.is_file():
            abort(404)
        return folder, path

    def typed_name():
        """The name the user typed, made safe: "my notes?.md" -> "my_notes.md". None if nothing is left."""
        return secure_filename(str(page_json().get("name", ""))) or None

    @app.get("/api/projects/<project_id>/files/<dir>/<name>")
    def api_open_file(project_id, dir, name):
        _, path = file_or_404(project_id, dir, name)
        stamp = notes.file_stamp(path)
        return jsonify(stamp=stamp, size=path.stat().st_size, **notes.read_file(path))

    @app.get("/api/projects/<project_id>/files/<dir>/<name>/bytes")
    def api_file_bytes(project_id, dir, name):
        """The file itself, for the image preview. Images only: an .html file shown here could run scripts."""
        _, path = file_or_404(project_id, dir, name)
        if path.suffix.lower() not in notes.IMAGE_TYPES:
            abort(404)
        return send_file(path, max_age=0)

    @app.post("/api/projects/<project_id>/files/<dir>")
    def api_new_file(project_id, dir):
        folder = brain_or_404(project_id)
        if dir not in brain_projects.FILE_FOLDERS:
            abort(404)
        name = typed_name()
        if not name:
            return jsonify(error="Use letters, numbers, - _ and . in the name."), 400
        try:
            notes.new_file(folder, dir, name)
        except FileExistsError:
            return jsonify(error=f"{dir}\\{name} already exists."), 400
        except OSError:
            return jsonify(error=LOCKED.format(f"{dir}\\{name}")), 400
        return jsonify(name=name)

    @app.post("/api/projects/<project_id>/files/<dir>/<name>")
    def api_save_file(project_id, dir, name):
        """409 = the file changed since it was opened, as for Save changes."""
        folder, path = file_or_404(project_id, dir, name)
        if notes.read_file(path)["kind"] != "text":
            return jsonify(error="This file is not text, so it can't be edited here."), 400
        data = page_json(text=str, stamp=str)
        try:
            brain_projects.refuse_secret(data["text"], name)
            stamp = notes.write_file(path, folder, data["text"], data["stamp"],
                                     datetime.now(), force=data.get("force", False))
        except notes.StaleNote:
            return jsonify(error="This file changed since you opened it."), 409
        except ValueError as err:
            return jsonify(error=str(err)), 400
        except OSError:
            return jsonify(error=LOCKED.format(name)), 400
        return jsonify(stamp=stamp)

    @app.post("/api/projects/<project_id>/files/<dir>/<name>/rename")
    def api_rename_file(project_id, dir, name):
        _, path = file_or_404(project_id, dir, name)
        new_name = typed_name()
        if not new_name:
            return jsonify(error="Use letters, numbers, - _ and . in the name."), 400
        try:
            notes.rename_file(path, new_name)
        except FileExistsError:
            return jsonify(error=f"{dir}\\{new_name} already exists."), 400
        except OSError:
            return jsonify(error=LOCKED.format(name)), 400
        return jsonify(name=new_name)

    @app.post("/api/projects/<project_id>/files/<dir>/<name>/delete")
    def api_delete_file(project_id, dir, name):
        folder, path = file_or_404(project_id, dir, name)
        try:
            notes.archive_file(path, folder, datetime.now())
        except OSError:
            return jsonify(error=LOCKED.format(name)), 400
        return jsonify(ok=True)

    @app.post("/api/projects/<project_id>/upload")
    def api_upload(project_id):
        """Upload button, drag-and-drop and pasted screenshots. Always into raw/, never overwrites."""
        folder = brain_or_404(project_id)
        now = datetime.now()
        try:
            names = [notes.save_upload(folder, secure_filename(f.filename or "") or "upload", f.read(), now)
                     for f in request.files.getlist("files")]
        except OSError:
            return jsonify(error=LOCKED.format(f"the {notes.UPLOAD_DIR} folder")), 400
        return jsonify(names=names)

    # ---------- Completed tab: ✓ Complete, Restore ----------

    def not_here():
        """Folders PROD_SCRIPTS must never be in."""
        return [f for f in (work_repos_folder, str(brain_folder)) if f]

    @app.get("/api/prod-folder")
    def api_prod_folder():
        """Where ✓ Complete would move a repo: the tagged folder, or None (the page then asks once)."""
        found = prod_folder.find(user_home, not_here(), work_near, prod_roots)
        return jsonify(folder=str(found) if found else None, suggest=prod_folder.suggestion(user_home, work_near))

    @app.post("/api/projects/<project_id>/complete")
    def api_complete(project_id):
        """✓ Complete: the repo (when there is one) moves from work_repos to PROD_SCRIPTS, and the brain folder
        from projects/ to completed_projects/ with its index line. The overview's repo: line then names where the
        repo went, and a "Completed" line goes under ## Last update. All of it or nothing.
        JSON {"prod_folder": path} = the one-time box's answer; without it the tagged folder is used.
        """
        folder = brain_or_404(project_id)
        named = brain_projects.read_overview(folder)["repo"]
        repo = brain_projects.repo_of(folder, work_repos_folder)
        linked = brain_projects.repo_there(repo)
        if not linked and (named or (work_repos_folder and not Path(work_repos_folder).is_dir())):
            return jsonify(error=FOLDER_AWAY.format(project_id)), 400      # it has a repo, but it is away now
        ready = brain_projects.ready_to_complete(folder, linked)
        if not ready:
            return jsonify(error=NOT_CLOSED.format(project_id)), 400
        now = datetime.now()
        moved = None
        if linked:
            moved = move_repo_out(project_id, repo, now)
            if not isinstance(moved, Path):
                return moved                                    # an error answer: nothing moved
        try:
            with all_or_nothing(folder):
                if moved:
                    brain_projects.set_overview(folder, {"repo": str(moved)})
                brain_projects.add_update(folder, COMPLETED_LINE.get(ready, "Completed"), now)
                second_brain.move_project_folder(brain_folder, folder.name, done=True, now=now)
        except (OSError, ValueError, second_brain.BrainError, brain_projects.PageProblem) as err:
            app.logger.error("Complete of %s failed: its brain folder did not move", project_id, exc_info=err)
            if moved:
                stuck = move_back(project_id, moved, repo)
                if stuck:
                    return stuck
            return jsonify(error=BRAIN_PROBLEM.format(brain_words(err))), 400
        return jsonify(ok=True)

    def brain_words(err):
        """Plain words for a brain folder that could not move."""
        if isinstance(err, (FileExistsError, ValueError, second_brain.BrainError, brain_projects.PageProblem)) \
                and err.args and isinstance(err.args[0], str):
            return str(err)             # already plain words: a page that can't be read, a name taken ...
        if isinstance(err, PermissionError):
            return LOCKED.format("the project's brain folder")
        return FILE_PROBLEM.format("the project's brain folder", err.strerror or err)

    def move_repo_out(project_id, repo, now):
        """Move a repo into PROD_SCRIPTS. Returns where it went, or an error answer (nothing moved)."""
        if not work_repos_folder or not same_folder(repo.parent, Path(work_repos_folder)):
            app.logger.warning("Complete of %s refused: its repo %s is not in work_repos", project_id, repo)
            return jsonify(error=NOT_IN_WORK_REPOS.format(project_id, repo, work_repos_folder or "not set")), 400
        data = request.get_json(silent=True)
        typed = data.get("prod_folder") if isinstance(data, dict) else None
        if typed is None:
            prod = prod_folder.find(user_home, not_here(), work_near, prod_roots)
            if prod is None:
                app.logger.warning("Complete of %s waits: no folder for completed projects yet (asked)", project_id)
                return jsonify(error=NEED_FOLDER, need_folder=True,
                               suggest=prod_folder.suggestion(user_home, work_near)), 400
        elif not isinstance(typed, str):
            app.logger.warning("Complete of %s refused: the folder sent was not text", project_id)
            return jsonify(error=TODO_ODD), 400
        else:
            prod, why = prod_folder.check_choice(typed, user_home, not_here(), prod_roots)
            if prod is None:
                app.logger.warning("Complete of %s refused: bad folder for completed projects (%s)", project_id, why)
                return jsonify(error=why), 400
        try:
            prod_folder.make(prod)
        except OSError as err:
            app.logger.error("Complete of %s failed: could not make %s or its tag file", project_id, prod, exc_info=err)
            return jsonify(error=CANT_MAKE.format(prod, err.strerror or err)), 400
        try:
            return prod_folder.move_out(repo, prod, now)
        except OSError as err:
            app.logger.error("Complete of %s failed: could not move %s to %s", project_id, repo, prod, exc_info=err)
            return jsonify(error=folder_problem(err, repo.name, work_repos_folder)), 400

    def move_back(project_id, moved, to):
        """Undo a repo move after the brain folder could not move. Returns an error answer if that fails too."""
        try:
            os.rename(moved, to)
            return None
        except OSError as err:
            app.logger.error("Could not put %s back to %s for %s", moved, to, project_id, exc_info=err)
            return jsonify(error=STUCK.format(project_id, moved)), 400

    @app.post("/api/completed/<project_id>/restore")
    def api_restore_project(project_id):
        """Restore: the repo (if Complete moved one to PROD_SCRIPTS) goes back to work_repos under the project's
        name, then the brain folder goes back to projects/ with its index line. Answers {id, warning?,
        still_closed?}: still_closed = its ticket has ## Closed.
        """
        folder = brain_projects.find_project(brain_folder, project_id, brain_projects.COMPLETED)
        if folder is None:
            abort(404)
        if os.path.lexists(brain_folder / brain_projects.PROJECTS / folder.name):
            return jsonify(error=RESTORE_CLASH.format(folder.name, brain_folder / brain_projects.PROJECTS)), 400
        named = brain_projects.read_overview(folder)["repo"]
        # The real path, once: a hand-edited line like "...\PROD_SCRIPTS\.." must not pass the checks below as
        # PROD_SCRIPTS and then move Documents (Windows tidies ".." away when it renames).
        try:
            moved = Path(named).expanduser().resolve() if named else None
        except RuntimeError:                  # ~nobody/x: no such user on this laptop, so no folder to bring back
            moved = Path(named)
        if moved and not moved.is_dir():      # you moved PROD_SCRIPTS since? Look in the one the tag file marks now
            now_at = prod_folder.find(user_home, not_here(), work_near, prod_roots)
            if now_at and (now_at / moved.name).is_dir():
                app.logger.info("Restore of %s: %s not there, found it in %s", project_id, moved, now_at)
                moved = now_at / moved.name
        back, warning, changes = None, "", {}
        if moved and not moved.is_dir():          # nothing to move: only the brain folder comes back
            app.logger.warning("Restore of %s: its repo %s is gone, only the brain folder comes back", project_id, moved)
            warning, changes = FOLDER_MISSING.format(moved), {"repo": ""}
        elif moved and prod_folder.has_tag(moved.parent):          # Complete moved it there: it goes back
            if prod_folder.check_choice(moved, user_home, not_here(), prod_roots)[0] is None:
                app.logger.warning("Restore of %s refused: its repo %s is outside the allowed places", project_id, moved)
                return jsonify(error=ODD_PROD_FOLDER.format(moved)), 400
            if not work_repos_folder or not Path(work_repos_folder).is_dir():
                app.logger.warning("Restore of %s refused: work_repos folder not found", project_id)
                return jsonify(error=NO_WORK_REPOS.format(moved)), 400
            back = Path(work_repos_folder) / folder.name
            if os.path.lexists(back):
                app.logger.warning("Restore of %s refused: %s already in work_repos", project_id, folder.name)
                return jsonify(error=RESTORE_CLASH.format(folder.name, work_repos_folder)), 400
            try:
                os.rename(moved, back)
            except OSError as err:
                app.logger.error("Restore of %s failed: could not move %s back", project_id, moved, exc_info=err)
                return jsonify(error=folder_problem(err, folder.name, work_repos_folder)), 400
            changes = {"repo": ""}                 # empty = work_repos/NAME again
        now = datetime.now()
        try:
            with all_or_nothing(folder):
                if changes:
                    brain_projects.set_overview(folder, changes)
                brain_projects.add_update(folder, "Restored from Completed", now)
                folder = second_brain.move_project_folder(brain_folder, folder.name, done=False, now=now)
        except (OSError, ValueError, second_brain.BrainError, brain_projects.PageProblem) as err:
            app.logger.error("Restore of %s failed: its brain folder did not move", project_id, exc_info=err)
            if back:
                stuck = move_back(project_id, back, moved)
                if stuck:
                    return stuck
            return jsonify(error=BRAIN_PROBLEM.format(brain_words(err))), 400
        answer = {"id": folder.name}
        if warning:
            answer["warning"] = warning
        if brain_projects.ready_to_complete(folder, has_repo(folder)) == "closed":
            answer["still_closed"] = True
        return jsonify(answer)

    # ----- To do page -----

    @app.get("/api/todos")
    def api_todos():
        try:
            return jsonify(todos.listing(todos.read_todos(brain_folder)))
        except todos.Unreadable as err:
            return jsonify(error=str(err)), 400
        except OSError:
            return jsonify(error=UNREADABLE.format(todos.TODO_FILE)), 400

    def todo_change(change, **fields):
        """Shared by every To do change. Checks the JSON body has these fields (name=type), runs change(body)
        and answers with the list it saved, so the page just redraws. A bool is not an int here (True is 1 in Python).
        """
        data = request.get_json(silent=True)
        if not (isinstance(data, dict) and all(type(data.get(name)) is kind for name, kind in fields.items())):
            return jsonify(error=TODO_ODD), 400
        try:
            saved = change(data)
        except todos.ListChanged:
            return jsonify(error=todos.CHANGED), 409
        except (todos.Unreadable, todos.BadText) as err:
            return jsonify(error=str(err)), 400
        except OSError:
            return jsonify(error=LOCKED.format(todos.TODO_FILE)), 400
        return jsonify(todos.listing(saved))

    @app.post("/api/todos")
    def api_add_todo():
        return todo_change(lambda d: todos.add(brain_folder, d["text"]), text=str)

    @app.post("/api/todos/done")
    def api_todo_done():
        return todo_change(lambda d: todos.set_done(brain_folder, d["row"], d["text"], d["done"]),
                           **TODO_ROW, done=bool)

    @app.post("/api/todos/high")
    def api_todo_high():
        return todo_change(lambda d: todos.set_high(brain_folder, d["row"], d["text"], d["high"]),
                           **TODO_ROW, high=bool)

    @app.post("/api/todos/text")
    def api_todo_text():
        return todo_change(lambda d: todos.set_text(brain_folder, d["row"], d["text"], d["new_text"]),
                           **TODO_ROW, new_text=str)

    @app.post("/api/todos/delete")
    def api_delete_todo():
        return todo_change(lambda d: todos.delete(brain_folder, d["row"], d["text"]), **TODO_ROW)

    @app.post("/api/todos/clear-done")
    def api_clear_done():
        # texts = the done todos the page showed in "Delete N done todos for good?"
        return todo_change(lambda d: todos.clear_done(brain_folder, d["texts"]), texts=list)

    # ----- Ideas page -----

    @app.get("/api/ideas")
    def api_ideas():
        try:
            return jsonify(ideas.listing(ideas.read_ideas(brain_folder)))
        except ideas.Unreadable as err:
            app.logger.warning("%s can't be read (%s)", ideas.IDEA_FILE, err)
            return jsonify(error=str(err)), 400
        except OSError as err:
            app.logger.warning("%s could not be read (%s)", ideas.IDEA_FILE, err)
            return jsonify(error=UNREADABLE.format(ideas.IDEA_FILE)), 400

    def idea_change(change, **fields):
        """Shared by every Ideas change, like todo_change: checks the body, runs change(body), answers with the list."""
        data = request.get_json(silent=True)
        if not (isinstance(data, dict) and all(type(data.get(name)) is kind for name, kind in fields.items())):
            return jsonify(error=TODO_ODD), 400
        try:
            saved = change(data)
        except ideas.ListChanged:
            return jsonify(error=ideas.CHANGED), 409
        except ideas.Unreadable as err:
            app.logger.warning("%s can't be read (%s)", ideas.IDEA_FILE, err)
            return jsonify(error=str(err)), 400
        except ideas.BadText as err:
            return jsonify(error=str(err)), 400
        except OSError as err:
            app.logger.warning("%s could not be saved (%s)", ideas.IDEA_FILE, err)
            return jsonify(error=LOCKED.format(ideas.IDEA_FILE)), 400
        return jsonify(ideas.listing(saved))

    @app.post("/api/ideas")
    def api_add_idea():
        return idea_change(lambda d: ideas.add(brain_folder, d["text"], datetime.now().strftime("%Y-%m-%d")),
                           text=str)

    @app.post("/api/ideas/delete")
    def api_delete_idea():
        return idea_change(lambda d: ideas.delete(brain_folder, d["row"], d["name"]), **IDEA_ROW)

    # ----- Slack button -----

    def slack_status():
        if slack is None:
            return {"state": "off", "message": slack_live.NO_USER_TOKEN, "mode": "",
                    **slack_inbox.Inbox().summary(datetime.now())}
        return slack.status()

    @app.get("/api/slack")
    def api_slack():
        """The page asks every few seconds. Never calls Slack: it reads what the Slack part already knows."""
        return jsonify(slack_status())

    @app.post("/api/slack/opened")
    def api_slack_opened():
        """You clicked a row (Slack opens it): it goes from the list at once."""
        data = request.get_json(silent=True) or {}
        channel, ts = data.get("channel"), data.get("ts")
        if not (isinstance(channel, str) and isinstance(ts, str) and channel and ts):
            return jsonify(error="channel and ts are needed"), 400
        if slack is not None:
            slack.inbox.opened(channel, ts)
        return jsonify(slack_status())

    return app


if __name__ == "__main__":
    create_app().run(port=PORT)
