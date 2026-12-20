"""skill_runs.py - remembers each skill run, so a correction made during one becomes a fix that lasts. It never
edits a skill.

    python3 skill_runs.py log <skill> --project <folder>              a skill ran: Claude logs it by hand
                                                                      (its session = today's date, or --session <id>)
    python3 skill_runs.py note <skill> "<what the user corrected>"   right when the user corrects a skill's work
    python3 skill_runs.py clean <skill>                               the skill ran with no correction
    python3 skill_runs.py answer <skill> one-time|every-time|skip     the user's answer to "one-time, or every time?"
    python3 skill_runs.py fixed <skill> "<the line added>"            after the approved one-line edit to the skill
    python3 skill_runs.py report [--session <id>]                     for retro: runs, open notes, repeat problems

How it works: nothing logs a run by itself. The retro skill's text says when Claude runs `log`; the run is then
open (check) until `clean` or `note`. A note waits for its answer (ask). An every-time answer stays open until
`fixed` or `skip`. `report` lists the runs of a session, every note still open, and each skill corrected in two
sessions or more. A run logged by hand has the day as its session (2026-12-20), so "two sessions" means two days.
A command on a skill goes to its newest run that is still open (else its newest run).

The log: Claude Code's folder, state/skill-runs.jsonl (one JSON line per event). Not .claude/state/ of a project.
A log that cannot be read is read as empty; a `log` that cannot be written leaves a warning and goes on.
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
    """Each run as a dict (id, skill, session, project, status, notes), oldest first."""
    found = {}
    for number, line in enumerate(read(claude)):
        kind = line.get("kind")
        if kind == "log":
            found[number] = {"id": number, "skill": line.get("skill"), "session": line.get("session"),
                             "project": line.get("project"), "stamp": line.get("stamp", ""), "status": "check",
                             "notes": []}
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
    return list(found.values())


def target(claude, skill):
    """The run a command on this skill is about: its newest open run, else its newest run."""
    mine = [run for run in runs(claude) if run["skill"] == skill]
    if not mine:
        raise Refusal(f"The skill {skill} did not run (no log line): check the name, as report shows it.")
    still_open = [run for run in mine if run["status"] in OPEN]
    return (still_open or mine)[-1]


def log_run(claude, session, project, skill):
    """A skill ran. Never raises."""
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
    actions.add_parser("report").add_argument("--session")
    logged = actions.add_parser("log")
    logged.add_argument("skill")
    logged.add_argument("--session")
    logged.add_argument("--project", default="")
    return top.parse_args(argv)


def main(argv=None, claude=None, today=None):
    """Returns the exit code: 0 done, 1 refused. today = the day as YYYY-MM-DD (given by the tests)."""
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
        else:
            session = args.session or today or datetime.date.today().isoformat()
            log_run(claude, session, args.project, args.skill)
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
