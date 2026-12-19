"""The second brain: one person's folder of lasting facts, wherever `brain_folder=` in settings.ini says. Pure Python.

    <brain_folder>/                for example C:\\Users\\you\\Desktop\\_2nd_brain (its own place, never inside a repo)
        index.md                  every page, grouped by category (the hooks check it, the dashboard will read it)
        usage.log                 one stamped line each time a page is handed to Claude or saved (log_use)
        servers/report-server.md  one thing per page, every fact dated, old facts marked as replaced, never deleted
        apis/ paths/ people/ libraries/ utils/ projects/ completed_projects/ retro_issues/ ui_references/
        projects/late-orders/     a project folder (it holds overview.md): one index line, for its overview.md,
                                  under `## projects`; no heading and no line for its other pages and folders
        OPEN_ITEMS.md             outside a repo: one line per open topic, `- <title> -> O.I._HANDOFFS/<slug>.md`
        O.I._HANDOFFS/            each open topic's handoff (the handoff shape); COMPLETED_HANDOFFS/ the closed ones

index.md is strict, so a program can read it:

    # Second brain: index

    ## servers
    Holds: where things run and where files live.
    - [Report server](servers/report-server.md): what is on it, folder by folder.

Who writes what: the hooks make the starter folder (make_starter), add new categories to an old brain
(add_categories) and only read after that. Claude writes pages and index lines with the ticket-flow:second-brain
skill. The gate (work_repos_hooks.py) stops a write that holds something shaped like a secret (find_secret).
"""
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

BRAIN = "_2nd_brain"          # the usual folder name (README); the hooks go by brain_folder= alone
SETTING = "brain_folder"
INDEX = "index.md"
USAGE_LOG = "usage.log"
TITLE = "# Second brain: index"
# Old starters had this line (new ones don't, M19 decides the glossary): still fine in an old index.
GLOSSARY_LINE = "Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_repos."
OLD_GLOSSARY_LINE = GLOSSARY_LINE.replace("work_repos", "work_jira")   # written before the rename: still fine
# The 10 starter categories and what each one holds. More come when the person asks for one (the skill adds them).
CATEGORIES = {
    "apis": "how to call each service: address, login steps, quirks (never the login itself).",
    "servers": "where things run and where files live.",
    "paths": "folders and shares: what is in each one.",
    "people": "who knows or owns what, and how to reach them.",
    "libraries": "notes on libraries and tools, read from their official docs: version, key facts, gotchas.",
    "utils": "your own tools, one page each (job_kit, the setup logs), and laptop setup steps that worked.",
    "projects": "one page per open project: where it is and what it is for (done = it moves to completed_projects).",
    "completed_projects": "a summary of each finished project.",
    "retro_issues": "one file per retro: the findings that could not be fixed at work, one stamped line each.",
    "ui_references": "screenshots of pages you like, for the ui-standards skill.",
}
NEW_CATEGORIES = ("projects", "retro_issues", "ui_references")   # added to an old brain too (add_categories)
EXAMPLE_PATH = r"C:\Users\YOU\Desktop\_2nd_brain"
OVERVIEW = "overview.md"     # a folder right inside a PROJECT_HOMES folder that holds this page is a project folder
PROJECT_HOMES = ("projects", "completed_projects")
MAX_DEPTH = 3                # folder levels a page may sit under: utils/network/routers/x.md is the deepest
SPLIT_AT = 20                # a folder with more pages than this is hard to scan: the map says to split it
INDEX_BUDGET = 4000          # characters handed to Claude at session start (a hook's whole text is cut at 10,000)
ME = "people/me.md"          # the notes about the user: handed first at session start (setup rethink M9)
ME_BUDGET = 2500             # me.md bigger than this = one "read this page first" line (with the index: under 10,000)
PASTE_LINES = 5              # a prompt this long is a paste: the prompt hook reminds Claude to save a lasting fact
PASTE_CHARS = 500

MARKED = re.compile(r"\((replaced|removed) \d\d/\d\d/\d{4} \d\d:\d\d E[SD]T\)\s*$")   # brain_save.py's mark + stamp:
                                                    # the line is kept, no longer true (the one pattern, M9)
HEADING = re.compile(r"^## +(?P<name>\S.*?)\s*$")
# Outside a repo (setup rethink M13): the open topics and their handoffs. Not pages: the index check skips them.
# Only brain_save.py open-item changes OPEN_ITEMS.md (after his yes); Claude writes and ticks the topic handoffs.
OPEN_ITEMS = "OPEN_ITEMS.md"
TOP_PAGES = ("todos.md", "ideas.md", "glossary.md")     # may sit at the top (casefolded): the To do
                                                       # list, the Ideas list, the team words
OI_FOLDER = "O.I._HANDOFFS"
DONE_FOLDER = "COMPLETED_HANDOFFS"
OPEN_ITEM = re.compile(r"^- (?P<title>\S.*?) -> (?P<link>" + re.escape(OI_FOLDER) + r"/[^\s/\\]+\.md)\s*$")
HOLDS = re.compile(r"^Holds: +\S")
PAGE_LINE = re.compile(r"^- \[(?P<title>[^\]]+)\]\((?P<link>[^)\s]+)\): +(?P<summary>\S.*?)\s*$")

# Secret shapes (not meaning: an odd password in plain words can pass; the skill's rule is the first guard).
# Each one needs a value, so words about a login ("the password is in the vault") pass.
PLACEHOLDER = r"(?![<*$%{]|os\.environ)"                    # <ask the lead>, ***, $VAR, %VAR%, ${VAR}
SECRETS = [
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a token", re.compile(
        r"\bxox[abposr]-[A-Za-z0-9-]{10,}"                  # Slack
        r"|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"   # GitHub
        r"|\bglpat-[A-Za-z0-9_-]{20,}"                       # GitLab
        r"|\bsk-[A-Za-z0-9_-]{20,}"                          # Anthropic, OpenAI
        r"|\bAKIA[0-9A-Z]{16}\b"                             # AWS access key
        r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"  # a JWT
        r"|\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")),
    # key = value with a long value that has letters AND digits: "token: SLACK_USER_TOKEN" (a name) passes.
    ("a token", re.compile(r"\b(?:api[_-]?key|token|secret|client[_-]?secret)\b[\"']?\s*[:=]\s*[\"']?" + PLACEHOLDER
                           + r"(?=[A-Za-z0-9._~+/=-]*\d)(?=[A-Za-z0-9._~+/=-]*[A-Za-z])[A-Za-z0-9._~+/=-]{20,}",
                           re.I)),
    ("a password", re.compile(r"://[^/\s:@]+:" + PLACEHOLDER + r"[^/\s@]+@")),  # https://user:pass@host
]
# "password: <value>": the value counts by its shape (user's pick, 2026-12-06), wherever it sits on the line.
PASSWORD_KEY = re.compile(r"\b(?:password|passwd|pwd)\b[\"']?[ \t]*[:=][ \t]*[\"']?(?P<value>[^\s;\"',&|]+)", re.I)
DRIVE_PATH = re.compile(r"[A-Za-z]:[\\/]")              # C:\Users\me, Z:/prod
NO_VALUE = ("n/a", "none", "tbd")                       # "password: n/a" says there is none
WRAPPERS = {"(": ")", "[": "]", "`": "`"}               # opening mark -> closing mark around a password


class BrainError(Exception):
    """A problem with the brain folder, as one plain sentence that says what to do."""


def brain_folder(settings):
    """(the brain folder, "") from brain_folder= in settings.ini, or (None, one sentence that says what to fix).

    A folder that is not there yet is fine when its parent is: make_starter makes it (grill answer 3).
    """
    value = (settings.get(SETTING) or "").strip()
    if not value:
        return None, (f"settings.ini has no {SETTING}= line: add one with the folder for your second brain, "
                      f"for example {SETTING}={EXAMPLE_PATH}, then start a new session.")
    folder = Path(value)
    if not folder.is_absolute():
        return None, (f"{SETTING}= in settings.ini must be a full path, for example {SETTING}={EXAMPLE_PATH}: "
                      "fix it, then start a new session.")
    try:
        if folder.exists() and not folder.is_dir():
            return None, (f"{SETTING}= in settings.ini points at {folder}, which is a file, not a folder: "
                          "point it at a folder, then start a new session.")
        if not folder.parent.is_dir():
            return None, (f"{SETTING}= in settings.ini points into {folder.parent}, which is not there: fix the "
                          "path or make that folder, then start a new session.")
        if holds_work_repos(folder, settings.get("work_repos_folder") or ""):
            return None, (f"{SETTING}= in settings.ini points at {folder}, which is your work_repos folder or a "
                          f"folder above it: give the brain its own folder, for example {SETTING}={EXAMPLE_PATH}, "
                          "then start a new session.")
    except OSError as err:
        log.warning("Second brain folder %s not checked: %s", folder, err)
        return None, (f"Couldn't open {folder} ({err.strerror or err}), named by {SETTING}= in settings.ini: "
                      "check you can open it, then start a new session.")
    return folder, ""


def holds_work_repos(folder, work_repos):
    """True when the brain folder is the work_repos folder or a folder above it: every ticket would be in the brain.
    Capitals don't count (Windows)."""
    if not work_repos.strip():
        return False
    def key(path):
        return os.path.normcase(str(Path(path).resolve()))
    root = Path(work_repos.strip()).resolve()
    return key(folder) in {key(place) for place in [root, *root.parents]}


def make_starter(folder):
    """Make the brain folder with index.md and the category folders, when index.md is missing.

    Returns True when it was made now, False when index.md was already there (then nothing is touched here;
    add_categories brings the new folders to an old brain). BrainError when it cannot be made, also when
    the folder's parent is missing (nothing is made then).
    """
    folder = Path(folder)
    if not folder.parent.is_dir():
        log.warning("Second brain not made: the folder above %s is missing", folder)
        raise BrainError(f"The folder {folder.parent} is not there: check {SETTING}= in settings.ini.")
    try:
        if (folder / INDEX).is_file():           # inside the try: a folder with no access raises here, not "False"
            return False
        for name in CATEGORIES:
            (folder / name).mkdir(parents=True, exist_ok=True)
        (folder / INDEX).write_text(starter_index(), encoding="utf-8")
    except OSError as err:
        log.warning("Second brain not made in %s: %s", folder, err)
        raise BrainError(f"Couldn't make {INDEX} in {folder} ({err.strerror or err}): close it in other programs, "
                         "or check the folder can be written; the hook tries again next session.") from err
    return True


def add_categories(folder):
    """Give an old brain the NEW_CATEGORIES it lacks: a heading + Holds: line at the end of index.md, and the folder.

    Returns the names added ([] = nothing to do). A heading in other capitals counts as there. Every other line
    stays as it is. BrainError when index.md or a folder cannot be written.
    """
    folder = Path(folder)
    text = read_text(folder)
    there = {name.casefold() for name in read_index(folder)["categories"]}
    missing = [name for name in NEW_CATEGORIES if name not in there]
    if not missing:
        return []
    added = "".join(f"\n## {name}\nHolds: {CATEGORIES[name]}\n" for name in missing)
    try:
        for name in missing:
            (folder / name).mkdir(exist_ok=True)
        (folder / INDEX).write_text(text.rstrip("\n") + "\n" + added, encoding="utf-8")
    except OSError as err:
        log.warning("Second brain categories not added in %s: %s", folder, err)
        raise BrainError(f"Couldn't add the new folders to {INDEX} ({err.strerror or err}): close it in other "
                         "programs; the hook tries again next session.") from err
    return missing


def in_git_repo(folder):
    """A warning when the brain sits in a git repo (a .git in it or in any folder above), else "".

    The brain is still used: this only says it (grill answer 5).
    """
    folder = Path(folder)
    for place in [folder, *folder.parents]:
        try:
            if (place / ".git").exists():
                return (f"Your second brain {folder} is inside a git repo ({place}): a commit there could take your "
                        f"notes with it. Move the brain out of the repo and change {SETTING}= in settings.ini.")
        except OSError as err:
            log.warning("Second brain git check could not read %s: %s", place, err)
            continue                              # a folder with no access: look further up
    return ""


def us_daylight_time(year):
    """(start, end) of New York daylight time in UTC, by the US rule since 2007.

    Starts the second Sunday of March at 02:00 EST (07:00 UTC), ends the first Sunday of November at
    02:00 EDT (06:00 UTC). Standard library only: no time zone files needed, on Windows too.
    """
    def sunday(month, nth):
        first = date(year, month, 1)
        return 1 + (6 - first.weekday()) % 7 + 7 * (nth - 1)      # weekday(): Monday = 0, Sunday = 6
    return (datetime(year, 3, sunday(3, 2), 7, tzinfo=timezone.utc),
            datetime(year, 11, sunday(11, 1), 6, tzinfo=timezone.utc))


def stamp(now=None):
    """The time as New York shows it, like `12/14/2026 09:12 EST`. now: any datetime (a naive one = this laptop's
    own clock); None = now."""
    moment = (now or datetime.now()).astimezone(timezone.utc)
    start, end = us_daylight_time(moment.year)
    hours, label = (-4, "EDT") if start <= moment < end else (-5, "EST")
    return f"{moment + timedelta(hours=hours):%m/%d/%Y %H:%M} {label}"


def file_stamp(now=None):
    """stamp() in a shape a file name can hold on Windows (no `/` or `:`), like `12-14-2026_0912_EST`."""
    day, clock, label = stamp(now).split(" ")
    return f"{day.replace('/', '-')}_{clock.replace(':', '')}_{label}"


STAMP_TEXT = re.compile(r"^(\d\d)/(\d\d)/(\d{4}) (\d\d):(\d\d) (EST|EDT)$")
CODE_FACT = re.compile(r"^- (\d\d/\d\d/\d{4} \d\d:\d\d E[SD]T), read from the code \((.+?)\): ")


def parse_stamp(text):
    """The moment a stamp() names, as a datetime with its time zone. None = not a stamp."""
    found = STAMP_TEXT.match(text.strip())
    if not found:
        return None
    month, day, year, hour, minute = (int(part) for part in found.groups()[:5])
    offset = timedelta(hours=-4 if found.group(6) == "EDT" else -5)
    try:
        return datetime(year, month, day, hour, minute, tzinfo=timezone(offset))
    except ValueError:
        return None


def stale_code_facts(text):
    """(path, stamp, "gone" or "changed") for each fact on a page read from a file that is gone or changed after
    the fact's stamp. A replaced or removed line, or a short path (saved before 7b), is not checked.

    The stamp has no seconds, so only a change after the stamp's minute counts.
    """
    stale = []
    for line in text.splitlines():
        found = CODE_FACT.match(line)
        if not found or MARKED.search(line):
            continue
        when, source = parse_stamp(found.group(1)), Path(found.group(2))
        if when is None or not source.is_absolute():
            continue
        try:
            changed = source.stat().st_mtime
        except FileNotFoundError:
            stale.append((str(source), found.group(1), "gone"))
            continue
        except OSError as err:
            log.warning("Code fact not checked, %s could not be read: %s", source, err)
            continue
        if changed >= (when + timedelta(minutes=1)).timestamp():
            stale.append((str(source), found.group(1), "changed"))
    return stale


def log_use(folder, action, page, now=None):
    """Add one line to usage.log: `12/14/2026 09:12 EST  handed  projects/rrh.md`. True when written.

    Never makes the brain folder. A problem is logged and gives False: a missing line must never stop a hook.
    """
    folder = Path(folder)
    if not folder.is_dir():
        log.warning("Second brain use not logged: folder %s is missing", folder)
        return False
    page = page.as_posix() if isinstance(page, Path) else str(page)
    try:
        with (folder / USAGE_LOG).open("a", encoding="utf-8") as file:
            file.write(f"{stamp(now)}  {action}  {page}\n")
    except OSError as err:
        log.warning("Second brain use not logged in %s: %s", folder / USAGE_LOG, err)
        return False
    return True


def starter_index():
    parts = [TITLE]
    for name, holds in CATEGORIES.items():
        parts += ["", f"## {name}", f"Holds: {holds}"]
    return "\n".join(parts) + "\n"


def read_text(folder):
    """index.md as text. BrainError when it is missing or cannot be read."""
    file = Path(folder) / INDEX
    try:
        return file.read_bytes().decode("utf-8")
    except FileNotFoundError as err:
        raise BrainError(f"{file.parent.name} has no {INDEX}: make it, with one `## <category>` heading and a "
                         "`Holds:` line per folder.") from err
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Second brain index %s not read: %s", file, err)
        raise BrainError(f"Couldn't read {file.parent.name}/{INDEX}: close it in other programs, or save it as UTF-8.") from err


def read_index(folder):
    """index.md as {"outside": [(line number, text)], "categories": {name: {"holds", "line", "pages", "odd"}}}.

    "outside" = lines above the first heading other than the title, the GLOSSARY.md line and blank lines.
    Each page = {"title", "link", "summary", "line"}; "odd" = lines in a category that are no page line.
    """
    index = {"outside": [], "categories": {}}
    current = None
    for number, line in enumerate(read_text(folder).splitlines(), start=1):
        line = line.rstrip()
        heading = HEADING.match(line)
        if heading:
            current = {"holds": "", "line": number, "pages": [], "odd": []}
            index["categories"][heading["name"]] = current
        elif current is None:
            if line.strip() and line not in (TITLE, GLOSSARY_LINE, OLD_GLOSSARY_LINE):
                index["outside"].append((number, line))
        elif not line.strip():
            continue
        elif HOLDS.match(line) and not current["holds"] and not current["pages"]:
            current["holds"] = line[len("Holds:"):].strip()
        elif page := PAGE_LINE.match(line):
            current["pages"].append({"title": page["title"], "link": page["link"],
                                     "summary": page["summary"], "line": number})
        else:
            current["odd"].append((number, line))
    return index


def check_index(folder):
    """Everything wrong between index.md and the folders, as plain sentences that say what to fix. [] = all good."""
    folder = Path(folder)
    try:
        index = read_index(folder)
    except BrainError as err:
        return [str(err)]
    try:
        return index_problems(folder, index)
    except OSError as err:
        log.warning("Second brain folder %s not checked: %s", folder, err)
        return [f"Couldn't read the folder {folder.name} ({err.strerror or err}): close its files in other programs, "
                "or check you can open the folder."]


def brain_folders(folder):
    """Every folder that holds pages, at any depth: {"utils/network" (casefolded): Path}. Skips dot folders and the
    open topics' handoff folders. OSError when a folder cannot be listed."""
    folder = Path(folder)
    not_pages = (OI_FOLDER.casefold(), DONE_FOLDER.casefold())         # the open topics' handoffs (M13)
    found, todo = {}, [folder]
    while todo:
        place = todo.pop()
        for path in place.iterdir():
            if not path.is_dir() or path.name.startswith("."):
                continue
            if place == folder and path.name.casefold() in not_pages:
                continue
            found[path.relative_to(folder).as_posix().casefold()] = path
            todo.append(path)
    return found


def folder_of(link):
    """The folder part of a page link: utils/network/x.md -> utils/network; x.md -> ""."""
    return link.rsplit("/", 1)[0] if "/" in link else ""


def project_folder_map(folders):
    """The project folders among what brain_folders gave: {"projects/late-orders" (casefolded): Path}.

    A project folder = a folder right inside projects/ or completed_projects/ that holds overview.md. The index
    has one line for it (its overview.md, under `## projects`), no heading, and no line for its other pages.
    """
    return {key: path for key, path in folders.items()
            if key.count("/") == 1 and key.split("/")[0] in PROJECT_HOMES and (path / OVERVIEW).is_file()}


def project_of(where, projects):
    """The project folder (a key of projects) that this casefolded folder is, or is inside. "" = none."""
    return next((key for key in projects if where == key or where.startswith(key + "/")), "")


def index_problems(folder, index):
    """check_index for a readable index. OSError when the folder cannot be listed."""
    said = [f"Line {n} of {INDEX} is outside any category: only the title goes above the first `## ` "
            "heading." for n, _ in index["outside"]]
    folder = Path(folder)
    categories = index["categories"]
    folders = brain_folders(folder)
    projects = project_folder_map(folders)
    listed = {}                                  # link -> the index line that lists it first
    for name, category in categories.items():
        if not category["holds"]:
            said.append(f"`## {name}` in {INDEX} has no `Holds:` line under it: add one line that says what the "
                        "folder holds.")
        project = project_of(name.casefold(), projects)
        if project:                              # the project folder itself, or a folder inside it
            said.append(f"`## {name}` in {INDEX} is in the project folder {project}/, which needs no heading. Take "
                        f"the heading and its lines out, and keep one line, for the project's {OVERVIEW}, under "
                        f"`## {project.split('/')[0]}`.")
        elif name.casefold() not in folders:
            said.append(f"`## {name}` in {INDEX} has no folder {name}/: make the folder.")
        if name.count("/") >= MAX_DEPTH:
            said.append(f"`## {name}` in {INDEX} is more than {MAX_DEPTH} folders deep: move its pages one level "
                        "up, a deep path is hard to find.")
        for number, _ in category["odd"]:
            said.append(f"Line {number} of {INDEX} is not a page line: write it as `- [<title>]({name}/<page>.md): "
                        "<one line>`.")
        for page in category["pages"]:
            link = page["link"].casefold()
            if link in listed:
                said.append(f"Line {page['line']} of {INDEX} lists {page['link']} again (first on line "
                            f"{listed[link]}): keep one line and take the other out.")
                continue
            listed[link] = page["line"]
            where = folder_of(link)
            project = project_of(where, projects)
            if project and link != f"{project}/{OVERVIEW}":
                said.append(f"Line {page['line']} of {INDEX} lists {page['link']}, a page inside the project folder "
                            f"{project}/: a project has one line, for its {OVERVIEW}. Take the line out.")
                continue
            if project:
                where = project.split("/")[0]            # a project's line goes under `## projects`
            if not where:
                said.append(f"Line {page['line']} of {INDEX} points at {page['link']}, which is not in a category "
                            "folder: move the page into one and fix the link.")
            elif where != name.casefold():
                said.append(f"Line {page['line']} of {INDEX} is under `## {name}` but points into {where}/: "
                            f"move the line under `## {where}`.")
            if not (folder / page["link"]).is_file():
                said.append(f"Line {page['line']} of {INDEX} points at {page['link']}, which is not there: fix the "
                            "link or take the line out.")
    for path in sorted(folder.glob("*.md")):
        if path.name.casefold() not in (INDEX, OPEN_ITEMS.casefold(), *TOP_PAGES):
            said.append(f"{path.name} sits loose in {folder.name}: move it into the category folder it belongs to and "
                        f"list it in {INDEX}.")
    headings = {name.casefold() for name in categories}
    for key, path in sorted(folders.items()):
        where = path.relative_to(folder).as_posix()
        if project_of(key, projects):
            if key in projects and f"{key}/{OVERVIEW}" not in listed:
                said.append(f"{where}/{OVERVIEW} has no line in {INDEX}: add `- [<title>]({where}/{OVERVIEW}): "
                            f"<one line>` under `## {where.split('/')[0]}`.")
            continue
        if key not in headings:
            said.append(f"Folder {where}/ has no `## {where}` heading in {INDEX}: add the heading and a "
                        "`Holds:` line.")
            continue
        for page in sorted(path.glob("*.md")):
            link = f"{where}/{page.name}"
            if link.casefold() not in listed:
                said.append(f"{link} has no line in {INDEX}: add `- [<title>]({link}): <one line>` under "
                            f"`## {where}`.")
    return said


def brain_map(folder, index=None):
    """The folder tree: one line per folder, its Holds: line and page count, deeper folders indented.
    A folder past SPLIT_AT pages says so. This is how Claude finds where to look, or where a new page goes."""
    index = index or read_index(folder)
    lines = []
    for name, category in sorted(index["categories"].items(), key=lambda item: item[0].casefold().split("/")):
        depth = name.count("/")
        count = len(category["pages"])
        split = f"; over {SPLIT_AT}: split it into subfolders" if count > SPLIT_AT else ""
        lines.append(f"{'  ' * depth}- {name}/ ({count} pages{split}): {category['holds']}")
    return lines


def find_secret(text):
    """What kind of secret the text seems to hold ("a token", "a password", "a private key"), or "" for none."""
    text = text or ""
    for kind, shape in SECRETS:
        if shape.search(text):
            return kind
    if any(is_password(found["value"]) for found in PASSWORD_KEY.finditer(text)):
        return "a password"
    return ""


def is_password(value):
    """True when the word after "password:" has a digit or a symbol: "Summer2026!" does, "stored" does not.

    Left out: placeholders (<ask>, ***, $VAR, %VAR%, ${VAR}), paths (/home/user, C:\\Users, ~/x, .\\x), markdown
    around words ((ask the lead), [vault](link), `ask`) and "no value" words (n/a, none, tbd).
    A wrapped word is judged by what is inside the marks: `Hunter22` and (Summer2026!) are passwords.
    Accepted gap (user, 2026-12-06): a password of letters only passes.
    """
    if value[:1] in WRAPPERS:                          # take the opening marks off (``x`` too), keep up to a closing one
        return is_password(value.lstrip(value[0]).split(WRAPPERS[value[0]])[0])
    value = value.rstrip(".,:)")                       # the end of a sentence is no symbol; "!" and "?" count
    if (not value or value[0] in "<*$%{/\\~." or DRIVE_PATH.match(value) or value.startswith("os.environ")
            or value.casefold() in NO_VALUE):
        return False
    return bool(re.search(r"[^A-Za-z]", value))


def is_paste(text):
    """True for a prompt of 5 lines or more, or 500 characters or more: likely pasted from somewhere."""
    text = text or ""
    return len(text) >= PASTE_CHARS or len(text.splitlines()) >= PASTE_LINES


def index_for_claude(folder):
    """index.md for the session-start hook: whole when it fits INDEX_BUDGET, else the folder map (brain_map)."""
    text = read_text(folder)
    if len(text) <= INDEX_BUDGET:
        return text
    parts = [TITLE, "", "The folder map (the page lines are left out: too long). To find a page, pick the folder "
             f"whose Holds: line fits, then read only its `## <folder>` block in {INDEX}.", "",
             *brain_map(folder)]
    short = "\n".join(parts) + "\n"
    return short if len(short) <= INDEX_BUDGET else short[:INDEX_BUDGET - 60] + f"\n… (cut: read {INDEX} for the list)\n"


def live_text(text):
    """The page without its marked lines (`(replaced <stamp>)` or `(removed <stamp>)` at the end)."""
    return "\n".join(line for line in text.splitlines() if not MARKED.search(line))


def page_names(index):
    """Each page's names, {link: [names]}, from its index line's bracket text split by `|`:
    `- [RRH | 5517](projects/rrh.md): ...` -> {"projects/rrh.md": ["RRH", "5517"]}. A page listed twice: first line."""
    names = {}
    for category in index["categories"].values():
        for page in category["pages"]:
            found = [name.strip() for name in page["title"].split("|") if name.strip()]
            names.setdefault(page["link"], found)
    return names


def named_pages(prompt, index):
    """The pages (read_index page dicts, in index order) with a name in the prompt as a whole word, capitals ignored:
    "check the rrh page" names RRH; "write a memo" does not name `me`."""
    prompt = prompt or ""
    pages, seen = [], set()
    names = page_names(index)
    for category in index["categories"].values():
        for page in category["pages"]:
            if page["link"] in seen:
                continue
            if any(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", prompt, re.I) for name in names[page["link"]]):
                pages.append(page)
                seen.add(page["link"])
    return pages


def open_items(folder):
    """The open topics in OPEN_ITEMS.md, in order: [{"title": ..., "link": "O.I._HANDOFFS/<slug>.md"}].
    No file = []. Other lines (the title line, a blank) are skipped. OSError / UnicodeDecodeError when it can't be read."""
    file = Path(folder) / OPEN_ITEMS
    if not file.is_file():
        return []
    items = []
    for line in file.read_bytes().decode("utf-8").splitlines():
        found = OPEN_ITEM.match(line)
        if found:
            items.append({"title": found["title"], "link": found["link"]})
    return items


# ---------- ✓ Complete and Restore move the project's page (setup rethink M29) ----------

OPEN_PAGES, DONE_PAGES = "projects", "completed_projects"
PLACE = ": where it is: "                 # the page's dated "where it is" line (ticket_start.py writes the first one)
PAGE_NOT_MOVED = ("Your second brain page {link} did not move to {to}/ ({why}). Close it in other programs, then move "
                  "it there by hand, with its line in index.md.")


def move_project_page(folder, name, done, where="", now=None):
    """✓ Complete (done=True): projects/<name>.md goes to completed_projects/, with its index.md line. Restore
    (done=False): back. `where` = the project folder's new place: a dated `where it is` line, the old one marked
    `(replaced <stamp>)`, never deleted. Returns "" (moved, or nothing to move) or one sentence for the person.

    Capitals in the page name are ignored. The other folder already has the page (project-summary wrote the story
    at the close): the facts join it, below the story, under that page's own index line (SH L45-47: one page).
    No brain (None, or a folder that is not there) or no page: nothing moves, one log line. A locked file: nothing
    moves (a half move is put back), the sentence says why.
    """
    if folder is None or not Path(folder).is_dir():
        log.info("Project page for %s not moved: no brain folder", name)
        return ""
    folder = Path(folder)
    old, new = (OPEN_PAGES, DONE_PAGES) if done else (DONE_PAGES, OPEN_PAGES)
    file = f"{name.lower()}.md"
    page = find_page(folder / old, file)
    if page is None:
        log.info("Project page not moved: no %s/%s in the brain", old, file)
        return ""
    there = find_page(folder / new, file)
    target = there or folder / new / page.name
    try:
        text = page.read_bytes().decode("utf-8")
        before = there.read_bytes().decode("utf-8") if there else None
        index_text = read_text(folder)
        index = moved_index(index_text, f"{old}/{page.name}", f"{new}/{target.name}", new, drop=there is not None)
        target.parent.mkdir(exist_ok=True)
        aside = page.with_name(page.name + ".moving") if there else target
        os.replace(page, aside)                  # a locked page fails here, before anything changed
        try:
            write_whole(target, with_place(joined(before, text), where, now))
            write_whole(folder / INDEX, index)
        except OSError:
            put_back(aside, page, text, target, before)
            raise
        if there:
            aside.unlink()
    except (OSError, UnicodeDecodeError, BrainError) as err:
        why = getattr(err, "strerror", None) or str(err)
        log.warning("Project page %s/%s not moved to %s/: %s", old, page.name, new, why)
        return PAGE_NOT_MOVED.format(link=f"{old}/{file}", to=new, why=why)
    log_use(folder, "moved", f"{new}/{target.name}", now)
    return ""


def find_page(category, file):
    """The page in this category folder whose name is `file`, capitals ignored, or None."""
    if not category.is_dir():
        return None
    return next((p for p in category.iterdir() if p.is_file() and p.name.casefold() == file.casefold()), None)


def joined(story, text):
    """The page text after a move: the moved page alone, or below the story page already there (its title off)."""
    if story is None:
        return text
    lines = [line for line in text.splitlines() if not line.startswith("# ")]
    return story.rstrip("\n") + "\n" + "\n".join(lines) + "\n"


def moved_index(text, old_link, new_link, new_heading, drop=False):
    """index.md with the page's line taken from its category and put last under new_heading, its link changed.
    drop=True: the line only goes (the page joined one that has its own line). No line for the page: index.md as
    it is. BrainError when new_heading is missing."""
    lines = text.splitlines()
    if f"## {new_heading}" not in lines:
        raise BrainError(f"index.md has no ## {new_heading} heading")
    found = [n for n, line in enumerate(lines)
             if (m := PAGE_LINE.match(line.rstrip())) and m["link"].casefold() == old_link.casefold()]
    if not found:
        return text
    moved = lines.pop(found[0])
    if not drop or not any((m := PAGE_LINE.match(line.rstrip())) and m["link"].casefold() == new_link.casefold()
                           for line in lines):
        at = lines.index(f"## {new_heading}")
        end = next((n for n in range(at + 1, len(lines)) if HEADING.match(lines[n])), len(lines))
        last = max(n for n in range(at, end) if lines[n].strip())
        lines.insert(last + 1, re.sub(r"\]\([^)\s]+\)", f"]({new_link})", moved, count=1))
    return "\n".join(lines) + "\n"


def with_index_line(text, index, heading, entry):
    """index.md's text with the entry added as the last line under its heading. index = read_index of this text;
    heading = the category's name as the index writes it."""
    lines = text.splitlines()
    start = index["categories"][heading]["line"] - 1
    later = [category["line"] - 1 for category in index["categories"].values() if category["line"] - 1 > start]
    end = min(later) if later else len(lines)
    last = max(number for number in range(start, end) if lines[number].strip())
    lines.insert(last + 1, entry)
    return "\n".join(lines) + "\n"


def with_place(text, where, now=None):
    """The page with a dated `where it is` line for the new place, the old live one marked replaced."""
    if not where:
        return text
    when = stamp(now)
    lines = text.splitlines()
    for n in range(len(lines) - 1, -1, -1):
        if lines[n].startswith("- ") and PLACE in lines[n] and not MARKED.search(lines[n]):
            lines[n] = f"{lines[n].rstrip()} (replaced {when})"
            break
    lines.append(f"- {when}{PLACE}{where}")
    return "\n".join(lines) + "\n"


def write_whole(path, text):
    """Write the file whole or not at all: a side file first, then one swap. OSError when it fails."""
    side = path.with_name(path.name + ".saving")
    try:
        with open(side, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(side, path)
    except OSError:
        try:
            side.unlink()
        except OSError as err:
            log.warning("Side file %s not removed: %s", side, err)
        raise


def put_back(aside, page, text, target, before):
    """Undo a half move: the page back where it was with its old text, the story page as it was. Logged on failure."""
    try:
        if before is not None:
            write_whole(target, before)
        else:
            write_whole(aside, text)
        os.replace(aside, page)
    except OSError as err:
        log.error("Project page %s could not be put back to %s: %s", aside, page, err)
