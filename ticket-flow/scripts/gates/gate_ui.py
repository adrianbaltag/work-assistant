"""ui-standards' hook parts (setup rethink M23b, M23d). See skills/ui-standards/SKILL.md, "A new page".

The pictures (23b): when ui-standards loads (the Skill tool's PostToolUse, whose answer carries a text, or a typed
/ui-standards or /ticket-flow:ui-standards), Claude gets the picture names in the brain's ui_references/ (png, jpg,
jpeg, webp), or, with none, the line to tell the engineer. It says whether the pictures changed since the last hand
(a hash of the file list, kept in the project's state, so it counts across sessions). On unless gates.json says
"new_guards": "off" (milestone 31): there only a WOULD-HAND line is logged.

The guards (23d). Each refuses unless gates.json says "new_guards": "off", there logs WOULD-BLOCK:
1. ui-standards ran before a page edit: gate_edit.check_skill (also refuses in block mode, as before).
2. new colours are hex inside :root: guard_colours, before the edit, on the text the edit would leave.
   Skips: non-page files (gate_edit.PAGE_FILES), `exempt` globs, flowcharts (docs/diagrams/), chart code in
   <script> blocks (dataviz picks those), and every line the edit does not add.
3. the mock-up guard: a Write of a NEW page needs an approved mock-up, design-system/mockup-<page>.html, the
   engineer's yes to it held by his_yes.py (asked by mockup_yes.py, its hash in the ask, so a later change needs
   a new yes), or "no mock-up for this one" typed this session. The yes goes into the "mockups" proof at the first
   event after it (keep_mockup_yes, every event of a project but SessionEnd, shell commands too) and before the
   next mock-up ask: his_yes keeps one ask only, so a later ask would wipe it.
   Skips: the mock-up files themselves (design-system/), flowcharts (docs/diagrams/), explain pages (any .html
   under docs/, or outside the project: a page in no git repo; a git repo with no gates.json is judged as a project,
   gate_run.outside, milestone 31), every non-.html file, an Edit (only a Write makes a new page), and a page
   already in git HEAD or on disk (a change to an existing page passes).
"""

import difflib
import hashlib
import subprocess
from pathlib import Path, PurePosixPath

import gate_core
import gate_edit
import gate_milestones
import gate_proof
import his_yes  # gate_core put the scripts folder on sys.path

UI_SKILL = gate_edit.UI_SKILL
PICTURES = "ui_references"
PICTURE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}
MAX_NAMES = 40   # the hand stays far under Claude Code's 10,000-character cap
NONE_LINE = "No pictures in ui_references/: add some, or say go on without"
FIRST, SAME, CHANGED = "first look at them", "the same as the last time", "changed since the last time"
MOCKUP_FOLDER = "design-system"
SKIP_FOLDERS = ("design-system/", "docs/")       # mock-ups; flowcharts and explain pages
DIAGRAMS = "docs/diagrams/"
NO_MOCKUP_WORDS = ("no mock-up for this one", "no mockup for this one")
ASK_START = "mock-up "
YES_SCRIPT = gate_edit.PLUGIN_ROOT / "skills" / UI_SKILL / "scripts" / "mockup_yes.py"


# ---------- 23b: the pictures ----------

def loaded_skill(event):
    """True when this event loads ui-standards: the Skill tool's answer, or a typed slash command."""
    name = event.get("hook_event_name")
    if name == "PostToolUse" and event.get("tool_name") == "Skill":
        skill = (event.get("tool_input") or {}).get("skill") or ""
    elif name == "UserPromptSubmit":
        words = gate_proof.typed_text(event.get("prompt") or "").split()
        skill = words[0][1:] if words and words[0].startswith("/") else ""
    else:
        return False
    return skill.rsplit(":", 1)[-1] == UI_SKILL


def picture_names(folder):
    """The picture file names in the folder, sorted. A missing folder has none."""
    if folder is None or not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if path.is_file() and path.suffix.lower() in PICTURE_TYPES)


def list_hash(folder, names):
    """A hash of the names and sizes, so an added, removed or replaced picture counts as a change."""
    sizes = [f"{name}:{(folder / name).stat().st_size}" for name in names]
    return hashlib.sha256("\n".join(sizes).encode("utf-8")).hexdigest()


def pictures_text(root, brain):
    folder = Path(brain) / PICTURES if brain else None
    names = picture_names(folder)
    if not names:
        where = folder if folder else "the second brain (no brain_folder= in settings.ini)"
        return f"ui-standards: no pictures in {where}. Tell the engineer, word for word: {NONE_LINE}"
    now = list_hash(folder, names)
    before = gate_core.read_proof(root, "ui-references").get("hash")
    gate_core.save_proof(root, "ui-references", {"hash": now})
    status = FIRST if before is None else SAME if before == now else CHANGED
    shown = ", ".join(names[:MAX_NAMES]) + (f" and {len(names) - MAX_NAMES} more" if len(names) > MAX_NAMES else "")
    return (f"ui-standards: {len(names)} pictures in {folder} ({status}): {shown}. Open each with the Read tool "
            "(step 2 of the mock-up flow). They are a reference for colours, fonts and spacing, never a copy.")


def hand_pictures(root, event):
    """The picture names for Claude when ui-standards loads (switched: off = WOULD-HAND logged)."""
    if not loaded_skill(event):
        return
    session = event.get("session_id")
    if not gate_core.new_guards_on(root):
        gate_core.finding(root, session, "WOULD-HAND", "ui-pictures", "ui-standards loaded")
        return
    gate_core.add_text(pictures_text(root, gate_edit.brain_folder(root)))


# ---------- "no mock-up for this one" ----------

def note_no_mockup(root, event):
    """He typed "no mock-up for this one": new pages go through for the rest of this session."""
    if event.get("hook_event_name") != "UserPromptSubmit":
        return
    words = gate_proof.typed_text(event.get("prompt") or "").casefold()
    if any(phrase in words for phrase in NO_MOCKUP_WORDS):
        notes = gate_core.read_notes(root, event.get("session_id"))
        notes["no_mockup"] = True
        gate_core.save_notes(root, event.get("session_id"), notes)


def on_event(root, event):
    """gate_run sends every event of a project here; each part decides for itself."""
    hand_pictures(root, event)
    note_no_mockup(root, event)


# ---------- 23d guard 2: hex inside :root ----------

def added_lines(before, after):
    """The line numbers (from 1) in `after` that the edit adds or changes."""
    lines = set()
    matcher = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    for tag, _, _, start, end in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            lines.update(range(start + 1, end + 1))
    return lines


def guard_colours(root, config, session, path, event):
    """Before a Write or Edit of a page file: every colour it adds is hex, inside :root."""
    suffix = PurePosixPath(path).suffix.lower()
    if suffix not in gate_edit.PAGE_FILES or gate_edit.is_exempt(config, path) or path.startswith(DIAGRAMS):
        return
    after = gate_milestones.text_after(root, event, path)
    if after is None:
        return
    before = gate_milestones.read_text(root, path) or ""
    for problem in gate_edit.colour_problems(after, added_lines(before, after), suffix in gate_edit.CSS_FILES):
        gate_core.guard(root, session, "hex-root", f"{path}:{problem}")


# ---------- 23d guard 3: the mock-up ----------

def mockup_for(path):
    """templates/orders.html -> design-system/mockup-orders.html"""
    return f"{MOCKUP_FOLDER}/mockup-{PurePosixPath(path).stem}.html"


def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()[:16]


def what_for(rel, file):
    """The ask his yes answers: the mock-up's path and its hash, so a changed mock-up needs a new yes."""
    return f"{ASK_START}{rel} {digest(file)}"


def project_root(file):
    """The project a mock-up belongs to: the folder with .claude/gates.json, else the git top folder, else cwd."""
    file = Path(file).resolve()
    found = gate_core.find_project(file.parent)
    if found:
        return found
    try:
        top = subprocess.run(["git", "-C", str(file.parent), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=gate_core.GIT_TIMEOUT)
        if top.returncode == 0 and top.stdout.strip():
            return Path(top.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return Path.cwd()


def keep_mockup_yes(root):
    """His yes to the waiting mock-up ask goes into the "mockups" proof now, so a later ask can't wipe it."""
    asked = his_yes.read_ask(his_yes.ask_file(root))
    if asked is None or not asked["what"].startswith(ASK_START) or not isinstance(asked.get("yes"), dict):
        return
    mockup, _, now = asked["what"][len(ASK_START):].rpartition(" ")
    if mockup and his_yes.given(root, asked["what"]):
        gate_core.save_proof(root, "mockups", {**gate_core.read_proof(root, "mockups"), mockup: now})


def ask_yes(root, file):
    """mockup_yes.py ask: the engineer's next yes approves this mock-up as it is now."""
    keep_mockup_yes(root)
    rel = gate_core.relative(root, file) or Path(file).name
    his_yes.ask(root, what_for(rel, file))


def in_head(root, path):
    try:
        return bool(gate_core.git_strict(root, "ls-tree", "--name-only", "HEAD", "--", path).strip())
    except gate_core.GitError:
        return False      # no commit yet, or not a repo: nothing is in HEAD


def why_not_approved(root, mockup):
    """None when the mock-up is approved as it is now; else the reason, in words Claude can act on."""
    file = Path(root) / mockup
    if not file.is_file():
        return f"no mock-up {mockup} yet: make it first (ui-standards, step 4)"
    now = digest(file)
    approved = gate_core.read_proof(root, "mockups")
    if approved.get(mockup) == now:
        return None
    if his_yes.given(root, what_for(mockup, file)):
        gate_core.save_proof(root, "mockups", {**approved, mockup: now})
        return None
    if mockup in approved:
        return f"{mockup} is not approved as it is now: it changed since the engineer's yes: ask again " \
               "(ui-standards, step 5)"
    return f"{mockup} is not approved: {where_the_yes_stands(root, what_for(mockup, file), mockup)}"


def where_the_yes_stands(root, what, mockup):
    """What Claude does next: ask, wait, or have the engineer type the yes in the chat themselves."""
    asked = his_yes.read_ask(his_yes.ask_file(root))
    if asked is None or asked["what"] != what:
        return f"run python3 \"{YES_SCRIPT}\" ask {mockup}, then the engineer types yes"
    if isinstance(asked.get("yes"), dict):
        return ("a yes came, but it is not marked as typed by the engineer (a script's or a `claude -p` yes never "
                "counts): ask the engineer to type yes in this chat themselves")
    return "the ask is waiting for the engineer's yes: show them the mock-up and wait until they type yes"


def check_new_page(root, session, path, event):
    """A Write of a new .html page needs an approved mock-up, or "no mock-up for this one" this session."""
    if event.get("tool_name") != "Write" or PurePosixPath(path).suffix.lower() != ".html":
        return
    if path.startswith(SKIP_FOLDERS) or (Path(root) / path).exists() or in_head(root, path):
        return
    if gate_core.read_notes(root, session).get("no_mockup"):
        return
    reason = why_not_approved(root, mockup_for(path))
    if reason:
        gate_core.guard(root, session, "mockup", f"{path}: a new page needs an approved mock-up; {reason}")


def before_edit(root, config, session, path, event):
    """gate_run's PreToolUse Write/Edit/MultiEdit: guards 2 and 3 (guard 1 is gate_edit.check_skill)."""
    guard_colours(root, config, session, path, event)
    check_new_page(root, session, path, event)
