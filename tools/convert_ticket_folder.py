"""Turn an old ticket folder into the new shape.

    .venv/bin/python tools/convert_ticket_folder.py <ticket folder>

1. tracking_log.md  ->  handoffs/HANDOFF.md (the agreed handoff shape; the dashboard card reads the same text).
2. ticket.md        ->  the last part of requirements.md (under brain_projects.TICKET_HEADING).
3. The two old files move to <folder>/old/. Nothing is ever deleted.

Run it a second time and nothing changes. The new files are written first and the old ones moved after,
so a failed write moves nothing. Made-up content only in tests: this repo is public.
"""

import argparse
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # run as a script: find notes.py etc.

import brain_projects as bp     # noqa: E402
import notes            # noqa: E402
import second_brain     # noqa: E402

log = logging.getLogger("convert_ticket_folder")
log.addHandler(logging.NullHandler())       # the plain errors are printed by main(); the log is for whoever sets it up

OLD_FOLDER = "old"
TRACKING_LOG = "tracking_log.md"     # the old files this tool reads ...
TICKET = "ticket.md"
HANDOFF = "handoffs/HANDOFF.md"      # ... and the in-repo handoff it writes (tools/move_to_brain.py takes it on)
COMMENT = re.compile(r"<!--.*?-->", re.S)


class ConvertError(Exception):
    """A plain-English reason the tool stopped. The message says what to do."""


# ---------- reading the old files ----------

def read_text(path):
    """The text of a file as UTF-8 (a BOM is dropped). A file that is not UTF-8 is a ConvertError."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ConvertError(f"{path.name} is not saved as UTF-8, so it can't be read. Open it in Notepad, choose "
                           "File > Save As, set Encoding to UTF-8, save it over the same file, then try again."
                           ) from None


def read_sections(text):
    """{"now": [lines], "next": [lines], "last": [lines]}: the lines under each of the log's three headings.

    The same rules the old card copy step had: comments are not content, only "# " and "## " lines are
    headings, and a heading that comes twice starts the section again. Lines are kept as they are (only the
    spaces at the end go, and the blank lines at the start and the end of a section).
    """
    text = COMMENT.sub("", text)
    found, key = {}, None
    for line in text.splitlines():
        if re.match(r"#{1,2}\s", line):
            key = bp.SECTIONS.get(line.lstrip("#").strip().lower())      # None for headings we don't use
            if key:
                found[key] = []
        elif key:
            found[key].append(line.rstrip())
    missing = [bp.HEADINGS[k] for k in bp.HEADINGS if k not in found]
    if missing:
        raise ConvertError(f"{TRACKING_LOG} has no {', '.join(missing)} heading. Put the headings back "
                           "(Now working on, Next up, Last update), then try again.")
    return {k: trimmed(lines) for k, lines in found.items()}


def trimmed(lines):
    """The lines without the blank lines at the start and at the end."""
    lines = list(lines)
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


# ---------- making the new text ----------

def next_up_lines(lines):
    """The lines for ## Next up in the handoff.

    Tick boxes already there are kept as they are. Plain lines become ONE open box: the non-empty lines joined
    by one space, which is how the card has always read them. No text = no box.
    """
    if any(bp.BOX.fullmatch(line.strip()) for line in lines):
        return lines
    text = " ".join(line.strip() for line in lines if line.strip())
    return [f"- [ ] {text}"] if text else []


def handoff_text(name, sections, stamp):
    """The handoffs/HANDOFF.md text: the six headings in the agreed order."""
    def section(heading, lines):
        return heading + "\n" + "".join(line + "\n" for line in lines) + "\n"

    return (f"# HANDOFF: {name}\n"
            f"Written {stamp}. True then: check the code before acting.\n"
            "This session: converted from tracking_log.md.\n\n"
            + section("## Now working on", sections["now"])
            + section("## Next up", next_up_lines(sections["next"]))
            + section("## Last update", sections["last"])
            + section("## Watch out", ["- Nothing yet."])
            + section("## Files that matter", ["- requirements.md"])
            + section("## Open, Claude's ideas", ["- None yet."]).rstrip("\n") + "\n")


def ticket_part(ticket_text):
    """The ticket.md text without its first "# title" line and the blank lines after it, ending in one newline."""
    lines = ticket_text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and re.match(r"#\s", lines[0]):
        lines.pop(0)
    lines = trimmed(lines)
    return "".join(line + "\n" for line in lines)


def requirements_with_ticket(existing, name, ticket_text):
    """The new requirements.md text: the old one (None = no file yet) with the ticket as its last part.

    Returns None when the file already has the ticket part: it stays as it is.
    """
    if existing is not None and bp.TICKET_HEADING in existing:
        return None
    part = bp.TICKET_HEADING + "\n" + ticket_part(ticket_text)
    if existing is None:
        return f"# {name}\n\n{part}"
    base = existing if existing.endswith("\n") or not existing else existing + "\n"
    return base + "\n" + part


# ---------- writing and moving ----------

def write_file(path, text):
    """Save text as UTF-8 (notes.safe_write: a failed save never leaves a half written file)."""
    notes.safe_write(path, text)


def free_name(folder, name):
    """name, or "name (2)", "name (3)" ... (before the extension) when the name is taken in the folder."""
    path = Path(name)
    candidate, number = name, 1
    while (folder / candidate).exists():
        number += 1
        candidate = f"{path.stem} ({number}){path.suffix}"
    return candidate


def explain(err, what):
    """A plain-English line for an OSError (or a bad character). what = what we were doing, e.g. "write x.md"."""
    if isinstance(err, notes.Locked):
        return str(err)
    if isinstance(err, FileNotFoundError):
        return f"Could not {what}: a file or folder is missing. Check the ticket folder, then try again."
    if isinstance(err, ValueError):
        return str(err)
    return (f"Could not {what} ({err.strerror or type(err).__name__}). If the file is open in another program, "
            "close it there. Also check the folder is not read-only, then try again.")


def convert(folder, now):
    """Convert one ticket folder. Returns the list of lines saying what was done (empty = nothing to convert).

    Raises ConvertError (plain English) when it stops. Nothing is moved unless every new file was written.
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise ConvertError(f"The folder {folder} does not exist. Check the path, then try again.")
    log_file, ticket_file = folder / TRACKING_LOG, folder / TICKET
    handoff_file, req_file = folder / HANDOFF, folder / bp.REQUIREMENTS
    todo = [f for f in (log_file, ticket_file) if f.is_file()]
    if not todo:
        return []
    if log_file.is_file() and handoff_file.is_file():
        raise ConvertError(f"{HANDOFF} is already there, and so is {TRACKING_LOG}. Nothing was changed: "
                           f"decide which one is right, move the other one out of the folder, then try again.")

    # Read and check everything first, so a bad file stops us before anything is written.
    handoff = None
    if log_file.is_file():
        handoff = handoff_text(folder.name, read_sections(read_text(log_file)), second_brain.stamp(now))
    new_req = None
    if ticket_file.is_file():
        old_req = read_text(req_file) if req_file.is_file() else None
        new_req = requirements_with_ticket(old_req, folder.name, read_text(ticket_file))
    else:
        old_req = None

    done, written = [], []          # written = (file, what was there before: text, or None = no file)
    try:
        if new_req is not None:
            write_file(req_file, new_req)
            written.append((req_file, old_req))
            done.append(f"{'Added the ticket to' if old_req is not None else 'Made'} {bp.REQUIREMENTS}"
                        f"{'' if old_req is not None else ' with the ticket'}")
        if handoff is not None:
            handoff_file.parent.mkdir(exist_ok=True)
            write_file(handoff_file, handoff)
            written.append((handoff_file, None))
            done.append(f"Wrote {HANDOFF} from {TRACKING_LOG}")
    except (OSError, ValueError) as err:
        log.error("Writing the new files in %s failed: %s", folder, err)
        undo(written)
        raise ConvertError(explain(err, f"write the new files in {folder.name}") + " Nothing was moved.") from err

    try:
        (folder / OLD_FOLDER).mkdir(exist_ok=True)
        for old in todo:
            target = free_name(folder / OLD_FOLDER, old.name)
            old.rename(folder / OLD_FOLDER / target)
            done.append(f"Moved {old.name} to {OLD_FOLDER}/{target}")
    except OSError as err:
        log.error("Moving the old files of %s failed: %s", folder, err)
        raise ConvertError(explain(err, f"move {old.name} to {OLD_FOLDER}/")
                           + " The new files are written. Run the same command again to finish.") from err
    return done


def undo(written):
    """Put back what was there before, newest change first. A file that can't be put back is logged."""
    for path, before in reversed(written):
        try:
            if before is None:
                path.unlink(missing_ok=True)
                if path.parent.name == "handoffs" and not any(path.parent.iterdir()):
                    path.parent.rmdir()
            else:
                write_file(path, before)
        except OSError as err:
            log.error("Could not put %s back: %s", path, err)


def main(argv=None, now=None):
    """Convert the folder named on the command line. Returns the exit code (0 = done or nothing to do, 1 = stopped)."""
    parser = argparse.ArgumentParser(description="Turn an old ticket folder into the new shape.")
    parser.add_argument("folder", help="the ticket folder (the one with tracking_log.md and ticket.md)")
    args = parser.parse_args(argv)
    try:
        done = convert(args.folder, now or datetime.now())
    except ConvertError as err:
        print(err, file=sys.stderr)
        return 1
    print("\n".join(done) if done else f"Nothing to convert in {args.folder}: no {TRACKING_LOG} or {TICKET}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
