"""The handoff file: handoffs/HANDOFF.md in the agreed shape, with tick boxes (setup rethink M10).

The agreed shape, in this order:

    # HANDOFF: <name>
    Written <stamp>. True then: check the code before acting.
    This session: <1-2 sentences>
    ## Now working on
    ## Next up              (tick boxes: - [ ] open, - [x] ticked)
    ## Last update          (each line: - YYYY-MM-DD — what happened)
    ## Watch out
    ## Files that matter
    ## Open, Claude's ideas

The next handoff is written first as handoffs/HANDOFF-new.md; swap_handoff.py swaps the two after his yes, and moves
the old one to COMPLETED_HANDOFFS/. The guard (ticket-flow/scripts/gates/gate_handoff.py) refuses a write with
problems(); after a Write the ticket hook calls after_write() (real time stamp, .gitignore lines).
Pure Python, no Flask.
"""
import logging
import re
from pathlib import PureWindowsPath

import second_brain

log = logging.getLogger(__name__)

FOLDER = "handoffs"
NAME = "HANDOFF.md"
NEW_NAME = "HANDOFF-new.md"
DONE_FOLDER = "COMPLETED_HANDOFFS"
TITLE = re.compile(r"^# HANDOFF: +(?P<name>\S.*?)\s*$")
WRITTEN_END = ". True then: check the code before acting."
WRITTEN = re.compile(r"^Written .+" + re.escape(WRITTEN_END) + r"\s*$")
SESSION = re.compile(r"^This session: +\S")
HEADINGS = ("## Now working on", "## Next up", "## Last update", "## Watch out", "## Files that matter",
            "## Open, Claude's ideas")
NEXT_UP, LAST_UPDATE = HEADINGS[1], HEADINGS[2]
BOX = re.compile(r"^\s*- \[(?P<mark>[ xX])\] +(?P<text>\S.*?)\s*$")
DATED = re.compile(r"^(?:- )?\d{4}-\d{2}-\d{2} — \S")  # the date the dashboard card reads (project_note.last_update);
#                                                       the skills and the tick text write it with no bullet
IGNORES = (f"{FOLDER}/{NAME}", f"{FOLDER}/{NEW_NAME}", f"{DONE_FOLDER}/")
IGNORE_HEADING = "# The handoff: kept on this laptop only"

STAMPED = "Stamped the real time on the Written line of {file}. Read the file again before the next edit."
IGNORES_ADDED = " Added {lines} to .gitignore (the handoff stays on this laptop). Tell the user in one line."
STAMP_FAILED = ("Couldn't stamp the time in {file} (it is open in another program or locked). Tell the user in one "
                "line: close it in other programs, then write it again.")
IGNORES_FAILED = (" Couldn't add {lines} to .gitignore (it is open in another program, locked or not UTF-8). Tell "
                  "the user in one line: close .gitignore in other programs; the next handoff write tries again.")


def lines_of(text):
    return (text or "").replace("\r\n", "\n").split("\n")


def section(text, heading):
    """The lines under this heading, up to the next ## heading. [] when the heading is missing."""
    lines = lines_of(text)
    try:
        start = [line.rstrip() for line in lines].index(heading)
    except ValueError:
        return []
    rest = lines[start + 1:]
    end = next((i for i, line in enumerate(rest) if line.startswith("## ")), len(rest))
    return rest[:end]


def problems(text):
    """What is wrong with this handoff text, as plain lines for Claude. [] = the agreed shape."""
    lines = [line.rstrip() for line in lines_of(text)]
    found = []
    top = [line for line in lines if line.strip()][:3]
    if not top or not TITLE.match(top[0]):
        found.append("The first line must be '# HANDOFF: <name>'.")
    if not any(WRITTEN.match(line) for line in top):
        found.append(f"After the title comes 'Written <time>{WRITTEN_END}' (the hook stamps the time).")
    if not any(SESSION.match(line) for line in top):
        found.append("After the Written line comes 'This session: <1-2 sentences>'.")
    places = [lines.index(heading) if heading in lines else None for heading in HEADINGS]
    for heading, place in zip(HEADINGS, places):
        if place is None:
            found.append(f"The heading '{heading}' is missing.")
    present = [place for place in places if place is not None]
    if present != sorted(present):
        found.append("The headings must come in this order: " + ", ".join(HEADINGS) + ".")
    if NEXT_UP in lines and not any(BOX.match(line) for line in section(text, NEXT_UP)):
        found.append(f"'{NEXT_UP}' needs at least one tick box: '- [ ] <step>'.")
    for line in section(text, LAST_UPDATE):
        if line.strip() and not line[:1].isspace() and not DATED.match(line):
            found.append(f"Each line under '{LAST_UPDATE}' starts 'YYYY-MM-DD — ' (the card reads that date).")
            break
    secret = second_brain.find_secret(text)
    if secret:
        found.append(f"It holds what looks like {secret}: take it out (a handoff never holds a login).")
    return found


def boxes(text):
    """(open, ticked): the text of each tick box under ## Next up, in order."""
    open_, ticked = [], []
    for line in section(text, NEXT_UP):
        match = BOX.match(line)
        if match:
            (open_ if match["mark"] == " " else ticked).append(match["text"])
    return open_, ticked


def name_of(text):
    """The <name> in '# HANDOFF: <name>', or ""."""
    for line in lines_of(text):
        match = TITLE.match(line.rstrip())
        if match:
            return match["name"]
    return ""


def stamp_written(text, now):
    """The text with the Written line's time set to now (the brain's New York stamp). Line endings are kept."""
    written = re.compile(r"^Written .+?" + re.escape(WRITTEN_END) + r"[ \t]*(?=\r?$)", re.M)
    return written.sub(lambda _found: f"Written {second_brain.stamp(now)}{WRITTEN_END}", text, count=1)


def is_handoff_file(path):
    """Is this handoffs/HANDOFF.md or handoffs/HANDOFF-new.md (any folder above)? Windows paths too."""
    parts = PureWindowsPath(str(path)).parts
    return len(parts) >= 2 and parts[-2] == FOLDER and parts[-1] in (NAME, NEW_NAME)


def read_text(file):
    with open(file, encoding="utf-8", newline="") as source:
        return source.read()


def write_text(file, text):
    with open(file, "w", encoding="utf-8", newline="") as out:
        out.write(text)


def append_text(file, text):
    with open(file, "a", encoding="utf-8", newline="") as out:
        out.write(text)


def lacking(text):
    """The IGNORES lines this .gitignore text lacks. A / at either end counts as the same line (git reads it so here)."""
    have = {line.strip().strip("/") for line in lines_of(text)}
    return [line for line in IGNORES if line.strip("/") not in have]


def missing_ignores(gitignore):
    """The IGNORES lines this .gitignore lacks, and its text."""
    text = read_text(gitignore) if gitignore.is_file() else ""
    return lacking(text), text


def add_ignores(folder):
    """Add the IGNORES lines the project's .gitignore lacks. Returns the lines added.

    No .gitignore = nothing is made: a ticket's starter .gitignore (clear-ticket) holds these lines, and it is only
    written when no .gitignore is there yet.
    """
    gitignore = folder / ".gitignore"
    if not gitignore.is_file():
        log.info("No .gitignore in %s: the handoff lines were not added", folder)
        return []
    missing, text = missing_ignores(gitignore)
    if not missing:
        return []
    newline = "\r\n" if "\r\n" in text else "\n"
    gap = "" if not text or text.endswith("\n") else newline
    blank = newline if text else ""
    append_text(gitignore, gap + blank + newline.join([IGNORE_HEADING, *missing]) + newline)
    return missing


def after_write(file, now):
    """After Claude writes a handoff: stamp the real time, keep the handoff out of git. Returns what to tell Claude.

    A missing file (the write failed) = "". A locked file = one plain sentence for the user, logged.
    """
    shown = f"{FOLDER}/{file.name}"
    try:
        text = read_text(file)
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff stamp skipped, %s can't be read: %s", file, err)
        return STAMP_FAILED.format(file=shown)
    stamped = stamp_written(text, now)
    try:
        if stamped == text:                     # no Written line (an older handoff): nothing to stamp or to say
            said = ""
        else:
            write_text(file, stamped)
            said = STAMPED.format(file=shown)
    except OSError as err:
        log.warning("Handoff stamp failed for %s: %s", file, err)
        said = STAMP_FAILED.format(file=shown)
    try:
        added = add_ignores(file.parent.parent)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff .gitignore lines not added in %s: %s", file.parent.parent, err)
        return (said + IGNORES_FAILED.format(lines=", ".join(IGNORES))).strip()
    return (said + (IGNORES_ADDED.format(lines=", ".join(added)) if added else "")).strip()
