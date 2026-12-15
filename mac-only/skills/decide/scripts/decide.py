"""decide.py - the /decide skill's script: it keeps the draft and saves the decision note. Personal Mac only.

    decide.py start "<topic>" [--personal]                   a new draft: for the git repo it runs in, or
                                                             personal (--personal, or run outside any repo)
    decide.py add <section> "<text>"                         one section: options, contrarian, verdict, choice,
                                                             why, turned-down
    decide.py save                                           the note; only after his yes to the choice
    decide.py list [--project <repo folder>]                 past decisions: date and choice

It refuses (one sentence on stderr, exit 1, nothing written):
- a verdict before the contrarian step has an answer;
- a save with a section missing (it names the section).
A project note goes to <repo>/docs/decisions/NNNN-<slug>.md, numbered like the grill's decision records.
A personal note goes to ~/decisions/YYYY-MM-DD-<slug>.md.

The draft: Claude Code's folder, state/decide-draft.json (one decision at a time). Log: state/decide.log there.
Practice script, error email off (his answer, 2026-12-14).
"""
import argparse
import datetime
import json
import logging
import os
import re
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

log = logging.getLogger("decide")

SECTIONS = ("options", "contrarian", "verdict", "choice", "why", "turned-down")
HEADINGS = {"options": "Options", "contrarian": "Contrarian points", "verdict": "Verdict",
            "why": "Why", "turned-down": "Options turned down"}
NOTE_ORDER = ("why", "turned-down", "contrarian", "verdict", "options")
NUMBERED = re.compile(r"^(\d{4})-")
LOG_BYTES = 1_000_000


class Refusal(Exception):
    """One sentence for Claude: what is wrong and what to do. Nothing was written."""


class Places:
    """Where the draft, the personal notes and the log live. Tests pass made-up folders."""

    def __init__(self, state, personal, log):
        self.state, self.personal, self.log = Path(state), Path(personal), Path(log)

    @classmethod
    def real(cls, env=os.environ):
        claude = Path((env.get("CLAUDE_CONFIG_DIR") or "").strip() or Path.home() / ".claude")
        return cls(claude / "state" / "decide-draft.json", Path.home() / "decisions", claude / "state" / "decide.log")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "decision"


def read_draft(where):
    if not where.state.exists():
        raise Refusal("No decision is open: run decide.py start \"<topic>\" first.")
    return json.loads(where.state.read_text(encoding="utf-8"))


def write_draft(where, draft):
    where.state.parent.mkdir(parents=True, exist_ok=True)
    where.state.write_text(json.dumps(draft, indent=2), encoding="utf-8")


def start(where, topic, project):
    if not topic.strip():
        raise Refusal("The topic is empty: give the decision in a few words.")
    write_draft(where, {"topic": topic.strip(), "project": str(project) if project else None, "sections": {}})
    log.info("Started a decision: %s (%s)", topic, project or "personal")


def add(where, section, text):
    draft = read_draft(where)
    if section not in SECTIONS:
        raise Refusal(f"Unknown section {section!r}: use one of {', '.join(SECTIONS)}.")
    if not text.strip():
        raise Refusal(f"The {section} section is empty: give its text.")
    if section == "verdict" and "contrarian" not in draft["sections"]:
        raise Refusal("No verdict yet: the contrarian step must have an answer first (decide.py add contrarian).")
    draft["sections"][section] = text.strip()
    write_draft(where, draft)
    log.info("Added %s to %s", section, draft["topic"])


def next_number(folder):
    numbers = [int(match.group(1)) for path in folder.glob("*.md") if (match := NUMBERED.match(path.name))]
    return max(numbers, default=0) + 1


def note_path(where, draft, today):
    if draft["project"]:
        folder = Path(draft["project"]) / "docs" / "decisions"
        return folder / f"{next_number(folder) if folder.exists() else 1:04d}-{slug(draft['topic'])}.md"
    return where.personal / f"{today}-{slug(draft['topic'])}.md"


def note_text(draft, today):
    sections = draft["sections"]
    lines = [f"# {draft['topic']}", "", f"Date: {today}", f"Choice: {sections['choice']}", ""]
    for section in NOTE_ORDER:
        lines += [f"## {HEADINGS[section]}", "", sections[section], ""]
    return "\n".join(lines)


def save(where, today=None):
    """Write the note. Returns its path. Run only after his yes to the choice."""
    draft = read_draft(where)
    missing = [section for section in SECTIONS if section not in draft["sections"]]
    if missing:
        raise Refusal(f"Not saved: the note has no {', '.join(missing)} section; add it with decide.py add.")
    today = today or datetime.date.today().isoformat()
    path = note_path(where, draft, today)
    if path.exists():
        raise Refusal(f"Not saved: {path} already exists; give the decision another topic.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(note_text(draft, today), encoding="utf-8")
    where.state.unlink()
    log.info("Saved the decision note %s", path)
    return path


def notes_in(folder):
    return sorted(folder.glob("*.md")) if folder.is_dir() else []


def field(text, name):
    match = re.search(rf"^{name}: (.+)$", text, re.M)
    return match.group(1).strip() if match else "?"


def listing(where, project):
    """One line per past decision: date, choice, topic. Personal ones and the project's."""
    folders = [where.personal] + ([Path(project) / "docs" / "decisions"] if project else [])
    lines = []
    for path in [path for folder in folders for path in notes_in(folder)]:
        text = path.read_text(encoding="utf-8")
        topic = text.splitlines()[0].lstrip("# ").strip() if text else path.stem
        lines.append(f"{field(text, 'Date')}  {field(text, 'Choice')}  ({topic})")
    return lines


def start_log(where):
    """Log to decide.log next to the draft. A log that can't open never stops the script."""
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    try:
        where.log.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(where.log, maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)


def repo_top(folder):
    """The top folder of the git repo that holds folder, or None outside any repo."""
    try:
        done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True,
                              text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("git could not tell the repo, so the decision is personal: %s", error)
        return None
    return Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None


def parse(argv):
    top = argparse.ArgumentParser(prog="decide.py")
    actions = top.add_subparsers(dest="action", required=True)
    begin = actions.add_parser("start")
    begin.add_argument("topic")
    begin.add_argument("--personal", action="store_true")
    section = actions.add_parser("add")
    section.add_argument("section")
    section.add_argument("text")
    actions.add_parser("save")
    past = actions.add_parser("list")
    past.add_argument("--project")
    return top.parse_args(argv)


def main(argv=None, where=None):
    """Returns the exit code: 0 done, 1 refused."""
    where = where or Places.real()
    start_log(where)
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        if args.action == "start":
            project = None if args.personal else repo_top(Path.cwd())
            start(where, args.topic, project)
            print(f"Started: {args.topic} ({'note in ' + str(project / 'docs' / 'decisions') if project else 'personal note'})")
        elif args.action == "add":
            add(where, args.section, args.text)
            print(f"Added: {args.section}")
        elif args.action == "save":
            print(f"Saved: {save(where)}")
        else:
            print("\n".join(listing(where, args.project)) or "No decisions saved yet.")
    except Refusal as refusal:
        log.warning("Refused: %s", refusal)
        sys.stderr.write(f"{refusal}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
