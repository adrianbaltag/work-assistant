"""skill_runs.py - remembers each skill run, so a correction made during one becomes a fix that lasts. It never
edits a skill.

    python3 skill_runs.py note <skill> "<what the user corrected>"   right when the user corrects a skill's work
    python3 skill_runs.py clean <skill>                               the skill ran with no correction
    python3 skill_runs.py answer <skill> one-time|every-time|skip     the user's answer to "one-time, or every time?"
    python3 skill_runs.py fixed <skill> "<the line added>"            after the approved one-line edit to the skill
    python3 skill_runs.py report [--session <id>]                     for retro: runs, open notes, repeat problems
    python3 skill_runs.py log <skill> --session <id> --project <folder>   the hook does this
    python3 skill_runs.py gate --session <id>                         the Stop hook does this (exit 2 = blocked)

How it works: the door logs a run when the Skill tool runs or the user types /<skill>. The run is then open. At
Stop, the gate blocks while a run of this session has no `clean` or `note` yet, and once more while a note has
no answer. At most 2 blocks per run, then it lets go and the run stays open (it never loops; that cap, not
Claude Code's stop_hook_active, is its guard). An every-time answer stays open until `fixed` or `skip`, and is
named at each session start.
A command on a skill goes to its newest run that is still open (else its newest run).

The log: Claude Code's folder, state/skill-runs.jsonl (one JSON line per event). Not .claude/state/ of a project.
A log that cannot be read or written never stops a session: the hook logs a warning and lets go.
"""
import argparse
import datetime
import json
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger("skill_runs")

LOG_NAME = "skill-runs.jsonl"
MAX_BLOCKS = 2
ANSWERS = ("one-time", "every-time", "skip")
OPEN = ("check", "ask", "every-time")            # check = needs clean or note; ask = a note needs its answer
EVERY_TIME_NEXT = ("Next: show the user one line for the {skill} skill and where it goes. After their OK, add it with "
                   "a dated comment beside it (<!-- YYYY-MM-DD fix: what went wrong -->), then run: "
                   "{command} fixed {skill} \"<the line>\"")
SCRIPT = Path(__file__).resolve()
COMMAND = f'python3 "{SCRIPT.as_posix()}"'


class Refusal(Exception):
    """One sentence for Claude: what is wrong and what to do. Nothing was written."""


def claude_folder(env=os.environ):
    return Path((env.get("CLAUDE_CONFIG_DIR") or "").strip() or Path.home() / ".claude")


def log_file(claude):
    return Path(claude) / "state" / LOG_NAME


def write(claude, entry):
    """Add one line to the log. Raises OSError when it can't."""
    entry = {"stamp": datetime.datetime.now().isoformat(timespec="seconds"), **entry}
    path = log_file(claude)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry) + "\n")


def read(claude):
    """Every log line as a dict. A missing or unreadable log = no lines; a broken line is skipped."""
    try:
        text = log_file(claude).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except OSError as error:
        log.warning("The skill runs log could not be read: %s", error)
        return []
    lines = []
    for raw in text.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            lines.append(line)
    return lines


def runs(claude):
    """Each run as a dict (id, skill, session, project, status, notes, blocks), oldest first."""
    found = {}
    for number, line in enumerate(read(claude)):
        kind = line.get("kind")
        if kind == "log":
            found[number] = {"id": number, "skill": line.get("skill"), "session": line.get("session"),
                             "project": line.get("project"), "stamp": line.get("stamp", ""), "status": "check",
                             "notes": [], "blocks": 0}
            continue
        run = found.get(line.get("run"))
        if run is None:
            continue
        if kind == "clean":
            run["status"] = "closed"
        elif kind == "note":
            run["status"] = "ask"
            run["notes"].append(line.get("text", ""))
        elif kind == "answer":
            run["status"] = "every-time" if line.get("text") == "every-time" else "closed"
        elif kind == "fixed":
            run["status"] = "closed"
        elif kind == "blocked":
            run["blocks"] += 1
    return list(found.values())


def target(claude, skill):
    """The run a command on this skill is about: its newest open run, else its newest run."""
    mine = [run for run in runs(claude) if run["skill"] == skill]
    if not mine:
        raise Refusal(f"The skill {skill} did not run (no log line): check the name, as the gate or report shows it.")
    still_open = [run for run in mine if run["status"] in OPEN]
    return (still_open or mine)[-1]


def log_run(claude, session, project, skill):
    """The hook: a skill ran. Never raises."""
    try:
        write(claude, {"kind": "log", "session": session, "project": str(project or ""), "skill": skill})
    except OSError as error:
        log.warning("The skill run of %s could not be logged: %s", skill, error)


def clean(claude, skill):
    run = target(claude, skill)
    if run["status"] != "check":
        raise Refusal(f"{skill} already has a note: record the user's answer with answer {skill} one-time|every-time.")
    write(claude, {"kind": "clean", "run": run["id"]})


def note(claude, skill, text):
    if not text.strip():
        raise Refusal("The note is empty: say what the user corrected.")
    write(claude, {"kind": "note", "run": target(claude, skill)["id"], "text": text.strip()})


def answer(claude, skill, word):
    if word not in ANSWERS:
        raise Refusal(f"Unknown answer {word!r}: use one-time, every-time or skip.")
    run = target(claude, skill)
    if run["status"] not in ("ask", "every-time"):
        raise Refusal(f"{skill} has no note waiting for an answer: record a note first, or clean.")
    write(claude, {"kind": "answer", "run": run["id"], "text": word})


def fixed(claude, skill, line):
    if not line.strip():
        raise Refusal("Give the line that was added to the skill.")
    write(claude, {"kind": "fixed", "run": target(claude, skill)["id"], "text": line.strip()})


def ask_text(run):
    skill = run["skill"]
    if run["status"] == "check":
        return (f"- Skill {skill} ran. Record one: {COMMAND} clean {skill}   or   "
                f"{COMMAND} note {skill} \"<what the user corrected>\"")
    return (f"- Skill {skill} has a note ({run['notes'][-1]}). Ask the user: one-time, or every time? Then record: "
            f"{COMMAND} answer {skill} one-time|every-time")


def waiting(claude, session):
    """This session's runs the gate would still ask about (read only)."""
    return [run for run in runs(claude)
            if run["session"] == session and run["status"] in ("check", "ask") and run["blocks"] < MAX_BLOCKS]


def gate(claude, session):
    """The Stop check: the message that blocks the stop, or None. Each run is blocked at most MAX_BLOCKS times."""
    asking = waiting(claude, session)
    if not asking:
        return None
    try:
        for run in asking:
            write(claude, {"kind": "blocked", "run": run["id"]})
    except OSError as error:            # a block that can't be counted could loop: let go instead
        log.warning("The skill runs gate could not count its block, so it lets go: %s", error)
        return None
    return "Before you stop, record each skill run of this session:\n" + "\n".join(ask_text(run) for run in asking)


def open_line(claude):
    """At session start: the notes still open, in one line, or None."""
    still = [run for run in runs(claude) if run["status"] in ("ask", "every-time")]
    if not still:
        return None
    named = ", ".join(f"{run['skill']} ({'every time' if run['status'] == 'every-time' else 'no answer yet'}: "
                      f"{run['notes'][-1] if run['notes'] else '?'})" for run in still)
    return (f"Skill fixes still open: {named}. Ask the user for the one line to add (and its place), or record skip: "
            f"{COMMAND} answer <skill> skip")


def report(claude, session=None):
    """For retro's row "Skills that ran": this session's runs, open notes, skills corrected in 2+ sessions."""
    every = runs(claude)
    if not every:
        return ["No skill runs logged yet."]
    session = session or every[-1]["session"]
    lines = ["Skills that ran this session: " + (", ".join(
        f"{run['skill']} ({run['status']})" for run in every if run["session"] == session) or "none")]
    still = [run for run in every if run["status"] in ("ask", "every-time")]
    for run in still:
        lines.append(f"Open: {run['skill']} ({run['status']}): {'; '.join(run['notes']) or 'no note'}")
    noted = {}
    for run in every:
        if run["notes"]:
            noted.setdefault(run["skill"], set()).add(run["session"])
    for skill, sessions in sorted(noted.items()):
        if len(sessions) >= 2:
            lines.append(f"{skill}: corrected in {len(sessions)} sessions: a fix that is forever (one line in it)")
    return lines


def known_skill(name, claude, cwd, plugin_skills):
    """Is /<name> a skill (not a built-in command like /clear)? A skill folder with a SKILL.md says so."""
    plugin, _, bare = name.rpartition(":")
    places = [Path(plugin_skills)] if plugin == "ticket-flow" else []
    if not plugin:
        places = [Path(claude) / "skills", Path(cwd) / ".claude" / "skills", Path(plugin_skills)]
    return bool(bare) and any((place / bare / "SKILL.md").is_file() for place in places)


def typed_skill(prompt, claude, cwd, plugin_skills):
    """The skill the user typed as /<name> at the start of the message, or None."""
    words = (prompt or "").strip().split()
    if not words or not words[0].startswith("/"):
        return None
    name = words[0][1:]
    return name if known_skill(name, claude, cwd or ".", plugin_skills) else None


def parse(argv):
    top = argparse.ArgumentParser(prog="skill_runs.py")
    actions = top.add_subparsers(dest="action", required=True)
    for name in ("note", "fixed"):
        action = actions.add_parser(name)
        action.add_argument("skill")
        action.add_argument("text")
    actions.add_parser("clean").add_argument("skill")
    reply = actions.add_parser("answer")
    reply.add_argument("skill")
    reply.add_argument("word")
    for name in ("report", "gate"):
        actions.add_parser(name).add_argument("--session")
    logged = actions.add_parser("log")
    logged.add_argument("skill")
    logged.add_argument("--session")
    logged.add_argument("--project", default="")
    return top.parse_args(argv)


def main(argv=None, claude=None):
    """Returns the exit code: 0 done, 1 refused, 2 the gate blocks."""
    args = parse(sys.argv[1:] if argv is None else argv)
    claude = Path(claude) if claude else claude_folder()
    try:
        if args.action == "note":
            note(claude, args.skill, args.text)
        elif args.action == "fixed":
            fixed(claude, args.skill, args.text)
        elif args.action == "clean":
            clean(claude, args.skill)
        elif args.action == "answer":
            answer(claude, args.skill, args.word)
        elif args.action == "report":
            print("\n".join(report(claude, args.session)))
        elif args.action == "log":
            log_run(claude, args.session, args.project, args.skill)
        else:
            message = gate(claude, args.session)
            if message:
                sys.stderr.write(message + "\n")
                return 2
        if args.action in ("note", "fixed", "clean", "answer"):
            print(f"Recorded: {args.action} {args.skill}")
        if args.action == "answer" and args.word == "every-time":
            print(EVERY_TIME_NEXT.format(skill=args.skill, command=COMMAND))
    except Refusal as refusal:
        log.warning("Refused: %s", refusal)
        sys.stderr.write(f"{refusal}\n")
        return 1
    except OSError as error:
        log.error("The skill runs log could not be written: %s", error)
        sys.stderr.write(f"Nothing was recorded: the log {log_file(claude)} could not be written ({error}); check "
                         "you can open that folder, then try again.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
