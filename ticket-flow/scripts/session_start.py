"""What Claude is handed at session start (redesign M4, Q24): the one text door.py gives the SessionStart hook.

    text(cwd, home, now) -> str      cwd = the session's folder, home = the Work Assistant folder (its settings.ini,
                                     brain_projects.py, second_brain.py, todos.py), now = a datetime (New York)

In every folder: the time; a missing brain is made and an old one gets the new categories (M8c), and a problem
with that is one plain sentence; one "Team words:" line when the brain has a GLOSSARY.md at its top; the brain index (the
folder map when the index is over INDEX_CHARS), with only the last LAST_HANDOFFS session handoffs; the open lines of
todos.md, numbered, with the line that tells Claude to show them.
In a repo: its brain folder (projects/NAME/, or the folder whose overview.md repo: line names this repo) in short:
Now working on, Next up, the newest Last update line, the open milestones, the names of the other pages, what
`brain_projects.check` says about this repo, and "Notes behind" when handoff.md is older than the newest commit.
Nothing here refuses anything. The whole text is at most TEXT_LIMIT characters (Claude Code's limit for a hook).
"""
import re
import subprocess
import sys
from pathlib import Path

LAST_HANDOFFS = 10
INDEX_CHARS = 6000          # a longer index is handed as the folder map
TEXT_LIMIT = 9_900          # Claude Code cuts a hook's text at 10,000
CUT_END = "\n... (cut here: the session start text is at most 10,000 characters; read the pages for the rest)"
PART_CHARS = 600            # one short part (a Now working on line) at most, so one long line can't crowd out the rest
GIT_SECONDS = 5
HANDOFFS_HEADING = "## session_handoffs"
GLOSSARY = "GLOSSARY.md"            # the team's word list, at the top of the brain
TODO_ASK = ("In your first reply, show the user this numbered To do list and ask which one to work on, unless their "
            "first message already names the work.")
NEW_BRAIN = ("A new, empty brain was made at {brain}: if your facts are in another folder, point brain_folder= in "
             "settings.ini at it, then start a new session.")
BEHIND = ("Notes behind: handoff.md is older than the newest commit of this repo. In your first reply, offer to write "
          "the missing Last update lines from the commits (git log since then), and write them only after the "
          "user's yes. Nothing is blocked.")


def text(cwd, home, now):
    home = Path(home)
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    import notes
    import second_brain
    parts = [f"Now: {second_brain.stamp(now)} (New York time; brain stamps use this same clock)."]
    try:
        settings = notes.load_settings(home / "settings.ini")
    except SystemExit as err:
        return capped("\n".join(parts + [f"The second brain can't be found: {err}"]))
    brain, problem = second_brain.brain_folder(settings)
    if brain is None:
        return capped("\n".join(parts + [f"The second brain can't be found: {problem}"]))
    parts += [f"Second brain: {brain}. It is the source of truth: look here first (pages below).",
              *brain_ready(brain, second_brain), *glossary_part(brain), "", index_part(brain, second_brain)]
    parts += todo_part(brain)
    repo = repo_top(cwd)
    if repo is not None:
        parts += ["", *project_part(repo, brain, (settings.get("work_repos_folder") or "").strip())]
    return capped("\n".join(parts))


def brain_ready(brain, second_brain):
    """Make a missing brain (make_starter) and give an old one the new categories (add_categories), on every start.
    [] when all is well, else one plain sentence: a brain made just now (a typo in brain_folder= would make an empty
    one), or what to do about a problem. The rest of the start text still comes."""
    try:
        if second_brain.make_starter(brain):
            return [NEW_BRAIN.format(brain=brain)]
        second_brain.add_categories(brain)
    except second_brain.BrainError as err:
        return [str(err)]
    return []


def glossary_part(brain):
    """One line that names the team's word list, when the brain has one at its top. Looked up on every start."""
    glossary = Path(brain) / GLOSSARY
    return [f"Team words: {glossary}"] if glossary.is_file() else []


def capped(whole):
    return whole if len(whole) <= TEXT_LIMIT else whole[:TEXT_LIMIT - len(CUT_END)] + CUT_END


def short(line):
    return line if len(line) <= PART_CHARS else line[:PART_CHARS - 1] + "…"


# ---------- the index ----------

def handoff_key(line):
    """Sort key from a handoff page name like handoff-12-17-2026_2230_EST: year, month, day, hour, minute."""
    found = re.search(r"(\d\d)-(\d\d)-(\d{4})_(\d\d)(\d\d)_E[SD]T", line)
    return tuple(int(found.group(i)) for i in (3, 1, 2, 4, 5)) if found else (0,)


def index_part(brain, second_brain):
    """The index with only the last LAST_HANDOFFS session handoffs; over INDEX_CHARS: the folder map instead."""
    try:
        index = (Path(brain) / second_brain.INDEX).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as err:
        return f"The brain's {second_brain.INDEX} could not be read ({err}): open it and save it as UTF-8."
    kept, handoffs, in_handoffs = [], [], False
    for line in index:
        if line.startswith("## "):
            in_handoffs = line.strip() == HANDOFFS_HEADING
        if in_handoffs and line.startswith("- "):
            handoffs.append(line)
        else:
            kept.append(line)
    handoffs.sort(key=handoff_key)
    shown = [short(line) for line in handoffs[-LAST_HANDOFFS:]]
    older = [f"- ({len(handoffs) - len(shown)} older handoffs: see {second_brain.INDEX})"] if len(handoffs) > len(shown) else []
    at = kept.index(HANDOFFS_HEADING) + 2 if HANDOFFS_HEADING in kept else len(kept)
    kept[at:at] = shown + older
    whole = "\n".join(kept)
    if len(whole) <= INDEX_CHARS:
        return whole
    try:
        folders = second_brain.brain_map(brain)
    except Exception as err:                    # a broken index line must not cost the whole start text
        folders = [f"(the folder map could not be made: {err})"]
    return "\n".join(["# Second brain: folder map", "",
                      "The index is long, so only its folders are shown. To find a page: pick the folder whose "
                      f"Holds: line fits, then read only its `## <folder>` block in {second_brain.INDEX}.", "",
                      *folders, "", HANDOFFS_HEADING + " (the last ones)", *shown, *older])


def todo_part(brain):
    import todos
    try:
        open_ones = [todo for todo in todos.read_todos(brain) if not todo["done"]]
    except todos.Unreadable as err:
        return ["", f"# To do\n{err}"]
    if not open_ones:
        return []
    lines = [f"{n}. {short(('(high) ' if todo['high'] else '') + todo['text'])}" for n, todo in enumerate(open_ones, 1)]
    return ["", "# To do", "", *lines, "", TODO_ASK]


# ---------- the project part ----------

def repo_top(cwd):
    """The top folder of the git repo cwd is in (cwd may be a file in it), or None outside a repo."""
    folder = Path(cwd)
    if not folder.is_dir():
        folder = folder.parent
    try:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=folder, capture_output=True, text=True,
                              timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    top = done.stdout.strip()
    return Path(top) if done.returncode == 0 and top else None


def brain_folder_of(repo, brain):
    """The repo's brain folder: the one whose overview.md repo: line names it, else projects/NAME/. None = neither."""
    import brain_projects
    for folder in brain_projects.project_folders(brain):
        try:
            line = brain_projects.read_overview(folder)["repo"]
        except brain_projects.PageProblem:
            continue
        if line and Path(line).is_absolute() and brain_projects.same(line) == brain_projects.same(repo):
            return folder
    folder = Path(brain) / brain_projects.PROJECTS / repo.name
    return folder if folder.is_dir() else None


def project_part(repo, brain, work_repos):
    import brain_projects
    folder = brain_folder_of(repo, brain)
    where = f"{brain_projects.PROJECTS}/{repo.name}/"
    if folder is None:
        return [f"# This repo: {repo.name}",
                f"The repo {repo.name} has no brain folder {where} in the second brain, so its notes have no home "
                "yet: offer the user to make it (the ticket start does), before notes are written."]
    lines = [f"# This repo: {repo.name}, its notes in the brain folder {brain_projects.PROJECTS}/{folder.name}/ "
             "(read the other pages only when you need them)"]
    try:
        handoff = brain_projects.read_handoff(brain_projects.page_text(folder, brain_projects.HANDOFF),
                                              brain_projects.HANDOFF)
        lines += [f"Now working on: {short(handoff['now'])}", f"Next up: {short(handoff['next'])}",
                  f"Last update: {short(brain_projects.plain(handoff['last'][0])) if handoff['last'] else ''}"]
    except FileNotFoundError:
        lines.append(f"It has no {brain_projects.HANDOFF} yet.")
    except brain_projects.PageProblem as err:
        lines.append(str(err))
    milestones = open_milestones(brain_projects.requirements_text(folder), brain_projects)
    if milestones:
        lines += ["Open milestones:", *milestones]
    others = [name for name in brain_projects.page_names(folder)
              if name not in (brain_projects.HANDOFF, brain_projects.REQUIREMENTS)]
    if others:
        lines.append(f"Other pages: {', '.join(others)}")
    if work_repos:
        lines += about_repo(brain_projects.check(brain, work_repos), repo)
    if brain_projects.notes_behind(folder, brain_projects.git_line(repo)):
        lines.append(BEHIND)
    return lines


def open_milestones(requirements, brain_projects):
    """The unticked milestone lines, above the pasted ticket (its text is never read as a milestone)."""
    above = requirements.split(brain_projects.TICKET_HEADING)[0]
    return [short(f"- [ ] M{m[1:]}{rest}") for m, ticked, rest in brain_projects.milestone_lines(above) if not ticked]


def about_repo(problems, repo):
    """The check's lines that name this repo: by its folder name as a word, or its full path."""
    name = re.compile(r"(?<![\w.-])" + re.escape(repo.name) + r"(?![\w-])")
    mine = [line for line in problems if name.search(line) or str(repo) in line]
    return [f"Check: {line}" for line in mine]
