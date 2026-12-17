"""The checks that run around an edit: test first, skipped skill, writing-for-agents, ruff, raw colours, and the
brain guards (Claude writes the second brain only through brain_save.py).

Each one logs, and in block mode a WOULD-BLOCK refuses. See rules/code-work.md for the rules they watch.
"""

import json
import os
import re
import subprocess
from pathlib import Path, PurePath

import gate_core
import run_hook  # gate_core put the door's folder on sys.path

RUFF = "ruff"
RUFF_RULES = "T201,LOG,G"
RUFF_TIMEOUT = 20
UI_SKILL = "ui-standards"
WRITING_SKILL = "writing-for-agents"
NOTED_SKILLS = (UI_SKILL, WRITING_SKILL)
AGENT_FILES = {"skill.md", "claude.md"}  # Always text Claude reads, wherever they sit.
AGENT_FOLDERS = {"skills", "rules", "agents"}  # Any .md under one of these is text Claude reads.
PAGE_FILES = {".css", ".scss", ".html", ".htm", ".jinja", ".jinja2", ".j2"}
FRONT_END_FILES = PAGE_FILES | {".js"}
CSS_FILES = {".css", ".scss"}
NON_HEX = re.compile(r"(?<![\w-])(?:rgba?|hsla?|oklch|oklab|lch|lab|hwb)\(", re.I)
HEX = re.compile(r"(?<![\w&/#])#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b", re.I)
ROOT_SELECTOR = r"(?<![\w-]):root(?:\[[^\]]*\]|\.[\w-]+|:not\([^)]*\))*"
ROOT_BLOCK = re.compile(rf"{ROOT_SELECTOR}(?:\s*,\s*{ROOT_SELECTOR})*\s*\{{")
SCRIPT_BLOCK = re.compile(r"<script\b.*?</script\s*>", re.I | re.S)
STYLE_BLOCK = re.compile(r"<style\b.*?</style\s*>", re.I | re.S)
STYLE_INSIDE = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.I | re.S)
CSS_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
SELECTOR_START = "{};"  # A rule's selector starts after one of these, or at the top of the CSS.
SELECTOR = re.compile(r"""[^;{}"'<]*\{""")
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
BRAIN_SAVE = PLUGIN_ROOT / "scripts" / "brain_save.py"
BRAIN_SETTING = "brain_folder"
SHELL_MARKS = ("&&", "||", ";", "|", "&", "\n")  # where one command line splits into the commands it runs
# Brain folders skills write themselves: drafts and screenshots. Summaries (completed_projects/) and library notes
# (libraries/) go through brain_save.py like every other brain file (M24 review d1, GOAL L90): a summary page by hand
# would skip his yes and the 3 story checks.
OPEN_FOLDERS = ("ui_references", ".drafts",
                "o.i._handoffs")     # the topics' handoffs: Claude writes and ticks them (M13); OPEN_ITEMS.md stays shut
# A folder change anywhere in a command: `(cd x`, `bash -c "cd x"`, `Push-Location x`.
MOVE_INTO = re.compile(r"(?<![\w.-])(?:cd|pushd|chdir|set-location|push-location|sl)(?![\w.-])", re.I)
NOT_A_COLOUR_BEFORE = re.compile(r"""(?:href|src|action|for|data-[\w-]+)\s*=\s*["']?$|url\(\s*["']?$""", re.I)


def is_exempt(config, path):
    return gate_core.matches(path, config["exempt"])


# ---------- test first ----------

def check_test_first(root, config, session_id, path):
    """A source edit needs a test file already in this branch. It can't prove the test came first."""
    is_source = gate_core.matches(path, config["source_globs"])
    if not is_source or gate_core.matches(path, config["test_globs"]) or is_exempt(config, path):
        return
    try:
        files = gate_core.branch_files(root, config)
    except gate_core.GitError as err:
        gate_core.finding(root, session_id, "FLAG", "test-first", f"{path}: can't list this branch's files: {err}")
        return
    if not any(gate_core.matches(file, config["test_globs"]) for file in files):
        gate_core.finding(root, session_id, "WOULD-BLOCK", "test-first", f"{path}: no test file in this branch yet")


# ---------- skipped skill ----------

def skill_mark(session_id, skill=UI_SKILL):
    """The file that says this session ran this skill. ui-standards keeps its old name, the session id alone."""
    name = gate_core.safe_id(session_id)
    return gate_core.SKILL_FOLDER / (name if skill == UI_SKILL else f"{name}.{skill}")


def note_skill(session_id, name):
    """Remember that this session ran a skill a check asks for. Kept outside any project: a session can span several.

    A plugin's skill comes as "ticket-flow:ui-standards": the part after the colon is the name.
    """
    skill = name.rsplit(":", 1)[-1]
    if skill in NOTED_SKILLS:
        gate_core.SKILL_FOLDER.mkdir(parents=True, exist_ok=True)
        skill_mark(session_id, skill).touch()


DIAGRAMS = "docs/diagrams/"          # charts: the flowchart skill's own look, no ui-standards run


def check_skill(root, config, session_id, path):
    """A front-end edit needs ui-standards to have run in this session.

    Refuses in block mode (an old check) and, since M23d, wherever the new guards are on (gate_core.new_guards_on) too.
    Skips a chart (docs/diagrams/): the flowchart skill gives it its own look (M24b).
    """
    if Path(path).suffix.lower() not in FRONT_END_FILES or is_exempt(config, path) or path.startswith(DIAGRAMS):
        return
    if not skill_mark(session_id).exists():
        gate_core.finding(root, session_id, "WOULD-BLOCK", "skipped-skill",
                          f"{path}: {UI_SKILL} hasn't run this session",
                          may_refuse=gate_core.old_checks_refuse or gate_core.new_guards_on(root))


# ---------- writing-for-agents ----------

def is_agent_text(path):
    """Is this a file Claude reads as instructions: a SKILL.md, a CLAUDE.md, or an .md in a skills, rules or
    agents folder?"""
    parts = [part.lower() for part in Path(path).parts]
    if parts[-1] in AGENT_FILES:
        return True
    return parts[-1].endswith(".md") and any(part in AGENT_FOLDERS for part in parts[:-1])


def check_agent_text(root, config, session_id, path):
    """A new guard: editing text Claude reads needs writing-for-agents to have run in this session.

    No exempt list here (agreed 2026-12-13): a starter file a skill writes waits for the skill too.
    """
    if is_agent_text(path) and not skill_mark(session_id, WRITING_SKILL).exists():
        gate_core.guard(root, session_id, WRITING_SKILL, f"{path}: {WRITING_SKILL} hasn't run this session")


# ---------- the project's own gates.json (17b) ----------

def check_gates_file(root, session_id, path):
    """A new guard: Claude's Write, Edit or MultiEdit of .claude/gates.json. The user changes it, the test command
    with set_test_command.py. Skips: every other file. Capitals don't count: .Claude/Gates.json is the same file on
    the Mac and on Windows."""
    if path.casefold() == gate_core.GATES_FILE.as_posix().casefold():
        gate_core.guard(root, session_id, "gates-file", f"{path}: only the user changes the project checks' settings")


# ---------- ruff ----------

def run_ruff(root, path):
    """Ruff's findings for one file. None = ruff isn't installed. A crash logs why and returns no findings."""
    command = [RUFF, "check", "--select", RUFF_RULES, "--output-format", "json", "--no-cache", path]
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=RUFF_TIMEOUT)
    except FileNotFoundError:
        return None
    except (OSError, subprocess.TimeoutExpired) as err:
        gate_core.log_problem(root, "ruff failed on %s: %s", path, err)
        return []
    try:
        if done.returncode not in (0, 1):
            raise ValueError(f"exit code {done.returncode}")
        return json.loads(done.stdout)
    except ValueError as err:
        gate_core.log_problem(root, "ruff failed on %s: %s %s", path, err, done.stderr.strip())
        return []


def check_ruff(root, config, session_id, path):
    """Log logging and print() problems, and say whether each sits on a line this change touched."""
    if Path(path).suffix != ".py" or is_exempt(config, path):
        return
    problems = run_ruff(root, path)
    if problems is None:
        gate_core.finding(root, session_id, "FLAG", "ruff", "not installed")
        return
    changed = gate_core.changed_lines(root, path) if problems else set()
    for problem in problems:
        row = problem["location"]["row"]
        where = "on a changed line" if row in changed else "on an old line"
        gate_core.finding(root, session_id, "FLAG", "ruff",
                          f"{path}:{row} {problem['code']} {problem['message']}, {where}")


# ---------- raw colours ----------

def spans(pattern, text):
    return [match.span() for match in pattern.finditer(text)]


def blank(text, gaps):
    """The text with these (start, end) gaps turned into spaces, so every position stays where it was."""
    chars = list(text)
    for start, end in gaps:
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def css_parts(text, is_css):
    """(where it starts, its CSS) for each piece of CSS in the text, comments blanked out.

    A page has one piece per <style> block.
    """
    parts = [(0, text)] if is_css else [(match.start(1), match.group(1)) for match in STYLE_INSIDE.finditer(text)]
    return [(start, blank(css, spans(CSS_COMMENT, css))) for start, css in parts]


def root_blocks(text, is_css=True):
    """(start, end) of each :root { ... } block, matching its braces.

    The selector must start the rule, so `.card, :root {` doesn't count. Comments and page text don't count either.
    """
    blocks = []
    for offset, css in css_parts(text, is_css):
        for match in ROOT_BLOCK.finditer(css):
            before = css[:match.start()].rstrip()
            if before and before[-1] not in SELECTOR_START:
                continue
            depth, position = 1, match.end()
            while depth and position < len(css):
                depth += {"{": 1, "}": -1}.get(css[position], 0)
                position += 1
            blocks.append((offset + match.start(), offset + position))
    return blocks


def inside(position, blocks):
    return any(start <= position < end for start, end in blocks)


def is_colour_value(text, match, styles):
    """Is this #abc a colour? Links and ids aren't, and neither is 'Ticket #123' in a page's text.

    Inside a tag, any attribute but a link counts. In CSS, it counts unless a '{' follows, which makes it a selector.
    """
    start = match.start()
    if NOT_A_COLOUR_BEFORE.search(text[max(0, start - 40):start]):
        return False
    if text.rfind("<", 0, start) > text.rfind(">", 0, start):
        return True
    return inside(start, styles) and not SELECTOR.match(text, match.end())


def line_of(text, match):
    return text.count("\n", 0, match.start()) + 1


def check_colours(root, config, session_id, path):
    """Flag new colours that aren't hex, and hex outside :root. Added lines only.

    Chart code in <script> blocks is left alone, because dataviz decides those colours.
    """
    tokens = config["tokens_file"]
    if Path(path).suffix.lower() not in PAGE_FILES or is_exempt(config, path) or not tokens:
        return
    if not (Path(root) / tokens).is_file():
        gate_core.finding(root, session_id, "FLAG", "raw-colour", f"tokens file {tokens} not found, colour check skipped")
        return
    text = (Path(root) / path).read_text(encoding="utf-8", errors="replace")
    is_css = Path(path).suffix.lower() in CSS_FILES
    for problem in colour_problems(text, gate_core.changed_lines(root, path), is_css):
        gate_core.finding(root, session_id, "FLAG", "raw-colour", f"{path}:{problem}")


def colour_problems(text, changed, is_css):
    """'<line> not hex: rgb(' and '<line> #abc outside :root' for each new colour on a changed line.

    Shared by the old check after an edit (FLAG) and the new guard before it (gate_ui, M23d).
    """
    roots, scripts = root_blocks(text, is_css), spans(SCRIPT_BLOCK, text)
    styles = [(0, len(text))] if is_css else spans(STYLE_BLOCK, text)

    def on_new_line(match):
        return line_of(text, match) in changed

    problems = []
    for match in filter(on_new_line, NON_HEX.finditer(text)):
        if not inside(match.start(), scripts):
            problems.append(f"{line_of(text, match)} not hex: {match.group()}")
    for match in filter(on_new_line, HEX.finditer(text)):
        if is_colour_value(text, match, styles) and not inside(match.start(), roots + scripts):
            problems.append(f"{line_of(text, match)} {match.group()} outside :root")
    return problems


# ---------- the brain guards (milestone 7b) ----------

def work_assistant_folder():
    """The Work Assistant folder, found the way the hooks find it. None = not found."""
    return run_hook.find_home(PLUGIN_ROOT, run_hook.claude_folder(os.environ))


def setting_path(root, name, what):
    """A full path from name= in the Work Assistant's settings.ini, or None.

    Read here with the standard library alone, so the gates never need the Work Assistant's code. A missing line
    is session start's to explain; a file or line that turns `what` off is logged in root's gates.log.
    """
    home = work_assistant_folder()
    if home is None:
        return None
    settings = home / "settings.ini"
    try:
        lines = settings.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as err:
        gate_core.log_problem(root, "%s off: %s not read (save it as UTF-8): %s", what, settings, err)
        return None
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() == name and value.strip():
            if Path(value.strip()).is_absolute():
                return Path(value.strip())
            gate_core.log_problem(root, "%s off: %s= in %s is not a full path", what, name, settings)
            return None
    return None


def brain_folder(root):
    """The brain folder from brain_folder= in the Work Assistant's settings.ini, or None."""
    return setting_path(root, BRAIN_SETTING, "brain guard")


def is_brain_file(brain, file_path, pure=PurePath):
    """Is this file inside the brain folder? Capitals don't count. `pure`: tests try Windows paths on a Mac."""
    root, file = pure(brain), pure(file_path)
    deep = len(root.parts)
    return len(file.parts) > deep and [p.casefold() for p in file.parts[:deep]] == [p.casefold() for p in root.parts]


def brain_forms(brain):
    """The brain folder as a command may write it: its full path, and its ~ form when it sits in the home folder."""
    brain = PurePath(brain)
    forms = [brain.as_posix()]
    try:
        forms.append("~/" + brain.relative_to(Path.home()).as_posix())
    except ValueError:
        pass
    return [form.casefold() for form in forms]


def names_brain(command, brain):
    """Does this shell command name the brain folder? Its full path or ~ form always counts. Its folder name alone
    counts only when it starts with _ or holds a digit (design answer C), so a brain called `notes` does not catch
    `git commit -m "update notes"`. A whole path part only: `_2nd_brain_old` is not `_2nd_brain`."""
    text = command.replace("\\ ", " ").replace("\\", "/").casefold()   # `My\ Brain` is `My Brain`
    edge = r"(?![\w.-])"
    for form in brain_forms(brain):
        if re.search(re.escape(form) + edge, text):
            return True
    name = PurePath(brain).name.casefold()
    if name.startswith("_") or any(char.isdigit() for char in name):
        return re.search(rf"(?<![\w.-]){re.escape(name)}{edge}", text) is not None
    return False


def in_open_folder(brain, file_path, pure=PurePath):
    """Is this brain file inside one of OPEN_FOLDERS (capitals don't count)?"""
    root, file = pure(brain), pure(file_path)
    rest = file.parts[len(root.parts):]
    return len(rest) > 1 and rest[0].casefold() in OPEN_FOLDERS


def split_commands(command):
    """One command line split into the commands it runs, at SHELL_MARKS outside quotes only.
    `brain_save.py add x "a; b"` stays one command. A backslash outside single quotes escapes the next mark."""
    parts, current, quote, i = [], [], None, 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == "\\" and quote == '"' and i + 1 < len(command):
                current.append(command[i:i + 2])
                i += 2
                continue
            if char == quote:
                quote = None
            current.append(char)
            i += 1
            continue
        if char in "'\"":
            quote = char
        elif char == "\\" and i + 1 < len(command):
            current.append(command[i:i + 2])
            i += 2
            continue
        mark = next((m for m in SHELL_MARKS if command.startswith(m, i)), None)
        if mark:
            parts.append("".join(current))
            current = []
            i += len(mark)
            continue
        current.append(char)
        i += 1
    parts.append("".join(current))
    return parts


def without_open_paths(command, brain):
    """The command with every path into an OPEN_FOLDERS folder taken out, so only other brain paths are left.
    A path with `..` in it is kept: `libraries/../index.md` is not inside libraries."""
    text = command.replace("\\ ", " ").replace("\\", "/")
    names = [re.escape(form) for form in brain_forms(brain)] + [re.escape(PurePath(brain).name)]
    folders = "|".join(re.escape(folder) for folder in OPEN_FOLDERS)
    path = re.compile(rf"(?:{'|'.join(names)})/(?:{folders})(?![\w.-])(?:/[^\s'\"<>()`$]*)?", re.I)
    return path.sub(lambda found: found.group(0) if ".." in found.group(0) else " ", text)


def check_brain_edit(root, session_id, event, brain):
    """A Write, Edit, MultiEdit or NotebookEdit on a brain file: refused, brain_save.py writes it instead.
    Files in OPEN_FOLDERS go through: skills write those pages themselves."""
    tool_input = event.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    brain_path = Path(brain).resolve()
    file = Path(path).resolve() if path else None
    if file and is_brain_file(brain_path, file) and not in_open_folder(brain_path, file):
        gate_core.guard(root, session_id, "brain-write", f"{path}: brain files are written only by {BRAIN_SAVE}")


def check_brain_shell(root, session_id, event, brain):
    """A shell command that names the brain folder: refused, unless that part of it runs brain_save.py, or names
    the brain only inside OPEN_FOLDERS (`rm <brain>/.drafts/x.md`).

    Each command of a chain is judged on its own, so `brain_save.py ... && rm <brain>/x` is still refused.
    """
    command = (event.get("tool_input") or {}).get("command") or ""
    for part in split_commands(command):
        # An open path counts only in a command with no folder change and no `..` anywhere: `cd <brain>/libraries
        # && rm ../index.md`, `os.chdir(...)`, `git -C <brain>/libraries rm ../index.md` are judged whole.
        tricky = MOVE_INTO.search(part) or ".." in part
        judged = part if tricky else without_open_paths(part, brain)
        if names_brain(judged, brain) and BRAIN_SAVE.name not in part:
            gate_core.guard(root, session_id, "brain-shell",     # never the command: it may hold a secret
                            f"a shell command named the brain folder: the brain is changed only by {BRAIN_SAVE}")
            return
