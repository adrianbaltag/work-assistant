"""Milestone 5 (setup rethink, group 2): the second brain gets its own place, from `brain_folder=` in settings.ini.

    brain_folder=C:\\Users\\YOU\\Desktop\\_2nd_brain     the only way any part finds the brain
    <brain>/usage.log                                  one stamped line per use (New York time)

Folders are fake (tmp_path), all names are made up.
"""
import io
import json
from datetime import datetime, timedelta, timezone

import pytest

import second_brain as sb
import work_repos_hooks as hooks
from test_work_repos_hooks import NOW, setup, settings_ini

PASTE = "From a colleague's chat message:\n> the config files moved\n> to folder Y\n> on the report server\n> since today"


def utc(text):
    return datetime.strptime(text, "%m/%d/%Y %H:%M").replace(tzinfo=timezone.utc)


# ---------- brain_folder(settings): the one finder ----------

def test_the_brain_folder_comes_from_its_settings_line(tmp_path):
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "_2nd_brain")})
    assert folder == tmp_path / "_2nd_brain" and why == ""


def test_a_brain_folder_that_is_not_there_yet_is_fine_when_its_parent_is(tmp_path):
    """The starter is made there at the next session start (grill answer 3)."""
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "new_brain")})
    assert folder == tmp_path / "new_brain" and why == ""


@pytest.mark.parametrize("settings", [{}, {"brain_folder": ""}, {"brain_folder": "   "}],
                         ids=["key missing", "path missing", "only spaces"])
def test_no_brain_folder_line_is_one_sentence_that_says_what_to_add(settings):
    folder, why = sb.brain_folder(settings)
    assert folder is None
    assert "brain_folder=" in why and "settings.ini" in why and why.count(". ") <= 1


def test_a_brain_folder_whose_parent_is_missing_says_what_to_fix(tmp_path):
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "gone" / "_2nd_brain")})
    assert folder is None
    assert str(tmp_path / "gone") in why and "brain_folder=" in why


def test_a_brain_folder_that_is_a_file_says_what_to_fix(tmp_path):
    (tmp_path / "brain.txt").write_text("x", encoding="utf-8")
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "brain.txt")})
    assert folder is None and "not a folder" in why


def test_a_relative_brain_folder_says_to_write_the_whole_path():
    folder, why = sb.brain_folder({"brain_folder": "_2nd_brain"})
    assert folder is None and "full path" in why


# ---------- make_starter(folder): the brain folder itself ----------

def test_make_starter_makes_the_brain_folder_itself(tmp_path):
    folder = tmp_path / "_2nd_brain"
    assert sb.make_starter(folder) is True
    assert (folder / sb.INDEX).is_file()
    for name in ("projects", "retro_issues", "ui_references"):
        assert (folder / name).is_dir()
    assert sb.check_index(folder) == []


def test_make_starter_makes_nothing_when_the_parent_is_missing(tmp_path):
    with pytest.raises(sb.BrainError) as err:
        sb.make_starter(tmp_path / "gone" / "_2nd_brain")
    assert "brain_folder=" in str(err.value)
    assert not (tmp_path / "gone").exists()


def test_a_new_starter_has_no_glossary_line(tmp_path):
    sb.make_starter(tmp_path / "_2nd_brain")
    assert "GLOSSARY" not in (tmp_path / "_2nd_brain" / sb.INDEX).read_text(encoding="utf-8")


def test_the_ten_categories_in_order():
    assert list(sb.CATEGORIES) == ["apis", "servers", "paths", "people", "libraries", "utils", "projects",
                                   "completed_projects", "retro_issues", "ui_references"]


# ---------- add_categories(folder): new folders reach an old brain ----------

OLD_INDEX = """# Second brain: index

Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_jira.

## servers
Holds: where things run and where files live.
- [Report server](servers/report-server.md): what is on it.

## utils
Holds: setup steps for your own laptop: installs, settings, fixes that worked.
"""


def old_brain(tmp_path, index=OLD_INDEX):
    folder = tmp_path / "_2nd_brain"
    (folder / "servers").mkdir(parents=True)
    (folder / "utils").mkdir()
    (folder / "servers" / "report-server.md").write_text("# Report server\n", encoding="utf-8")
    (folder / sb.INDEX).write_text(index, encoding="utf-8")
    return folder


def test_an_old_brain_gets_the_three_new_folders_and_keeps_every_line(tmp_path):
    folder = old_brain(tmp_path)
    assert sb.add_categories(folder) == ["projects", "retro_issues", "ui_references"]
    text = (folder / sb.INDEX).read_text(encoding="utf-8")
    assert text.startswith(OLD_INDEX)                       # nothing above changed, the old glossary line too
    for name in ("projects", "retro_issues", "ui_references"):
        assert f"## {name}\nHolds: {sb.CATEGORIES[name]}" in text and (folder / name).is_dir()
    assert sb.check_index(folder) == []
    assert sb.add_categories(folder) == []                  # the second time: nothing to add
    assert (folder / sb.INDEX).read_text(encoding="utf-8") == text


def test_an_index_with_no_last_newline_still_gets_clean_headings(tmp_path):
    folder = old_brain(tmp_path, OLD_INDEX.rstrip("\n"))
    sb.add_categories(folder)
    assert "fixes that worked.\n\n## projects\n" in (folder / sb.INDEX).read_text(encoding="utf-8")


def test_a_new_category_already_there_in_other_capitals_is_not_added_again(tmp_path):
    folder = old_brain(tmp_path, OLD_INDEX + "\n## Projects\nHolds: open work.\n")
    (folder / "Projects").mkdir()
    assert "projects" not in sb.add_categories(folder)


def test_add_categories_in_a_locked_index_is_a_brain_error(tmp_path, monkeypatch):
    folder = old_brain(tmp_path)

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(sb.Path, "write_text", locked)
    with pytest.raises(sb.BrainError) as err:
        sb.add_categories(folder)
    assert "index.md" in str(err.value) and "close it" in str(err.value)


# ---------- in_git_repo(folder): a warning, the brain is still used ----------

def test_a_brain_inside_a_git_repo_gives_a_warning(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    folder = tmp_path / "repo" / "notes" / "_2nd_brain"
    folder.mkdir(parents=True)
    said = sb.in_git_repo(folder)
    assert "git" in said and str(tmp_path / "repo") in said and "brain_folder=" in said


def test_a_git_file_counts_too_and_a_brain_with_its_own_git_does(tmp_path):
    (tmp_path / "_2nd_brain").mkdir()
    (tmp_path / "_2nd_brain" / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    assert sb.in_git_repo(tmp_path / "_2nd_brain")


def test_a_brain_outside_any_repo_gives_no_warning(tmp_path):
    (tmp_path / "_2nd_brain").mkdir()
    assert sb.in_git_repo(tmp_path / "_2nd_brain") == ""


# ---------- stamp(now): New York time, standard library only ----------

@pytest.mark.parametrize("moment, expected", [
    ("03/08/2026 06:59", "03/08/2026 01:59 EST"),           # spring forward: 02:00 EST becomes 03:00 EDT
    ("03/08/2026 07:00", "03/08/2026 03:00 EDT"),
    ("11/01/2026 05:59", "11/01/2026 01:59 EDT"),           # fall back: 02:00 EDT becomes 01:00 EST
    ("11/01/2026 06:00", "11/01/2026 01:00 EST"),
    ("07/04/2026 16:00", "07/04/2026 12:00 EDT"),
    ("12/14/2026 14:12", "12/14/2026 09:12 EST"),
    ("01/01/2027 03:30", "12/31/2026 22:30 EST"),           # the day before, in New York
])
def test_stamp_is_new_york_time_with_its_label(moment, expected):
    assert sb.stamp(utc(moment)) == expected


def test_stamp_reads_a_time_in_another_zone_the_same_way():
    london = timezone(timedelta(hours=0))
    berlin = timezone(timedelta(hours=1))
    assert sb.stamp(utc("12/14/2026 14:12").astimezone(berlin)) == "12/14/2026 09:12 EST"
    assert sb.stamp(utc("12/14/2026 14:12").astimezone(london)) == "12/14/2026 09:12 EST"


def test_stamp_with_no_time_uses_now():
    assert sb.stamp().endswith((" EST", " EDT"))


# ---------- log_use(folder, action, page, now): one line in usage.log ----------

def test_log_use_adds_one_line(tmp_path):
    folder = tmp_path / "_2nd_brain"
    folder.mkdir()
    assert sb.log_use(folder, "handed", "projects/rrh.md", utc("12/14/2026 14:12")) is True
    assert sb.log_use(folder, "saved", "people/me.md", utc("12/14/2026 14:13")) is True
    assert (folder / sb.USAGE_LOG).read_text(encoding="utf-8") == (
        "12/14/2026 09:12 EST  handed  projects/rrh.md\n12/14/2026 09:13 EST  saved  people/me.md\n")


def test_log_use_with_a_missing_folder_makes_nothing_and_logs_why(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.log_use(tmp_path / "gone", "handed", "x/y.md", utc("12/14/2026 14:12")) is False
    assert not (tmp_path / "gone").exists() and "gone" in caplog.text


def test_log_use_with_a_locked_log_returns_false_and_logs_why(tmp_path, monkeypatch, caplog):
    folder = tmp_path / "_2nd_brain"
    folder.mkdir()

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(sb.Path, "open", locked)
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.log_use(folder, "handed", "x/y.md", utc("12/14/2026 14:12")) is False
    assert "usage.log" in caplog.text


def test_the_usage_log_is_no_index_problem(tmp_path):
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    sb.log_use(folder, "handed", "x/y.md", utc("12/14/2026 14:12"))
    assert sb.check_index(folder) == []


# ---------- the hooks: the index in every folder, from brain_folder= ----------

def brain_settings(tmp_path):
    settings, _ = setup(tmp_path)
    assert settings["brain_folder"] == str(tmp_path / "_2nd_brain")       # the shared test helper has the line
    return settings


def start_in(settings, cwd):
    return hooks.session_start({"cwd": str(cwd), "source": "startup"}, settings, NOW)[0]


@pytest.mark.real_brain
@pytest.mark.parametrize("where", ["elsewhere", "work_repos", "work_repos/DEMO-1"])
def test_session_start_hands_the_index_in_every_folder(tmp_path, where):
    settings = brain_settings(tmp_path)
    (tmp_path / where).mkdir(parents=True, exist_ok=True)
    context = start_in(settings, tmp_path / where)
    assert "ticket-flow:second-brain" in context and "## projects" in context
    assert (tmp_path / "_2nd_brain" / sb.INDEX).is_file()
    assert not (tmp_path / "work_repos" / sb.BRAIN).exists()


@pytest.mark.real_brain
def test_session_start_with_no_brain_folder_line_says_what_to_add_in_every_folder(tmp_path):
    settings, _ = setup(tmp_path)
    del settings["brain_folder"]
    (tmp_path / "elsewhere").mkdir()
    for where in (tmp_path / "elsewhere", tmp_path / "work_repos"):
        context = start_in(settings, where)
        assert context.startswith("Second brain:") and "brain_folder=" in context
    assert not (tmp_path / "work_repos" / sb.BRAIN).exists()


@pytest.mark.real_brain
def test_session_start_tells_about_new_folders_added_to_an_old_brain(tmp_path):
    settings = brain_settings(tmp_path)
    old_brain(tmp_path)
    context = start_in(settings, tmp_path / "work_repos")
    assert "projects, retro_issues, ui_references" in context
    assert "projects, retro_issues" not in start_in(settings, tmp_path / "work_repos")


@pytest.mark.real_brain
def test_session_start_warns_about_a_brain_in_a_git_repo_and_still_hands_it(tmp_path):
    settings = {**brain_settings(tmp_path), "brain_folder": str(tmp_path / "repo" / "_2nd_brain")}
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    context = start_in(settings, tmp_path / "work_repos")
    assert "git repo" in context and "## people" in context


@pytest.mark.real_brain
def test_session_start_with_no_work_repos_still_hands_the_brain(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    settings = {"brain_folder": str(tmp_path / "_2nd_brain")}
    assert "## people" in start_in(settings, tmp_path / "elsewhere")


def gate(settings, path, content):
    return hooks.gate({"tool_name": "Write", "tool_input": {"file_path": str(path), "content": content}}, settings)


def test_the_gate_guards_the_brain_from_its_settings_line_even_without_work_repos(tmp_path):
    secret = "token: xoxp-1234567890-0987654321-abcdefABCDEF"
    settings = brain_settings(tmp_path)
    assert "a token" in gate(settings, tmp_path / "_2nd_brain" / "apis" / "x.md", secret)
    assert "a token" in gate({"brain_folder": settings["brain_folder"]}, tmp_path / "_2nd_brain" / "x.md", secret)
    assert gate(settings, tmp_path / "work_repos" / sb.BRAIN / "x.md", secret) == ""   # the old place: no brain now


def test_after_edit_checks_the_brain_named_in_settings(tmp_path, capsys):
    settings = brain_settings(tmp_path)
    sb.make_starter(tmp_path / "_2nd_brain")
    (tmp_path / "_2nd_brain" / "loose.md").write_text("x", encoding="utf-8")
    event = {"tool_input": {"file_path": str(tmp_path / "_2nd_brain" / "loose.md")}}
    assert hooks.main(["after-edit"], io.StringIO(json.dumps(event)), settings_ini(tmp_path, settings), NOW) == 0
    assert "loose.md sits loose" in capsys.readouterr().out


def test_a_paste_gets_the_save_reminder_in_any_folder_with_a_brain(tmp_path, capsys):
    settings = brain_settings(tmp_path)
    sb.make_starter(tmp_path / "_2nd_brain")
    event = {"cwd": str(tmp_path), "prompt": PASTE}
    assert hooks.main(["prompt"], io.StringIO(json.dumps(event)), settings_ini(tmp_path, settings), NOW) == 0
    assert "ticket-flow:second-brain" in capsys.readouterr().out


def test_the_prompt_hook_without_settings_ini_still_gives_the_one_step_line(tmp_path, capsys):
    event = {"cwd": str(tmp_path), "prompt": PASTE}
    assert hooks.main(["prompt"], io.StringIO(json.dumps(event)), tmp_path / "missing.ini", NOW) == 0
    out = capsys.readouterr().out
    assert hooks.ONE_STEP in out and "second-brain" not in out


def test_settings_example_has_the_brain_folder_line_with_a_comment():
    lines = (hooks.Path(__file__).parent.parent / "settings.ini.example").read_text(encoding="utf-8").splitlines()
    at = lines.index("brain_folder=")
    assert lines[at - 1].startswith("#")


# ---------- review round 1 (2026-12-13) ----------

@pytest.mark.parametrize("where", ["work_repos", "."], ids=["work_repos itself", "the folder above it"])
def test_a_brain_folder_that_is_work_repos_or_above_it_is_refused(tmp_path, where):
    """Else every ticket file would count as a brain file and the gate would let code through."""
    settings, _ = setup(tmp_path)
    settings["brain_folder"] = str((tmp_path / where).resolve())
    folder, why = sb.brain_folder(settings)
    assert folder is None and "work_repos" in why and "brain_folder=" in why


def test_the_gate_still_judges_a_ticket_file_that_also_sits_in_the_brain(tmp_path):
    """A brain set inside a ticket folder: a clean write there still meets the ticket rules (no code before the yes)."""
    settings, _ = setup(tmp_path)
    work = tmp_path / "work_repos" / "DEMO-1"
    work.mkdir()
    (work / "ticket.md").write_text("A made-up ticket.\n", encoding="utf-8")
    settings["brain_folder"] = str(work)
    said = gate(settings, work / "main.py", "print('hi')\n")
    assert "no creator's yes yet" in said and "secret" not in said     # the ticket rule judged it, not the brain


def test_a_git_check_that_cannot_read_a_folder_logs_why(tmp_path, monkeypatch, caplog):
    (tmp_path / "_2nd_brain").mkdir()
    original = sb.Path.exists

    def denied(self, *args, **kwargs):
        if self.name == ".git":
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(sb.Path, "exists", denied)
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.in_git_repo(tmp_path / "_2nd_brain") == ""
    assert "git" in caplog.text


def test_settings_brain_logs_why_there_is_no_brain(tmp_path, caplog):
    with caplog.at_level("INFO", logger="work_repos_hooks"):
        assert hooks.settings_brain(tmp_path / "missing.ini") is None
    assert "missing.ini" in caplog.text


def test_a_paste_with_a_locked_brain_logs_why_there_is_no_reminder(tmp_path, monkeypatch, caplog):
    original = sb.Path.is_file

    def denied(self, *args, **kwargs):
        if sb.BRAIN in str(self):
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(sb.Path, "is_file", denied)
    with caplog.at_level("WARNING", logger="work_repos_hooks"):
        assert hooks.brain_reminder({"prompt": PASTE}, tmp_path / sb.BRAIN) == ""
    assert "index.md" in caplog.text


# ---------- review round 2 (2026-12-13) ----------

def test_a_tick_in_a_ticket_that_also_sits_in_the_brain_still_gets_its_checklist(tmp_path):
    """The brain check of an edit must never hide the tick checklist (brain_folder= set to a ticket folder)."""
    from test_work_repos_hooks import SESSION, begin, tick, ticket
    settings, work = ticket(tmp_path)
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "tool_input": {"file_path": str(tick(work))}}, NOW,
                            work)
    assert "M2 ticked in requirements.md" in said


# ---------- move_project_page: ✓ Complete moves the project's page, Restore moves it back (setup rethink M29) ----------

def project_brain(tmp_path, page_text=None):
    """A starter brain with projects/demo-12.md and its index line (page_text None = no page, no line)."""
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    if page_text is not None:
        (folder / "projects" / "demo-12.md").write_text(page_text, encoding="utf-8")
        index = (folder / sb.INDEX).read_text(encoding="utf-8").replace(
            "(done = it moves to completed_projects).\n",
            "(done = it moves to completed_projects).\n- [DEMO-12](projects/demo-12.md): a daily report of old files.\n")
        (folder / sb.INDEX).write_text(index, encoding="utf-8")
    return folder


PAGE = "# DEMO-12\n- 12/01/2026 09:00 EST: where it is: C:\\work_repos\\DEMO-12\n"


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_complete_moves_the_page_and_its_index_line_and_adds_the_new_place(tmp_path):
    folder = project_brain(tmp_path, PAGE)

    said = sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\Documents\\PROD_SCRIPTS\\DEMO-12",
                                now=utc("12/14/2026 14:12"))

    assert said == ""
    assert not (folder / "projects" / "demo-12.md").exists()
    assert (folder / "completed_projects" / "demo-12.md").read_text(encoding="utf-8").splitlines() == [
        "# DEMO-12",
        "- 12/01/2026 09:00 EST: where it is: C:\\work_repos\\DEMO-12 (replaced 12/14/2026 09:12 EST)",
        "- 12/14/2026 09:12 EST: where it is: C:\\Documents\\PROD_SCRIPTS\\DEMO-12"]
    index = sb.read_index(folder)["categories"]
    assert index["projects"]["pages"] == []
    assert [p["link"] for p in index["completed_projects"]["pages"]] == ["completed_projects/demo-12.md"]
    assert sb.check_index(folder) == []
    assert "moved  completed_projects/demo-12.md" in (folder / sb.USAGE_LOG).read_text(encoding="utf-8")


def test_restore_moves_the_page_back_with_its_index_line(tmp_path):
    folder = project_brain(tmp_path, PAGE)
    sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\Documents\\PROD_SCRIPTS\\DEMO-12",
                         now=utc("12/14/2026 14:12"))

    said = sb.move_project_page(folder, "DEMO-12", done=False, where="C:\\work_repos\\DEMO-12",
                                now=utc("12/15/2026 14:00"))

    assert said == ""
    assert not (folder / "completed_projects" / "demo-12.md").exists()
    lines = (folder / "projects" / "demo-12.md").read_text(encoding="utf-8").splitlines()
    assert lines[-1] == "- 12/15/2026 09:00 EST: where it is: C:\\work_repos\\DEMO-12"
    assert lines[-2].endswith("(replaced 12/15/2026 09:00 EST)")
    assert [p["link"] for p in sb.read_index(folder)["categories"]["projects"]["pages"]] == ["projects/demo-12.md"]
    assert sb.check_index(folder) == []


def test_no_new_place_moves_the_page_and_adds_no_line(tmp_path):
    folder = project_brain(tmp_path, PAGE)
    assert sb.move_project_page(folder, "DEMO-12", done=True, now=utc("12/14/2026 14:12")) == ""
    assert (folder / "completed_projects" / "demo-12.md").read_text(encoding="utf-8") == PAGE


def test_no_brain_or_no_page_moves_nothing_and_logs_one_line(tmp_path, caplog):
    folder = project_brain(tmp_path)
    before = snapshot(folder)
    with caplog.at_level("INFO", logger="second_brain"):
        assert sb.move_project_page(None, "DEMO-12", done=True) == ""
        assert sb.move_project_page(folder, "DEMO-12", done=True) == ""
    assert snapshot(folder) == before
    assert "no brain" in caplog.text and "projects/demo-12.md" in caplog.text


def test_a_missing_brain_folder_moves_nothing_and_says_nothing(tmp_path):
    assert sb.move_project_page(tmp_path / "gone", "DEMO-12", done=True) == ""
    assert not (tmp_path / "gone").exists()


STORY = "# DEMO-12 report\nThe whole story, A to Z.\n"


def with_story(folder):
    """project-summary's page at the close: completed_projects/DEMO-12.md (its own capitals) + its index line."""
    (folder / "completed_projects" / "DEMO-12.md").write_text(STORY, encoding="utf-8")
    index = (folder / sb.INDEX).read_text(encoding="utf-8").replace(
        "## completed_projects\nHolds: a summary of each finished project.\n",
        "## completed_projects\nHolds: a summary of each finished project.\n"
        "- [DEMO-12 report](completed_projects/DEMO-12.md): a daily report of old files, the story.\n")
    (folder / sb.INDEX).write_text(index, encoding="utf-8")


def test_complete_joins_the_facts_into_the_story_page_the_summary_wrote(tmp_path):
    """SH L45-47: one page per project; at Complete it goes to completed_projects and gets the new path + the story."""
    folder = project_brain(tmp_path, PAGE)
    with_story(folder)

    said = sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\Documents\\PROD_SCRIPTS\\DEMO-12",
                                now=utc("12/14/2026 14:12"))

    assert said == ""
    assert sorted(p.name for p in (folder / "completed_projects").iterdir()) == ["DEMO-12.md"]
    assert not (folder / "projects" / "demo-12.md").exists()
    assert (folder / "completed_projects" / "DEMO-12.md").read_text(encoding="utf-8").splitlines() == [
        "# DEMO-12 report",
        "The whole story, A to Z.",
        "- 12/01/2026 09:00 EST: where it is: C:\\work_repos\\DEMO-12 (replaced 12/14/2026 09:12 EST)",
        "- 12/14/2026 09:12 EST: where it is: C:\\Documents\\PROD_SCRIPTS\\DEMO-12"]
    index = sb.read_index(folder)["categories"]
    assert index["projects"]["pages"] == []
    assert [p["link"] for p in index["completed_projects"]["pages"]] == ["completed_projects/DEMO-12.md"]
    assert sb.check_index(folder) == []


def test_restore_of_a_joined_page_brings_it_back_whole(tmp_path):
    folder = project_brain(tmp_path, PAGE)
    with_story(folder)
    sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\x", now=utc("12/14/2026 14:12"))

    assert sb.move_project_page(folder, "DEMO-12", done=False, where="C:\\work_repos\\DEMO-12",
                                now=utc("12/15/2026 14:00")) == ""

    page = (folder / "projects" / "DEMO-12.md").read_text(encoding="utf-8")
    assert page.startswith(STORY) and page.splitlines()[-1].endswith("where it is: C:\\work_repos\\DEMO-12")
    assert [p["link"] for p in sb.read_index(folder)["categories"]["projects"]["pages"]] == ["projects/DEMO-12.md"]
    assert sb.check_index(folder) == []


def test_a_join_whose_index_cannot_be_written_changes_nothing(tmp_path, monkeypatch):
    folder = project_brain(tmp_path, PAGE)
    with_story(folder)
    before = snapshot(folder)
    real_replace = sb.os.replace

    def index_locked(src, dst):
        if sb.Path(dst).name == sb.INDEX:
            raise PermissionError(13, "The process cannot access the file")
        real_replace(src, dst)
    monkeypatch.setattr(sb.os, "replace", index_locked)
    said = sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\x", now=utc("12/14/2026 14:12"))
    assert said.startswith("Your second brain page projects/demo-12.md did not move")
    assert snapshot(folder) == before


def test_a_locked_page_moves_nothing_and_says_what_to_do(tmp_path, monkeypatch, caplog):
    folder = project_brain(tmp_path, PAGE)
    before = snapshot(folder)

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "The process cannot access the file")
    monkeypatch.setattr(sb.os, "replace", locked)
    with caplog.at_level("WARNING", logger="second_brain"):
        said = sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\x", now=utc("12/14/2026 14:12"))
    assert snapshot(folder) == before
    assert said.startswith("Your second brain page projects/demo-12.md did not move")
    assert "close it in other programs" in said.lower()
    assert "demo-12.md" in caplog.text


def test_an_index_that_cannot_be_written_puts_the_page_back(tmp_path, monkeypatch):
    folder = project_brain(tmp_path, PAGE)
    before = snapshot(folder)
    real_replace = sb.os.replace

    def index_locked(src, dst):
        if sb.Path(dst).name == sb.INDEX:
            raise PermissionError(13, "The process cannot access the file")
        real_replace(src, dst)
    monkeypatch.setattr(sb.os, "replace", index_locked)
    said = sb.move_project_page(folder, "DEMO-12", done=True, where="C:\\x", now=utc("12/14/2026 14:12"))
    assert said.startswith("Your second brain page projects/demo-12.md did not move")
    assert snapshot(folder) == before
