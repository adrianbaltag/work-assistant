"""The second brain: one person's folder of lasting facts under work_repos. Pure Python, no Flask.

    <work_repos>/_2nd_brain/
        index.md                  every page, grouped by category (the hooks check it, the dashboard will read it)
        servers/report-server.md  one thing per page, every fact dated, old facts marked as replaced, never deleted
        apis/ paths/ people/ libraries/ utils/ completed_projects/

The name starts with "_": the dashboard makes no card for it and the gate's ticket rules skip it.

index.md is strict, so a program can read it:

    # Second brain: index

    Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_repos.

    ## servers
    Holds: where things run and where files live.
    - [Report server](servers/report-server.md): what is on it, folder by folder.

Who writes what: the hooks make the starter folder (make_starter) and only read after that. Claude writes pages
and index lines with the ticket-flow:second-brain skill. The gate (work_repos_hooks.py) stops a write that holds
something shaped like a secret (find_secret).
"""
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

BRAIN = "_2nd_brain"
INDEX = "index.md"
TITLE = "# Second brain: index"
GLOSSARY_LINE = "Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_repos."
OLD_GLOSSARY_LINE = GLOSSARY_LINE.replace("work_repos", "work_jira")   # written before the rename: still fine
# The 7 starter categories and what each one holds. More come when the person asks for one (the skill adds them).
CATEGORIES = {
    "apis": "how to call each service: address, login steps, quirks (never the login itself).",
    "servers": "where things run and where files live.",
    "paths": "folders and shares: what is in each one.",
    "people": "who knows or owns what, and how to reach them.",
    "libraries": "notes on libraries and tools, read from their official docs: version, key facts, gotchas.",
    "utils": "setup steps for your own laptop: installs, settings, fixes that worked.",
    "completed_projects": "a summary of each finished project.",
}
INDEX_BUDGET = 4000          # characters handed to Claude at session start (a hook's whole text is cut at 10,000)
PASTE_LINES = 5              # a prompt this long is a paste: the prompt hook reminds Claude to save a lasting fact
PASTE_CHARS = 500

HEADING = re.compile(r"^## +(?P<name>\S.*?)\s*$")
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


def make_starter(work_repos):
    """Make <work_repos>/_2nd_brain with index.md and the 7 category folders, when index.md is missing.

    Returns True when it was made now, False when index.md was already there (then nothing is touched:
    a category the person removed stays removed). BrainError when it cannot be made.
    """
    work_repos = Path(work_repos)
    if not work_repos.is_dir():
        log.warning("Second brain not made: work_repos folder %s is missing", work_repos)
        raise BrainError(f"The work_repos folder {work_repos} is not there: check work_repos_folder= in settings.ini.")
    folder = work_repos / BRAIN
    try:
        if (folder / INDEX).is_file():           # inside the try: a folder with no access raises here, not "False"
            return False
        for name in CATEGORIES:
            (folder / name).mkdir(parents=True, exist_ok=True)
        (folder / INDEX).write_text(starter_index(), encoding="utf-8")
    except OSError as err:
        log.warning("Second brain not made in %s: %s", folder, err)
        raise BrainError(f"Couldn't make {BRAIN}/{INDEX} ({err.strerror or err}): close it in other programs, "
                         "or check the folder can be written; the hook tries again next session.") from err
    return True


def starter_index():
    parts = [TITLE, "", GLOSSARY_LINE]
    for name, holds in CATEGORIES.items():
        parts += ["", f"## {name}", f"Holds: {holds}"]
    return "\n".join(parts) + "\n"


def read_text(folder):
    """index.md as text. BrainError when it is missing or cannot be read."""
    file = Path(folder) / INDEX
    try:
        return file.read_bytes().decode("utf-8")
    except FileNotFoundError as err:
        raise BrainError(f"{BRAIN} has no {INDEX}: make it, with one `## <category>` heading and a "
                         "`Holds:` line per folder.") from err
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Second brain index %s not read: %s", file, err)
        raise BrainError(f"Couldn't read {BRAIN}/{INDEX}: close it in other programs, or save it as UTF-8.") from err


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
        return [f"Couldn't read the folder {BRAIN} ({err.strerror or err}): close its files in other programs, "
                "or check you can open the folder."]


def index_problems(folder, index):
    """check_index for a readable index. OSError when the folder cannot be listed."""
    said = [f"Line {n} of {INDEX} is outside any category: only the title and the GLOSSARY.md line go above "
            "the first `## ` heading." for n, _ in index["outside"]]
    categories = index["categories"]
    folders = {path.name.casefold(): path for path in folder.iterdir() if path.is_dir()
               and not path.name.startswith(".")}
    listed = {}                                  # link -> the index line that lists it first
    for name, category in categories.items():
        if not category["holds"]:
            said.append(f"`## {name}` in {INDEX} has no `Holds:` line under it: add one line that says what the "
                        "folder holds.")
        if name.casefold() not in folders:
            said.append(f"`## {name}` in {INDEX} has no folder {name}/: make the folder.")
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
            where = link.split("/")[0] if "/" in link else ""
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
        if path.name.casefold() != INDEX:
            said.append(f"{path.name} sits loose in {BRAIN}: move it into the category folder it belongs to and "
                        f"list it in {INDEX}.")
    headings = {name.casefold() for name in categories}
    for key, path in sorted(folders.items()):
        if key not in headings:
            said.append(f"Folder {path.name}/ has no `## {path.name}` heading in {INDEX}: add the heading and a "
                        "`Holds:` line.")
            continue
        for page in sorted(path.glob("*.md")):
            link = f"{path.name}/{page.name}"
            if link.casefold() not in listed:
                said.append(f"{link} has no line in {INDEX}: add `- [<title>]({link}): <one line>` under "
                            f"`## {path.name}`.")
    return said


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
    """index.md for the session-start hook: whole when it fits INDEX_BUDGET, else the headings and Holds: lines."""
    text = read_text(folder)
    if len(text) <= INDEX_BUDGET:
        return text
    parts = [TITLE, "", GLOSSARY_LINE]
    for name, category in read_index(folder)["categories"].items():
        parts += ["", f"## {name}", f"Holds: {category['holds']}", f"({len(category['pages'])} pages)"]
    parts += ["", f"The page lines are left out here (too long): read {INDEX} for the list."]
    short = "\n".join(parts) + "\n"
    return short if len(short) <= INDEX_BUDGET else short[:INDEX_BUDGET - 60] + f"\n… (cut: read {INDEX} for the list)\n"
