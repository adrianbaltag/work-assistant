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
import json
import logging
import re
from pathlib import Path, PureWindowsPath

import second_brain as sb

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
    secret = sb.find_secret(text)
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
    return written.sub(lambda _found: f"Written {sb.stamp(now)}{WRITTEN_END}", text, count=1)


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


def after_write(file, now, ignores=True):
    """After Claude writes a handoff: stamp the real time, keep the handoff out of git. Returns what to tell Claude.

    A missing file (the write failed) = "". A locked file = one plain sentence for the user, logged.
    ignores=False: only the stamp (a topic's handoff in the brain, which is no repo).
    """
    shown = f"{file.parent.name}/{file.name}"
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
    if not ignores:
        return said
    try:
        added = add_ignores(file.parent.parent)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff .gitignore lines not added in %s: %s", file.parent.parent, err)
        return (said + IGNORES_FAILED.format(lines=", ".join(IGNORES))).strip()
    return (said + (IGNORES_ADDED.format(lines=", ".join(added)) if added else "")).strip()


# ---------- start and close in a repo (setup rethink M11) ----------
#
# Session start hands what the handoff is about and its open boxes (start_part); the whole start text is put together
# by assemble(), at most LIMIT characters. The last tick or `done` starts the close (begin_close + close_text); the
# Stop hook asks stop_check(): it refuses once while the close is not finished, and a finished close writes the saved
# mark (<claude folder>/state/saved/<session id>) the status line reads. The hooks call these only where the flow is on
# (work_repos_hooks.flow_on), except start_part's summary of an existing handoff, which is only words.
# What a close remembers lives in <claude folder>/state/handoff-close/<session id>.json, never in the repo.

LIMIT = 10_000             # Claude Code cuts a hook's text at 10,000 characters per event
CUT_LINE = "Cut to fit the {limit:,}-character limit: read {source} yourself."
CUT_NO_FILE = "Cut to fit the {limit:,}-character limit: {count:,} more characters left out."
DONE_WORD = re.compile(r"^done[.!]?$", re.I)
CLOSE_FOLDER = ("state", "handoff-close")
SAVED_FOLDER = ("state", "saved")
CLOSE_DAYS = 2             # older close files are removed when a new one is written
LAST_TICK, EARLY = "last-tick", "done"

SHOW_START = "Open handoff, {file}. Show the user these lines first, as they are:\n{about}\n{boxes}"
NO_OPEN_BOX = "(every box is ticked: type done to close it)"
NO_HANDOFF = (f"This repo has no {FOLDER}/{NAME}. Ask the user what this session is for and offer 3-5 tick boxes for "
              f"it. After his ok, write {FOLDER}/{NAME} in the handoff skill's shape (the hook stamps the time).")
FACTS = ("New facts: show the user, in 2-3 lines, the lasting facts this session found (a server, a path, who owns "
         "what). After his yes, save each one with brain_save.py (the ticket-flow:second-brain skill says how). "
         "No new fact: say so in one line.")
ENDED = "Then tell the user: Session ended, start a new one."
LAST_TICK_CLOSE = (
    "Every box in {file} is ticked: close this session now, in this order.\n"
    "1. " + FACTS + "\n"
    "2. Something left to do: write {folder}/{new} in the handoff skill's shape (what is left + new tick boxes). "
    "Run {swap} ask swap, show the user 'This session' and the boxes of {new}, and ask for his yes. After his yes, "
    "run {swap} swap.\n"
    "   Nothing left: run {swap} ask finish and ask him, word for word: Is {name} finished? After his yes, run "
    "{swap} finish.\n"
    "3. " + ENDED)
DONE_CLOSE = (
    "The user typed done: close this session early, in this order.\n"
    "1. In {file}: write where this stands under '## Now working on', and add one line under '## Last update': "
    "`{today} — <what happened>`. Leave the boxes as they are: the handoff stays while a box is open.\n"
    "2. " + FACTS + "\n"
    "3. " + ENDED)
DONE_NO_HANDOFF = (
    "The user typed done, and this repo has no {file} yet: close this session, in this order.\n"
    "1. Write {file} in the handoff skill's shape: what is left as tick boxes, and one line under '## Last update': "
    "`{today} — <what happened>`. Show the user 'This session' and the boxes first, write it after his ok.\n"
    "2. " + FACTS + "\n"
    "3. " + ENDED)
NEW_TALK, TOPIC_TICK, TOPIC_DONE = "new-talk", "topic-tick", "topic-done"      # outside a repo (setup rethink M13)
NOT_FINISHED = {
    LAST_TICK: "The close is not finished: the old handoff has not moved yet ({swap} swap, or finish, after his yes).",
    EARLY: f"The close is not finished: {FOLDER}/{NAME} has no new line under '## Last update' yet.",
    NEW_TALK: (f"The close is not finished: he has not said no, and {sb.OPEN_ITEMS} has no new topic with its handoff "
               "yet (after his yes: {save} open-item add \"<title>\", then write the handoff file it names)."),
    TOPIC_TICK: ("The close is not finished: every box of {file} is still ticked. After his yes: {save} open-item "
                 "close \"{title}\"; after his no: write {file} again with new tick boxes."),
    TOPIC_DONE: "The close is not finished: {file} has no new line under '## Last update' yet.",
}
NOT_FINISHED_END = " Finish it now, or tell the user in one line what it waits for (his yes)."


def find_repo(start):
    """The folder at or above start that holds .git (a folder, or a file in a worktree), or None."""
    here = Path(start)
    return next((folder for folder in [here, *here.parents] if (folder / ".git").exists()), None)


def start_part(repo, flow_on):
    """Session start in a repo: what the handoff is about and its open boxes. No handoff: the offer (flow on only)."""
    file = Path(repo) / FOLDER / NAME
    shown = f"{FOLDER}/{NAME}"
    try:
        text = read_text(file)
    except FileNotFoundError:
        return NO_HANDOFF if flow_on else ""
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff %s not handed at session start: %s", file, err)
        return f"Couldn't read {shown} ({err}). Tell the user in one line: close it in other programs, save it as UTF-8."
    about = next((line.rstrip() for line in lines_of(text) if SESSION.match(line)), f"This session: {name_of(text)}")
    open_ = boxes(text)[0]
    listed = "\n".join(f"- {box}" for box in open_) if open_ else NO_OPEN_BOX
    return SHOW_START.format(file=shown, about=about, boxes=listed)


def assemble(parts, limit=LIMIT):
    """One start text from (text, source) parts, in this order, at most limit characters.

    Too long: whole parts are cut from the end, each leaving one line, "read <source> yourself" (source None: how
    many characters were left out). A first part that alone is too long is cut short, with its line.
    """
    parts = [(text, source) for text, source in parts if text]
    kept = [text for text, _ in parts]
    index = len(parts) - 1
    while index > 0 and len("\n\n".join(kept)) > limit:
        kept[index] = cut_line(parts[index][1], len(parts[index][0]), limit)
        index -= 1
    if kept and len("\n\n".join(kept)) > limit:          # the first part alone is too long
        text, source = parts[0]
        line = cut_line(source, len(text), limit)
        rest = "\n\n".join(kept[1:])
        room = limit - len(line) - 2 - (len(rest) + 2 if rest else 0)
        kept[0] = text[:max(room, 0)].rstrip() + "\n\n" + line
    return "\n\n".join(kept)[:limit]


def cut_line(source, count, limit):
    return CUT_LINE.format(limit=limit, source=source) if source else CUT_NO_FILE.format(limit=limit, count=count)


def is_done(typed):
    """Is the whole message `done` (any capitals, one . or ! after it)?"""
    return bool(DONE_WORD.match((typed or "").strip()))


def safe_name(session_id):
    """The session id as a file name, or None when it is missing or odd (it could reach outside the folder)."""
    name = str(session_id or "")
    return name if re.fullmatch(r"[\w-]+", name) else None


def close_file(claude, session_id):
    name = safe_name(session_id)
    return Path(claude).joinpath(*CLOSE_FOLDER, f"{name}.json") if name else None


def read_close(claude, session_id):
    """This session's close, or None (none started, or a damaged file: logged)."""
    file = close_file(claude, session_id)
    if file is None or not file.is_file():
        return None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log.warning("Handoff close file %s not read, the close is not checked: %s", file, err)
        return None
    return data if isinstance(data, dict) and data.get("kind") in NOT_FINISHED else None


def write_close(file, data, now):
    """Save the close, after removing close files older than CLOSE_DAYS. A problem is logged, never raised."""
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        limit = now.timestamp() - CLOSE_DAYS * 24 * 3600
        for old in file.parent.glob("*.json"):
            try:
                if old != file and old.stat().st_mtime < limit:
                    old.unlink()
            except OSError as err:
                log.warning("Old handoff close file %s not removed: %s", old, err)
        file.write_text(json.dumps(data), encoding="utf-8")
    except OSError as err:
        log.warning("Handoff close file %s not written, Stop will not check this close: %s", file, err)


def done_count(repo):
    folder = Path(repo) / DONE_FOLDER
    return len([f for f in folder.iterdir() if f.is_file()]) if folder.is_dir() else 0


def update_lines(repo):
    """The dated lines under ## Last update in the repo's handoff ([] when there is none, or it can't be read)."""
    return dated_lines(Path(repo) / FOLDER / NAME)


def dated_lines(file):
    """The dated lines under ## Last update in this handoff file ([] when it is missing or can't be read)."""
    try:
        text = read_text(file)
    except (OSError, UnicodeDecodeError):
        return []
    return [line.rstrip() for line in section(text, LAST_UPDATE) if DATED.match(line)]


def begin_close(claude, session_id, repo, kind, now):
    """Start this session's close. False when one already started (the close is handed once per session)."""
    file = close_file(claude, session_id)
    if file is None or read_close(claude, session_id) is not None:
        return False
    write_close(file, {"repo": str(repo), "kind": kind, "done_count": done_count(repo),
                       "updates": update_lines(repo), "stop_refused": False}, now)
    return True


def close_text(kind, name, swap, today, has_handoff=True):
    """What Claude does to close: the last tick's close (swap or finish), or the early close of `done`."""
    file = f"{FOLDER}/{NAME}"
    if kind == LAST_TICK:
        return LAST_TICK_CLOSE.format(file=file, folder=FOLDER, new=NEW_NAME, swap=swap, name=name or "this project")
    return (DONE_CLOSE if has_handoff else DONE_NO_HANDOFF).format(file=file, today=today)


def close_finished(data):
    """Last tick: the old handoff moved (one more file in COMPLETED_HANDOFFS/). done: a new dated Last update line.
    Outside a repo: see outside_finished."""
    if data["kind"] in (NEW_TALK, TOPIC_TICK, TOPIC_DONE):
        return outside_finished(data)
    repo = Path(data.get("repo") or "")
    if data["kind"] == LAST_TICK:
        return done_count(repo) > int(data.get("done_count") or 0)
    return bool(set(update_lines(repo)) - set(data.get("updates") or []))


def stop_check(claude, session_id, stop_hook_active, now, swap="swap_handoff.py", save="brain_save.py"):
    """At Stop: a finished close writes the saved mark; an unfinished one is refused once. Returns the text, or ""."""
    data = read_close(claude, session_id)
    if data is None or data.get("saved"):
        return ""
    file = close_file(claude, session_id)
    if close_finished(data):
        if mark_saved(claude, session_id, now):
            data["saved"] = True
            write_close(file, data, now)
        return ""
    if stop_hook_active or data.get("stop_refused"):
        return ""
    data["stop_refused"] = True
    write_close(file, data, now)
    return NOT_FINISHED[data["kind"]].format(swap=swap, save=save, file=data.get("shown") or "",
                                             title=data.get("title") or "") + NOT_FINISHED_END


def saved_file(claude, session_id):
    name = safe_name(session_id)
    return Path(claude).joinpath(*SAVED_FOLDER, name) if name else None


def mark_saved(claude, session_id, now):
    """Write the saved mark: the status line stops showing NOT SAVED. Returns True when written (a problem is logged)."""
    file = saved_file(claude, session_id)
    if file is None:
        log.warning("Saved mark not written: the session id %r can't be a file name", session_id)
        return False
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(sb.stamp(now) + "\n", encoding="utf-8")
    except OSError as err:
        log.warning("Saved mark %s not written, the status line still says NOT SAVED: %s", file, err)
        return False
    return True


# ---------- outside a repo: OPEN ITEMS in the second brain (setup rethink M13) ----------
#
# Session start lists the open topics (topics_part). A topic's handoff, <brain>/O.I._HANDOFFS/<slug>.md, has the repo
# handoff's shape; an edit of it marks this session's topic (note_topic). Three closes, kept like a repo's close:
#   NEW_TALK    `done`, no topic touched: Claude asks ADD_QUESTION; yes = open-item add + the topic's handoff, no = none
#   TOPIC_TICK  the topic's last box ticked (or `done` then): Claude asks "Is <topic> finished?"; yes = open-item close,
#               no = the handoff written again with new boxes
#   TOPIC_DONE  `done` while a box is open: Now working on + a dated Last update line, the topic stays
# The hooks record the yes ask (his_yes, outside the repo: tied to this session) and hand these texts. The flow is on
# outside a repo wherever the brain folder exists (group 3 plan, decision 2).

ADD_QUESTION = "Should I add this to the OPEN ITEMS?"
ADD_ASK = "open-item add"                  # what his_yes waits for: brain_save.py checks the same words
TOPIC_FOLDER = ("state", "handoff-topic")
NO_WORD = re.compile(r"^(?:no|n)[.!]?$", re.I)

TOPICS_START = ("OPEN ITEMS, from the second brain ({file}). Show the user this numbered list first, as it is, and "
                "ask: which one to resume, or a new talk?\n{items}\n"
                "He picks one: read its handoff, show its 'This session' line and its open boxes, and tick each box "
                "(Edit) when it is done. The handoffs: {files}")
ENDED_LINE = "Tell the user: Session ended, start a new one."
NEW_TALK_CLOSE = (
    "The user typed done, outside a repo. Close this session, in this order.\n"
    f"1. Ask him now, word for word, and nothing else in that reply: {ADD_QUESTION}\n"
    "   His yes: run {save} open-item add \"<a short title for this talk>\", then write the handoff file it names, in "
    "the handoff skill's shape (what is left as tick boxes). His no: save nothing.\n"
    "2. " + FACTS + "\n"
    "3. " + ENDED_LINE)
TOPIC_TICK_CLOSE = (
    "Every box in {file} (OPEN ITEMS topic '{title}') is ticked. Close this session, in this order.\n"
    "1. Ask him now, word for word, and nothing else in that reply: Is {title} finished?\n"
    "   His yes: run {save} open-item close \"{title}\" (the line leaves OPEN ITEMS, the handoff moves to "
    f"{sb.DONE_FOLDER}/). His no: write {{file}} again in the handoff skill's shape, what is left as new tick boxes.\n"
    "2. " + FACTS + "\n"
    "3. " + ENDED_LINE)


def close_ask(title):
    """What his_yes waits for before brain_save.py closes this topic."""
    return f"open-item close {title}"


def topics_part(brain):
    """Session start outside a repo: the open topics as a numbered list. "" = no topics (the start reads as before)."""
    try:
        items = sb.open_items(brain)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("OPEN ITEMS not handed at session start, %s not read: %s", Path(brain) / sb.OPEN_ITEMS, err)
        return (f"Couldn't read {sb.OPEN_ITEMS} in the second brain ({err}). Tell the user in one line: close it in "
                "other programs, save it as UTF-8.")
    if not items:
        return ""
    listed = "\n".join(f"{number}. {item['title']}" for number, item in enumerate(items, 1))
    files = "; ".join(f"{number} = {(Path(brain) / item['link']).as_posix()}" for number, item in enumerate(items, 1))
    return TOPICS_START.format(file=sb.OPEN_ITEMS, items=listed, files=files)


def is_topic_file(brain, path):
    """Is this file a topic's handoff, <brain>/O.I._HANDOFFS/<name>.md? Capitals don't count; Windows paths too."""
    if not brain or not path:
        return False
    root, file = PureWindowsPath(str(brain)), PureWindowsPath(str(path))
    deep = len(root.parts)
    return (len(file.parts) == deep + 2 and [p.casefold() for p in file.parts[:deep]] == [p.casefold() for p in root.parts]
            and file.parts[deep].casefold() == sb.OI_FOLDER.casefold() and file.suffix.casefold() == ".md")


def topic_title(brain, file):
    """The OPEN ITEMS title whose line points at this handoff file, or None (not listed, or the list can't be read)."""
    link = f"{sb.OI_FOLDER}/{Path(file).name}".casefold()
    try:
        items = sb.open_items(brain)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("OPEN ITEMS not read, the topic of %s is unknown: %s", file, err)
        return None
    return next((item["title"] for item in items if item["link"].casefold() == link), None)


def topic_mark(claude, session_id):
    name = safe_name(session_id)
    return Path(claude).joinpath(*TOPIC_FOLDER, name) if name else None


def note_topic(claude, session_id, file):
    """This session works on this topic's handoff (its edit was seen). A problem is logged, never raised."""
    mark = topic_mark(claude, session_id)
    if mark is None:
        return
    try:
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text(str(file), encoding="utf-8")
    except OSError as err:
        log.warning("Topic mark %s not written, done will ask to add a new topic: %s", mark, err)


def read_topic(claude, session_id):
    """The topic handoff this session edited, or None."""
    mark = topic_mark(claude, session_id)
    if mark is None or not mark.is_file():
        return None
    try:
        return Path(mark.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Topic mark %s not read: %s", mark, err)
        return None


def begin_outside(claude, session_id, kind, brain, now, file=None, title=None):
    """Start this session's close outside a repo. False when one already started (handed once per session)."""
    close = close_file(claude, session_id)
    if close is None or read_close(claude, session_id) is not None:
        return False
    try:
        titles = [item["title"] for item in sb.open_items(brain)]
    except (OSError, UnicodeDecodeError) as err:
        log.warning("OPEN ITEMS not read at the close, every topic counts as new: %s", err)
        titles = []
    write_close(close, {"kind": kind, "brain": str(brain), "titles": titles, "file": str(file or ""),
                        "shown": (Path(file).as_posix() if file else ""), "title": title or "",
                        "updates": dated_lines(file) if file else [], "stop_refused": False, "declined": False}, now)
    return True


def outside_close_text(kind, save, today, title="", file=""):
    """What Claude does to close outside a repo."""
    shown = Path(file).as_posix() if file else ""
    if kind == NEW_TALK:
        return NEW_TALK_CLOSE.format(save=save)
    if kind == TOPIC_TICK:
        return TOPIC_TICK_CLOSE.format(file=shown, title=title, save=save)
    return DONE_CLOSE.format(file=shown, today=today).replace("the handoff stays while a box is open",
                                                             "the topic stays in OPEN ITEMS while a box is open")


def answered(claude, session_id, said_yes, now):
    """He answered the close's question (yes or no): Stop may send Claude back once more if it then stops unfinished.
    A no to ADD_QUESTION ends a new talk's close with nothing saved. Returns the close's kind, or None."""
    data = read_close(claude, session_id)
    if data is None or data.get("saved") or data["kind"] not in (NEW_TALK, TOPIC_TICK):
        return None
    data["stop_refused"] = False
    if data["kind"] == NEW_TALK and not said_yes:
        data["declined"] = True
    write_close(close_file(claude, session_id), data, now)
    return data["kind"]


def outside_finished(data):
    """New talk: his no, or a new OPEN ITEMS topic whose handoff exists. Topic tick: the topic left OPEN ITEMS, or its
    handoff has an open box again. Topic done: a new dated Last update line in its handoff."""
    brain, file = Path(data.get("brain") or ""), Path(data.get("file") or "")
    if data["kind"] == TOPIC_DONE:
        return bool(set(dated_lines(file)) - set(data.get("updates") or []))
    try:
        items = sb.open_items(brain)
    except (OSError, UnicodeDecodeError) as err:
        log.warning("OPEN ITEMS not read at Stop, the close counts as unfinished: %s", err)
        return False
    if data["kind"] == NEW_TALK:
        before = {title.casefold() for title in data.get("titles") or []}
        return bool(data.get("declined")) or any(
            item["title"].casefold() not in before and (brain / item["link"]).is_file() for item in items)
    if all(item["title"] != data.get("title") for item in items):
        return True
    try:
        return bool(boxes(read_text(file))[0])
    except (OSError, UnicodeDecodeError):
        return False


def text_after(file, tool_name, tool_input):
    """The text the file would hold after this Write, Edit or MultiEdit. None when a change can't be applied (its old
    text isn't there: the edit fails on its own) or the file can't be read."""
    if tool_name == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    changes = tool_input.get("edits") if tool_name == "MultiEdit" else [tool_input]
    if not isinstance(changes, list) or not changes:
        return None
    try:
        text = read_text(file)
    except FileNotFoundError:
        text = ""
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff %s not read before an edit, its shape is not checked: %s", file, err)
        return None
    for change in changes:
        old, new = (change.get("old_string"), change.get("new_string")) if isinstance(change, dict) else (None, None)
        if not isinstance(old, str) or not isinstance(new, str) or old not in text:
            return None
        text = text.replace(old, new) if change.get("replace_all") else text.replace(old, new, 1)
    return text
