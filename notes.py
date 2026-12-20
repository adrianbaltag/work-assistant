"""The fields block of a note or an overview, settings.ini, and safe file operations. Pure Python, no Flask.
The projects themselves are read in brain_projects.py (the second brain).

The fields block, as in an old card's note.md or a project's overview.md:

    ---
    title: Fix the RAN alarms
    status: pending
    ---
    # Notes ...
"""
import configparser
import logging
import os
import re
import shutil
import stat
import sys
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath

SETTINGS_FILE = Path(__file__).parent / "settings.ini"
NOTE_FILE = "note.md"
ARCHIVE_FOLDER = "_archive"     # archived projects, inside the projects folder
FILE_ARCHIVE = "archive"        # archived files, inside one project folder
STATUSES = ("active", "pending", "idea")     # "done" = archived, not a status
NEW_STATUSES = ("active", "pending")         # + New project: ideas get their own page (G5)
QUIET_DAYS = 7               # untouched this long = "gone quiet"
IGNORED_FILES = {"desktop.ini", "thumbs.db"}     # the system makes these: they are no change of yours (lower case)
WORK_FOLDER_DEPTH = 2        # a work card's days-ago also looks this many folder levels into its work folder
OLD_WORK_FOLDER_KEY = "work_jira_folder"    # the old settings.ini name of work_repos_folder=: still read
SYNCED_FIELDS = ("status", "blocked_by", "working_on", "next")   # on such a card the sync fills these in: not yours to edit
HISTORY_HEADING = "## History"
HISTORY_LINE = re.compile(r"(\d{4}-\d{2}-\d{2}) · (.+?) · (.*)")    # 2026-10-14 · you · text
FILE_DIRS = ("sessions", "raw")    # the only sub-folders the card shows and edits
UPLOAD_DIR = "raw"
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
TEXT_LIMIT = 1_000_000          # bigger text files are not opened in the editor (the page would hang)
LOCKED = "Could not change {}. Is it open in another program (e.g. Excel)? Close it and try again."
NOT_UTF8 = ("{} isn't saved as UTF-8. Open it in Notepad, choose File > Save As, set Encoding to UTF-8, "
            "save, then reload this page (F5).")
BROKEN_CHAR = ("The text has a broken character (half an emoji, usually from a bad paste). "
               "Delete it or retype that part, then save again.")


def load_settings(path=SETTINGS_FILE):
    """Read key=value lines from settings.ini into a dict.

    The file has no [section] header, so we add one before parsing.
    Raw mode: backslashes and % in paths/URLs are kept as typed.
    """
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"{path} not found. Copy settings.ini.example to "
                         "settings.ini and set brain_folder= to your second brain folder.")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SystemExit(f"{path} is not plain text. Open it in Notepad and save it again with Encoding: UTF-8.") from None
    except OSError as err:
        raise SystemExit(f"{path} can't be opened ({err.strerror or err}). Close it if another program has it "
                         "open, or check that you may read it.") from None
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string("[settings]\n" + text)
    except configparser.Error as err:
        raise SystemExit(unreadable_line(path, text, err)) from None
    settings = dict(parser["settings"])
    if "work_repos_folder" not in settings and OLD_WORK_FOLDER_KEY in settings:    # settings.ini from before the rename
        settings["work_repos_folder"] = settings[OLD_WORK_FOLDER_KEY]
    return settings


def unreadable_line(path, text, err):
    """A configparser error in plain English: which file, which line, the line as the person wrote it."""
    rows = text.splitlines()

    def line(n):        # n - 2: load_settings adds "[settings]" on top
        return rows[n - 2] if 2 <= n <= len(rows) + 1 else ""

    if isinstance(err, configparser.DuplicateOptionError):
        return f"{path} has {err.option}= twice (again on line {err.lineno - 1}). Keep one of them."
    if isinstance(err, configparser.ParsingError) and err.errors:
        n = err.errors[0][0]
        return (f'{path} line {n - 1} is not "key=value": {line(n)}  Fix or delete that line '
                "(a line starting with # is a note).")
    return f"{path} can't be read: {err}".splitlines()[0]


def path_hint(folder, platform=sys.platform, home=None):
    """One extra sentence when a settings.ini path is the wrong kind for this laptop, else "".

    A Windows path (C:\\... or backslashes) on a Mac, or a Mac path (/Users/...) on Windows.
    The example uses this laptop's own home folder and the folder's last name.
    """
    home = str(Path.home() if home is None else home)
    if platform == "win32":
        if folder.startswith("/") and not folder.startswith("//"):     # //server/share = a Windows network path
            example = PureWindowsPath(home) / "Desktop" / PurePosixPath(folder).name
            return f" That is a Mac path. On this laptop a path looks like {example}."
    elif re.match(r"[A-Za-z]:", folder) or "\\" in folder:
        example = PurePosixPath(home) / "Desktop" / PureWindowsPath(folder).name
        return f" That is a Windows path. On this laptop a path looks like {example} (forward slashes, no C:)."
    return ""


def writable_then_retry(func, path, exc_info):
    """rmtree's onerror: a delete that was refused (PermissionError from os.unlink or os.rmdir) gets the write
    right added, then one more try. Windows refuses to delete a read-only file ("Access is denied"), and git's
    object files are read-only. Any other error (a folder that can't be opened, say) is raised as it came, and
    nothing is changed. A second failure raises."""
    err = exc_info[1]
    if func not in (os.unlink, os.rmdir) or not isinstance(err, PermissionError):
        raise err
    os.chmod(path, stat.S_IMODE(os.lstat(path).st_mode) | stat.S_IWRITE)     # keeps the other rights
    func(path)


def remove_tree(path):
    """shutil.rmtree that also deletes a git folder on Windows (read-only files). Python 3.10: onerror, not onexc."""
    shutil.rmtree(path, onerror=writable_then_retry)


def parse_note(text):
    """Split note text into (fields dict, body text).

    Fields are simple "key: value" lines between two "---" lines.
    Unknown keys are kept. No "---" at the top means no fields.
    """
    lines = text.splitlines(keepends=True)
    end = block_end(lines)
    if end is None:
        return {}, text     # no block, or no closing "---": treat it all as body

    fields = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields, "".join(lines[end + 1:])


def block_end(lines):
    """Line number of the closing "---" of the fields block, or None if there is no block."""
    if not lines or lines[0].strip() != "---":
        return None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return i
    return None


def has_fields_block(text):
    """True if the note starts with a complete "---" fields block."""
    return block_end(text.splitlines()) is not None


def newest_change(folder, max_depth=None):
    """Newest modified time of any file in the project, skipping its archive folder.

    Hidden files and folders (.DS_Store, .git), desktop.ini and Thumbs.db are not the user's work: skipped.
    A file that can't be read (a dangling link, one deleted a moment ago) is skipped.
    max_depth = how many folder levels below `folder` to look (None = all of them).
    """
    newest = 0
    folder = Path(folder)
    for root, dirs, files in os.walk(folder):
        depth = len(Path(root).relative_to(folder).parts)
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        if root == str(folder) and FILE_ARCHIVE in dirs:
            dirs.remove(FILE_ARCHIVE)
        if max_depth is not None and depth >= max_depth:
            dirs.clear()
        for name in files:
            if name.startswith(".") or name.casefold() in IGNORED_FILES:
                continue
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root, name)))
            except OSError:
                continue
    return newest


log = logging.getLogger(__name__)
_logged = {}        # key -> the problem last written to the terminal for it


def log_once(key, problem):
    """Write a problem to the terminal (a warning) once, not on every 30-second refresh.

    The same key with the same problem again says nothing. problem=None: it is gone (it may be said again later).
    """
    if problem is None:
        _logged.pop(key, None)
    elif _logged.get(key) != problem:
        _logged[key] = problem
        log.warning("%s: %s", key, problem)


def by_name(path):
    """Sort key for folders and files: A-Z by name, capitals don't count.

    Without it Python sorts paths with capitals first on the Mac and ignores capitals on Windows,
    so the two laptops would show a different order.
    """
    return (path.name.casefold(), path.name)


# ---------- editing note.md (slice 3) ----------

class StaleNote(Exception):
    """A file changed on disk after the card opened it (e.g. Claude Code saved it)."""


def set_fields(text, changes):
    """Return the note text with these fields set. Body, order and other keys stay as they are.

    Existing keys are changed in place. New keys go at the end of the block,
    but only if they have a value. A note without a block gets one.
    """
    changes = {k: " ".join(str(v).split()) for k, v in changes.items()}     # split(): U+2028, \x0b ... end a line too
    lines = text.splitlines(keepends=True)
    end = block_end(lines)
    if end is None:
        lines, end = ["---\n", "---\n"] + lines, 1

    seen = set()
    for i in range(1, end):
        key = lines[i].partition(":")[0].strip()
        if key in changes:         # every copy, because parse_note reads the last one
            value = changes[key]
            lines[i] = f"{key}: {value}\n" if value else f"{key}:\n"
            seen.add(key)
    new = [f"{k}: {v}\n" for k, v in changes.items() if v and k not in seen]
    return "".join(lines[:end] + new + lines[end:])


def history_lines(lines):
    """Positions (start, end) of the list lines under "## History", or None if no such section."""
    for i, line in enumerate(lines):
        if line.strip() == HISTORY_HEADING:
            end = i + 1
            while end < len(lines) and not lines[end].startswith(("# ", "## ")):
                end += 1
            return i + 1, end
    return None


def read_history(text):
    """The "- date · who · text" lines under "## History", as dicts, in file order (newest first)."""
    lines = text.splitlines()
    found = history_lines(lines)
    if not found:
        return []
    history = []
    for line in lines[found[0]:found[1]]:
        if line.startswith("- "):
            match = HISTORY_LINE.fullmatch(line[2:].strip())
            date, who, said = match.groups() if match else ("", "", line[2:].strip())
            history.append({"date": date, "who": who, "text": said})
    return history


# ---------- finding and saving a project safely ----------

def plain_name(name):
    """True for a plain, visible file or folder name: no "../", no slashes, no leading dot."""
    return bool(name) and name == Path(name).name and not name.startswith(".")


def file_stamp(path):
    """A file's last-changed time and size, as text. If it differs later, someone else saved the file.

    Size too, because some disks round the time to 1-2 seconds.
    """
    info = Path(path).stat()
    return f"{info.st_mtime_ns}-{info.st_size}"


def note_stamp(folder):
    return file_stamp(Path(folder) / NOTE_FILE)


def free_name(target_dir, name, now, folder=False):
    """The path for name in target_dir, with a time suffix if it is taken: "a (2026-10-15 10-42).txt".

    folder=True: the suffix goes at the very end ("v1.2 tool (...)"), as folders have no extension.
    """
    name = Path(name)
    stem, ext = (name.name, "") if folder else (name.stem, name.suffix)
    target = Path(target_dir) / name
    suffix = now.strftime(" (%Y-%m-%d %H-%M)")
    count = 1
    while target.exists():
        extra = suffix if count == 1 else f"{suffix[:-1]} {count})"
        target = Path(target_dir) / f"{stem}{extra}{ext}"
        count += 1
    return target


def archive_copy(path, folder, now):
    """Copy a file into the project's archive folder. Never overwrites: a taken name gets a time suffix."""
    target_dir = Path(folder) / FILE_ARCHIVE / Path(path).parent.relative_to(folder)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = free_name(target_dir, Path(path).name, now)
    shutil.copy2(path, target)
    return target


class Locked(PermissionError):
    """A file can't be saved because another program has it open. str(err) is the plain message."""


def safe_write(path, text):
    """Save text as UTF-8 so a failed save never leaves the file empty or half written.

    The text is turned into bytes first, written to a temp file next to the target, then os.replace swaps it in.
    LF line ends are kept (write_text would turn them into CRLF on Windows).
    ValueError = the text has a character UTF-8 can't hold (half an emoji). Locked = another program has the file open.
    """
    path = Path(path)
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(BROKEN_CHAR) from None
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")      # a dot name: the card never lists it
    try:
        with open(temp, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)      # Windows: PermissionError when another program has the file open
    except PermissionError:
        temp.unlink(missing_ok=True)
        raise Locked(LOCKED.format(path.name)) from None
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def write_note(folder, text, stamp, now, force=False):
    """Save note.md and return its new stamp.

    stamp = what the card saw when it opened. If the file changed since:
    raise StaleNote, or with force=True archive their version first, then save.
    """
    if not has_fields_block(text):
        raise ValueError("The note must start with the --- fields block.")
    return write_file(Path(folder) / NOTE_FILE, folder, text, stamp, now, force)


def write_file(path, folder, text, stamp, now, force=False):
    """Save any text file in the project, with the same "changed since you opened it?" check as note.md."""
    if file_stamp(path) != stamp:
        if not force:
            raise StaleNote()
        archive_copy(path, folder, now)
    safe_write(path, text)
    return file_stamp(path)


# ---------- sessions\ and raw\ files (slice 4) ----------

def list_files(folder):
    """The files in sessions\\ and raw\\, newest name first (session files are named by date)."""
    files = {}
    for dir in FILE_DIRS:
        path = Path(folder) / dir
        found = path.iterdir() if path.is_dir() else []
        files[dir] = [{"name": f.name, "size": f.stat().st_size}
                      for f in sorted(found, key=by_name, reverse=True)
                      if f.is_file() and not f.name.startswith(".")]
    return files


def file_path(folder, dir, name):
    """folder/dir/name, or None if dir is not sessions/raw or name is not a plain, visible file name.

    Stops names like "../note.md" from reaching other files.
    """
    if dir not in FILE_DIRS or not plain_name(name):
        return None
    return Path(folder) / dir / name


def read_file(path):
    """What the card shows: {"kind": "text", "text": ...}, {"kind": "image"} or {"kind": "other"}.

    Text = any file that reads as UTF-8 and is not huge. Other = Excel, PDF, zip, ...
    """
    path = Path(path)
    if path.suffix.lower() in IMAGE_TYPES:
        return {"kind": "image"}
    if path.stat().st_size > TEXT_LIMIT:
        return {"kind": "other"}
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")      # -sig: drops the BOM Windows Notepad may add
    except UnicodeDecodeError:
        return {"kind": "other"}
    return {"kind": "other"} if "\0" in text else {"kind": "text", "text": text}


def new_file(folder, dir, name):
    """Create an empty file. Raises FileExistsError if the name is taken."""
    path = Path(folder) / dir / name
    path.parent.mkdir(exist_ok=True)
    path.touch(exist_ok=False)
    return path


def rename_file(path, new_name):
    """Rename within the same folder. Raises FileExistsError if the name is taken.

    A case-only change (a.txt -> A.txt) is allowed: on Windows that is the same file.
    """
    path = Path(path)
    target = path.with_name(new_name)
    if target.exists() and not target.samefile(path):
        raise FileExistsError(new_name)
    path.rename(target)
    return target


def archive_file(path, folder, now):
    """"Delete" = move the file to the project's archive folder. Nothing is ever really deleted."""
    target = archive_copy(path, folder, now)
    try:
        Path(path).unlink()
    except OSError:
        target.unlink()     # still there (e.g. open in Excel on Windows): take the copy back, change nothing
        raise
    return target


def save_upload(folder, name, data, now):
    """Save uploaded bytes in raw\\ and return the name used. A taken name gets a time suffix."""
    target_dir = Path(folder) / UPLOAD_DIR
    target_dir.mkdir(exist_ok=True)
    target = free_name(target_dir, name, now)
    target.write_bytes(data)
    return target.name


# ---------- ticket keys ----------

TICKET_ID = re.compile(r"[A-Z][A-Z0-9]*-\d+")     # Jira keys: ABC-123, NET5G-42. Not "phase-2" or "my_idea"


# ---------- the old cards' _archive (tools/move_to_brain.py reads it) ----------

def archived_name(name):
    """An archived folder's own name without the time suffix free_name added: "ABC-1 (2026-10-15 10-42)" -> "ABC-1"."""
    return re.sub(r" \(\d{4}-\d{2}-\d{2} \d{2}-\d{2}(?: \d+)?\)$", "", name)


def find_archived(projects_folder, project_id):
    """The folder of this archived project, or None. A plain name only (see plain_name)."""
    if not plain_name(project_id):
        return None
    folder = Path(projects_folder) / ARCHIVE_FOLDER / project_id
    return folder if (folder / NOTE_FILE).is_file() else None
