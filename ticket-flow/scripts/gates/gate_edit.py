"""The checks that run around an edit: test first, skipped skill, writing-for-agents, ruff and raw colours.

Each one logs, and in block mode a WOULD-BLOCK refuses. See rules/code-work.md for the rules they watch.
"""

import json
import re
import subprocess
from pathlib import Path

import gate_core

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


def check_skill(root, config, session_id, path):
    """A front-end edit needs ui-standards to have run in this session."""
    if Path(path).suffix.lower() not in FRONT_END_FILES or is_exempt(config, path):
        return
    if not skill_mark(session_id).exists():
        gate_core.finding(root, session_id, "WOULD-BLOCK", "skipped-skill",
                          f"{path}: {UI_SKILL} hasn't run this session")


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
    changed = gate_core.changed_lines(root, path)
    is_css = Path(path).suffix.lower() in CSS_FILES
    roots, scripts = root_blocks(text, is_css), spans(SCRIPT_BLOCK, text)
    styles = [(0, len(text))] if is_css else spans(STYLE_BLOCK, text)

    def on_new_line(match):
        return line_of(text, match) in changed

    for match in filter(on_new_line, NON_HEX.finditer(text)):
        if not inside(match.start(), scripts):
            gate_core.finding(root, session_id, "FLAG", "raw-colour",
                              f"{path}:{line_of(text, match)} not hex: {match.group()}")
    for match in filter(on_new_line, HEX.finditer(text)):
        if is_colour_value(text, match, styles) and not inside(match.start(), roots + scripts):
            gate_core.finding(root, session_id, "FLAG", "raw-colour",
                              f"{path}:{line_of(text, match)} {match.group()} outside :root")
